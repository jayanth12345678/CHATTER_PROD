"""Anonymous session lifecycle, consent enforcement, and public stats."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta

from redis.exceptions import RedisError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import rate_limited, service_unavailable
from app.core.security import (
    generate_session_token,
    hash_rate_limit_identity,
    hash_token,
    now_utc,
)
from app.db.redis import get_redis
from app.models.enums import EndReason
from app.models.sessions import AnonymousSession
from app.repositories.matches import MatchRepository
from app.repositories.sessions import SessionRepository
from app.repositories.connections import ConnectionRepository
from app.schemas import (
    Acceptance,
    ActiveMatchView,
    PartnerView,
    PublicStats,
    SessionCreateRequest,
    SessionMe,
    SessionPreferencesRequest,
    SessionView,
    VibeView,
)
from app.services.legal_service import LegalService
from app.services.connection_service import ConnectionService
from app.services.match_lifecycle import MatchLifecycle
from app.services.preference_service import PreferenceService
from app.services.presence_service import PresenceService
from app.services.rate_limit import RateLimiter
from app.services.rating_service import RatingService
from app.services.turnstile_service import TurnstileService
from app.services.vibe_service import VibeService
from app.settings import Settings, get_settings

logger = logging.getLogger("chatter.sessions")


class SessionService:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    async def create(
        self,
        db: AsyncSession,
        payload: SessionCreateRequest,
        *,
        client_ip: str,
    ) -> tuple[AnonymousSession, str]:
        limiter = RateLimiter(get_redis())
        limit = await limiter.hit(
            bucket="session-create",
            identity=hash_rate_limit_identity(client_ip),
            limit=10,
            window_seconds=3600,
        )
        if not limit.allowed:
            raise rate_limited(limit.retry_after_ms)

        await TurnstileService(self._settings).verify(
            payload.turnstile_token, client_ip=client_ip
        )

        documents = await LegalService().validate_acceptance(db, payload.accepted)
        token = generate_session_token()
        now = now_utc()
        session = await SessionRepository(db).create(
            token_hash=hash_token(token),
            display_name=payload.display_name,
            expires_at=now + timedelta(days=self._settings.session_ttl_days),
            documents=documents,
            interests=[interest.value for interest in payload.interests],
            intent=payload.intent.value if payload.intent else None,
            mood=payload.mood.value if payload.mood else None,
            gender=payload.gender.value if payload.gender else None,
            looking_for=PreferenceService().serialize_looking_for(payload.looking_for),
            open_to_fallback=payload.open_to_fallback,
            safe_lane=payload.safe_lane,
        )
        try:
            await db.commit()
        except IntegrityError as exc:
            await db.rollback()
            logger.exception("session token collision")
            raise service_unavailable("Could not create a session. Try again.") from exc

        logger.info("session created", extra={"session_id": str(session.id)})
        return session, token

    async def authenticate(
        self, db: AsyncSession, token: str | None
    ) -> AnonymousSession | None:
        if not token:
            return None
        repo = SessionRepository(db)
        session = await repo.get_active_by_token_hash(hash_token(token))
        if session is None:
            return None

        now = now_utc()
        elapsed = now - session.last_seen_at
        if elapsed >= timedelta(seconds=self._settings.session_touch_interval_seconds):
            session.last_seen_at = now
            session.expires_at = now + timedelta(days=self._settings.session_ttl_days)
            await db.commit()
        return session

    async def get_by_id(
        self, db: AsyncSession, session_id: uuid.UUID
    ) -> AnonymousSession | None:
        return await SessionRepository(db).get_by_id(session_id)

    async def consent_status(
        self, db: AsyncSession, session: AnonymousSession
    ) -> tuple[bool, list[str]]:
        return await LegalService().consent_status(db, session.id)

    async def me(self, db: AsyncSession, session: AnonymousSession) -> SessionMe:
        consent_current, missing = await self.consent_status(db, session)
        active = await self.active_match_view(db, session.id)
        ratings = RatingService()
        connections = ConnectionService()
        stamps, stamp_count = await ratings.stamps(db, session.id)
        spark = await ratings.spark(db, session.id)
        if spark is not None:
            spark = await connections.decorate_spark(db, session.id, spark)
        return SessionMe(
            session=SessionView(
                display_name=session.display_name,
                created_at=session.created_at,
                expires_at=session.expires_at,
                consent_current=consent_current,
                missing_consents=missing,
                vibe=await self._vibe_view(db, session),
                preferences=PreferenceService().view(session),
                stamps=stamps,
                stamp_count=stamp_count,
            ),
            active_match=active,
            spark=spark,
            connections=await connections.views(db, session.id),
        )

    async def _vibe_view(self, db: AsyncSession, session: AnonymousSession) -> VibeView:
        interests = await SessionRepository(db).interests_for(session.id)
        return VibeService().view(
            intent=session.intent,
            mood=session.mood,
            interests=interests,
        )

    async def active_match_view(
        self, db: AsyncSession, session_id: uuid.UUID
    ) -> ActiveMatchView | None:
        match = await MatchRepository(db).get_active_for(session_id)
        if match is None:
            return None
        partner = await SessionRepository(db).partner_for(match, session_id)
        if partner is None:
            return None
        online = False
        try:
            online = await PresenceService(get_redis()).is_online(partner.id)
        except RedisError:
            logger.warning("presence unavailable while reading /me", exc_info=True)
        return ActiveMatchView(
            match_id=match.id,
            started_at=match.started_at,
            partner=PartnerView(
                display_name=partner.display_name,
                online=online,
                vibe=await self._vibe_view(db, partner),
            ),
        )

    async def reaccept(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        accepted: list[Acceptance],
    ) -> SessionMe:
        documents = await LegalService().validate_acceptance(db, accepted)
        await SessionRepository(db).add_consents(session.id, documents)
        await db.commit()
        logger.info("policy consent refreshed", extra={"session_id": str(session.id)})
        return await self.me(db, session)

    async def rename(
        self, db: AsyncSession, session: AnonymousSession, display_name: str
    ) -> SessionMe:
        await SessionRepository(db).rename(session, display_name)
        await db.commit()
        return await self.me(db, session)

    async def set_preferences(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        payload: SessionPreferencesRequest,
    ) -> SessionMe:
        """Preferences apply to the next queue join, never to an active chat.

        Safe Lane eligibility is enforced by the schema, so a stored row can
        never hold a contradictory combination.
        """
        await SessionRepository(db).set_preferences(
            session,
            gender=payload.gender.value if payload.gender else None,
            looking_for=PreferenceService().serialize_looking_for(payload.looking_for),
            open_to_fallback=payload.open_to_fallback,
            safe_lane=payload.safe_lane,
        )
        await db.commit()
        logger.info("match preferences updated", extra={"session_id": str(session.id)})
        return await self.me(db, session)

    async def logout(self, db: AsyncSession, session: AnonymousSession) -> None:
        lifecycle = MatchLifecycle(get_redis())
        await lifecycle.end_active_for_session(
            db,
            session.id,
            reason=EndReason.LEFT.value,
            by_session_id=session.id,
        )
        # Connections live on this anonymous session. Signing out severs them
        # for both people without a notification.
        await ConnectionRepository(db).delete_for_session(session.id)
        await SessionRepository(db).end(session, reason="user_logout")
        await db.commit()
        try:
            await PresenceService(get_redis()).clear(session.id)
        except RedisError:
            logger.warning("presence clear failed during logout", exc_info=True)
        logger.info("session ended", extra={"session_id": str(session.id)})

    async def public_stats(self, db: AsyncSession) -> PublicStats:
        presence = PresenceService(get_redis())
        start_of_day = datetime.now(UTC).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        matches_today = await MatchRepository(db).count_since(start_of_day)
        return PublicStats(
            online_count=await presence.online_count_safe(),
            queued_count=await presence.queue_count_safe(),
            matches_today=matches_today,
            server_time=now_utc(),
        )
