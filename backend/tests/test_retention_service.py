"""Retention cutoffs are derived from settings and stay independent per table."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

from app.services import retention_service
from app.services.retention_service import RetentionService
from app.settings import Settings

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)


def test_retention_uses_each_configured_window(monkeypatch):
    calls: dict[str, datetime] = {}

    class FakeRepository:
        def __init__(self, db) -> None:
            self.db = db

        async def purge_ended_matches(self, before: datetime) -> int:
            calls["matches"] = before
            return 2

        async def purge_reports(self, before: datetime) -> int:
            calls["reports"] = before
            return 3

        async def purge_ended_sessions(self, before: datetime) -> int:
            calls["sessions"] = before
            return 4

    monkeypatch.setattr(retention_service, "RetentionRepository", FakeRepository)
    settings = Settings(
        _env_file=None,
        app_env="test",
        match_retention_days=30,
        report_retention_days=180,
        session_retention_days=7,
    )

    counts = asyncio.run(RetentionService(settings).run(object(), now=NOW))

    assert counts == {
        "messages_and_matches": 2,
        "reports": 3,
        "sessions": 4,
    }
    assert calls["matches"] == NOW - timedelta(days=30)
    assert calls["reports"] == NOW - timedelta(days=180)
    assert calls["sessions"] == NOW - timedelta(days=7)
