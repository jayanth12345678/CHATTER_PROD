"""Post-chat notes, positive stamps, and the mutual-only Spark.

Why this is a service rather than rules inside the WebSocket handler:
the eligibility gate is the difference between a useful signal and a retaliation
tool. It is enforced on the server, with one pure function that can be unit
tested for every boundary. The handler only parses, delegates, and replies.

The core promise is asymmetric on purpose: a one-sided "would talk again" is
stored but produces no event, no notification, and no reveal. Only two yes
answers create a Spark. Tags are private to the writer's own confirmation; the
recipient sees only an aggregate on their own session.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import now_utc
from app.db.redis import get_redis
from app.models.chat import Match
from app.models.enums import MatchStatus, VibeStamp, VibeVerdict
from app.models.sessions import AnonymousSession
from app.models.vibes import Spark
from app.realtime.channels import publish, user_channel
from app.repositories.matches import MatchRepository
from app.repositories.sessions import SessionRepository
from app.repositories.vibes import VibeRepository
from app.schemas import SparkView, StampView, VibeRatePayload
from app.services.stamp_taxonomy import STAMP_LABELS
from app.settings import Settings, get_settings

logger = logging.getLogger("chatter.ratings")

REASON_MESSAGES: dict[str, str] = {
    "already_rated": "You already sent a note for this chat.",
    "still_active": "You can leave a note after the chat ends.",
    "too_short": "Chats need at least 3 minutes before you can leave a note.",
    "too_few_messages": "You both need to send at least 5 messages first.",
    "reported": "Notes are off after a report.",
    "blocked": "Notes are off after a block.",
    "new_session": "Chat a little more before leaving notes.",
    "daily_limit": "You've sent a lot of notes today. Try again tomorrow.",
    "connection_chat": "You're already connected — no note is needed here.",
}


@dataclass(frozen=True)
class RatingEligibility:
    eligible: bool
    reason: str | None = None

    def as_error(self) -> AppError:
        reason = self.reason or "too_short"
        if reason == "daily_limit":
            return AppError(
                "RATE_LIMITED",
                REASON_MESSAGES[reason],
                status_code=429,
                retryable=True,
                details={"reason": reason},
            )
        return AppError(
            "RATING_NOT_ELIGIBLE",
            REASON_MESSAGES.get(reason, "This chat cannot be rated."),
            status_code=409,
            details={"reason": reason},
        )


@dataclass
class RatedNote:
    """The sender's own note after a successful or repeated submission."""

    match_id: uuid.UUID
    verdict: VibeVerdict
    tags: list[str]
    already_rated: bool
    spark: Spark | None
    partner_name: str | None = None


def evaluate_eligibility(
    *,
    match_status: MatchStatus | str,
    duration_seconds: float,
    message_counts: dict[uuid.UUID, int],
    participants: tuple[uuid.UUID, uuid.UUID],
    has_report: bool,
    has_block: bool,
    already_rated: bool,
    session_age_seconds: float,
    completed_matches: int,
    daily_ratings: int,
    min_seconds: int,
    min_messages: int,
    min_session_age_seconds: int,
    min_completed_matches: int,
    daily_limit: int,
    is_connection: bool = False,
) -> RatingEligibility:
    """Pure eligibility gate. Order is part of the UX and the tests."""
    if already_rated:
        return RatingEligibility(False, "already_rated")

    if is_connection:
        # The Spark offer has already been answered by keeping the connection.
        # Asking "would you talk again" here would be noise, not a signal.
        return RatingEligibility(False, "connection_chat")

    status_value = (
        match_status.value if isinstance(match_status, MatchStatus) else match_status
    )
    if status_value != MatchStatus.ENDED.value:
        return RatingEligibility(False, "still_active")

    if duration_seconds < min_seconds:
        return RatingEligibility(False, "too_short")

    first, second = participants
    if min(
        message_counts.get(first, 0), message_counts.get(second, 0)
    ) < min_messages:
        return RatingEligibility(False, "too_few_messages")

    if has_report:
        return RatingEligibility(False, "reported")
    if has_block:
        return RatingEligibility(False, "blocked")

    if (
        session_age_seconds < min_session_age_seconds
        and completed_matches < min_completed_matches
    ):
        return RatingEligibility(False, "new_session")

    if daily_ratings >= daily_limit:
        return RatingEligibility(False, "daily_limit")

    return RatingEligibility(True)


def stamp_weight(
    *, age_days: float, half_life_days: int
) -> float:
    """A 90-day half-life: older kindness matters, but less."""
    if half_life_days <= 0:
        return 1.0
    return 0.5 ** (max(0.0, age_days) / half_life_days)


