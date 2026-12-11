"""The daily retention promise, callable by the API and by the CLI.

The database work is one transaction. The caller decides whether to commit (live)
or roll back (dry run). Redis presence/queue cleanup stays in maintenance because
those keys expire on their own; this service only enforces stored-data windows.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.retention import RetentionRepository
from app.settings import Settings, get_settings


class RetentionService:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    async def run(
        self, db: AsyncSession, *, now: datetime
    ) -> dict[str, int]:
        repo = RetentionRepository(db)
        return {
            "messages_and_matches": await repo.purge_ended_matches(
                now - timedelta(days=self._settings.match_retention_days)
            ),
            "reports": await repo.purge_reports(
                now - timedelta(days=self._settings.report_retention_days)
            ),
            "sessions": await repo.purge_ended_sessions(
                now - timedelta(days=self._settings.session_retention_days)
            ),
        }
