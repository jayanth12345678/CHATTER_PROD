"""SQL for saved connections, capacity, and expired offers.

The consent rules and streak decisions live in `ConnectionService`; this module
only answers concrete row questions. The pair is always stored in UUID order so
one unique constraint protects both directions.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import and_, case, delete, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.security import now_utc
from app.models.connections import SavedConnection
from app.models.enums import ConnectionStatus, SessionStatus
from app.models.sessions import AnonymousSession


def ordered_pair(
    first: uuid.UUID, second: uuid.UUID
) -> tuple[uuid.UUID, uuid.UUID]:
    return (first, second) if first < second else (second, first)


class ConnectionRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def get(self, connection_id: uuid.UUID) -> SavedConnection | None:
        return await self._db.get(SavedConnection, connection_id)

    async def get_pair(
        self, first: uuid.UUID, second: uuid.UUID
    ) -> SavedConnection | None:
        a_id, b_id = ordered_pair(first, second)
        result = await self._db.execute(
            select(SavedConnection)
            .where(
                SavedConnection.session_a_id == a_id,
                SavedConnection.session_b_id == b_id,
            )
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get_for_update(
        self, connection_id: uuid.UUID
    ) -> SavedConnection | None:
        result = await self._db.execute(
            select(SavedConnection)
            .where(SavedConnection.id == connection_id)
            .with_for_update()
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get_pair_for_update(
        self, first: uuid.UUID, second: uuid.UUID
    ) -> SavedConnection | None:
        a_id, b_id = ordered_pair(first, second)
        result = await self._db.execute(
            select(SavedConnection)
            .where(
                SavedConnection.session_a_id == a_id,
                SavedConnection.session_b_id == b_id,
            )
            .with_for_update()
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def active_for_session(
        self, session_id: uuid.UUID
    ) -> list[SavedConnection]:
        result = await self._db.execute(
            select(SavedConnection)
            .where(
                SavedConnection.status == ConnectionStatus.ACTIVE,
                or_(
                    SavedConnection.session_a_id == session_id,
                    SavedConnection.session_b_id == session_id,
                ),
            )
            .order_by(
                SavedConnection.activated_at.desc(),
                SavedConnection.created_at.desc(),
            )
        )
        return list(result.scalars().all())

    async def usage_count(
        self, session_id: uuid.UUID, *, exclude_id: uuid.UUID | None = None
    ) -> int:
        """Count active rows plus pending offers this person has already kept."""
        now = now_utc()
        kept_for_me = case(
            (
                SavedConnection.session_a_id == session_id,
                SavedConnection.a_kept_at,
            ),
            else_=SavedConnection.b_kept_at,
        )
        conditions = [
            or_(
                SavedConnection.session_a_id == session_id,
                SavedConnection.session_b_id == session_id,
            ),
            or_(
                SavedConnection.status == ConnectionStatus.ACTIVE,
                and_(
                    SavedConnection.status == ConnectionStatus.PENDING,
                    kept_for_me.is_not(None),
                    SavedConnection.expires_at > now,
                ),
            ),
        ]
        if exclude_id is not None:
            conditions.append(SavedConnection.id != exclude_id)
        result = await self._db.execute(
            select(func.count(SavedConnection.id)).where(*conditions)
        )
        return int(result.scalar_one())

    async def add_pending(
        self,
        *,
        first: uuid.UUID,
        second: uuid.UUID,
        kept_by: uuid.UUID,
        kept_at: datetime,
        expires_at: datetime,
        source_match_id: uuid.UUID | None = None,
    ) -> SavedConnection:
        a_id, b_id = ordered_pair(first, second)
        row = SavedConnection(
            session_a_id=a_id,
            session_b_id=b_id,
            status=ConnectionStatus.PENDING,
            source_match_id=source_match_id,
            a_kept_at=kept_at if kept_by == a_id else None,
            b_kept_at=kept_at if kept_by == b_id else None,
            expires_at=expires_at,
            streak_days=0,
        )
        self._db.add(row)
        await self._db.flush()
        return row

    async def remove(self, row: SavedConnection) -> None:
        await self._db.delete(row)
        await self._db.flush()

    async def freeze_pair(self, first: uuid.UUID, second: uuid.UUID) -> bool:
        row = await self.get_pair(first, second)
        if row is None or row.status == ConnectionStatus.FROZEN:
            return False
        row.status = ConnectionStatus.FROZEN
        row.frozen_at = now_utc()
        await self._db.flush()
        return True

    async def delete_pair(self, first: uuid.UUID, second: uuid.UUID) -> int:
        a_id, b_id = ordered_pair(first, second)
        result = await self._db.execute(
            delete(SavedConnection).where(
                SavedConnection.session_a_id == a_id,
                SavedConnection.session_b_id == b_id,
            )
        )
        return int(result.rowcount or 0)

    async def delete_for_session(self, session_id: uuid.UUID) -> int:
        result = await self._db.execute(
            delete(SavedConnection).where(
                or_(
                    SavedConnection.session_a_id == session_id,
                    SavedConnection.session_b_id == session_id,
                )
            )
        )
        return int(result.rowcount or 0)

    async def purge_dead(self, now: datetime) -> int:
        """Remove offers that expired, and links to sessions that are gone."""
        first = aliased(AnonymousSession)
        second = aliased(AnonymousSession)
        dead_session = or_(
            exists().where(
                first.id == SavedConnection.session_a_id,
                or_(
                    first.status != SessionStatus.ACTIVE,
                    first.expires_at <= now,
                ),
            ),
            exists().where(
                second.id == SavedConnection.session_b_id,
                or_(
                    second.status != SessionStatus.ACTIVE,
                    second.expires_at <= now,
                ),
            ),
        )
        expired_offer = and_(
            SavedConnection.status == ConnectionStatus.PENDING,
            SavedConnection.expires_at.is_not(None),
            SavedConnection.expires_at <= now,
        )
        result = await self._db.execute(
            delete(SavedConnection).where(or_(dead_session, expired_offer))
        )
        return int(result.rowcount or 0)