@dataclass
class _StampAggregate:
    count: int = 0
    weight: float = 0.0
    latest: datetime | None = None


def rank_stamps(
    rows: list[tuple[str, datetime]],
    *,
    now: datetime,
    half_life_days: int,
    limit: int = 3,
) -> list[StampView]:
    """Aggregate by tag, order by decayed weight, and cap the visible shelf."""
    grouped: dict[str, _StampAggregate] = {}
    for tag, created_at in rows:
        if tag not in STAMP_LABELS:
            continue
        age_days = max(0.0, (now - created_at).total_seconds() / 86_400)
        weight = stamp_weight(age_days=age_days, half_life_days=half_life_days)
        entry = grouped.setdefault(tag, _StampAggregate())
        entry.count += 1
        entry.weight += weight
        if entry.latest is None or created_at > entry.latest:
            entry.latest = created_at

    ordered = sorted(
        grouped.items(),
        key=lambda item: (
            -item[1].weight,
            -(item[1].latest or now).timestamp(),
            STAMP_LABELS[item[0]],
        ),
    )
    return [
        StampView(
            tag=VibeStamp(tag),
            label=STAMP_LABELS[tag],
            count=entry.count,
        )
        for tag, entry in ordered[:limit]
    ]


class RatingService:
    def __init__(
        self,
        redis: Redis | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._redis = redis or get_redis()
        self._settings = settings or get_settings()

    async def eligibility_for_match(
        self,
        db: AsyncSession,
        match_id: uuid.UUID,
        session_id: uuid.UUID,
    ) -> RatingEligibility:
        """Public entry point for a socket that only knows the match id."""
        match = await MatchRepository(db).get(match_id)
        if match is None:
            return RatingEligibility(False, "no_match")
        return await self.eligibility(db, match, session_id)

    async def eligibility(
        self,
        db: AsyncSession,
        match: Match,
        session_id: uuid.UUID,
    ) -> RatingEligibility:
        """Facts in, one decision out. Also used to shape `chat.ended`."""
        if session_id not in (match.session_a_id, match.session_b_id):
            return RatingEligibility(False, "not_participant")

        repo = VibeRepository(db)
        now = now_utc()
        counts = await repo.message_counts(match.id)
        already = await repo.rating_for(match.id, session_id)
        session = await SessionRepository(db).get_by_id(session_id)
        if session is None:
            return RatingEligibility(False, "not_participant")

        age_seconds = max(0.0, (now - session.created_at).total_seconds())
        completed = (
            await repo.completed_match_count(session_id)
            if age_seconds < self._settings.vibe_rating_min_session_age_seconds
            else self._settings.vibe_rating_min_completed_matches
        )
        start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)

        return evaluate_eligibility(
            match_status=match.status,
            duration_seconds=max(
                0.0,
                ((match.ended_at or now) - match.started_at).total_seconds(),
            ),
            message_counts=counts,
            participants=(match.session_a_id, match.session_b_id),
            has_report=await repo.match_has_report(match.id),
            has_block=await MatchRepository(db).blocked_between(
                match.session_a_id, match.session_b_id
            ),
            already_rated=already is not None,
            session_age_seconds=age_seconds,
            completed_matches=completed,
            daily_ratings=await repo.rating_count_since(session_id, start_of_day),
            min_seconds=self._settings.vibe_rating_min_seconds,
            min_messages=self._settings.vibe_rating_min_messages,
            min_session_age_seconds=self._settings.vibe_rating_min_session_age_seconds,
            min_completed_matches=self._settings.vibe_rating_min_completed_matches,
            daily_limit=self._settings.vibe_rating_daily_limit,
            is_connection=match.connection_id is not None,
        )

    async def rate(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        payload: VibeRatePayload,
    ) -> RatedNote:
        repo = VibeRepository(db)
        match = await MatchRepository(db).get(payload.match_id)
        if match is None:
            raise AppError(
                "NO_MATCH",
                "That chat could not be found.",
                status_code=404,
            )
        if session.id not in (match.session_a_id, match.session_b_id):
            raise AppError(
                "FORBIDDEN",
                "You were not part of that chat.",
                status_code=403,
            )

        partner_id = (
            match.session_b_id
            if match.session_a_id == session.id
            else match.session_a_id
        )
        partner = await SessionRepository(db).get_by_id(partner_id)
        partner_name = partner.display_name if partner else None

        existing = await repo.rating_for(match.id, session.id)
        if existing is not None:
            # A retried frame must never create a second note or a second Spark.
            spark = await self._active_spark(db, match.id)
            if spark is None and existing.verdict is VibeVerdict.WOULD:
                spark, created = await self._ensure_spark(db, match, session.id)
                if spark is not None and created:
                    await self._publish_spark(db, match, spark)
            return RatedNote(
                match_id=match.id,
                verdict=existing.verdict,
                tags=await repo.tags_for(existing.id),
                already_rated=True,
                spark=spark,
                partner_name=partner_name,
            )

        eligibility = await self.eligibility(db, match, session.id)
        if not eligibility.eligible:
            raise eligibility.as_error()
        try:
            rating = await repo.add_rating(
                match_id=match.id,
                rater_session_id=session.id,
                ratee_session_id=partner_id,
                verdict=payload.verdict,
                tags=[tag.value for tag in payload.tags],
            )
            await db.commit()
        except IntegrityError:
            # Two frames for the same match: keep the first, return it as a retry.
            await db.rollback()
            existing = await repo.rating_for(match.id, session.id)
            if existing is None:
                raise
            return RatedNote(
                match_id=match.id,
                verdict=existing.verdict,
                tags=await repo.tags_for(existing.id),
                already_rated=True,
                spark=await self._active_spark(db, match.id),
                partner_name=partner_name,
            )

        spark: Spark | None = None
        if payload.verdict is VibeVerdict.WOULD:
            # Reconcile after commit. If both people submit within milliseconds,
            # the later writer is guaranteed to see the other's committed note.
            spark, created = await self._ensure_spark(db, match, session.id)
            if spark is not None and created:
                await self._publish_spark(db, match, spark)

        logger.info(
            "vibe note stored",
            extra={
                "match_id": str(match.id),
                "session_id": str(session.id),
                "verdict": payload.verdict.value,
                "spark": spark is not None,
            },
        )
        return RatedNote(
            match_id=match.id,
            verdict=rating.verdict,
            tags=await repo.tags_for(rating.id),
            already_rated=False,
            spark=spark,
            partner_name=partner_name,
        )

    async def _ensure_spark(
        self,
        db: AsyncSession,
        match: Match,
        session_id: uuid.UUID,
    ) -> tuple[Spark | None, bool]:
        """Create the Spark if the counterpart's committed note is also `would`."""
        partner_id = (
            match.session_b_id
            if match.session_a_id == session_id
            else match.session_a_id
        )
        other = await VibeRepository(db).rating_for(match.id, partner_id)
        if other is None or other.verdict is not VibeVerdict.WOULD:
            return None, False
        spark, created = await VibeRepository(db).add_spark(
            match_id=match.id,
            session_a_id=match.session_a_id,
            session_b_id=match.session_b_id,
            expires_at=now_utc() + timedelta(days=self._settings.spark_ttl_days),
        )
        await db.commit()
        return spark, created

    async def stamps(
        self, db: AsyncSession, session_id: uuid.UUID
    ) -> tuple[list[StampView], int]:
        now = now_utc()
        since = now - timedelta(days=self._settings.vibe_stamp_window_days)
        rows = await VibeRepository(db).stamp_rows(session_id, since=since)
        return (
            rank_stamps(
                rows,
                now=now,
                half_life_days=self._settings.vibe_stamp_half_life_days,
                limit=3,
            ),
            len(rows),
        )

    async def spark(
        self, db: AsyncSession, session_id: uuid.UUID
    ) -> SparkView | None:
        spark = await VibeRepository(db).active_spark_for_session(session_id)
        if spark is None:
            return None
        partner_id = (
            spark.session_b_id
            if spark.session_a_id == session_id
            else spark.session_a_id
        )
        partner = await SessionRepository(db).get_by_id(partner_id)
        if partner is None:
            return None
        return SparkView(
            match_id=spark.match_id,
            partner_name=partner.display_name,
            created_at=spark.created_at,
            expires_at=spark.expires_at,
        )

    async def _active_spark(
        self, db: AsyncSession, match_id: uuid.UUID
    ) -> Spark | None:
        spark = await VibeRepository(db).spark_for_match(match_id)
        if spark is None or spark.expires_at <= now_utc():
            return None
        return spark

    async def _publish_spark(
        self, db: AsyncSession, match: Match, spark: Spark
    ) -> None:
        sessions = await SessionRepository(db).get_many(
            [match.session_a_id, match.session_b_id]
        )
        first = sessions.get(match.session_a_id)
        second = sessions.get(match.session_b_id)
        if first is None or second is None:
            return
        for viewer, partner in ((first, second), (second, first)):
            try:
                await publish(
                    self._redis,
                    user_channel(viewer.id),
                    "spark.created",
                    {
                        "match_id": spark.match_id,
                        "partner": {"display_name": partner.display_name},
                        "expires_at": spark.expires_at,
                    },
                )
            except RedisError:
                logger.warning(
                    "spark stored but notification failed",
                    exc_info=True,
                    extra={"match_id": str(match.id)},
                )
