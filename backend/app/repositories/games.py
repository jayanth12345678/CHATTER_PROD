"""SQL for in-chat games. Rules live in `app.games`."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import and_, case, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import GameStatus, GameType
from app.models.games import Game


class GameRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def get(self, game_id: uuid.UUID) -> Game | None:
        return await self._db.get(Game, game_id)

    async def get_for_update(self, game_id: uuid.UUID) -> Game | None:
        result = await self._db.execute(
            select(Game).where(Game.id == game_id).with_for_update()
        )
        return result.scalar_one_or_none()

    async def open_for_match(self, match_id: uuid.UUID) -> Game | None:
        result = await self._db.execute(
            select(Game)
            .where(
                Game.match_id == match_id,
                Game.status.in_([GameStatus.INVITED, GameStatus.ACTIVE]),
            )
            .order_by(Game.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def create(
        self,
        *,
        match_id: uuid.UUID,
        game_type: GameType,
        host_session_id: uuid.UUID,
        guest_session_id: uuid.UUID,
        expires_at: datetime,
        board: list[int] | None = None,
        state: dict | None = None,
    ) -> Game:
        game = Game(
            match_id=match_id,
            game_type=game_type,
            status=GameStatus.INVITED,
            host_session_id=host_session_id,
            guest_session_id=guest_session_id,
            board=board or [],
            state=state,
            moves=0,
            expires_at=expires_at,
        )
        self._db.add(game)
        await self._db.flush()
        return game

    async def stale(
        self,
        *,
        now: datetime,
        limit: int = 50,
    ) -> list[Game]:
        """Rows whose deadline passed. Skipped locks let every worker sweep safely."""
        result = await self._db.execute(
            select(Game)
            .where(
                or_(
                    and_(
                        Game.status == GameStatus.INVITED,
                        Game.expires_at < now,
                    ),
                    and_(
                        Game.status == GameStatus.ACTIVE,
                        Game.turn_deadline_at < now,
                    ),
                )
            )
            .order_by(Game.created_at.asc())
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return list(result.scalars().all())

    async def abandon_active_for_match(
        self, match_id: uuid.UUID, *, ended_at: datetime
    ) -> None:
        """Called when the conversation ends; a board cannot outlive its room.

        Truth or Dare stores prompt/answer text in its state JSON, Red Flag
        / Green Flag stores statement text and private choices, One Truth,
        Two Lies stores topics, written statements and guesses, Never Have I
        Ever stores prompts and answers, and Guess the Drawing stores strokes,
        guesses and the secret word. When the room closes there is no game left
        to reconnect to, so those states are dropped rather than kept. Connect 4
        and Tic Tac Toe keep their boards for the audit trail because they
        contain no free text.
        """
        await self._db.execute(
            update(Game)
            .where(
                Game.match_id == match_id,
                Game.status.in_([GameStatus.INVITED, GameStatus.ACTIVE]),
            )
            .values(
                status=GameStatus.ABANDONED,
                ended_at=ended_at,
                turn_session_id=None,
                turn_deadline_at=None,
                state=case(
                    (
                        Game.game_type.in_(
                            [
                                GameType.TRUTH_OR_DARE,
                                GameType.RED_GREEN_FLAG,
                                GameType.TWO_LIES,
                                GameType.NEVER_HAVE_I_EVER,
                                GameType.GUESS_THE_DRAWING,
                                GameType.UNO,
                            ]
                        ),
                        None,
                    ),
                    else_=Game.state,
                ),
            )
        )
