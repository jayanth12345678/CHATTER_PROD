"""In-chat games: Connect 4 and Truth or Dare.

The chat never yields control: an invite is a normal event, a decline leaves the
conversation untouched, and a game is a panel the pair can close. Every action
is validated against stored state, so a modified client cannot claim a win,
invent a prompt card, or skip the other person's turn.

A game is bound to one match and is abandoned when the conversation ends. It is
never rated and never creates a connection; the Spark flow stays separate.

Connect 4 is a board. Truth or Dare is a small alternating round:

    choosing -> picking -> answering -> next round

Only the chooser may draw/choose; only the responder may finish/pass. The
maintenance sweep auto-passes an expired round so a game cannot freeze the chat.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, rate_limited
from app.core.security import now_utc
from app.db.redis import get_redis
from app.games import connect4
from app.games import truth_or_dare as tod
from app.models.enums import GameStatus, GameType, MatchStatus
from app.models.games import Game
from app.models.sessions import AnonymousSession
from app.realtime.channels import publish, room_channel
from app.repositories.games import GameRepository
from app.repositories.matches import MatchRepository
from app.repositories.sessions import SessionRepository
from app.schemas import GameView, TruthOrDareView
from app.services.rate_limit import RateLimiter
from app.settings import Settings, get_settings

logger = logging.getLogger("chatter.games")

INVITE_TTL_SECONDS = 60


class GameService:
    def __init__(
        self, redis: Redis | None = None, settings: Settings | None = None
    ) -> None:
        self._redis = redis or get_redis()
        self._settings = settings or get_settings()

    async def invite(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        *,
        game_type: GameType = GameType.CONNECT4,
        tone: str | None = None,
    ) -> Game:
        self._assert_enabled()
        limit = await RateLimiter(self._redis).hit(
            bucket="game-invite",
            identity=str(session.id),
            limit=self._settings.game_invite_rate_limit,
            window_seconds=self._settings.game_invite_rate_window_seconds,
        )
        if not limit.allowed:
            raise rate_limited(limit.retry_after_ms)

        match = await MatchRepository(db).get_active_for_update(session.id)
        if match is None:
            raise AppError(
                "NOT_IN_MATCH", "You are not in an active chat.", status_code=409
            )
        partner = await SessionRepository(db).partner_for(match, session.id)
        if partner is None:
            raise AppError(
                "NOT_IN_MATCH", "Your partner is no longer available.", status_code=409
            )

        initial_state: dict | None = None
        if game_type == GameType.TRUTH_OR_DARE:
            normalized = tod.normalize_tone(tone)
            if normalized is None:
                raise AppError(
                    "GAME_OPTION_INVALID",
                    "Pick a tone before inviting someone to Truth or Dare.",
                    status_code=422,
                )
            # The host picked the tone, so the guest gets the first choice. That
            # keeps the invitation from feeling like a host-controlled quiz.
            initial_state = tod.new_state(
                normalized,
                partner.id,
                session.id,
                max_rounds=self._settings.truth_or_dare_rounds,
            )
        elif tone is not None:
            raise AppError(
                "GAME_OPTION_INVALID",
                "That option is only used by Truth or Dare.",
                status_code=422,
            )

        repo = GameRepository(db)
        existing = await repo.open_for_match(match.id)
        now = now_utc()
        if existing is not None:
            if not self._is_expired(existing, now):
                raise AppError(
                    "GAME_ALREADY_OPEN",
                    "There is already a game open in this chat.",
                    status_code=409,
                )
            # The maintenance sweep runs every minute; close an expired game
            # now so it cannot block a fresh invite in the meantime.
            await self._abandon(
                existing,
                db,
                reason="timeout" if existing.status == GameStatus.ACTIVE else "expired",
                now=now,
            )

        game = await repo.create(
            match_id=match.id,
            game_type=game_type,
            host_session_id=session.id,
            guest_session_id=partner.id,
            expires_at=now + timedelta(seconds=INVITE_TTL_SECONDS),
            state=initial_state,
        )
        await db.commit()
        await self._publish(match.id, "game.invited", self._view(game))
        logger.info(
            "game invited",
            extra={
                "match_id": str(match.id),
                "session_id": str(session.id),
                "game": game_type.value,
            },
        )
        return game

    async def accept(
        self, db: AsyncSession, session: AnonymousSession, game_id: uuid.UUID
    ) -> Game:
        self._assert_enabled()
        game = await self._participant_game(db, session, game_id, lock=True)
        if game.status != GameStatus.INVITED:
            raise self._unavailable()
        if game.guest_session_id != session.id:
            raise AppError(
                "GAME_NOT_YOURS", "Only the person invited can accept.", status_code=403
            )
        now = now_utc()
        if game.expires_at is not None and game.expires_at <= now:
            game.status = GameStatus.ABANDONED
            game.ended_at = now
            await db.commit()
            await self._publish(
                game.match_id,
                "game.result",
                {**self._view(game), "reason": "expired"},
            )
            raise AppError(
                "GAME_EXPIRED", "That invitation has expired.", status_code=409
            )

        game.status = GameStatus.ACTIVE
        game.started_at = now
        game.expires_at = None
        if game.game_type == GameType.CONNECT4:
            game.board = connect4.empty_board()
            game.moves = 0
            game.turn_session_id = game.host_session_id
            game.turn_deadline_at = now + timedelta(
                seconds=self._settings.game_turn_seconds
            )
        else:
            state = self._state_or_none(game)
            if state is None:
                await self._abandon(game, db, reason="error", now=now)
                raise self._unavailable()
            # A fresh state resets the 60-second invite clock and any cards that
            # were dealt before the guest accepted.
            state = tod.new_state(
                state["tone"],
                game.guest_session_id,
                game.host_session_id,
                max_rounds=self._settings.truth_or_dare_rounds,
            )
            game.state = state
            game.board = []
            game.moves = 0
            self._set_tod_turn(game, state, now)

        await db.commit()
        await self._publish(game.match_id, "game.started", self._view(game))
        return game

    async def decline(
        self, db: AsyncSession, session: AnonymousSession, game_id: uuid.UUID
    ) -> Game:
        self._assert_enabled()
        game = await self._participant_game(db, session, game_id, lock=True)
        if game.status != GameStatus.INVITED:
            raise self._unavailable()
        if game.guest_session_id != session.id:
            raise AppError(
                "GAME_NOT_YOURS", "Only the person invited can decline.", status_code=403
            )
        game.status = GameStatus.DECLINED
        game.ended_at = now_utc()
        await db.commit()
        await self._publish(
            game.match_id,
            "game.result",
            {**self._view(game), "reason": "declined"},
        )
        return game

    async def move(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        column: int,
    ) -> Game:
        self._assert_enabled()
        await self._action_limit(session)
        game = await self._participant_game(db, session, game_id, lock=True)
        if game.game_type != GameType.CONNECT4:
            raise self._unavailable()
        if game.status != GameStatus.ACTIVE:
            raise self._unavailable()
        now = now_utc()
        if game.turn_deadline_at is not None and game.turn_deadline_at <= now:
            await self._abandon(game, db, reason="timeout", now=now)
            raise AppError(
                "GAME_TIMED_OUT", "That turn timed out.", status_code=409
            )
        if game.turn_session_id != session.id:
            raise AppError(
                "GAME_NOT_YOUR_TURN", "It is the other player's turn.", status_code=409
            )

        board = connect4.board_from_payload(game.board)
        if board is None:
            logger.error(
                "stored game board is malformed",
                extra={"event": f"game_id={game.id}"},
            )
            await self._abandon(game, db, reason="error", now=now)
            raise self._unavailable()

        player = (
            connect4.HOST
            if session.id == game.host_session_id
            else connect4.GUEST
        )
        try:
            next_board, _row = connect4.drop(board, column, player)
        except ValueError as exc:
            raise AppError(
                "GAME_COLUMN_FULL",
                "That column is full. Pick another.",
                status_code=409,
            ) from exc

        game.board = next_board
        game.moves += 1
        champion = connect4.winner(next_board)
        if champion is not None:
            game.status = GameStatus.WON
            game.winner_session_id = (
                game.host_session_id if champion == connect4.HOST else game.guest_session_id
            )
            game.turn_session_id = None
            game.turn_deadline_at = None
            game.ended_at = now
        elif connect4.board_full(next_board):
            game.status = GameStatus.DRAW
            game.winner_session_id = None
            game.turn_session_id = None
            game.turn_deadline_at = None
            game.ended_at = now
        else:
            game.turn_session_id = (
                game.guest_session_id
                if session.id == game.host_session_id
                else game.host_session_id
            )
            game.turn_deadline_at = now + timedelta(
                seconds=self._settings.game_turn_seconds
            )

        await db.commit()
        await self._publish(game.match_id, "game.state", self._view(game))
        if game.status in (GameStatus.WON, GameStatus.DRAW):
            await self._publish(
                game.match_id,
                "game.result",
                {**self._view(game), "reason": "finished"},
            )
        return game

    async def draw(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        mode: str,
    ) -> Game:
        """Deal three cards for the chooser's selected mode."""
        self._assert_enabled()
        await self._action_limit(session)
        game, state, now = await self._tod_action_game(db, session, game_id)
        if state["phase"] not in ("choosing", "picking"):
            raise self._phase_error("Pick a truth or dare first.")
        self._assert_chooser(state, session)
        normalized_mode = tod.normalize_mode(mode)
        if normalized_mode is None:
            raise AppError(
                "GAME_OPTION_INVALID", "Pick truth or dare.", status_code=422
            )
        options = tod.deal(state, normalized_mode)
        if not options:
            logger.error(
                "truth or dare deck is empty",
                extra={"event": f"game_id={game.id}"},
            )
            await self._abandon(game, db, reason="error", now=now)
            raise self._unavailable()

        tod.remember_options(state, options)
        state.update(
            {
                "mode": normalized_mode,
                "options": options,
                "phase": "picking",
                "prompt": None,
            }
        )
        game.state = state
        game.turn_session_id = session.id
        game.turn_deadline_at = now + timedelta(
            seconds=self._settings.truth_or_dare_choose_seconds
        )
        await db.commit()
        await self._publish(game.match_id, "game.state", self._view(game))
        return game

    async def choose(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        *,
        prompt_id: str | None,
        custom_text: str | None,
    ) -> Game:
        """Lock in one dealt card or a validated custom prompt."""
        self._assert_enabled()
        await self._action_limit(session)
        game, state, now = await self._tod_action_game(db, session, game_id)
        if state["phase"] != "picking":
            raise self._phase_error("Pick a card first.")
        self._assert_chooser(state, session)
        try:
            prompt = tod.choose_prompt(
                state,
                prompt_id,
                custom_text=custom_text,
                max_chars=self._settings.truth_or_dare_custom_max_chars,
            )
        except ValueError as exc:
            raise AppError(
                "GAME_PROMPT_INVALID", str(exc), status_code=422
            ) from exc

        state.update(
            {
                "phase": "answering",
                "prompt": prompt,
                "mode": prompt["mode"],
                "options": [],
            }
        )
        game.state = state
        game.turn_session_id = state["responder_session_id"]
        game.turn_deadline_at = now + timedelta(
            seconds=self._settings.truth_or_dare_answer_seconds
        )
        await db.commit()
        await self._publish(game.match_id, "game.state", self._view(game))
        return game

    async def finish_round(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        *,
        status: str,
    ) -> Game:
        """Close the answering round as done or passed. Only the responder."""
        self._assert_enabled()
        await self._action_limit(session)
        game, state, now = await self._tod_action_game(db, session, game_id)
        if state["phase"] != "answering":
            raise self._phase_error("That round is not waiting on an answer.")
        if state.get("responder_session_id") != str(session.id):
            raise AppError(
                "GAME_NOT_YOUR_TURN",
                "The other person is answering this one.",
                status_code=409,
            )
        if status not in ("done", "passed"):
            raise AppError("GAME_OPTION_INVALID", "Unknown round result.", status_code=422)
        await self._close_tod_round(
            game, state, db, now=now, status=status, actor=session.id
        )
        return game

    async def nudge(
        self, db: AsyncSession, session: AnonymousSession, game_id: uuid.UUID
    ) -> Game:
        """A rate-limited, non-persistent tap on the shoulder."""
        self._assert_enabled()
        limit = await RateLimiter(self._redis).hit(
            bucket="game-nudge",
            identity=str(session.id),
            limit=1,
            window_seconds=self._settings.truth_or_dare_nudge_cooldown_seconds,
        )
        if not limit.allowed:
            raise rate_limited(limit.retry_after_ms)
        game = await self._participant_game(db, session, game_id, lock=False)
        if game.game_type != GameType.TRUTH_OR_DARE or game.status != GameStatus.ACTIVE:
            raise self._unavailable()
        await self._publish(
            game.match_id,
            "game.nudged",
            {"game_id": str(game.id), "by_session_id": str(session.id)},
        )
        return game

    async def leave(
        self, db: AsyncSession, session: AnonymousSession, game_id: uuid.UUID
    ) -> Game:
        game = await self._participant_game(db, session, game_id, lock=True)
        if game.status not in (GameStatus.INVITED, GameStatus.ACTIVE):
            raise self._unavailable()
        await self._abandon(game, db, reason="left", now=now_utc())
        return game

    async def open_for_match(self, db: AsyncSession, match_id: uuid.UUID) -> dict | None:
        """The reconnect payload. Expired states are advanced, not restored stale."""
        game = await GameRepository(db).open_for_match(match_id)
        if game is None:
            return None
        now = now_utc()
        if not self._is_expired(game, now):
            return self._view(game)
        if game.status == GameStatus.INVITED:
            await self._abandon(game, db, reason="expired", now=now)
            return None
        if game.game_type == GameType.CONNECT4:
            await self._abandon(game, db, reason="timeout", now=now)
            return None
        state = self._state_or_none(game)
        if state is None:
            await self._abandon(game, db, reason="error", now=now)
            return None
        # A Truth or Dare timeout is a passed round, not a dead game. Advance
        # before restoring so a refresh never brings back an expired prompt.
        await self._close_tod_round(
            game, state, db, now=now, status="timeout", actor=None
        )
        return self._view(game)

    async def sweep(self, db: AsyncSession) -> int:
        """Close expired invites and advance/pass expired rounds. Safe per worker."""
        games = await GameRepository(db).stale(now=now_utc())
        if not games:
            return 0
        now = now_utc()
        payloads: list[tuple[uuid.UUID, str, dict]] = []
        for game in games:
            if game.status == GameStatus.INVITED:
                game.status = GameStatus.ABANDONED
                game.ended_at = now
                game.turn_session_id = None
                game.turn_deadline_at = None
                payloads.append(
                    (
                        game.match_id,
                        "game.result",
                        {**self._view(game), "reason": "expired"},
                    )
                )
                continue

            if game.game_type == GameType.CONNECT4:
                game.status = GameStatus.ABANDONED
                game.ended_at = now
                game.turn_session_id = None
                game.turn_deadline_at = None
                payloads.append(
                    (
                        game.match_id,
                        "game.result",
                        {**self._view(game), "reason": "timeout"},
                    )
                )
                continue

            state = self._state_or_none(game)
            if state is None:
                game.status = GameStatus.ABANDONED
                game.ended_at = now
                game.turn_session_id = None
                game.turn_deadline_at = None
                payloads.append(
                    (
                        game.match_id,
                        "game.result",
                        {**self._view(game), "reason": "error"},
                    )
                )
                continue

            next_state = tod.advance(state, status="timeout", actor_session_id=None)
            game.state = next_state
            game.moves = next_state["completed_rounds"] + next_state["passes"]
            if tod.is_complete(next_state):
                game.status = GameStatus.COMPLETED
                game.ended_at = now
                game.turn_session_id = None
                game.turn_deadline_at = None
                payloads.append(
                    (
                        game.match_id,
                        "game.result",
                        {**self._view(game), "reason": "finished"},
                    )
                )
            else:
                self._set_tod_turn(game, next_state, now)
                payloads.append(
                    (game.match_id, "game.state", self._view(game))
                )

        await db.commit()
        for match_id, event, payload in payloads:
            await self._publish(match_id, event, payload)
        return len(games)

    async def _close_tod_round(
        self,
        game: Game,
        state: dict,
        db: AsyncSession,
        *,
        now: datetime,
        status: str,
        actor: uuid.UUID | None,
    ) -> None:
        next_state = tod.advance(
            state, status=status, actor_session_id=actor
        )
        game.state = next_state
        game.moves = next_state["completed_rounds"] + next_state["passes"]
        if tod.is_complete(next_state):
            game.status = GameStatus.COMPLETED
            game.winner_session_id = None
            game.ended_at = now
            game.turn_session_id = None
            game.turn_deadline_at = None
            await db.commit()
            await self._publish(game.match_id, "game.state", self._view(game))
            await self._publish(
                game.match_id,
                "game.result",
                {**self._view(game), "reason": "finished"},
            )
            return
        self._set_tod_turn(game, next_state, now)
        await db.commit()
        await self._publish(game.match_id, "game.state", self._view(game))

    async def _tod_action_game(
        self, db: AsyncSession, session: AnonymousSession, game_id: uuid.UUID
    ) -> tuple[Game, dict, datetime]:
        game = await self._participant_game(db, session, game_id, lock=True)
        if game.game_type != GameType.TRUTH_OR_DARE or game.status != GameStatus.ACTIVE:
            raise self._unavailable()
        state = self._state_or_none(game)
        if state is None:
            now = now_utc()
            await self._abandon(game, db, reason="error", now=now)
            raise self._unavailable()
        return game, state, now_utc()

    async def _abandon(
        self, game: Game, db: AsyncSession, *, reason: str, now: datetime
    ) -> None:
        game.status = GameStatus.ABANDONED
        game.ended_at = now
        game.turn_session_id = None
        game.turn_deadline_at = None
        await db.commit()
        await self._publish(
            game.match_id, "game.result", {**self._view(game), "reason": reason}
        )

    async def _participant_game(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        *,
        lock: bool,
    ) -> Game:
        repo = GameRepository(db)
        game = (
            await repo.get_for_update(game_id)
            if lock
            else await repo.get(game_id)
        )
        if game is None or session.id not in (
            game.host_session_id,
            game.guest_session_id,
        ):
            raise AppError(
                "GAME_NOT_FOUND", "That game could not be found.", status_code=404
            )
        match = await MatchRepository(db).get(game.match_id)
        if match is None or match.status != MatchStatus.ACTIVE:
            raise self._unavailable()
        return game

    async def _action_limit(self, session: AnonymousSession) -> None:
        limit = await RateLimiter(self._redis).hit(
            bucket="game-action",
            identity=str(session.id),
            limit=self._settings.game_move_rate_limit,
            window_seconds=self._settings.game_move_rate_window_seconds,
        )
        if not limit.allowed:
            raise rate_limited(limit.retry_after_ms)

    def _set_tod_turn(self, game: Game, state: dict, now: datetime) -> None:
        if state["phase"] == "answering":
            game.turn_session_id = uuid.UUID(str(state["responder_session_id"]))
            game.turn_deadline_at = now + timedelta(
                seconds=self._settings.truth_or_dare_answer_seconds
            )
        else:
            game.turn_session_id = uuid.UUID(str(state["chooser_session_id"]))
            game.turn_deadline_at = now + timedelta(
                seconds=self._settings.truth_or_dare_choose_seconds
            )

    @staticmethod
    def _assert_chooser(state: dict, session: AnonymousSession) -> None:
        if state.get("chooser_session_id") != str(session.id):
            raise AppError(
                "GAME_NOT_YOUR_TURN",
                "It is the other person's turn to choose.",
                status_code=409,
            )

    @staticmethod
    def _phase_error(message: str) -> AppError:
        return AppError("GAME_PHASE", message, status_code=409)

    def _state_or_none(self, game: Game) -> dict | None:
        state = tod.state_from_payload(
            game.state, max_rounds=self._settings.truth_or_dare_rounds
        )
        if state is None:
            logger.error(
                "stored game state is malformed",
                extra={"event": f"game_id={game.id}"},
            )
        return state

    @staticmethod
    def _is_expired(game: Game, now: datetime) -> bool:
        if game.status == GameStatus.INVITED:
            return game.expires_at is not None and game.expires_at <= now
        if game.status == GameStatus.ACTIVE:
            return game.turn_deadline_at is not None and game.turn_deadline_at <= now
        return False

    def _view(self, game: Game) -> dict:
        board: list[int] = []
        truth_or_dare: TruthOrDareView | None = None
        if game.game_type == GameType.CONNECT4:
            board = connect4.board_from_payload(game.board) or connect4.empty_board()
        else:
            state = self._state_or_none(game)
            if state is not None:
                truth_or_dare = TruthOrDareView(
                    tone=state["tone"],
                    round=state["round"],
                    max_rounds=state["max_rounds"],
                    phase=state["phase"],
                    chooser_session_id=state["chooser_session_id"],
                    responder_session_id=state["responder_session_id"],
                    mode=state["mode"],
                    options=state["options"],
                    prompt=state["prompt"],
                    history=state["history"],
                    completed_rounds=state["completed_rounds"],
                    passes=state["passes"],
                )
        return GameView(
            game_id=game.id,
            game=game.game_type,
            status=game.status,
            board=board,
            moves=game.moves,
            host_session_id=game.host_session_id,
            guest_session_id=game.guest_session_id,
            turn_session_id=game.turn_session_id,
            winner_session_id=game.winner_session_id,
            turn_deadline_at=game.turn_deadline_at,
            started_at=game.started_at,
            ended_at=game.ended_at,
            truth_or_dare=truth_or_dare,
        ).model_dump(mode="json")

    async def _publish(self, match_id: uuid.UUID, event: str, payload: dict) -> None:
        try:
            await publish(self._redis, room_channel(match_id), event, payload)
        except RedisError:
            logger.warning(
                "game event fan-out failed",
                exc_info=True,
                extra={"match_id": str(match_id), "event": event},
            )

    def _assert_enabled(self) -> None:
        if not self._settings.feature_games_enabled:
            raise AppError(
                "FEATURE_DISABLED",
                "Games are paused for a moment. The chat still works.",
                status_code=503,
                retryable=True,
            )

    @staticmethod
    def _unavailable() -> AppError:
        return AppError(
            "GAME_UNAVAILABLE",
            "That game is no longer open.",
            status_code=409,
        )
