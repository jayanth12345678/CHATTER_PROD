"""Saved connections: the mutual next step after a Spark, plus a shared streak.

The rules are deliberately small and symmetric:

- A Spark offers a connection. Nobody is saved automatically.
- Each person keeps it privately. A one-sided keep is invisible to the other.
- Two keeps activate one row between the pair (stored in UUID order).
- A connection opens a normal private room; both people must be online and free.
- A streak counts a UTC day only when both people sent a message that day.
- A report freezes the connection; a block severs it; removing is silent.

Connections belong to anonymous sessions. Signing out ends them, and the copy
must say so. There is no offline inbox in this version.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, rate_limited
from app.core.security import now_utc, sanitize_message
from app.db.redis import get_redis
from app.models.connections import SavedConnection
from app.models.enums import ConnectionStatus, ReportCategory, SessionStatus
from app.models.sessions import AnonymousSession
from app.realtime.channels import publish, user_channel
from app.repositories.connections import ConnectionRepository, ordered_pair
from app.repositories.matches import MatchRepository
from app.repositories.sessions import SessionRepository
from app.repositories.vibes import VibeRepository
from app.schemas import ConnectionView, SparkView
from app.services.matchmaking_service import MatchmakingService
from app.services.presence_service import PresenceService
from app.services.rate_limit import RateLimiter
from app.settings import Settings, get_settings

logger = logging.getLogger("chatter.connections")


@dataclass(frozen=True)
class KeepResult:
    state: str
    connection_id: uuid.UUID | None = None
    message: str | None = None


def advance_streak(
    *,
    streak_days: int,
    last_date: date | None,
    today: date,
) -> tuple[int, date]:
    """A pure, testable day boundary: consecutive days grow, a gap restarts."""
    if last_date == today:
        return streak_days, today
    if last_date == today - timedelta(days=1):
        return streak_days + 1, today
    return 1, today


def visible_streak(
    *, streak_days: int, last_date: date | None, today: date
) -> tuple[int, bool]:
    """Only today or yesterday keeps the number alive; never show guilt copy."""
    if last_date is None:
        return 0, False
    gap = (today - last_date).days
    if gap < 0 or gap > 1:
        return 0, False
    return streak_days, last_date == today


class ConnectionService:
    def __init__(
        self,
        redis: Redis | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._redis = redis or get_redis()
        self._settings = settings or get_settings()
        self._presence = PresenceService(self._redis)

    async def views(
        self, db: AsyncSession, session_id: uuid.UUID
    ) -> list[ConnectionView]:
        """Active connections only. Pending keeps are never shown as links."""
        rows = await ConnectionRepository(db).active_for_session(session_id)
        if not rows:
            return []
        partner_ids = [
            row.session_b_id if row.session_a_id == session_id else row.session_a_id
            for row in rows
        ]
        partners = await SessionRepository(db).get_many(partner_ids)
        try:
            online = await self._presence.online_map(partner_ids)
        except RedisError:
            logger.warning("presence unavailable for connections", exc_info=True)
            online = {}

        now = now_utc()
        today = now.date()
        views: list[ConnectionView] = []
        for row, partner_id in zip(rows, partner_ids, strict=True):
            partner = partners.get(partner_id)
            if not _session_available(partner, now):
                continue
            days, spoke_today = visible_streak(
                streak_days=row.streak_days,
                last_date=row.streak_last_date,
                today=today,
            )
            views.append(
                ConnectionView(
                    id=row.id,
                    partner_name=partner.display_name,
                    created_at=row.activated_at or row.created_at,
                    streak_days=days,
                    streak_today=spoke_today,
                    online=online.get(partner_id, False),
                )
            )
        return views

    async def decorate_spark(
        self, db: AsyncSession, session_id: uuid.UUID, spark: SparkView
    ) -> SparkView | None:
        """Attach only the viewer's own keep state; never the partner's answer."""
        row = await VibeRepository(db).spark_for_match(spark.match_id)
        if row is None:
            return spark
        partner_id = (
            row.session_b_id if row.session_a_id == session_id else row.session_a_id
        )
        partner = await SessionRepository(db).get_by_id(partner_id)
        if not _session_available(partner, now_utc()):
            # A Spark to a session that signed out can never become a connection.
            return None
        if await MatchRepository(db).blocked_between(session_id, partner_id):
            return None
        connection = await ConnectionRepository(db).get_pair(session_id, partner_id)
        if connection is None:
            return spark
        if connection.status in (
            ConnectionStatus.ACTIVE,
            ConnectionStatus.FROZEN,
            ConnectionStatus.REMOVED,
        ):
            # A saved link, a reported link, or a removed link has spent the
            # Spark offer. Only a pending keep can return to the open offer.
            return None
        if not _kept_by(connection, session_id):
            # Never reveal that the other person kept first. The Spark still
            # looks open, and the keep endpoint is keyed by the match, not this id.
            return spark
        return spark.model_copy(
            update={
                "connection_id": connection.id,
                "connection_state": "keeping",
            }
        )

    async def keep(
        self, db: AsyncSession, session: AnonymousSession, match_id: uuid.UUID
    ) -> KeepResult:
        self._assert_enabled()
        spark = await VibeRepository(db).spark_for_match(match_id)
        if spark is None:
            raise AppError(
                "SPARK_NOT_FOUND", "That Spark could not be found.", status_code=404
            )
        if session.id not in (spark.session_a_id, spark.session_b_id):
            raise AppError(
                "FORBIDDEN", "That Spark is not yours.", status_code=403
            )
        now = now_utc()
        if spark.expires_at <= now:
            raise AppError(
                "SPARK_EXPIRED",
                "That Spark has faded. A newer one may still be open.",
                status_code=409,
            )

        partner_id = (
            spark.session_b_id
            if spark.session_a_id == session.id
            else spark.session_a_id
        )
        partner = await SessionRepository(db).get_by_id(partner_id)
        if not _session_available(partner, now):
            raise AppError(
                "CONNECTION_UNAVAILABLE",
                "That Spark is no longer available.",
                status_code=409,
            )
        if await MatchRepository(db).blocked_between(session.id, partner_id):
            raise AppError(
                "CONNECTION_UNAVAILABLE",
                "That Spark is no longer available.",
                status_code=409,
            )

        a_id, b_id = ordered_pair(session.id, partner_id)
        await db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"connection:{a_id}:{b_id}"},
        )
        repo = ConnectionRepository(db)
        row = await repo.get_pair_for_update(session.id, partner_id)

        if row is not None:
            if row.status in (ConnectionStatus.FROZEN, ConnectionStatus.REMOVED):
                raise AppError(
                    "CONNECTION_UNAVAILABLE",
                    "That Spark is no longer available.",
                    status_code=409,
                )
            if row.status == ConnectionStatus.ACTIVE:
                return KeepResult("connected", row.id)
            if _kept_by(row, session.id):
                # Idempotent: a retried keep never creates a second offer.
                return KeepResult("keeping", row.id)
            if await repo.usage_count(session.id, exclude_id=row.id) >= (
                self._settings.connection_limit
            ):
                await db.rollback()
                return KeepResult("open", message=self._full_message())
            _set_kept(row, session.id, now)
            activated = _kept_by(row, partner_id)
            if activated:
                row.status = ConnectionStatus.ACTIVE
                row.activated_at = now
                row.expires_at = None
            await db.commit()
            if activated:
                await self._publish_ready(db, row, session.id, partner_id)
                logger.info(
                    "connection activated",
                    extra={
                        "connection_id": str(row.id),
                        "session_id": str(session.id),
                    },
                )
            return KeepResult("connected" if activated else "keeping", row.id)

        if await repo.usage_count(session.id) >= self._settings.connection_limit:
            await db.rollback()
            return KeepResult("open", message=self._full_message())

        row = await repo.add_pending(
            first=session.id,
            second=partner_id,
            kept_by=session.id,
            kept_at=now,
            expires_at=spark.expires_at,
            source_match_id=match_id,
        )
        await db.commit()
        logger.info(
            "connection kept privately",
            extra={"connection_id": str(row.id), "session_id": str(session.id)},
        )
        return KeepResult("keeping", row.id)

    async def ring(
        self, db: AsyncSession, session: AnonymousSession, connection_id: uuid.UUID
    ) -> uuid.UUID:
        self._assert_enabled()
        limit = await RateLimiter(self._redis).hit(
            bucket="connection-ring",
            identity=str(session.id),
            limit=self._settings.connection_ring_rate_limit,
            window_seconds=self._settings.connection_ring_rate_window_seconds,
        )
        if not limit.allowed:
            raise rate_limited(limit.retry_after_ms)

        repo = ConnectionRepository(db)
        row = await repo.get(connection_id)
        if row is None:
            raise AppError(
                "CONNECTION_NOT_FOUND",
                "That connection could not be found.",
                status_code=404,
            )
        if session.id not in (row.session_a_id, row.session_b_id):
            raise AppError(
                "FORBIDDEN", "That connection is not yours.", status_code=403
            )

        partner_id = (
            row.session_b_id if row.session_a_id == session.id else row.session_a_id
        )
        a_id, b_id = ordered_pair(session.id, partner_id)
        await db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"connection:{a_id}:{b_id}"},
        )
        row = await repo.get(connection_id)
        if row is None or row.status != ConnectionStatus.ACTIVE:
            raise AppError(
                "CONNECTION_UNAVAILABLE",
                "That connection is no longer available.",
                status_code=409,
            )
        if await MatchRepository(db).blocked_between(session.id, partner_id):
            raise AppError(
                "CONNECTION_UNAVAILABLE",
                "That connection is no longer available.",
                status_code=409,
            )
        partner = await SessionRepository(db).get_by_id(partner_id)
        if not _session_available(partner, now_utc()):
            raise AppError(
                "CONNECTION_UNAVAILABLE",
                "That connection is no longer available.",
                status_code=409,
            )

        match = await MatchmakingService(self._settings).create_connection_match(
            db, session, partner, connection_id=row.id
        )
        return match.id

    async def remove(
        self, db: AsyncSession, session: AnonymousSession, connection_id: uuid.UUID
    ) -> None:
        row = await ConnectionRepository(db).get(connection_id)
        if row is None:
            raise AppError(
                "CONNECTION_NOT_FOUND",
                "That connection could not be found.",
                status_code=404,
            )
        if session.id not in (row.session_a_id, row.session_b_id):
            raise AppError(
                "FORBIDDEN", "That connection is not yours.", status_code=403
            )
        partner_id = (
            row.session_b_id if row.session_a_id == session.id else row.session_a_id
        )
        a_id, b_id = ordered_pair(session.id, partner_id)
        await db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"connection:{a_id}:{b_id}"},
        )
        row = await ConnectionRepository(db).get(connection_id)
        if row is None:
            return
        if row.status == ConnectionStatus.REMOVED:
            return
        if row.status == ConnectionStatus.PENDING and not _kept_by(row, session.id):
            # A pending row belongs to whoever kept it. The other person has no
            # way to know it exists and must not be able to delete it.
            raise AppError(
                "CONNECTION_NOT_FOUND",
                "That connection could not be found.",
                status_code=404,
            )
        if await MatchRepository(db).get_active_for_connection(row.id) is not None:
            raise AppError(
                "CHAT_ACTIVE",
                "Finish the chat before removing the connection.",
                status_code=409,
            )
        if row.status in (ConnectionStatus.ACTIVE, ConnectionStatus.FROZEN):
            # The pair already used the Spark. Keep a private tombstone so the
            # same offer cannot silently re-open for either person. The other
            # person is not sent an event or told a reason.
            row.status = ConnectionStatus.REMOVED
        else:
            # A pending keep is only a one-sided offer. Withdrawing it deletes
            # the row so the Spark returns to its open state until it fades.
            await ConnectionRepository(db).remove(row)
        await db.commit()
        # Removal is silent: the other person is not sent an event or a reason.
        logger.info(
            "connection removed",
            extra={"connection_id": str(connection_id), "session_id": str(session.id)},
        )

    async def report(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        connection_id: uuid.UUID,
        *,
        category: ReportCategory,
        note: str | None,
        block: bool,
    ) -> str:
        """Report or block a saved link outside an open room.

        If the pair is currently talking, the report goes through the chat path so
        both people get the normal ending event. Otherwise the link is frozen (or
        severed on block) and the report stores the latest available evidence.
        """
        limit = await RateLimiter(self._redis).hit(
            bucket="report",
            identity=str(session.id),
            limit=self._settings.report_rate_limit,
            window_seconds=self._settings.report_rate_window_seconds,
        )
        if not limit.allowed:
            raise rate_limited(limit.retry_after_ms)

        repo = ConnectionRepository(db)
        row = await repo.get(connection_id)
        if row is None or session.id not in (row.session_a_id, row.session_b_id):
            raise AppError(
                "CONNECTION_NOT_FOUND",
                "That connection could not be found.",
                status_code=404,
            )
        if row.status != ConnectionStatus.ACTIVE:
            raise AppError(
                "CONNECTION_UNAVAILABLE",
                "That connection is no longer available.",
                status_code=409,
            )
        active = await MatchRepository(db).get_active_for_connection(row.id)
        if active is not None:
            from app.services.chat_service import ChatService

            await ChatService(self._redis).report(
                db, session, category=category, note=note, block=block
            )
            return "blocked" if block else "reported"

        partner_id = (
            row.session_b_id if row.session_a_id == session.id else row.session_a_id
        )
        cleaned_note: str | None = None
        if note:
            try:
                cleaned_note = sanitize_message(note)[:500]
            except ValueError:
                cleaned_note = None

        latest = await MatchRepository(db).latest_for_connection(row.id)
        evidence = None
        if latest is not None:
            messages = await MatchRepository(db).history(latest.id, limit=20)
            evidence = {
                "captured_at": now_utc().isoformat(),
                "match_started_at": latest.started_at.isoformat(),
                "reporter_session_id": str(session.id),
                "messages": [
                    {
                        "seq": message.seq,
                        "sender_session_id": str(message.sender_session_id),
                        "body": message.body,
                        "created_at": message.created_at.isoformat(),
                    }
                    for message in messages
                ],
            }
        match_repo = MatchRepository(db)
        await match_repo.add_report(
            match_id=latest.id if latest is not None else None,
            reporter_session_id=session.id,
            reported_session_id=partner_id,
            category=category.value,
            note=cleaned_note,
            blocked_partner=block,
            evidence=evidence,
        )
        if block:
            await match_repo.add_block(
                blocker_session_id=session.id, blocked_session_id=partner_id
            )
            await self.sever_between(db, session.id, partner_id)
        else:
            await self.freeze_between(db, session.id, partner_id)
        await db.commit()
        logger.info(
            "connection reported from lobby",
            extra={
                "connection_id": str(connection_id),
                "session_id": str(session.id),
            },
        )
        return "blocked" if block else "reported"

    async def record_message(
        self,
        db: AsyncSession,
        connection_id: uuid.UUID,
        sender_session_id: uuid.UUID,
        *,
        at: datetime,
    ) -> bool:
        """Update both day markers inside the message transaction.

        A day counts only when both people spoke. The row lock serializes the two
        message writes, so simultaneous first messages cannot double-count.
        """
        row = await ConnectionRepository(db).get_for_update(connection_id)
        if row is None or row.status != ConnectionStatus.ACTIVE:
            return False
        if sender_session_id == row.session_a_id:
            row.a_spoke_on = at.date()
        elif sender_session_id == row.session_b_id:
            row.b_spoke_on = at.date()
        else:
            return False

        today = at.date()
        changed = False
        if (
            row.a_spoke_on == today
            and row.b_spoke_on == today
            and row.streak_last_date != today
        ):
            row.streak_days, row.streak_last_date = advance_streak(
                streak_days=row.streak_days,
                last_date=row.streak_last_date,
                today=today,
            )
            changed = True
        await db.flush()
        return changed

    async def freeze_between(
        self, db: AsyncSession, first: uuid.UUID, second: uuid.UUID
    ) -> None:
        """A report freezes the link; the caller owns the transaction."""
        await ConnectionRepository(db).freeze_pair(first, second)

    async def sever_between(
        self, db: AsyncSession, first: uuid.UUID, second: uuid.UUID
    ) -> None:
        """A block severs the link; the caller owns the transaction."""
        await ConnectionRepository(db).delete_pair(first, second)

    async def _publish_ready(
        self,
        db: AsyncSession,
        row: SavedConnection,
        first_id: uuid.UUID,
        second_id: uuid.UUID,
    ) -> None:
        sessions = await SessionRepository(db).get_many([first_id, second_id])
        first = sessions.get(first_id)
        second = sessions.get(second_id)
        if first is None or second is None:
            return
        for viewer, partner in ((first, second), (second, first)):
            try:
                await publish(
                    self._redis,
                    user_channel(viewer.id),
                    "connection.ready",
                    {
                        "connection_id": row.id,
                        "match_id": row.source_match_id,
                        "partner": {"display_name": partner.display_name},
                    },
                )
            except RedisError:
                logger.warning(
                    "connection stored but notification failed",
                    exc_info=True,
                    extra={"connection_id": str(row.id)},
                )

    def _full_message(self) -> str:
        return (
            f"Your connections are full ({self._settings.connection_limit}). "
            "Remove one before keeping another."
        )

    def _assert_enabled(self) -> None:
        if not self._settings.feature_connections_enabled:
            raise AppError(
                "FEATURE_DISABLED",
                "Connections are paused for a moment. Try again shortly.",
                status_code=503,
                retryable=True,
            )


def _session_available(session: AnonymousSession | None, now: datetime) -> bool:
    return (
        session is not None
        and session.status == SessionStatus.ACTIVE
        and session.expires_at > now
    )


def _kept_by(row: SavedConnection, session_id: uuid.UUID) -> bool:
    if row.session_a_id == session_id:
        return row.a_kept_at is not None
    if row.session_b_id == session_id:
        return row.b_kept_at is not None
    return False


def _set_kept(
    row: SavedConnection, session_id: uuid.UUID, kept_at: datetime
) -> None:
    if row.session_a_id == session_id:
        row.a_kept_at = kept_at
    elif row.session_b_id == session_id:
        row.b_kept_at = kept_at
