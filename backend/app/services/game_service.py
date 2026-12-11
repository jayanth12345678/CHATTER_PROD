"""Connect 4, played inside an existing conversation.

The chat never yields control: an invite is a normal event, a decline leaves the
conversation untouched, and the board is a modal the pair can close. Every move
is validated against the stored board, so a modified client cannot claim a win.

A game is bound to one match and is abandoned when the conversation ends. It is
never rated and never creates a connection; the Spark flow stays separate.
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
from app.models.enums import GameStatus, MatchStatus
from app.models.games import Game
from app.models.sessions import AnonymousSession
from app.realtime.channels import publish, room_channel
from app.repositories.games import GameRepository
from app.repositories.matches import MatchRepository
from app.repositories.sessions import SessionRepository
from app.schemas import GameView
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
        self, db: AsyncSession, session: AnonymousSession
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
            # The maintenance sweep runs once a minute; close an expired board
            # now so it cannot block a fresh invite in the meantime.
            await self._abandon(
                existing,
                db,
                reason="timeout" if existing.status == GameStatus.ACTIVE else "expired",
                now=now,
            )

        game = await repo.create(
            match_id=match.id,
            host_session_id=session.id,
            guest_session_id=partner.id,
            expires_at=now + timedelta(seconds=INVITE_TTL_SECONDS),
        )
        await db.commit()
        await self._publish(
            match.id, "game.invited", self._view(game)
        )
        logger.info(
            "game invited",
            extra={"match_id": str(match.id), "session_id": str(session.id)},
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
        game.board = connect4.empty_board()
        game.turn_session_id = game.host_session_id
        game.turn_deadline_at = now + timedelta(
            seconds=self._settings.game_turn_seconds
        )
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
        limit = await RateLimiter(self._redis).hit(
            bucket="game-move",
            identity=str(session.id),
            limit=self._settings.game_move_rate_limit,
            window_seconds=self._settings.game_move_rate_window_seconds,
        )
        if not limit.allowed:
            raise rate_limited(limit.retry_after_ms)

        game = await self._participant_game(db, session, game_id, lock=True)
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

    async def leave(
        self, db: AsyncSession, session: AnonymousSession, game_id: uuid.UUID
    ) -> Game:
        game = await self._participant_game(db, session, game_id, lock=True)
        if game.status not in (GameStatus.INVITED, GameStatus.ACTIVE):
            raise self._unavailable()
        await self._abandon(game, db, reason="left", now=now_utc())
        return game

    async def open_for_match(self, db: AsyncSession, match_id: uuid.UUID) -> dict | None:
        """The reconnect payload. Expired boards are closed instead of restored."""
        game = await GameRepository(db).open_for_match(match_id)
        if game is None:
            return None
        now = now_utc()
        if self._is_expired(game, now):
            await self._abandon(game, db, reason="timeout", now=now)
            return None
        return self._view(game)

    async def sweep(self, db: AsyncSession) -> int:
        """Close expired invites and turns. Safe to run on every worker."""
        games = await GameRepository(db).stale(now=now_utc())
        if not games:
            return 0
        now = now_utc()
        payloads: list[tuple[uuid.UUID, dict]] = []
        for game in games:
            reason = "timeout" if game.status == GameStatus.ACTIVE else "expired"
            game.status = GameStatus.ABANDONED
            game.ended_at = now
            game.turn_session_id = None
            game.turn_deadline_at = None
            payloads.append(
                (game.match_id, {**self._view(game), "reason": reason})
            )
        await db.commit()
        for match_id, payload in payloads:
            await self._publish(match_id, "game.result", payload)
        return len(games)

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

    @staticmethod
    def _is_expired(game: Game, now: datetime) -> bool:
        if game.status == GameStatus.INVITED:
            return game.expires_at is not None and game.expires_at <= now
        if game.status == GameStatus.ACTIVE:
            return game.turn_deadline_at is not None and game.turn_deadline_at <= now
        return False

    def _view(self, game: Game) -> dict:
        return GameView(
            game_id=game.id,
            game=game.game_type,
            status=game.status,
            board=connect4.board_from_payload(game.board) or connect4.empty_board(),
            moves=game.moves,
            host_session_id=game.host_session_id,
            guest_session_id=game.guest_session_id,
            turn_session_id=game.turn_session_id,
            winner_session_id=game.winner_session_id,
            turn_deadline_at=game.turn_deadline_at,
            started_at=game.started_at,
            ended_at=game.ended_at,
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
