"""Bulk deletes that enforce the retention promises made in the Privacy Policy."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chat import Match, Report
from app.models.enums import MatchStatus, SessionStatus
from app.models.sessions import AnonymousSession


class RetentionRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def purge_ended_matches(self, before: datetime) -> int:
        result = await self._db.execute(
            delete(Match).where(
                Match.status == MatchStatus.ENDED,
                Match.ended_at.is_not(None),
                Match.ended_at < before,
            )
        )
        return int(result.rowcount or 0)

    async def purge_reports(self, before: datetime) -> int:
        result = await self._db.execute(
            delete(Report).where(Report.created_at < before)
        )
        return int(result.rowcount or 0)

    async def purge_ended_sessions(self, before: datetime) -> int:
        in_active_match = exists(
            select(Match.id).where(
                Match.status == MatchStatus.ACTIVE,
                or_(
                    Match.session_a_id == AnonymousSession.id,
                    Match.session_b_id == AnonymousSession.id,
                ),
            )
        )
        result = await self._db.execute(
            delete(AnonymousSession).where(
                AnonymousSession.status.in_(
                    [SessionStatus.ENDED, SessionStatus.BANNED]
                ),
                or_(
                    AnonymousSession.ended_at < before,
                    AnonymousSession.expires_at < before,
                ),
                ~in_active_match,
            )
        )
        return int(result.rowcount or 0)
