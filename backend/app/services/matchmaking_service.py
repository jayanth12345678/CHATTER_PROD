"""Redis-backed FIFO matchmaking with database truth and cross-instance events."""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, rate_limited, service_unavailable
from app.core.security import now_utc
from app.db.redis import get_redis
from app.models.chat import Match, Message
from app.models.sessions import AnonymousSession
from app.realtime.channels import publish, user_channel
from app.repositories.matches import MatchRepository
from app.repositories.sessions import SessionRepository
from app.schemas import PublicStats, VibeView
from app.services.compatibility_service import Compatibility, score_pair
from app.services.legal_service import LegalService
from app.services.match_lifecycle import MatchLifecycle
from app.services.preference_service import PreferenceService
from app.services.presence_service import QUEUE_KEY, PresenceService
from app.services.rate_limit import RateLimiter
from app.services.vibe_service import VibeService
from app.settings import Settings, get_settings

logger = logging.getLogger("chatter.matchmaking")

_POP_OR_JOIN = """
local partner = redis.call('ZPOPMIN', KEYS[1])
if #partner == 0 then
  redis.call('ZADD', KEYS[1], ARGV[1], ARGV[2])
  return {}
end
if partner[1] == ARGV[2] then
  redis.call('ZADD', KEYS[1], ARGV[1], ARGV[2])
  return {}
end
return partner
"""

_RELEASE_LOCK = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
  return redis.call('DEL', KEYS[1])
