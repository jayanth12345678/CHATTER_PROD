"""In-chat games: Connect 4, Tic Tac Toe, UNO, Truth or Dare, Red Flag / Green
Flag, Two Lies, Never Have I Ever and Guess the Drawing.

The chat never yields control: an invite is a normal event, a decline leaves the
conversation untouched, and a game is a panel the pair can close. Every action
is validated against stored state, so a modified client cannot claim a win,
invent a prompt card, read the partner's private choice, or skip the clock.

A game is bound to one match and is abandoned when the conversation ends. It is
never rated and never creates a connection; the Spark flow stays separate.

Connect 4 and Tic Tac Toe are turn-based boards. The server owns the board,
turn order, win detection and turn clock; the client only sends a column or a
square:

    Connect 4:  drop a disc in one of seven columns
    Tic Tac Toe: claim one of nine squares

Truth or Dare is a shared round game:

    mode_vote -> choosing -> giving -> answering -> next round

Both people vote on the format for five seconds. The guest chooses first: they
pick truth or dare, then the host sees that choice and picks a curated card or
writes a prompt. The taker answers inside the panel. Roles swap every round.
Only the taker may draw during `choosing`; only the giver may choose during
`giving`; only the taker may answer or pass during `answering`.

Red Flag / Green Flag is a simultaneous, private-choice game:

    voting -> next statement | complete

Both people read the same curated behaviour statement for ten seconds. Each
locks red or green without seeing the other's answer. Both answers advance
immediately; an expired statement is missed and does not count. The final
percentage is revealed only when the last statement closes.

One Truth, Two Lies is a simultaneous writing and guessing game:

    writing -> guessing -> reveal -> next round | complete

Both people write one truth and two lies about the same topic. The server
shuffles each set and keeps the truth id private until both guesses are in.
Only the reveal carries statement text; completion scrubs the topic, both sets,
the guesses and the seats while keeping the scoreline.

Never Have I Ever is a simultaneous private-answer game:

    answering -> reveal -> next prompt | complete

Both people see one curated prompt and privately answer have/never. Neither
answer leaves the server until both are locked in, then both reveal together.
An unanswered round is missed and never exposes the lone answer. Completion
scrubs the prompts and answers while keeping neutral per-round result kinds.

Guess the Drawing is an alternating draw-and-guess game:

    drawing -> reveal -> next round | complete

The artist owns a stroke canvas and sees the secret word; the guesser types
answers. The secret word is never in a room event during drawing. It is sent to
the artist's own connection (or that socket's reconnect snapshot) and becomes
shared only in the reveal. Live pointer chunks are relayed without a database
write; only completed strokes are stored. Completion erases the drawing, the
guesses and the words while keeping neutral per-round results and the scoreline.

UNO is a private-hand card game:

    mode_vote -> playing -> complete

Both people vote on classic or stacking for ten seconds. The server deals and
owns every hand, the discard, the draw pile, the turn and the winner. Only the
viewer's own hand ever enters a `game.state` frame, so UNO state is published
separately to each person's user channel instead of the shared room channel.
Completion removes both hands, the draw pile and the play log while keeping the
final counts, mode and winner for the recap.

The maintenance sweep auto-advances an expired turn so a game cannot freeze the
chat. A closed game is scrubbed of prompt/answer text, statement text, drawings,
guesses and private choices before it is stored or published.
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
from app.games import doodle
from app.games import never_have_i_ever as nhie
from app.games import red_green_flag as rgf
from app.games import tic_tac_toe as ttt
from app.games import truth_or_dare as tod
from app.games import two_lies as tl
from app.games import uno
from app.models.enums import GameStatus, GameType, MatchStatus
from app.models.games import Game
from app.models.sessions import AnonymousSession
from app.realtime.channels import publish, room_channel, user_channel
from app.repositories.games import GameRepository
from app.repositories.matches import MatchRepository
from app.repositories.sessions import SessionRepository
from app.schemas import (
    DoodleGuessView,
    DoodleRoundView,
    DoodleStrokeView,
    GameView,
    GuessTheDrawingView,
    NeverHaveIEverAnswer,
    NeverHaveIEverPrompt,
    NeverHaveIEverRound,
    NeverHaveIEverView,
    RedGreenFlagStatement,
    RedGreenFlagView,
    TruthOrDareView,
    TwoLiesGuess,
    TwoLiesRound,
    TwoLiesSet,
    TwoLiesStatement,
    TwoLiesTopic,
    TwoLiesView,
    UnoView,
)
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
            # The host picked the tone and gives the opening prompt. The guest
            # is the first taker, so the choice is never host-controlled.
            initial_state = tod.new_state(
                normalized,
                session.id,
                partner.id,
                max_rounds=self._settings.truth_or_dare_rounds,
            )
        elif game_type == GameType.RED_GREEN_FLAG:
            if tone is not None:
                raise AppError(
                    "GAME_OPTION_INVALID",
                    "Red Flag / Green Flag does not use a tone.",
                    status_code=422,
                )
            # No statement is dealt until the guest accepts, so the invite
            # payload cannot leak the opening line.
            initial_state = rgf.new_state(
                session.id,
                partner.id,
                max_rounds=self._settings.red_green_flag_rounds,
            )
        elif game_type == GameType.TWO_LIES:
            if tone is not None:
                raise AppError(
                    "GAME_OPTION_INVALID",
                    "One Truth, Two Lies does not use a tone.",
                    status_code=422,
                )
            # The topic deck is dealt on accept, so the invite cannot leak the
            # first topic to someone who has not agreed to play.
            initial_state = tl.new_state(
                session.id,
                partner.id,
                max_rounds=self._settings.two_lies_rounds,
            )
        elif game_type == GameType.NEVER_HAVE_I_EVER:
            normalized = nhie.normalize_tone(tone)
            if normalized is None:
                raise AppError(
                    "GAME_OPTION_INVALID",
                    "Pick a tone before inviting someone to Never Have I Ever.",
                    status_code=422,
                )
            # The prompt deck is dealt on accept, so the invite cannot leak the
            # first prompt to someone who has not agreed to play.
            initial_state = nhie.new_state(
                session.id,
                partner.id,
                normalized,
                max_rounds=self._settings.never_have_i_ever_rounds,
            )
        elif game_type == GameType.UNO:
            if tone is not None:
                raise AppError(
                    "GAME_OPTION_INVALID",
                    "UNO does not use a tone.",
                    status_code=422,
                )
            # The invite is mode-neutral. No card is dealt until the guest
            # accepts and the short classic/stacking vote locks.
            initial_state = uno.new_state(session.id, partner.id)
        elif game_type == GameType.GUESS_THE_DRAWING:
            if tone is not None:
                raise AppError(
                    "GAME_OPTION_INVALID",
                    "Guess the Drawing does not use a tone.",
                    status_code=422,
                )
            # The word is not dealt until the guest accepts, so the invite can
            # never leak the opening word to someone who has not agreed to play.
            initial_state = doodle.new_state(
                session.id,
                partner.id,
                max_rounds=self._settings.doodle_rounds,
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
            game.turn_session_id = None
            game.turn_deadline_at = None
            self._scrub_game(game)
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
        elif game.game_type == GameType.TIC_TAC_TOE:
            # The host draws first, matching Connect 4's turn order.
            game.board = ttt.empty_board()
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
            if game.game_type == GameType.TRUTH_OR_DARE:
                # A fresh state resets the invite clock and opens the five-second
                # format vote. The guest is seated as the first taker, so the
                # host gives the opening round after the taker chooses.
                state = tod.new_state(
                    state["tone"],
                    game.host_session_id,
                    game.guest_session_id,
                    max_rounds=self._settings.truth_or_dare_rounds,
                )
                game.state = state
                game.board = []
                game.moves = 0
                game.turn_session_id = None
                game.turn_deadline_at = now + timedelta(
                    seconds=self._settings.truth_or_dare_mode_vote_seconds
                )
            elif game.game_type == GameType.RED_GREEN_FLAG:
                try:
                    state = rgf.begin(state)
                except ValueError:
                    await self._abandon(game, db, reason="error", now=now)
                    raise self._unavailable() from None
                game.state = state
                game.board = []
                game.moves = 0
                self._set_rgf_turn(game, now)
            elif game.game_type == GameType.TWO_LIES:
                try:
                    state = tl.begin(state)
                except ValueError:
                    await self._abandon(game, db, reason="error", now=now)
                    raise self._unavailable() from None
                game.state = state
                game.board = []
                game.moves = 0
                self._set_two_lies_turn(game, state, now)
            elif game.game_type == GameType.NEVER_HAVE_I_EVER:
                try:
                    state = nhie.begin(state)
                except ValueError:
                    await self._abandon(game, db, reason="error", now=now)
                    raise self._unavailable() from None
                game.state = state
                game.board = []
                game.moves = 0
                self._set_nhie_turn(game, state, now)
            elif game.game_type == GameType.UNO:
                # A fresh state drops anything prepared for the invite and
                # opens the ten-second mode vote. No card exists yet.
                state = uno.new_state(game.host_session_id, game.guest_session_id)
                game.state = state
                game.board = []
                game.moves = 0
                game.turn_session_id = None
                game.turn_deadline_at = now + timedelta(
                    seconds=self._settings.uno_mode_vote_seconds
                )
            elif game.game_type == GameType.GUESS_THE_DRAWING:
                try:
                    state = doodle.begin(state, now_epoch=now.timestamp())
                except ValueError:
                    await self._abandon(game, db, reason="error", now=now)
                    raise self._unavailable() from None
                game.state = state
                game.board = []
                game.moves = 0
                self._set_doodle_turn(game, state, now)
            else:
                await self._abandon(game, db, reason="error", now=now)
                raise self._unavailable()

        await db.commit()
        await self._publish(game.match_id, "game.started", self._view(game))
        if game.game_type == GameType.GUESS_THE_DRAWING:
            await self._publish_doodle_word(game)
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
        game.turn_session_id = None
        game.turn_deadline_at = None
        self._scrub_game(game)
        await db.commit()
        await self._publish(
            game.match_id,
            "game.result",
            {**self._view(game), "reason": "declined"},
        )
        return game

    async def vote(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        fmt: str,
    ) -> Game:
        """Lock one person's five-second format vote.

        Votes are final and recorded in arrival order. As soon as both are in,
        the format locks without waiting for the deadline; the first vote is
        the tie-breaker when the two choices differ.
        """
        self._assert_enabled()
        await self._action_limit(session)
        game, state, now = await self._tod_action_game(
            db, session, game_id, expire=False
        )
        if state["phase"] != "mode_vote":
            raise self._phase_error("The format vote has closed.")
        if game.turn_deadline_at is not None and game.turn_deadline_at <= now:
            tod.resolve_vote_timeout(state)
            game.state = state
            self._set_tod_turn(game, state, now)
            await db.commit()
            await self._publish(game.match_id, "game.state", self._view(game))
            raise AppError(
                "GAME_VOTE_CLOSED", "The format vote has closed.", status_code=409
            )
        normalized = tod.normalize_format(fmt)
        if normalized is None:
            raise AppError(
                "GAME_OPTION_INVALID",
                "Pick the deck or your own prompts.",
                status_code=422,
            )
        try:
            tod.cast_vote(state, session.id, normalized)
        except ValueError as exc:
            raise AppError(
                "GAME_VOTE_INVALID", str(exc), status_code=409
            ) from exc
        game.state = state
        if state["phase"] == "mode_vote":
            # Both people vote, so there is no single turn owner yet. Keep the
            # original five-second deadline instead of extending it on a vote.
            game.turn_session_id = None
        else:
            self._set_tod_turn(game, state, now)
        await db.commit()
        await self._publish(game.match_id, "game.state", self._view(game))
        return game

    async def uno_mode(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        mode: str,
    ) -> Game:
        """Record one final classic/stacking vote.

        Both votes lock the mode immediately. The first vote breaks a split,
        matching votes agree, and the deadline path handles a lone or missing
        vote. A duplicate identical vote is a harmless retry.
        """
        game, state, now = await self._uno_action_game(db, session, game_id)
        if state["phase"] != "mode_vote":
            raise self._phase_error("The mode vote has closed.")
        normalized = uno.normalize_mode(mode)
        if normalized is None:
            raise AppError(
                "GAME_OPTION_INVALID",
                "Pick classic or stacking.",
                status_code=422,
            )
        try:
            uno.cast_mode_vote(state, session.id, normalized)
        except ValueError as exc:
            raise AppError(
                "GAME_VOTE_INVALID", str(exc), status_code=409
            ) from exc
        game.state = state
        game.moves = 0
        if state["phase"] == "playing":
            self._set_uno_turn(game, state, now)
        else:
            # A lone vote keeps the original vote deadline instead of
            # extending it on every tap.
            game.turn_session_id = None
        await db.commit()
        await self._publish_uno(game, "game.state")
        return game

    async def uno_play(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        card_id: str,
        *,
        color: str | None = None,
    ) -> Game:
        """Play one card from the caller's hand. The server owns legality."""
        game, state, now = await self._uno_action_game(db, session, game_id)
        if state["phase"] != "playing":
            raise self._phase_error("That game is already over.")
        try:
            uno.play_card(state, session.id, card_id, color=color)
        except ValueError as exc:
            raise AppError(
                "GAME_CARD_INVALID", str(exc), status_code=422
            ) from exc
        game.moves = int(state.get("turn_count") or 0)
        if uno.is_complete(state):
            self._mark_uno_complete(game, state, now)
            await db.commit()
            await self._publish_uno(game, "game.result", reason="finished")
            return game
        game.state = state
        self._set_uno_turn(game, state, now)
        await db.commit()
        await self._publish_uno(game, "game.state")
        return game

    async def uno_draw(
        self, db: AsyncSession, session: AnonymousSession, game_id: uuid.UUID
    ) -> Game:
        """Draw one card, or take a pending stack, on the caller's turn."""
        game, state, now = await self._uno_action_game(db, session, game_id)
        if state["phase"] != "playing":
            raise self._phase_error("That game is already over.")
        try:
            uno.draw_card(state, session.id)
        except ValueError as exc:
            raise AppError(
                "GAME_DRAW_INVALID", str(exc), status_code=409
            ) from exc
        game.state = state
        game.moves = int(state.get("turn_count") or 0)
        self._set_uno_turn(game, state, now)
        await db.commit()
        await self._publish_uno(game, "game.state")
        return game

    async def uno_pass(
        self, db: AsyncSession, session: AnonymousSession, game_id: uuid.UUID
    ) -> Game:
        """Keep the card just drawn and end the turn."""
        game, state, now = await self._uno_action_game(db, session, game_id)
        if state["phase"] != "playing":
            raise self._phase_error("That game is already over.")
        try:
            uno.pass_after_draw(state, session.id)
        except ValueError as exc:
            raise AppError(
                "GAME_PASS_INVALID", str(exc), status_code=409
            ) from exc
        game.state = state
        game.moves = int(state.get("turn_count") or 0)
        self._set_uno_turn(game, state, now)
        await db.commit()
        await self._publish_uno(game, "game.state")
        return game

    async def flag(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        choice: str,
    ) -> Game:
        """Lock one private red/green choice for the open statement.

        The partner sees only that an answer arrived, never the choice. Both
        answers close the statement immediately; one answer keeps the original
        statement deadline instead of extending it.
        """
        self._assert_enabled()
        await self._action_limit(session)
        game, state, now = await self._rgf_action_game(db, session, game_id)
        if state["phase"] != "voting":
            raise self._phase_error("That game is already finished.")
        round_before = state["round"]
        try:
            next_state = rgf.choose(state, session.id, choice)
        except ValueError as exc:
            raise AppError(
                "GAME_CHOICE_INVALID", str(exc), status_code=409
            ) from exc

        game.state = next_state
        game.moves = rgf.closed_rounds(next_state)
        if rgf.is_complete(next_state):
            self._mark_rgf_complete(game, next_state, now)
            await db.commit()
            await self._publish(
                game.match_id,
                "game.result",
                {**self._view(game), "reason": "finished"},
            )
            return game
        if next_state["round"] != round_before:
            self._set_rgf_turn(game, now)
        await db.commit()
        await self._publish(game.match_id, "game.state", self._view(game))
        return game

    async def write(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        statements: list[str],
    ) -> Game:
        """Lock one person's truth and two lies for the open topic.

        The statements are stored shuffled and never published while the other
        person is still writing. The first submission does not extend or reset
        the round clock; the second one opens guessing with a fresh deadline.
        """
        self._assert_enabled()
        await self._action_limit(session)
        game, state, now = await self._two_lies_action_game(db, session, game_id)
        if state["phase"] != "writing":
            raise self._phase_error("That round is not open for writing.")
        try:
            next_state = tl.submit(state, session.id, statements)
        except ValueError as exc:
            raise AppError(
                "GAME_STATEMENT_INVALID", str(exc), status_code=422
            ) from exc

        game.state = next_state
        game.moves = len(next_state["history"])
        if next_state["phase"] == "guessing":
            self._set_two_lies_turn(game, next_state, now)
        await db.commit()
        await self._publish(game.match_id, "game.state", self._view(game))
        return game

    async def guess(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        statement_id: str,
    ) -> Game:
        """Lock one guess at which of the partner's statements is true.

        A guess is final for the round. When both are in the round scores and
        the reveal opens; the statement text stays in the reveal view only until
        the game or round is scrubbed.
        """
        self._assert_enabled()
        await self._action_limit(session)
        game, state, now = await self._two_lies_action_game(db, session, game_id)
        if state["phase"] != "guessing":
            raise self._phase_error("That round is not open for guessing.")
        try:
            next_state = tl.guess(state, session.id, statement_id)
        except ValueError as exc:
            raise AppError("GAME_GUESS_INVALID", str(exc), status_code=422) from exc

        game.state = next_state
        if next_state["phase"] == "reveal":
            self._set_two_lies_turn(game, next_state, now)
        await db.commit()
        await self._publish(game.match_id, "game.state", self._view(game))
        return game

    async def nhie_answer(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        answer: str,
    ) -> Game:
        """Lock one private Never Have I Ever answer for the open prompt.

        The partner sees only that an answer arrived, never the choice. Both
        answers open the reveal together; one answer keeps the original prompt
        deadline instead of extending it.
        """
        self._assert_enabled()
        await self._action_limit(session)
        game, state, now = await self._nhie_action_game(db, session, game_id)
        if state["phase"] != "answering":
            raise self._phase_error("That prompt is already closed.")
        try:
            next_state = nhie.answer(state, session.id, answer)
        except ValueError as exc:
            raise AppError(
                "GAME_ANSWER_INVALID", str(exc), status_code=422
            ) from exc

        game.state = next_state
        game.moves = nhie.closed_rounds(next_state)
        if next_state["phase"] == "reveal":
            self._set_nhie_turn(game, next_state, now)
        await db.commit()
        await self._publish(game.match_id, "game.state", self._view(game))
        return game

    async def nhie_next(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
    ) -> Game:
        """Advance an open reveal without waiting for the reveal clock.

        Either participant may move the pair on; the first tap wins and a
        duplicate or stale tap is a harmless conflict.
        """
        self._assert_enabled()
        await self._action_limit(session)
        game, state, now = await self._nhie_action_game(db, session, game_id)
        if state["phase"] != "reveal":
            raise self._phase_error("That reveal is already over.")
        next_state = nhie.next_round(state)
        game.moves = nhie.closed_rounds(next_state)
        if nhie.is_complete(next_state):
            self._mark_nhie_complete(game, next_state, now)
            await db.commit()
            await self._publish(
                game.match_id,
                "game.result",
                {**self._view(game), "reason": "finished"},
            )
            return game
        game.state = next_state
        self._set_nhie_turn(game, next_state, now)
        await db.commit()
        await self._publish(game.match_id, "game.state", self._view(game))
        return game

    async def doodle_live(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        *,
        round_number: int,
        stroke_id: int,
        seq: int,
        color: str,
        width: int,
        tool: str,
        points: list[tuple[int, int]],
    ) -> Game:
        """Relay one in-progress stroke chunk without touching the database.

        This is the only high-frequency game event. It is deliberately
        transient: the completed stroke is committed separately, so a busy
        pointer never turns into a write per frame. The sender and the partner
        still get the chunk immediately, which is what makes the canvas feel
        live. The secret word is not part of this event.
        """
        self._assert_enabled()
        await self._doodle_stroke_limit(session)
        game = await self._participant_game(db, session, game_id, lock=False)
        if (
            game.game_type != GameType.GUESS_THE_DRAWING
            or game.status != GameStatus.ACTIVE
        ):
            raise self._unavailable()
        state = self._state_or_none(game)
        if state is None:
            raise self._unavailable()
        now = now_utc()
        if game.turn_deadline_at is not None and game.turn_deadline_at <= now:
            raise AppError(
                "GAME_TURN_ENDED",
                "That drawing round has ended.",
                status_code=409,
            )
        self._assert_doodle_artist(state, session)
        self._assert_doodle_round(state, round_number)
        if state["phase"] != "drawing":
            raise self._phase_error("That drawing is already closed.")
        await self._publish(
            game.match_id,
            "game.doodle.live",
            {
                "game_id": str(game.id),
                "round": round_number,
                "stroke_id": stroke_id,
                "seq": seq,
                "color": color,
                "width": width,
                "tool": tool,
                "points": [list(point) for point in points],
                "author_session_id": str(session.id),
            },
        )
        return game

    async def doodle_stroke(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        *,
        round_number: int,
        stroke_id: int,
        color: str,
        width: int,
        tool: str,
        points: list[tuple[int, int]],
    ) -> Game:
        """Commit one finished stroke so the drawing survives reconnect."""
        self._assert_enabled()
        await self._doodle_stroke_limit(session)
        game, state, now = await self._doodle_action_game(db, session, game_id)
        self._assert_doodle_artist(state, session)
        self._assert_doodle_round(state, round_number)
        try:
            next_state, created = doodle.add_stroke(
                state,
                session.id,
                stroke_id=stroke_id,
                color=color,
                width=width,
                tool=tool,
                points=points,
            )
        except ValueError as exc:
            raise AppError(
                "GAME_DOODLE_INVALID", str(exc), status_code=409
            ) from exc
        game.state = next_state
        if not created:
            await db.commit()
            return game
        await db.commit()
        await self._publish(
            game.match_id,
            "game.doodle.stroke",
            {
                "game_id": str(game.id),
                "round": round_number,
                "stroke_id": stroke_id,
                "color": color,
                "width": width,
                "tool": tool,
                "points": [list(point) for point in points],
                "author_session_id": str(session.id),
            },
        )
        return game

    async def doodle_undo(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        *,
        round_number: int,
    ) -> Game:
        """Remove the artist's last committed stroke for everyone."""
        self._assert_enabled()
        await self._action_limit(session)
        game, state, _now = await self._doodle_action_game(db, session, game_id)
        self._assert_doodle_artist(state, session)
        self._assert_doodle_round(state, round_number)
        try:
            removed_id = doodle.undo_stroke(state, session.id)
        except ValueError as exc:
            raise AppError("GAME_DOODLE_INVALID", str(exc), status_code=409) from exc
        game.state = state
        await db.commit()
        await self._publish(
            game.match_id,
            "game.doodle.undo",
            {
                "game_id": str(game.id),
                "round": round_number,
                "stroke_id": removed_id,
                "author_session_id": str(session.id),
            },
        )
        return game

    async def doodle_clear(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        *,
        round_number: int,
    ) -> Game:
        """Clear the whole canvas for both people."""
        self._assert_enabled()
        await self._action_limit(session)
        game, state, _now = await self._doodle_action_game(db, session, game_id)
        self._assert_doodle_artist(state, session)
        self._assert_doodle_round(state, round_number)
        try:
            changed = doodle.clear_strokes(state, session.id)
        except ValueError as exc:
            raise AppError("GAME_DOODLE_INVALID", str(exc), status_code=409) from exc
        game.state = state
        await db.commit()
        if changed:
            await self._publish(
                game.match_id,
                "game.doodle.clear",
                {
                    "game_id": str(game.id),
                    "round": round_number,
                    "author_session_id": str(session.id),
                },
            )
        return game

    async def doodle_guess(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        *,
        round_number: int,
        text: str,
    ) -> Game:
        """Check one guess against the secret word and close the round on a hit."""
        self._assert_enabled()
        await self._action_limit(session)
        game, state, now = await self._doodle_action_game(db, session, game_id)
        self._assert_doodle_round(state, round_number)
        if str(session.id) != state.get("guesser_session_id"):
            raise AppError(
                "GAME_NOT_YOUR_TURN",
                "Only the guesser can guess.",
                status_code=409,
            )
        try:
            next_state, correct = doodle.guess(
                state,
                session.id,
                text,
                now_epoch=now.timestamp(),
                drawing_seconds=self._settings.doodle_drawing_seconds,
            )
        except ValueError as exc:
            raise AppError(
                "GAME_GUESS_INVALID", str(exc), status_code=422
            ) from exc
        game.state = next_state
        game.moves = doodle.closed_rounds(next_state)
        if correct:
            self._set_doodle_turn(game, next_state, now)
        await db.commit()
        await self._publish(game.match_id, "game.state", self._view(game))
        return game

    async def doodle_skip(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        *,
        round_number: int,
    ) -> Game:
        """The artist gives up on the word; the round reveals as missed."""
        self._assert_enabled()
        await self._action_limit(session)
        game, state, now = await self._doodle_action_game(db, session, game_id)
        self._assert_doodle_artist(state, session)
        self._assert_doodle_round(state, round_number)
        try:
            next_state = doodle.skip_round(
                state,
                session.id,
                now_epoch=now.timestamp(),
                drawing_seconds=self._settings.doodle_drawing_seconds,
            )
        except ValueError as exc:
            raise AppError("GAME_DOODLE_INVALID", str(exc), status_code=409) from exc
        game.state = next_state
        game.moves = doodle.closed_rounds(next_state)
        self._set_doodle_turn(game, next_state, now)
        await db.commit()
        await self._publish(game.match_id, "game.state", self._view(game))
        return game

    async def doodle_next(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        *,
        round_number: int,
    ) -> Game:
        """Advance a reveal early. Either participant may tap."""
        self._assert_enabled()
        await self._action_limit(session)
        game, state, now = await self._doodle_action_game(db, session, game_id)
        self._assert_doodle_round(state, round_number)
        if state["phase"] != "reveal":
            raise self._phase_error("That reveal is already over.")
        try:
            next_state = doodle.next_round(
                state, now_epoch=now.timestamp()
            )
        except ValueError as exc:
            raise AppError("GAME_DOODLE_INVALID", str(exc), status_code=409) from exc
        game.moves = doodle.closed_rounds(next_state)
        if doodle.is_complete(next_state):
            self._mark_doodle_complete(game, next_state, now)
            await db.commit()
            await self._publish(
                game.match_id,
                "game.result",
                {**self._view(game), "reason": "finished"},
            )
            return game
        game.state = next_state
        self._set_doodle_turn(game, next_state, now)
        await db.commit()
        await self._publish(game.match_id, "game.state", self._view(game))
        await self._publish_doodle_word(game, next_state)
        return game

    async def doodle_peek(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        *,
        round_number: int,
    ) -> Game:
        """Send the artist their own secret word on their own channel.

        This is the reconnect backstop for the targeted word event. It never
        publishes to the room, so the guesser cannot learn the word by watching
        the wire.
        """
        self._assert_enabled()
        await self._action_limit(session)
        game = await self._participant_game(db, session, game_id, lock=False)
        if (
            game.game_type != GameType.GUESS_THE_DRAWING
            or game.status != GameStatus.ACTIVE
        ):
            raise self._unavailable()
        state = self._state_or_none(game)
        if state is None:
            raise self._unavailable()
        self._assert_doodle_artist(state, session)
        self._assert_doodle_round(state, round_number)
        if state["phase"] != "drawing":
            return game
        await self._publish_doodle_word(game, state)
        return game

    async def resolve_vote(
        self, db: AsyncSession, session: AnonymousSession, game_id: uuid.UUID
    ) -> Game:
        """Resolve an expired vote, statement, prompt or doodle phase on a safe nudge.

        The maintenance sweep is the fallback, but the visible deadlines are
        short. The client calls this at the deadline; the server checks the
        stored deadline, so an early or duplicate call is a harmless no-op.
        """
        self._assert_enabled()
        game = await self._participant_game(db, session, game_id, lock=True)
        now = now_utc()
        if game.game_type == GameType.UNO:
            if game.status != GameStatus.ACTIVE:
                raise self._unavailable()
            state = self._state_or_none(game)
            if state is None:
                await self._abandon(game, db, reason="error", now=now)
                raise self._unavailable()
            if game.turn_deadline_at is None or game.turn_deadline_at > now:
                return game
            completed = self._apply_uno_timeout(game, state, now)
            await db.commit()
            if completed:
                await self._publish_uno(game, "game.result", reason="timeout")
            else:
                await self._publish_uno(game, "game.state")
            return game

        if game.game_type == GameType.RED_GREEN_FLAG:
            if game.status != GameStatus.ACTIVE:
                raise self._unavailable()
            state = self._state_or_none(game)
            if state is None:
                await self._abandon(game, db, reason="error", now=now)
                raise self._unavailable()
            if (
                state["phase"] != "voting"
                or not rgf.has_round(state)
                or game.turn_deadline_at is None
                or game.turn_deadline_at > now
            ):
                return game
            completed = self._apply_rgf_timeout(game, state, now)
            await db.commit()
            await self._publish(
                game.match_id,
                "game.result" if completed else "game.state",
                {
                    **self._view(game),
                    **({"reason": "finished"} if completed else {}),
                },
            )
            return game

        if game.game_type == GameType.TWO_LIES:
            if game.status != GameStatus.ACTIVE:
                raise self._unavailable()
            state = self._state_or_none(game)
            if state is None:
                await self._abandon(game, db, reason="error", now=now)
                raise self._unavailable()
            if game.turn_deadline_at is None or game.turn_deadline_at > now:
                return game
            completed = self._apply_two_lies_timeout(game, state, now)
            await db.commit()
            await self._publish(
                game.match_id,
                "game.result" if completed else "game.state",
                {
                    **self._view(game),
                    **({"reason": "finished"} if completed else {}),
                },
            )
            return game

        if game.game_type == GameType.NEVER_HAVE_I_EVER:
            if game.status != GameStatus.ACTIVE:
                raise self._unavailable()
            state = self._state_or_none(game)
            if state is None:
                await self._abandon(game, db, reason="error", now=now)
                raise self._unavailable()
            if game.turn_deadline_at is None or game.turn_deadline_at > now:
                return game
            completed = self._apply_nhie_timeout(game, state, now)
            await db.commit()
            await self._publish(
                game.match_id,
                "game.result" if completed else "game.state",
                {
                    **self._view(game),
                    **({"reason": "finished"} if completed else {}),
                },
            )
            return game

        if game.game_type == GameType.GUESS_THE_DRAWING:
            if game.status != GameStatus.ACTIVE:
                raise self._unavailable()
            state = self._state_or_none(game)
            if state is None:
                await self._abandon(game, db, reason="error", now=now)
                raise self._unavailable()
            if game.turn_deadline_at is None or game.turn_deadline_at > now:
                return game
            completed = self._apply_doodle_timeout(game, state, now)
            await db.commit()
            await self._publish(
                game.match_id,
                "game.result" if completed else "game.state",
                {
                    **self._view(game),
                    **({"reason": "finished"} if completed else {}),
                },
            )
            if not completed:
                await self._publish_doodle_word(game)
            return game

        if game.game_type != GameType.TRUTH_OR_DARE or game.status != GameStatus.ACTIVE:
            raise self._unavailable()
        state = self._state_or_none(game)
        if state is None:
            await self._abandon(game, db, reason="error", now=now)
            raise self._unavailable()
        if state["phase"] != "mode_vote":
            return game
        if game.turn_deadline_at is None or game.turn_deadline_at > now:
            return game
        tod.resolve_vote_timeout(state)
        game.state = state
        self._set_tod_turn(game, state, now)
        await db.commit()
        await self._publish(game.match_id, "game.state", self._view(game))
        return game

    async def move(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        column: int,
    ) -> Game:
        """Drop one Connect 4 disc. The board and turn order stay server-side."""
        game, now = await self._board_turn(
            db, session, game_id, GameType.CONNECT4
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

        self._apply_board_move(
            game, next_board, connect4.winner(next_board), now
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

    async def play_cell(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        cell: int,
    ) -> Game:
        """Claim one Tic Tac Toe square. A client can never send a winner."""
        game, now = await self._board_turn(
            db, session, game_id, GameType.TIC_TAC_TOE
        )
        board = ttt.board_from_payload(game.board)
        if board is None:
            logger.error(
                "stored tic tac toe board is malformed",
                extra={"event": f"game_id={game.id}"},
            )
            await self._abandon(game, db, reason="error", now=now)
            raise self._unavailable()

        player = ttt.HOST if session.id == game.host_session_id else ttt.GUEST
        try:
            next_board = ttt.play(board, cell, player)
        except ValueError as exc:
            raise AppError(
                "GAME_CELL_TAKEN",
                "That square is already taken. Pick another.",
                status_code=409,
            ) from exc

        self._apply_board_move(game, next_board, ttt.winner(next_board), now)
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
        """Let the taker choose truth or dare for the round.

        A curated game deals three cards for the giver. A custom game deals none
        and the giver's client opens the writing box. The choice is final, so
        the giver sees one kind before writing the prompt.
        """
        self._assert_enabled()
        await self._action_limit(session)
        game, state, now = await self._tod_action_game(db, session, game_id)
        if state["phase"] != "choosing":
            raise self._phase_error("It is not the choosing turn right now.")
        self._assert_taker(state, session)
        normalized_mode = tod.normalize_mode(mode)
        if normalized_mode is None:
            raise AppError(
                "GAME_OPTION_INVALID", "Pick truth or dare.", status_code=422
            )
        try:
            options = tod.draw(state, normalized_mode)
        except ValueError as exc:
            raise AppError(
                "GAME_PHASE", str(exc), status_code=409
            ) from exc
        fmt = state.get("format")
        if fmt == "curated" and not options:
            logger.error(
                "truth or dare deck is empty",
                extra={"event": f"game_id={game.id}"},
            )
            await self._abandon(game, db, reason="error", now=now)
            raise self._unavailable()

        game.state = state
        self._set_tod_turn(game, state, now)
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
        """Lock in a dealt card or a validated custom prompt."""
        self._assert_enabled()
        await self._action_limit(session)
        game, state, now = await self._tod_action_game(db, session, game_id)
        if state["phase"] != "giving":
            raise self._phase_error("Wait for the taker to choose truth or dare.")
        self._assert_giver(state, session)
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
                "options": [],
            }
        )
        game.state = state
        self._set_tod_turn(game, state, now)
        await db.commit()
        await self._publish(game.match_id, "game.state", self._view(game))
        return game

    async def answer(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        *,
        text: str,
    ) -> Game:
        """Close the answering round with an in-panel answer."""
        self._assert_enabled()
        await self._action_limit(session)
        game, state, now = await self._tod_action_game(db, session, game_id)
        if state["phase"] != "answering":
            raise self._phase_error("That round is not waiting on an answer.")
        if state.get("taker_session_id") != str(session.id):
            raise AppError(
                "GAME_NOT_YOUR_TURN",
                "The other person is answering this one.",
                status_code=409,
            )
        try:
            next_state = tod.answer_round(
                state,
                session.id,
                text,
                max_chars=self._settings.truth_or_dare_answer_max_chars,
            )
        except ValueError as exc:
            raise AppError(
                "GAME_ANSWER_INVALID", str(exc), status_code=422
            ) from exc
        await self._finish_tod_round(game, next_state, db, now=now)
        return game

    async def pass_round(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
    ) -> Game:
        """Close the answering round privately. Only the taker may pass."""
        self._assert_enabled()
        await self._action_limit(session)
        game, state, now = await self._tod_action_game(db, session, game_id)
        if state["phase"] != "answering":
            raise self._phase_error("That round is not waiting on an answer.")
        try:
            next_state = tod.pass_round(state, session.id)
        except ValueError as exc:
            raise AppError(
                "GAME_NOT_YOUR_TURN", str(exc), status_code=409
            ) from exc
        await self._finish_tod_round(game, next_state, db, now=now)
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

    async def open_for_match(
        self,
        db: AsyncSession,
        match_id: uuid.UUID,
        *,
        viewer_session_id: uuid.UUID | str | None = None,
    ) -> dict | None:
        """The reconnect payload. Expired states are advanced, not restored stale.

        `viewer_session_id` lets Guess the Drawing include the artist's own
        secret word in that socket's snapshot. The room broadcast never passes
        a viewer, so the guesser can never receive it early.
        """
        game = await GameRepository(db).open_for_match(match_id)
        if game is None:
            return None
        now = now_utc()
        if not self._is_expired(game, now):
            return self._view(game, viewer_session_id=viewer_session_id)
        if game.status == GameStatus.INVITED:
            await self._abandon(game, db, reason="expired", now=now)
            return None
        if game.game_type in (GameType.CONNECT4, GameType.TIC_TAC_TOE):
            await self._abandon(game, db, reason="timeout", now=now)
            return None
        if game.game_type == GameType.UNO:
            state = self._state_or_none(game)
            if state is None:
                await self._abandon(game, db, reason="error", now=now)
                return None
            # An expired vote locks the mode; an expired turn auto-draws. The
            # snapshot always describes the state after that nudge.
            completed = self._apply_uno_timeout(game, state, now)
            await db.commit()
            if completed:
                await self._publish_uno(game, "game.result", reason="timeout")
                return None
            return self._view(game, viewer_session_id=viewer_session_id)
        state = self._state_or_none(game)
        if state is None:
            await self._abandon(game, db, reason="error", now=now)
            return None
        if game.game_type == GameType.RED_GREEN_FLAG:
            if not rgf.has_round(state):
                await self._abandon(game, db, reason="error", now=now)
                return None
            # A flag timeout is a missed statement, not a dead game. Advance
            # before restoring so a refresh never brings back an expired line.
            self._apply_rgf_timeout(game, state, now)
        elif game.game_type == GameType.TWO_LIES:
            # A two-lies timeout closes the phase instead of freezing the game.
            self._apply_two_lies_timeout(game, state, now)
        elif game.game_type == GameType.NEVER_HAVE_I_EVER:
            # A timed-out prompt is missed, never a frozen game.
            self._apply_nhie_timeout(game, state, now)
        elif game.game_type == GameType.GUESS_THE_DRAWING:
            # A timed-out drawing opens its reveal; a timed-out reveal deals
            # the next round. Neither freezes the game.
            self._apply_doodle_timeout(game, state, now)
        else:
            # A Truth or Dare timeout is a passed round, not a dead game.
            self._apply_tod_timeout(game, state, now)
        await db.commit()
        return self._view(game, viewer_session_id=viewer_session_id)

    async def sweep(self, db: AsyncSession) -> int:
        """Close expired invites and advance/pass expired turns. Safe per worker."""
        games = await GameRepository(db).stale(now=now_utc())
        if not games:
            return 0
        now = now_utc()
        payloads: list[tuple[uuid.UUID, str, dict]] = []
        doodle_words: list[tuple[Game, dict]] = []
        uno_payloads: list[tuple[Game, str, str | None]] = []
        for game in games:
            if game.status == GameStatus.INVITED:
                game.status = GameStatus.ABANDONED
                game.ended_at = now
                game.turn_session_id = None
                game.turn_deadline_at = None
                self._scrub_game(game)
                payloads.append(
                    (
                        game.match_id,
                        "game.result",
                        {**self._view(game), "reason": "expired"},
                    )
                )
                continue

            if game.game_type in (GameType.CONNECT4, GameType.TIC_TAC_TOE):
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

            if game.game_type == GameType.UNO:
                state = self._state_or_none(game)
                if state is None:
                    game.status = GameStatus.ABANDONED
                    game.ended_at = now
                    game.turn_session_id = None
                    game.turn_deadline_at = None
                    game.state = None
                    payloads.append(
                        (
                            game.match_id,
                            "game.result",
                            {**self._view(game), "reason": "error"},
                        )
                    )
                    continue
                completed = self._apply_uno_timeout(game, state, now)
                uno_payloads.append(
                    (
                        game,
                        "game.result" if completed else "game.state",
                        "timeout" if completed else None,
                    )
                )
                continue

            state = self._state_or_none(game)
            if state is None or (
                game.game_type == GameType.RED_GREEN_FLAG and not rgf.has_round(state)
            ) or (
                game.game_type == GameType.NEVER_HAVE_I_EVER
                and not nhie.has_prompt(state)
            ):
                game.status = GameStatus.ABANDONED
                game.ended_at = now
                game.turn_session_id = None
                game.turn_deadline_at = None
                game.state = None
                payloads.append(
                    (
                        game.match_id,
                        "game.result",
                        {**self._view(game), "reason": "error"},
                    )
                )
                continue

            if game.game_type == GameType.RED_GREEN_FLAG:
                completed = self._apply_rgf_timeout(game, state, now)
            elif game.game_type == GameType.TWO_LIES:
                completed = self._apply_two_lies_timeout(game, state, now)
            elif game.game_type == GameType.NEVER_HAVE_I_EVER:
                completed = self._apply_nhie_timeout(game, state, now)
            elif game.game_type == GameType.GUESS_THE_DRAWING:
                completed = self._apply_doodle_timeout(game, state, now)
                if not completed and game.state.get("phase") == "drawing":
                    doodle_words.append((game, game.state))
            else:
                completed = self._apply_tod_timeout(game, state, now)
            payloads.append(
                (
                    game.match_id,
                    "game.result" if completed else "game.state",
                    {
                        **self._view(game),
                        **({"reason": "finished"} if completed else {}),
                    },
                )
            )

        await db.commit()
        for match_id, event, payload in payloads:
            await self._publish(match_id, event, payload)
        for game, event, reason in uno_payloads:
            await self._publish_uno(game, event, reason=reason)
        for game, state in doodle_words:
            await self._publish_doodle_word(game, state)
        return len(games)

    def _apply_tod_timeout(
        self, game: Game, state: dict, now: datetime
    ) -> bool:
        """Resolve an expired vote or pass an expired round. Returns complete."""
        if state.get("phase") == "mode_vote":
            tod.resolve_vote_timeout(state)
            game.state = state
            game.moves = state["completed_rounds"] + state["passes"]
            self._set_tod_turn(game, state, now)
            return False
        if state.get("phase") in ("choosing", "giving", "answering"):
            next_state = tod.timeout_turn(state)
            game.moves = next_state["completed_rounds"] + next_state["passes"]
            if tod.is_complete(next_state):
                self._mark_tod_complete(game, next_state, now)
                return True
            game.state = next_state
            self._set_tod_turn(game, next_state, now)
            return False
        return False

    async def _finish_tod_round(
        self,
        game: Game,
        next_state: dict,
        db: AsyncSession,
        *,
        now: datetime,
    ) -> None:
        """Persist an answer/pass. A final round is scrubbed before publishing."""
        game.moves = next_state["completed_rounds"] + next_state["passes"]
        if tod.is_complete(next_state):
            self._mark_tod_complete(game, next_state, now)
            await db.commit()
            await self._publish(
                game.match_id,
                "game.result",
                {**self._view(game), "reason": "finished"},
            )
            return
        game.state = next_state
        self._set_tod_turn(game, next_state, now)
        await db.commit()
        await self._publish(game.match_id, "game.state", self._view(game))

    def _mark_tod_complete(
        self, game: Game, state: dict, now: datetime
    ) -> None:
        """Erase the transcript and close the game as a cooperative finish."""
        game.state = tod.scrub_state(state)
        game.status = GameStatus.COMPLETED
        game.winner_session_id = None
        game.ended_at = now
        game.turn_session_id = None
        game.turn_deadline_at = None

    def _scrub_game(self, game: Game) -> None:
        """Remove free text and private choices from a closed stateful game."""
        if game.game_type == GameType.TRUTH_OR_DARE:
            state = self._state_or_none(game)
            if state is not None:
                game.state = tod.scrub_state(state)
        elif game.game_type == GameType.RED_GREEN_FLAG:
            state = self._state_or_none(game)
            if state is not None:
                game.state = rgf.scrub_state(state)
        elif game.game_type == GameType.TWO_LIES:
            state = self._state_or_none(game)
            if state is not None:
                game.state = tl.scrub_state(state)
        elif game.game_type == GameType.NEVER_HAVE_I_EVER:
            state = self._state_or_none(game)
            if state is not None:
                game.state = nhie.scrub_state(state)
        elif game.game_type == GameType.GUESS_THE_DRAWING:
            state = self._state_or_none(game)
            game.state = doodle.scrub_state(state) if state is not None else None
        elif game.game_type == GameType.UNO:
            state = self._state_or_none(game)
            if state is None or state.get("phase") == "mode_vote":
                # Nothing was dealt, so there is no table worth keeping. A
                # declined or expired invite closes with `uno: null`.
                game.state = None
            else:
                game.state = uno.scrub_state(state)

    async def _rgf_action_game(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
    ) -> tuple[Game, dict, datetime]:
        """Load an active flag game and close an expired statement first.

        A late choice must not land on a statement the clock already closed.
        Applying the timeout here keeps both clients on the new statement and
        turns the stale action into a retryable conflict.
        """
        game = await self._participant_game(db, session, game_id, lock=True)
        if game.game_type != GameType.RED_GREEN_FLAG or game.status != GameStatus.ACTIVE:
            raise self._unavailable()
        state = self._state_or_none(game)
        if state is None:
            now = now_utc()
            await self._abandon(game, db, reason="error", now=now)
            raise self._unavailable()
        now = now_utc()
        if game.turn_deadline_at is not None and game.turn_deadline_at <= now:
            completed = self._apply_rgf_timeout(game, state, now)
            await db.commit()
            await self._publish(
                game.match_id,
                "game.result" if completed else "game.state",
                {
                    **self._view(game),
                    **({"reason": "finished"} if completed else {}),
                },
            )
            raise AppError(
                "GAME_TURN_ENDED",
                "That statement has ended. The next one is ready.",
                status_code=409,
            )
        return game, state, now

    def _apply_rgf_timeout(
        self, game: Game, state: dict, now: datetime
    ) -> bool:
        """Record an expired statement as missed. Returns whether it completed."""
        next_state = rgf.timeout_round(state)
        game.moves = rgf.closed_rounds(next_state)
        if rgf.is_complete(next_state):
            self._mark_rgf_complete(game, next_state, now)
            return True
        game.state = next_state
        self._set_rgf_turn(game, now)
        return False

    def _mark_rgf_complete(self, game: Game, state: dict, now: datetime) -> None:
        """Erase statements and choices, then close with the reveal intact."""
        game.state = rgf.scrub_state(state)
        game.status = GameStatus.COMPLETED
        game.winner_session_id = None
        game.ended_at = now
        game.turn_session_id = None
        game.turn_deadline_at = None

    def _set_rgf_turn(self, game: Game, now: datetime) -> None:
        """Both people answer at once, so there is no single turn owner."""
        game.turn_session_id = None
        game.turn_deadline_at = now + timedelta(
            seconds=self._settings.red_green_flag_round_seconds
        )

    async def _two_lies_action_game(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
    ) -> tuple[Game, dict, datetime]:
        """Load an active two-lies game and close an expired phase first.

        A late write or guess must not land on a phase the clock already closed.
        Applying the timeout here keeps both clients on the new phase and turns
        the stale action into a retryable conflict.
        """
        game = await self._participant_game(db, session, game_id, lock=True)
        if game.game_type != GameType.TWO_LIES or game.status != GameStatus.ACTIVE:
            raise self._unavailable()
        state = self._state_or_none(game)
        if state is None:
            now = now_utc()
            await self._abandon(game, db, reason="error", now=now)
            raise self._unavailable()
        now = now_utc()
        if game.turn_deadline_at is not None and game.turn_deadline_at <= now:
            completed = self._apply_two_lies_timeout(game, state, now)
            await db.commit()
            await self._publish(
                game.match_id,
                "game.result" if completed else "game.state",
                {
                    **self._view(game),
                    **({"reason": "finished"} if completed else {}),
                },
            )
            raise AppError(
                "GAME_TURN_ENDED",
                "That phase has ended. The game has moved on.",
                status_code=409,
            )
        return game, state, now

    def _apply_two_lies_timeout(self, game: Game, state: dict, now: datetime) -> bool:
        """Close an expired phase. Returns whether the game completed."""
        next_state = tl.timeout_round(state)
        game.moves = len(next_state["history"])
        if tl.is_complete(next_state):
            self._mark_two_lies_complete(game, next_state, now)
            return True
        game.state = next_state
        self._set_two_lies_turn(game, next_state, now)
        return False

    def _mark_two_lies_complete(self, game: Game, state: dict, now: datetime) -> None:
        """Erase the topic, statements and guesses, keeping only the scoreline."""
        game.state = tl.scrub_state(state)
        game.status = GameStatus.COMPLETED
        game.winner_session_id = None
        game.ended_at = now
        game.turn_session_id = None
        game.turn_deadline_at = None

    def _set_two_lies_turn(self, game: Game, state: dict, now: datetime) -> None:
        """Both people act at once, so there is no single turn owner."""
        game.turn_session_id = None
        phase = state.get("phase")
        if phase == "writing":
            seconds = self._settings.two_lies_write_seconds
        elif phase == "guessing":
            seconds = self._settings.two_lies_guess_seconds
        elif phase == "reveal":
            seconds = self._settings.two_lies_reveal_seconds
        else:
            game.turn_deadline_at = None
            return
        game.turn_deadline_at = now + timedelta(seconds=seconds)

    async def _nhie_action_game(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
    ) -> tuple[Game, dict, datetime]:
        """Load an active Never Have I Ever game and close an expired phase first.

        A late answer must not land on a prompt the clock already closed.
        Applying the timeout here keeps both clients on the new prompt and turns
        the stale action into a retryable conflict.
        """
        game = await self._participant_game(db, session, game_id, lock=True)
        if (
            game.game_type != GameType.NEVER_HAVE_I_EVER
            or game.status != GameStatus.ACTIVE
        ):
            raise self._unavailable()
        state = self._state_or_none(game)
        if state is None:
            now = now_utc()
            await self._abandon(game, db, reason="error", now=now)
            raise self._unavailable()
        now = now_utc()
        if game.turn_deadline_at is not None and game.turn_deadline_at <= now:
            completed = self._apply_nhie_timeout(game, state, now)
            await db.commit()
            await self._publish(
                game.match_id,
                "game.result" if completed else "game.state",
                {
                    **self._view(game),
                    **({"reason": "finished"} if completed else {}),
                },
            )
            raise AppError(
                "GAME_TURN_ENDED",
                "That prompt has ended. The game has moved on.",
                status_code=409,
            )
        return game, state, now

    def _apply_nhie_timeout(
        self, game: Game, state: dict, now: datetime
    ) -> bool:
        """Close an expired prompt or reveal. Returns whether it completed."""
        next_state = nhie.timeout_round(state)
        game.moves = nhie.closed_rounds(next_state)
        if nhie.is_complete(next_state):
            self._mark_nhie_complete(game, next_state, now)
            return True
        game.state = next_state
        self._set_nhie_turn(game, next_state, now)
        return False

    def _mark_nhie_complete(self, game: Game, state: dict, now: datetime) -> None:
        """Erase prompts and answers, keeping only the neutral counts."""
        game.state = nhie.scrub_state(state)
        game.status = GameStatus.COMPLETED
        game.winner_session_id = None
        game.ended_at = now
        game.turn_session_id = None
        game.turn_deadline_at = None

    def _set_nhie_turn(self, game: Game, state: dict, now: datetime) -> None:
        """Both people answer at once, so there is no single turn owner."""
        game.turn_session_id = None
        phase = state.get("phase")
        if phase == "answering":
            seconds = self._settings.never_have_i_ever_answer_seconds
        elif phase == "reveal":
            seconds = self._settings.never_have_i_ever_reveal_seconds
        else:
            game.turn_deadline_at = None
            return
        game.turn_deadline_at = now + timedelta(seconds=seconds)

    async def _doodle_action_game(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
    ) -> tuple[Game, dict, datetime]:
        """Load an active drawing round and close an expired phase first.

        A late stroke or guess must not land on a round the clock already
        closed. Applying the timeout here keeps both canvases on the new phase
        and turns the stale action into a retryable conflict.
        """
        game = await self._participant_game(db, session, game_id, lock=True)
        if (
            game.game_type != GameType.GUESS_THE_DRAWING
            or game.status != GameStatus.ACTIVE
        ):
            raise self._unavailable()
        state = self._state_or_none(game)
        if state is None:
            now = now_utc()
            await self._abandon(game, db, reason="error", now=now)
            raise self._unavailable()
        now = now_utc()
        if game.turn_deadline_at is not None and game.turn_deadline_at <= now:
            completed = self._apply_doodle_timeout(game, state, now)
            await db.commit()
            await self._publish(
                game.match_id,
                "game.result" if completed else "game.state",
                {
                    **self._view(game),
                    **({"reason": "finished"} if completed else {}),
                },
            )
            if not completed:
                await self._publish_doodle_word(game)
            raise AppError(
                "GAME_TURN_ENDED",
                "That round has ended. The game has moved on.",
                status_code=409,
            )
        return game, state, now

    def _apply_doodle_timeout(
        self, game: Game, state: dict, now: datetime
    ) -> bool:
        """Close an expired drawing or reveal. Returns whether it completed."""
        next_state = doodle.timeout_round(
            state,
            now_epoch=now.timestamp(),
            drawing_seconds=self._settings.doodle_drawing_seconds,
        )
        game.moves = doodle.closed_rounds(next_state)
        if doodle.is_complete(next_state):
            self._mark_doodle_complete(game, next_state, now)
            return True
        game.state = next_state
        self._set_doodle_turn(game, next_state, now)
        return False

    def _mark_doodle_complete(self, game: Game, state: dict, now: datetime) -> None:
        """Erase the drawing, guesses and words, then close on the scoreline."""
        host_score = int(state.get("host_score") or 0)
        guest_score = int(state.get("guest_score") or 0)
        game.state = doodle.scrub_state(state)
        game.status = (
            GameStatus.DRAW if host_score == guest_score else GameStatus.WON
        )
        if host_score > guest_score:
            game.winner_session_id = game.host_session_id
        elif guest_score > host_score:
            game.winner_session_id = game.guest_session_id
        else:
            game.winner_session_id = None
        game.ended_at = now
        game.turn_session_id = None
        game.turn_deadline_at = None

    def _set_doodle_turn(self, game: Game, state: dict, now: datetime) -> None:
        """The artist owns the drawing clock; a reveal is open to both."""
        phase = state.get("phase")
        if phase == "drawing":
            game.turn_session_id = uuid.UUID(str(state["artist_session_id"]))
            game.turn_deadline_at = now + timedelta(
                seconds=self._settings.doodle_drawing_seconds
            )
        elif phase == "reveal":
            game.turn_session_id = None
            game.turn_deadline_at = now + timedelta(
                seconds=self._settings.doodle_reveal_seconds
            )
        else:
            game.turn_session_id = None
            game.turn_deadline_at = None

    @staticmethod
    def _assert_doodle_artist(state: dict, session: AnonymousSession) -> None:
        if str(session.id) != state.get("artist_session_id"):
            raise AppError(
                "GAME_NOT_YOUR_TURN",
                "Only the artist can do that this round.",
                status_code=409,
            )

    @staticmethod
    def _assert_doodle_round(state: dict, round_number: int) -> None:
        if int(state.get("round") or 0) != int(round_number):
            raise AppError(
                "GAME_ROUND_STALE",
                "That round is already over.",
                status_code=409,
            )

    async def _doodle_stroke_limit(self, session: AnonymousSession) -> None:
        """A high ceiling for pointer chunks, separate from round actions."""
        limit = await RateLimiter(self._redis).hit(
            bucket="game-doodle-stroke",
            identity=str(session.id),
            limit=self._settings.doodle_stroke_rate_limit,
            window_seconds=self._settings.doodle_stroke_rate_window_seconds,
        )
        if not limit.allowed:
            raise rate_limited(limit.retry_after_ms)

    async def _publish_doodle_word(
        self, game: Game, state: dict | None = None
    ) -> None:
        """Send the secret word to the artist's own connection, never the room."""
        if game.game_type != GameType.GUESS_THE_DRAWING:
            return
        current = state or self._state_or_none(game)
        if current is None or current.get("phase") != "drawing":
            return
        word = doodle.current_word(current)
        if word is None:
            return
        try:
            await publish(
                self._redis,
                user_channel(str(current["artist_session_id"])),
                "game.doodle.word",
                {
                    "game_id": str(game.id),
                    "round": int(current.get("round") or 1),
                    "word": word.text,
                    "category": word.category,
                },
            )
        except RedisError:
            logger.warning(
                "doodle word fan-out failed",
                exc_info=True,
                extra={"match_id": str(game.match_id), "game_id": str(game.id)},
            )

    async def _tod_action_game(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        *,
        expire: bool = True,
    ) -> tuple[Game, dict, datetime]:
        game = await self._participant_game(db, session, game_id, lock=True)
        if game.game_type != GameType.TRUTH_OR_DARE or game.status != GameStatus.ACTIVE:
            raise self._unavailable()
        state = self._state_or_none(game)
        if state is None:
            now = now_utc()
            await self._abandon(game, db, reason="error", now=now)
            raise self._unavailable()
        now = now_utc()
        if (
            expire
            and game.turn_deadline_at is not None
            and game.turn_deadline_at <= now
        ):
            # A late action must not steal a turn that the clock already closed.
            # Apply the timeout, publish it, and make the stale action retry.
            completed = self._apply_tod_timeout(game, state, now)
            await db.commit()
            await self._publish(
                game.match_id,
                "game.result" if completed else "game.state",
                {
                    **self._view(game),
                    **({"reason": "finished"} if completed else {}),
                },
            )
            raise AppError(
                "GAME_TURN_ENDED",
                "That turn has ended. The next one is ready.",
                status_code=409,
            )
        return game, state, now

    async def _abandon(
        self, game: Game, db: AsyncSession, *, reason: str, now: datetime
    ) -> None:
        game.status = GameStatus.ABANDONED
        game.ended_at = now
        game.turn_session_id = None
        game.turn_deadline_at = None
        self._scrub_game(game)
        await db.commit()
        await self._publish(
            game.match_id, "game.result", {**self._view(game), "reason": reason}
        )

    async def _board_turn(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
        expected: GameType,
    ) -> tuple[Game, datetime]:
        """Load an active board and enforce the turn before a move is applied.

        An expired turn abandons the board first, so a late click can never
        revive a board the clock already closed. Callers only decide how the
        board itself changes.
        """
        self._assert_enabled()
        await self._action_limit(session)
        game = await self._participant_game(db, session, game_id, lock=True)
        if game.game_type != expected or game.status != GameStatus.ACTIVE:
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
        return game, now

    def _apply_board_move(
        self,
        game: Game,
        board: list[int],
        champion: int | None,
        now: datetime,
    ) -> None:
        """Store a validated board result and either close or flip the turn.

        Both board modules use 1 for the host and 2 for the guest, and 0 for an
        empty cell, so the win/draw/turn bookkeeping is identical.
        """
        game.board = board
        game.moves += 1
        if champion is not None:
            game.status = GameStatus.WON
            game.winner_session_id = (
                game.host_session_id if champion == 1 else game.guest_session_id
            )
            game.turn_session_id = None
            game.turn_deadline_at = None
            game.ended_at = now
        elif all(cell != 0 for cell in board):
            game.status = GameStatus.DRAW
            game.winner_session_id = None
            game.turn_session_id = None
            game.turn_deadline_at = None
            game.ended_at = now
        else:
            mover_is_host = game.turn_session_id == game.host_session_id
            game.turn_session_id = (
                game.guest_session_id if mover_is_host else game.host_session_id
            )
            game.turn_deadline_at = now + timedelta(
                seconds=self._settings.game_turn_seconds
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
        """Put the turn clock on the current chooser, giver or taker.

        A `mode_vote` state has no single turn owner; the vote deadline was
        already set when the guest accepted, so it is left untouched.
        """
        phase = state.get("phase")
        if phase == "mode_vote":
            game.turn_session_id = None
            return
        if phase == "complete":
            game.turn_session_id = None
            game.turn_deadline_at = None
            return
        if phase == "answering":
            game.turn_session_id = uuid.UUID(str(state["taker_session_id"]))
            game.turn_deadline_at = now + timedelta(
                seconds=self._settings.truth_or_dare_answer_seconds
            )
        elif phase == "choosing":
            game.turn_session_id = uuid.UUID(str(state["taker_session_id"]))
            game.turn_deadline_at = now + timedelta(
                seconds=self._settings.truth_or_dare_choose_seconds
            )
        else:
            game.turn_session_id = uuid.UUID(str(state["giver_session_id"]))
            game.turn_deadline_at = now + timedelta(
                seconds=self._settings.truth_or_dare_choose_seconds
            )

    @staticmethod
    def _assert_giver(state: dict, session: AnonymousSession) -> None:
        if state.get("giver_session_id") != str(session.id):
            raise AppError(
                "GAME_NOT_YOUR_TURN",
                "It is the other person's turn to give.",
                status_code=409,
            )

    @staticmethod
    def _assert_taker(state: dict, session: AnonymousSession) -> None:
        if state.get("taker_session_id") != str(session.id):
            raise AppError(
                "GAME_NOT_YOUR_TURN",
                "It is the other person's turn to choose.",
                status_code=409,
            )

    @staticmethod
    def _phase_error(message: str) -> AppError:
        return AppError("GAME_PHASE", message, status_code=409)

    def _state_or_none(self, game: Game) -> dict | None:
        if game.game_type == GameType.RED_GREEN_FLAG:
            state = rgf.state_from_payload(
                game.state, max_rounds=self._settings.red_green_flag_rounds
            )
        elif game.game_type == GameType.TWO_LIES:
            state = tl.state_from_payload(
                game.state, max_rounds=self._settings.two_lies_rounds
            )
        elif game.game_type == GameType.NEVER_HAVE_I_EVER:
            state = nhie.state_from_payload(
                game.state, max_rounds=self._settings.never_have_i_ever_rounds
            )
        elif game.game_type == GameType.GUESS_THE_DRAWING:
            state = doodle.state_from_payload(
                game.state, max_rounds=self._settings.doodle_rounds
            )
        elif game.game_type == GameType.UNO:
            state = uno.state_from_payload(game.state)
        elif game.game_type == GameType.TRUTH_OR_DARE:
            state = tod.state_from_payload(
                game.state, max_rounds=self._settings.truth_or_dare_rounds
            )
        else:
            return None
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

    def _view(
        self,
        game: Game,
        *,
        viewer_session_id: uuid.UUID | str | None = None,
    ) -> dict:
        board: list[int] = []
        truth_or_dare: TruthOrDareView | None = None
        red_green_flag: RedGreenFlagView | None = None
        two_lies: TwoLiesView | None = None
        never_have_i_ever: NeverHaveIEverView | None = None
        guess_the_drawing: GuessTheDrawingView | None = None
        uno_view: UnoView | None = None
        if game.game_type == GameType.CONNECT4:
            board = connect4.board_from_payload(game.board) or connect4.empty_board()
        elif game.game_type == GameType.TIC_TAC_TOE:
            board = ttt.board_from_payload(game.board) or ttt.empty_board()
        else:
            state = self._state_or_none(game)
            if state is not None and game.game_type == GameType.TRUTH_OR_DARE:
                truth_or_dare = TruthOrDareView(
                    tone=state["tone"],
                    round=state["round"],
                    max_rounds=state["max_rounds"],
                    phase=state["phase"],
                    format=state["format"],
                    votes=state["votes"],
                    mode_reason=state["mode_reason"],
                    giver_session_id=state["giver_session_id"],
                    taker_session_id=state["taker_session_id"],
                    round_mode=state["round_mode"],
                    options=state["options"],
                    prompt=state["prompt"],
                    history=state["history"],
                    completed_rounds=state["completed_rounds"],
                    passes=state["passes"],
                )
            elif state is not None and game.game_type == GameType.RED_GREEN_FLAG:
                statement = rgf.current_statement(state)
                complete = rgf.is_complete(state)
                answered = [
                    uuid.UUID(str(item["session_id"]))
                    for item in state.get("choices") or []
                    if isinstance(item, dict) and item.get("session_id")
                ]
                red_green_flag = RedGreenFlagView(
                    round=state["round"],
                    max_rounds=state["max_rounds"],
                    phase=state["phase"],
                    statement=(
                        RedGreenFlagStatement(**statement)
                        if statement is not None
                        else None
                    ),
                    answered_session_ids=[] if complete else answered,
                    # Both people answer privately. The running score stays
                    # hidden until the last statement closes so nobody can
                    # read the result from a mid-game frame.
                    counted_rounds=state["counted_rounds"] if complete else 0,
                    matched_rounds=state["matched_rounds"] if complete else 0,
                    match_percentage=(
                        state["match_percentage"] if complete else None
                    ),
                    results=rgf.results(state) if complete else [],
                )
            elif state is not None and game.game_type == GameType.TWO_LIES:
                phase = state["phase"]
                topic = tl.current_topic(state)
                sets_view: list[TwoLiesSet] = []
                if phase in ("guessing", "reveal"):
                    for author in (game.host_session_id, game.guest_session_id):
                        raw_set = (state.get("sets") or {}).get(str(author))
                        if not isinstance(raw_set, dict):
                            continue
                        sets_view.append(
                            TwoLiesSet(
                                author_session_id=author,
                                statements=[
                                    TwoLiesStatement(**item)
                                    for item in raw_set["statements"]
                                ],
                                # The truth is hidden while both people are
                                # choosing; only the reveal exposes it.
                                truth_id=(
                                    raw_set["truth_id"]
                                    if phase == "reveal"
                                    else None
                                ),
                            )
                        )
                guesses_view: list[TwoLiesGuess] = []
                if phase == "reveal":
                    for item in state["guesses"]:
                        voter = uuid.UUID(str(item["session_id"]))
                        target_author = (
                            game.guest_session_id
                            if voter == game.host_session_id
                            else game.host_session_id
                        )
                        target = (state.get("sets") or {}).get(str(target_author))
                        if not isinstance(target, dict):
                            continue
                        statement_id = str(item["statement_id"])
                        guesses_view.append(
                            TwoLiesGuess(
                                session_id=voter,
                                statement_id=statement_id,
                                correct=statement_id == target["truth_id"],
                            )
                        )
                two_lies = TwoLiesView(
                    round=state["round"],
                    max_rounds=state["max_rounds"],
                    phase=phase,
                    topic=TwoLiesTopic(**topic) if topic is not None else None,
                    submitted_session_ids=[
                        uuid.UUID(item) for item in tl.submitted_session_ids(state)
                    ],
                    sets=sets_view,
                    guessed_session_ids=[
                        uuid.UUID(item) for item in tl.guessed_session_ids(state)
                    ],
                    guesses=guesses_view,
                    host_score=state["host_score"],
                    guest_score=state["guest_score"],
                    history=[
                        TwoLiesRound(**entry) for entry in state["history"]
                    ],
                )
            elif state is not None and game.game_type == GameType.NEVER_HAVE_I_EVER:
                phase = state["phase"]
                prompt = nhie.current_prompt(state)
                # Both answers exist in the stored state as soon as the reveal
                # opens, but the wire only carries them in `reveal`. An
                # answering frame exposes who locked in, never what they chose.
                revealed = (
                    [
                        NeverHaveIEverAnswer(
                            session_id=uuid.UUID(str(item["session_id"])),
                            answer=item["answer"],
                        )
                        for item in state["answers"]
                    ]
                    if phase == "reveal"
                    else []
                )
                tally = nhie.counts(state)
                never_have_i_ever = NeverHaveIEverView(
                    tone=state["tone"],
                    round=state["round"],
                    max_rounds=state["max_rounds"],
                    phase=phase,
                    prompt=(
                        NeverHaveIEverPrompt(**prompt) if prompt is not None else None
                    ),
                    answered_session_ids=[
                        uuid.UUID(item) for item in nhie.answered_session_ids(state)
                    ],
                    answers=revealed,
                    result=nhie.current_result(state),
                    both_have_rounds=tally["both_have"],
                    one_has_rounds=tally["one_has"],
                    both_never_rounds=tally["both_never"],
                    missed_rounds=tally["missed"],
                    history=[
                        NeverHaveIEverRound(**entry) for entry in state["history"]
                    ],
                )
            elif state is not None and game.game_type == GameType.GUESS_THE_DRAWING:
                current = doodle.view_state(
                    state,
                    viewer_session_id=viewer_session_id,
                    now_epoch=now_utc().timestamp(),
                    drawing_seconds=self._settings.doodle_drawing_seconds,
                )
                guess_the_drawing = GuessTheDrawingView(
                    round=current["round"],
                    max_rounds=current["max_rounds"],
                    phase=current["phase"],
                    artist_session_id=current["artist_session_id"],
                    guesser_session_id=current["guesser_session_id"],
                    category=current["category"],
                    # The room view has no viewer, so the secret word stays
                    # hidden until the reveal. Only the artist's reconnect
                    # snapshot passes their own session id.
                    word=current["word"],
                    word_length=current["word_length"],
                    hint=current["hint"],
                    strokes=[
                        DoodleStrokeView(**stroke)
                        for stroke in current["strokes"]
                    ],
                    guesses=[
                        DoodleGuessView(**guess_item)
                        for guess_item in current["guesses"]
                    ],
                    host_score=current["host_score"],
                    guest_score=current["guest_score"],
                    reveal_reason=current["reveal_reason"],
                    guessed_by_session_id=current["guessed_by_session_id"],
                    round_points=current["round_points"],
                    history=[
                        DoodleRoundView(**entry) for entry in current["history"]
                    ],
                )
            elif state is not None and game.game_type == GameType.UNO:
                current = uno.view_state(
                    state, viewer_session_id=viewer_session_id
                )
                # The room view has no viewer, so its hand is empty. Live UNO
                # frames are instead published to each user channel below.
                uno_view = UnoView(**current)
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
            red_green_flag=red_green_flag,
            two_lies=two_lies,
            never_have_i_ever=never_have_i_ever,
            guess_the_drawing=guess_the_drawing,
            uno=uno_view,
        ).model_dump(mode="json")

    async def _uno_action_game(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        game_id: uuid.UUID,
    ) -> tuple[Game, dict, datetime]:
        """Load an active UNO table and close an expired turn first.

        A late action must not land on a turn the clock already nudged. The
        timeout is applied here, broadcast to both private channels, and the
        stale action becomes a retryable conflict.
        """
        self._assert_enabled()
        await self._action_limit(session)
        game = await self._participant_game(db, session, game_id, lock=True)
        if game.game_type != GameType.UNO or game.status != GameStatus.ACTIVE:
            raise self._unavailable()
        state = self._state_or_none(game)
        if state is None:
            now = now_utc()
            await self._abandon(game, db, reason="error", now=now)
            raise self._unavailable()
        now = now_utc()
        if game.turn_deadline_at is not None and game.turn_deadline_at <= now:
            completed = self._apply_uno_timeout(game, state, now)
            await db.commit()
            if completed:
                await self._publish_uno(game, "game.result", reason="timeout")
            else:
                await self._publish_uno(game, "game.state")
            raise AppError(
                "GAME_TURN_ENDED",
                "That turn has ended. The next one is ready.",
                status_code=409,
            )
        return game, state, now

    def _apply_uno_timeout(
        self, game: Game, state: dict, now: datetime
    ) -> bool:
        """Resolve an expired vote or auto-draw a turn. Returns complete."""
        phase = state.get("phase")
        if phase == "mode_vote":
            uno.resolve_mode_vote(state)
            game.state = state
            game.moves = 0
            self._set_uno_turn(game, state, now)
            return False
        if phase == "playing":
            ended = uno.apply_timeout(
                state,
                abandon_after=self._settings.uno_timeouts_before_abandon,
            )
            game.moves = int(state.get("turn_count") or 0)
            if ended:
                self._mark_uno_complete(game, state, now)
                return True
            game.state = state
            self._set_uno_turn(game, state, now)
            return False
        return phase == "complete"

    def _mark_uno_complete(
        self, game: Game, state: dict, now: datetime
    ) -> None:
        """Scrub both hands and the play log, then close win or timeout."""
        final = uno.scrub_state(state)
        game.state = final
        game.moves = int(final.get("turn_count") or 0)
        winner = final.get("winner_session_id")
        game.winner_session_id = uuid.UUID(str(winner)) if winner else None
        game.status = GameStatus.WON if winner is not None else GameStatus.ABANDONED
        game.ended_at = now
        game.turn_session_id = None
        game.turn_deadline_at = None

    def _set_uno_turn(self, game: Game, state: dict, now: datetime) -> None:
        """A playing state names its owner; the vote and completion do not."""
        phase = state.get("phase")
        if phase == "playing":
            turn = state.get("turn_session_id")
            game.turn_session_id = (
                uuid.UUID(str(turn)) if turn is not None else None
            )
            game.turn_deadline_at = now + timedelta(
                seconds=self._settings.uno_turn_seconds
            )
        elif phase == "mode_vote":
            game.turn_session_id = None
            game.turn_deadline_at = now + timedelta(
                seconds=self._settings.uno_mode_vote_seconds
            )
        else:
            game.turn_session_id = None
            game.turn_deadline_at = None

    async def _publish_uno(
        self,
        game: Game,
        event: str,
        *,
        reason: str | None = None,
    ) -> None:
        """Send each seat its own view; the room never receives a hand.

        The same event name is used on both user channels so the client code
        does not need a second handler. A reconnect rebuilds the same view from
        the stored state.
        """
        if game.game_type != GameType.UNO:
            return
        for seat in (game.host_session_id, game.guest_session_id):
            payload = self._view(game, viewer_session_id=seat)
            if reason is not None:
                payload["reason"] = reason
            try:
                await publish(
                    self._redis, user_channel(seat), event, payload
                )
            except RedisError:
                logger.warning(
                    "uno event fan-out failed",
                    exc_info=True,
                    extra={
                        "match_id": str(game.match_id),
                        "session_id": str(seat),
                        "event": event,
                    },
                )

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
