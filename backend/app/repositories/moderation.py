"""SQL used by the internal moderation dashboard.

Reports are a safety record, so they are never hard-deleted by a moderator. The
audit table is append-only; resolution changes the report row and adds an action.
"""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.security import now_utc
from app.models.chat import ModerationAction, Report
from app.models.enums import ReportStatus
from app.models.sessions import AnonymousSession


class ModerationRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def list_reports(
        self,
        *,
        status: ReportStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[tuple[Report, str | None, str | None]]:
        reporter = aliased(AnonymousSession)
        reported = aliased(AnonymousSession)
        statement = (
            select(Report, reporter.display_name, reported.display_name)
            .outerjoin(reporter, reporter.id == Report.reporter_session_id)
            .outerjoin(reported, reported.id == Report.reported_session_id)
            .order_by(Report.created_at.asc())
            .limit(limit)
            .offset(offset)
        )
        if status is not None:
            statement = statement.where(Report.status == status)
        result = await self._db.execute(statement)
        return [
            (row[0], row[1], row[2]) for row in result.all()
        ]

    async def get_report(self, report_id: uuid.UUID) -> Report | None:
        return await self._db.get(Report, report_id)

    async def get_report_for_update(self, report_id: uuid.UUID) -> Report | None:
        result = await self._db.execute(
            select(Report).where(Report.id == report_id).with_for_update()
        )
        return result.scalar_one_or_none()

    async def open_count(self) -> int:
        result = await self._db.execute(
            select(func.count(Report.id)).where(Report.status == ReportStatus.OPEN)
        )
        return int(result.scalar_one())

    async def resolve(
        self,
        report: Report,
        *,
        status: ReportStatus,
        actor: str,
        note: str | None,
    ) -> None:
        report.status = status
        report.reviewed_at = now_utc()
        report.reviewed_by = actor
        report.resolution_note = note
        await self._db.flush()

    async def add_action(
        self,
        *,
        actor: str,
        action: str,
        report_id: uuid.UUID | None = None,
        subject_session_id: uuid.UUID | None = None,
        note: str | None = None,
    ) -> ModerationAction:
        row = ModerationAction(
            report_id=report_id,
            actor=actor,
            action=action,
            subject_session_id=subject_session_id,
            note=note,
        )
        self._db.add(row)
        await self._db.flush()
        return row

    async def actions_for(self, report_id: uuid.UUID) -> list[ModerationAction]:
        result = await self._db.execute(
            select(ModerationAction)
            .where(ModerationAction.report_id == report_id)
            .order_by(ModerationAction.created_at.asc())
        )
        return list(result.scalars().all())

    async def recent_actions(self, limit: int = 20) -> list[ModerationAction]:
        result = await self._db.execute(
            select(ModerationAction)
            .order_by(ModerationAction.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())
