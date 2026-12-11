"""Human moderation decisions.

Nothing here decides whether a report is credible. The dashboard shows one item
at a time, a human chooses reviewed/dismissed and optionally bans the reported
session, and every choice writes an immutable audit row. The service never
auto-resolves a report and never messages the reporter with an outcome.
"""

from __future__ import annotations

import logging
import uuid

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import not_found
from app.models.chat import ModerationAction, Report
from app.models.enums import ReportStatus
from app.realtime.channels import publish, user_channel
from app.repositories.moderation import ModerationRepository
from app.repositories.sessions import SessionRepository
from app.schemas import (
    ModerationActionView,
    ModerationReportView,
    ModerationResolvedView,
)
from app.services.match_lifecycle import MatchLifecycle
from app.settings import get_settings

logger = logging.getLogger("chatter.moderation")


class ModerationService:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis
        self._settings = get_settings()

    async def queue(
        self,
        db: AsyncSession,
        *,
        status: ReportStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[ModerationReportView], int]:
        rows = await ModerationRepository(db).list_reports(
            status=status, limit=limit, offset=offset
        )
        reports = [
            ModerationReportView(
                id=report.id,
                created_at=report.created_at,
                status=report.status,
                category=report.category,
                note=report.note,
                blocked_partner=report.blocked_partner,
                match_id=report.match_id,
                reporter_session_id=report.reporter_session_id,
                reported_session_id=report.reported_session_id,
                reporter_name=reporter_name,
                reported_name=reported_name,
                evidence=report.evidence,
            )
            for report, reporter_name, reported_name in rows
        ]
        return reports, await ModerationRepository(db).open_count()

    async def resolve(
        self,
        db: AsyncSession,
        report_id: uuid.UUID,
        *,
        action: str,
        note: str | None,
        ban: bool,
        actor: str,
    ) -> ModerationResolvedView:
        repo = ModerationRepository(db)
        report = await repo.get_report_for_update(report_id)
        if report is None:
            raise not_found("That report could not be found.")
        if report.status != ReportStatus.OPEN:
            from app.core.errors import AppError

            raise AppError(
                "REPORT_ALREADY_RESOLVED",
                "That report has already been reviewed.",
                status_code=409,
            )

        status = (
            ReportStatus.REVIEWED if action == "reviewed" else ReportStatus.DISMISSED
        )
        await repo.resolve(report, status=status, actor=actor, note=note)
        await repo.add_action(
            actor=actor,
            action=f"report.{status.value}",
            report_id=report.id,
            subject_session_id=report.reported_session_id,
            note=note,
        )

        banned_session_id: uuid.UUID | None = None
        if ban and report.reported_session_id is not None:
            target = await SessionRepository(db).get_by_id(
                report.reported_session_id
            )
            if target is not None:
                await SessionRepository(db).ban(target, reason="moderation")
                banned_session_id = target.id
                await repo.add_action(
                    actor=actor,
                    action="session.banned",
                    report_id=report.id,
                    subject_session_id=target.id,
                    note=note,
                )

        await db.commit()

        if banned_session_id is not None:
            await self._eject(db, banned_session_id)

        actions = await ModerationRepository(db).actions_for(report.id)
        audit = (
            ModerationActionView(
                id=actions[-1].id,
                created_at=actions[-1].created_at,
                actor=actions[-1].actor,
                action=actions[-1].action,
                report_id=actions[-1].report_id,
                subject_session_id=actions[-1].subject_session_id,
                note=actions[-1].note,
            )
            if actions
            else self._empty_action(report)
        )
        logger.info(
            "moderation report resolved",
            extra={"event": f"report={report.id} action={action} ban={ban}"},
        )
        return ModerationResolvedView(
            report_id=report.id,
            status=status,
            banned_session_id=banned_session_id,
            action=audit,
        )

    async def _eject(self, db: AsyncSession, session_id: uuid.UUID) -> None:
        """End the banned session's room, then close its live socket."""
        try:
            await MatchLifecycle(self._redis).end_active_for_session(
                db, session_id, reason="blocked"
            )
        except Exception:
            logger.exception(
                "could not end banned session's match",
                extra={"event": f"session={session_id}"},
            )
        try:
            await publish(
                self._redis,
                user_channel(session_id),
                "session.banned",
                {"reason": "moderation"},
            )
        except RedisError:
            logger.warning(
                "ban stored but socket notification failed",
                exc_info=True,
                extra={"event": f"session={session_id}"},
            )

    @staticmethod
    def _empty_action(report: Report) -> ModerationActionView:
        return ModerationActionView(
            id=report.id,
            created_at=report.reviewed_at or report.created_at,
            actor=report.reviewed_by or "moderator",
            action="report.reviewed",
            report_id=report.id,
            subject_session_id=report.reported_session_id,
            note=report.resolution_note,
        )

    async def actions(
        self, db: AsyncSession, report_id: uuid.UUID
    ) -> list[ModerationAction]:
        return await ModerationRepository(db).actions_for(report_id)
