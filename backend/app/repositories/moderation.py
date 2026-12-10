"""SQL used by the moderation CLI. No HTTP surface by design."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import now_utc
from app.models.chat import Report
from app.models.enums import ReportStatus


class ModerationRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def list_reports(
        self, *, status: ReportStatus | None = None, limit: int = 25
    ) -> list[Report]:
        statement = select(Report).order_by(Report.created_at.asc()).limit(limit)
        if status is not None:
            statement = statement.where(Report.status == status)
        result = await self._db.execute(statement)
        return list(result.scalars().all())

    async def get_report(self, report_id: uuid.UUID) -> Report | None:
        return await self._db.get(Report, report_id)

    async def resolve(self, report: Report, status: ReportStatus) -> None:
        report.status = status
        report.reviewed_at = now_utc()
        await self._db.flush()