end
return 0
"""

QUEUE_MAX_AGE_MS = 20 * 60 * 1000
# A joiner scans a short window of the queue, not all of it: enough to prefer a
# compatible partner without turning a cheap FIFO into an expensive global sort.
MATCH_SCAN_LIMIT = 12


@dataclass
class QueueJoinResult:
    queued: bool
    match_id: uuid.UUID | None = None
    resumed: bool = False


@dataclass
class QueueStatus:
    position: int
    queued_at: datetime


@dataclass
class WaitingCandidate:
    """A popped queue member that passed every hard safety filter."""

    session: AnonymousSession
    queue_score: float
    compatibility: Compatibility


@dataclass
class MatchSnapshot:
    match: Match
    partner: AnonymousSession
    partner_online: bool
    partner_vibe: VibeView
    messages: list[Message]
    viewer_session_id: uuid.UUID

    def partner_payload(self) -> dict:
        return {
            "display_name": self.partner.display_name,
            "online": self.partner_online,
            "vibe": self.partner_vibe.model_dump(),
        }

    def payload(self) -> dict:
        return {
            "match_id": self.match.id,
            "started_at": self.match.started_at,
            "partner": self.partner_payload(),
            "context": self.context_payload(),
            "messages": [
                {
                    "message_id": message.seq,
                    "seq": message.seq,
                    "client_msg_id": message.client_msg_id,
                    "sender": (
                        "you"
                        if message.sender_session_id == self.viewer_session_id
                        else "stranger"
                    ),
                    "body": message.body,
                    "ts": message.created_at,
                }
                for message in self.messages
            ],
        }

    def context_payload(self) -> dict | None:
        """One human sentence plus the optional connection marker."""
        if not self.match.match_summary and self.match.connection_id is None:
            return None
        context: dict = {}
        if self.match.match_summary:
            context["summary"] = self.match.match_summary
        if self.match.connection_id is not None:
            context["connection"] = True
        return context


class MatchmakingService:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._redis: Redis = get_redis()
        self._presence = PresenceService(self._redis)
        self._lifecycle = MatchLifecycle(self._redis)

    async def join_queue(
        self, db: AsyncSession, session: AnonymousSession
    ) -> QueueJoinResult:
        await LegalService().assert_consent_current(db, session.id)

        active = await MatchRepository(db).get_active_for(session.id)
        if active is not None:
            return QueueJoinResult(queued=False, match_id=active.id, resumed=True)

        limiter = RateLimiter(self._redis)
        limit = await limiter.hit(
            bucket="queue-join",
            identity=str(session.id),
            limit=self._settings.queue_join_rate_limit,
            window_seconds=self._settings.queue_join_rate_window_seconds,
        )
        if not limit.allowed:
            raise rate_limited(limit.retry_after_ms)

        lock_key = f"chatter:queue:lock:{session.id}"
        lock_value = uuid.uuid4().hex
        acquired = await self._redis.set(lock_key, lock_value, nx=True, ex=10)
        if not acquired:
            raise rate_limited(1000)

        try:
            return await self._join_locked(db, session)
        finally:
            try:
                await self._redis.eval(_RELEASE_LOCK, 1, lock_key, lock_value)
            except RedisError:
                logger.warning("queue lock release failed", exc_info=True)

    async def _join_locked(
        self, db: AsyncSession, session: AnonymousSession
    ) -> QueueJoinResult:
        now_ms = int(time.time() * 1000)
        try:
            await self._redis.zremrangebyscore(
                QUEUE_KEY, "-inf", now_ms - QUEUE_MAX_AGE_MS
            )
            existing_score = await self._redis.zscore(QUEUE_KEY, str(session.id))
        except RedisError as exc:
            raise service_unavailable("Matching is briefly unavailable.") from exc

        # A retry or reconnect must keep the original wait position. Only a
        # genuinely new queue entry gets a fresh score.
        join_score = (
            int(float(existing_score))
            if existing_score is not None
            else PreferenceService().queue_score(
                now_ms=now_ms,
                safe_lane=bool(session.safe_lane),
                priority_seconds=self._settings.safe_lane_priority_seconds,
            )
        )

        candidates = await self._pop_candidates(db, session, now_ms, join_score)
        # Highest compatibility first; an equal score keeps the longest waiter.
        candidates.sort(
            key=lambda candidate: (
                -candidate.compatibility.score,
                candidate.queue_score,
            )
        )

        for candidate in candidates:
            match = await self._create_match(db, session, candidate)
            if match is not None:
                await self._requeue(
                    [other for other in candidates if other is not candidate]
                )
                return QueueJoinResult(queued=False, match_id=match.id)

        # Nobody in this shortlist could be claimed. Put them back exactly where
        # they were and keep this session queued; a later join can try again.
        await self._requeue(candidates)

        match_id = await self._match_pointer(session.id)
        if match_id is not None:
            match = await MatchRepository(db).get(match_id)
            if match is not None and match.status.value == "active":
                return QueueJoinResult(queued=False, match_id=match.id, resumed=True)
            await self._redis.delete(self._presence.match_key(session.id))

        await self._redis.zadd(QUEUE_KEY, {str(session.id): join_score})
        return QueueJoinResult(queued=True)

    async def _pop_candidates(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        now_ms: int,
        join_score: int,
    ) -> list[WaitingCandidate]:
        """Pop and score a short FIFO window. Hard safety filters run first."""
        repo = SessionRepository(db)
        viewer_interests = await repo.interests_for(session.id)
        candidates: list[WaitingCandidate] = []
        # People who fail only a *soft* filter (preference or Safe Lane) are not
        # removed from the queue; they keep their original wait position.
        deferred: list[tuple[uuid.UUID, float]] = []

        for _ in range(MATCH_SCAN_LIMIT):
            try:
                popped = await self._redis.eval(
                    _POP_OR_JOIN, 1, QUEUE_KEY, join_score, str(session.id)
                )
            except RedisError as exc:
                raise service_unavailable("Matching is briefly unavailable.") from exc

            if not popped:
                break

            try:
                partner_id = uuid.UUID(str(popped[0]))
                partner_score = float(popped[1])
            except (ValueError, IndexError):
                continue

            partner = await repo.get_by_id(partner_id)
            if not await self._candidate_ok(db, session, partner):
                continue

            if not await self._preference_ok(
                db, session, partner, now_ms=now_ms, partner_score=partner_score
            ):
                deferred.append((partner.id, partner_score))
                continue

            compatibility = score_pair(
                viewer_interests=viewer_interests,
                viewer_intent=session.intent,
                viewer_mood=session.mood,
                partner_interests=await repo.interests_for(partner.id),
                partner_intent=partner.intent,
                partner_mood=partner.mood,
                waited_ms=self._actual_wait_ms(partner, partner_score, now_ms),
            )
            candidates.append(
                WaitingCandidate(
                    session=partner,
                    queue_score=partner_score,
                    compatibility=compatibility,
                )
            )

        await self._requeue_pair_scores(deferred)
        return candidates

    def _actual_wait_ms(
        self,
        session: AnonymousSession,
        queue_score: float,
        now_ms: int,
    ) -> float:
        """Undo the Safe Lane head start so fallback waits on real time.

        Queue scores store ``join_ms - priority``. Without this correction a
        Safe Lane user would look like they had already waited a minute and
        would widen their own preference instantly.
        """
        head_start = (
            self._settings.safe_lane_priority_seconds * 1000 if session.safe_lane else 0
        )
        return max(0.0, now_ms - queue_score - head_start)

    async def _requeue(self, candidates: list[WaitingCandidate]) -> None:
        if not candidates:
            return
        await self._requeue_pair_scores(
            [(candidate.session.id, candidate.queue_score) for candidate in candidates]
        )

    async def _requeue_pair_scores(self, rows: list[tuple[uuid.UUID, float]]) -> None:
        if not rows:
            return
        try:
            await self._redis.zadd(
                QUEUE_KEY,
                {str(session_id): score for session_id, score in rows},
            )
        except RedisError:
            logger.warning("could not requeue compatibility candidates", exc_info=True)

    async def _candidate_ok(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        partner: AnonymousSession | None,
    ) -> bool:
        """Hard safety checks: nobody can bypass these with preferences."""
        if partner is None:
            return False
        if partner.status.value != "active":
            return False
        if partner.expires_at <= now_utc():
            return False
        try:
            if not await self._presence.is_online(partner.id):
                return False
        except RedisError:
            logger.warning("presence check failed while matching", exc_info=True)
            return False

        repo = MatchRepository(db)
        if await repo.blocked_between(session.id, partner.id):
            return False
        active = await repo.get_active_for(partner.id)
        return active is None

    async def _preference_ok(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        partner: AnonymousSession,
        *,
        now_ms: int,
        partner_score: float,
    ) -> bool:
        preferences = PreferenceService()
        # The joiner has just (re)entered at now; only the waiting partner can
        # have earned a fallback window. The partner's own filter still applies.
        partner_fallback = preferences.fallback_active(
            open_to_fallback=partner.open_to_fallback,
            waited_ms=self._actual_wait_ms(partner, partner_score, now_ms),
            threshold_seconds=self._settings.preference_fallback_seconds,
        )
        if not preferences.mutual_match(
            viewer_gender=session.gender,
            viewer_looking_for=preferences.parse_looking_for(session.looking_for),
            viewer_fallback_active=False,
            partner_gender=partner.gender,
            partner_looking_for=preferences.parse_looking_for(partner.looking_for),
            partner_fallback_active=partner_fallback,
        ):
            return False

        # Safe Lane must hold no matter which side triggered the scan.
        if not await self._safe_lane_ok(db, guarded=session, candidate=partner):
            return False
        return await self._safe_lane_ok(db, guarded=partner, candidate=session)

    async def _safe_lane_ok(
        self,
        db: AsyncSession,
        *,
        guarded: AnonymousSession,
        candidate: AnonymousSession,
    ) -> bool:
        """A Safe Lane participant is never paired with a flagged candidate."""
        if not guarded.safe_lane:
            return True
        repo = MatchRepository(db)
        now = now_utc()
        if await repo.count_open_reports_against(
            candidate.id,
            since=now - timedelta(days=self._settings.safe_lane_report_window_days),
        ):
            return False
        blocked = await repo.count_safe_lane_blocks_against(
            candidate.id,
            since=now - timedelta(days=self._settings.safe_lane_block_window_days),
        )
        return blocked < self._settings.safe_lane_block_threshold

    async def _create_match(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        candidate: WaitingCandidate,
    ) -> Match | None:
        partner = candidate.session
        repo = MatchRepository(db)
        # Advisory locks make "no active match" + create atomic across API instances.
        for session_id in sorted([str(session.id), str(partner.id)]):
            await db.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:sid))"),
                {"sid": session_id},
            )

        if await repo.get_active_for(session.id) or await repo.get_active_for(
            partner.id
        ):
            await db.rollback()
            return None

        match = await repo.create(
            session.id,
            partner.id,
            compatibility_score=candidate.compatibility.score,
            match_summary=candidate.compatibility.summary,
        )
        await db.commit()

        try:
            await self._register_match(match, session, partner)
        except RedisError:
            logger.exception("match created but Redis registration failed")
            await self._lifecycle.end(db, match, by_session_id=None, reason="timeout")
            raise service_unavailable("Matching is briefly unavailable.") from None

        logger.info(
            "match created",
            extra={"match_id": str(match.id), "session_id": str(session.id)},
        )
        return match

    async def _register_match(
        self,
        match: Match,
        initiator: AnonymousSession,
        partner: AnonymousSession,
        *,
        notify_session_ids: tuple[uuid.UUID, ...] | None = None,
    ) -> None:
        pipe = self._redis.pipeline()
        pipe.set(
            self._presence.match_key(initiator.id), str(match.id), ex=7 * 24 * 3600
        )
        pipe.set(self._presence.match_key(partner.id), str(match.id), ex=7 * 24 * 3600)
        pipe.zrem(QUEUE_KEY, str(initiator.id), str(partner.id))
        await pipe.execute()

        # Queue matching notifies only the partner because the initiator receives
        # the snapshot directly. A connection room is opened over HTTP, so both
        # sockets need the pointer.
        for session_id in notify_session_ids or (partner.id,):
            await publish(
                self._redis,
                user_channel(session_id),
                "match.found",
                {
                    "match_id": match.id,
                    "started_at": match.started_at,
                },
            )

    async def create_connection_match(
        self,
        db: AsyncSession,
        initiator: AnonymousSession,
        partner: AnonymousSession,
        *,
        connection_id: uuid.UUID,
    ) -> Match:
        """Open a private room for two saved connections, without the queue.

        The same per-session advisory locks as queue matching make "no active
        chat" and creation atomic. Both people must still be online: a room with
        nobody in it would just time out. Connection rooms are normal matches for
        safety, reporting and retention; only the streak lives on the connection.
        """
        repo = MatchRepository(db)
        for session_id in sorted([str(initiator.id), str(partner.id)]):
            await db.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:sid))"),
                {"sid": session_id},
            )

        if await repo.get_active_for(initiator.id) is not None:
            await db.rollback()
            raise AppError(
                "ALREADY_MATCHED",
                "You are already in a chat.",
                status_code=409,
            )
        if await repo.get_active_for(partner.id) is not None:
            await db.rollback()
            raise AppError(
                "PARTNER_BUSY",
                "They're in another chat right now. Try again soon.",
                status_code=409,
                retryable=True,
            )
        if await repo.blocked_between(initiator.id, partner.id):
            await db.rollback()
            raise AppError(
                "CONNECTION_UNAVAILABLE",
                "That connection is no longer available.",
                status_code=409,
            )

        try:
            initiator_online = await self._presence.is_online(initiator.id)
            partner_online = await self._presence.is_online(partner.id)
        except RedisError:
            initiator_online = partner_online = False
        if not initiator_online:
            await db.rollback()
            raise AppError(
                "SOCKET_REQUIRED",
                "Reconnect before saying hi.",
                status_code=409,
                retryable=True,
            )
        if not partner_online:
            await db.rollback()
            raise AppError(
                "PARTNER_AWAY",
                "They're away right now. Try again when they're around.",
                status_code=409,
                retryable=True,
            )

        match = await repo.create(
            initiator.id,
            partner.id,
            connection_id=connection_id,
            match_summary="A connection you both chose to keep.",
        )
        await db.commit()

        try:
            await self._register_match(
                match,
                initiator,
                partner,
                notify_session_ids=(initiator.id, partner.id),
            )
        except RedisError:
            logger.exception("connection match created but Redis registration failed")
            await self._lifecycle.end(db, match, by_session_id=None, reason="timeout")
            raise service_unavailable("Matching is briefly unavailable.") from None

        logger.info(
            "connection chat opened",
            extra={
                "match_id": str(match.id),
                "connection_id": str(connection_id),
                "session_id": str(initiator.id),
            },
        )
        return match

    async def _match_pointer(self, session_id: uuid.UUID) -> uuid.UUID | None:
        raw = await self._redis.get(self._presence.match_key(session_id))
        if not raw:
            return None
        try:
            return uuid.UUID(raw)
        except ValueError:
            return None

    async def leave_queue(self, session: AnonymousSession) -> bool:
        removed = await self._redis.zrem(QUEUE_KEY, str(session.id))
        if int(removed) == 0:
            raise AppError("NOT_IN_QUEUE", "You are not in the queue.", status_code=409)
        return True

    async def queue_position(self, session_id: uuid.UUID) -> int:
        rank = await self._redis.zrank(QUEUE_KEY, str(session_id))
        return int(rank) + 1 if rank is not None else 0

    async def queue_status(self, session_id: uuid.UUID) -> QueueStatus | None:
        """Return the live queue view for a reconnecting browser, if still waiting."""
        score = await self._redis.zscore(QUEUE_KEY, str(session_id))
        if score is None:
            return None
        position = await self.queue_position(session_id)
        if position == 0:
            return None
        # Safe Lane stores an earlier score to grant priority, so this display
        # timestamp can be slightly before the real join time.
        queued_at = datetime.fromtimestamp(float(score) / 1000, tz=timezone.utc)
        return QueueStatus(position=position, queued_at=queued_at)

    async def dequeue(self, session_id: uuid.UUID) -> None:
        try:
            await self._redis.zrem(QUEUE_KEY, str(session_id))
        except RedisError:
            logger.warning("could not remove session from queue", exc_info=True)

    async def snapshot(
        self,
        db: AsyncSession,
        session_id: uuid.UUID,
        *,
        history_limit: int = 50,
    ) -> MatchSnapshot | None:
        repo = MatchRepository(db)
        match = await repo.get_active_for(session_id)
        if match is None:
            return None
        sessions = SessionRepository(db)
        partner = await sessions.partner_for(match, session_id)
        if partner is None:
            return None
        try:
            online = await self._presence.is_online(partner.id)
        except RedisError:
            online = False
        messages = await repo.history(match.id, limit=history_limit)
        vibe = VibeService().view(
            intent=partner.intent,
            mood=partner.mood,
            interests=await sessions.interests_for(partner.id),
        )
        return MatchSnapshot(
            match=match,
            partner=partner,
            partner_online=online,
            partner_vibe=vibe,
            messages=messages,
            viewer_session_id=session_id,
        )

    async def public_stats(self, db: AsyncSession) -> PublicStats:
        start_of_day = now_utc().replace(hour=0, minute=0, second=0, microsecond=0)
        return PublicStats(
            online_count=await self._presence.online_count_safe(),
            queued_count=await self._presence.queue_count_safe(),
            matches_today=await MatchRepository(db).count_since(start_of_day),
            server_time=now_utc(),
        )

    async def purge_stale(self) -> tuple[int, int]:
        """Remove presence entries whose TTL passed and queue entries nobody refreshed."""
        now = now_utc()
        now_ms = int(now.timestamp() * 1000)
        presence_removed = int(
            await self._redis.zremrangebyscore(
                "chatter:presence:online", "-inf", now.timestamp()
            )
        )
        queue_removed = int(
            await self._redis.zremrangebyscore(
                QUEUE_KEY, "-inf", now_ms - QUEUE_MAX_AGE_MS
            )
        )
        return presence_removed, queue_removed

    async def end_if_both_offline(self, db: AsyncSession, match: Match) -> bool:
        try:
            a_online = await self._presence.is_online(match.session_a_id)
            b_online = await self._presence.is_online(match.session_b_id)
        except RedisError:
            return False
        if a_online or b_online:
            return False
        ended = await self._lifecycle.end(
            db, match, by_session_id=None, reason="timeout"
        )
        return ended
