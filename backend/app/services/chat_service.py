"""Durable chat messages, endings, reports and blocks."""

from __future__ import annotations

import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, rate_limited
from app.core.security import now_utc, sanitize_message
from app.db.redis import get_redis
from app.models.chat import Match, Message
from app.models.enums import EndReason, ReportCategory
from app.models.sessions import AnonymousSession
from app.realtime.channels import message_event, publish, room_channel
from app.repositories.matches import MatchRepository
from app.repositories.sessions import SessionRepository
from app.schemas import MessagePayload
from app.services.connection_service import ConnectionService
from app.services.match_lifecycle import MatchLifecycle
from app.services.rate_limit import RateLimiter
from app.settings import get_settings

logger = logging.getLogger("chatter.chat")


class ChatService:
    def __init__(self, redis: Redis | None = None) -> None:
        self._redis = redis or get_redis()
        self._lifecycle = MatchLifecycle(self._redis)
        self._settings = get_settings()

    async def _active_match(self, db: AsyncSession, session_id) -> Match:
        match = await MatchRepository(db).get_active_for(session_id)
        if match is None:
            raise AppError(
                "NOT_IN_MATCH",
                "You are not in an active chat.",
                status_code=409,
            )
        return match

    async def send_message(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        payload: MessagePayload,
    ) -> tuple[Message, bool]:
        match = await self._active_match(db, session.id)

        limit = await RateLimiter(self._redis).hit(
            bucket="message",
            identity=str(session.id),
            limit=self._settings.message_rate_limit,
            window_seconds=self._settings.message_rate_window_seconds,
        )
        if not limit.allowed:
            raise rate_limited(limit.retry_after_ms)

        try:
            body = sanitize_message(payload.body)
        except ValueError as exc:
            raise AppError("VALIDATION_ERROR", str(exc)) from exc
        if len(body) > self._settings.max_message_chars:
            raise AppError(
                "VALIDATION_ERROR",
                f"Messages can be at most {self._settings.max_message_chars} characters.",
            )

        repo = MatchRepository(db)
        try:
            message = await repo.add_message(
                match_id=match.id,
                sender_session_id=session.id,
                client_msg_id=str(payload.client_msg_id),
                body=body,
            )
            await repo.touch(match)
            if match.connection_id is not None:
                await ConnectionService(self._redis).record_message(
                    db,
                    match.connection_id,
                    session.id,
                    at=message.created_at,
                )
            await db.commit()
            created = True
        except IntegrityError:
            await db.rollback()
            existing = await repo.message_by_client_id(
                match.id, str(payload.client_msg_id)
            )
            if existing is None:
                raise
            return existing, False

        try:
            event, event_payload = message_event(message)
            await publish(self._redis, room_channel(match.id), event, event_payload)
        except RedisError:
            logger.error("message stored but fan-out failed", exc_info=True)

        return message, created

    async def set_typing(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        *,
        is_typing: bool,
    ) -> None:
        match = await self._active_match(db, session.id)
        try:
            await publish(
                self._redis,
                room_channel(match.id),
                "chat.typing",
                {"is_typing": is_typing, "sender_session_id": str(session.id)},
            )
        except RedisError:
            logger.warning("typing event dropped", exc_info=True)

    async def end(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        *,
        reason: str = EndReason.LEFT.value,
    ) -> Match:
        match = await self._active_match(db, session.id)
        ended = await self._lifecycle.end(
            db, match, by_session_id=session.id, reason=reason
        )
        if not ended:
            raise AppError(
                "MATCH_ENDED", "That chat has already ended.", status_code=409
            )
        return match

    async def report(
        self,
        db: AsyncSession,
        session: AnonymousSession,
        *,
        category: ReportCategory,
        note: str | None,
        block: bool,
    ) -> Match:
        match = await self._active_match(db, session.id)
        partner = await SessionRepository(db).partner_for(match, session.id)
        if partner is None:
            raise AppError(
                "NOT_IN_MATCH", "Your partner is no longer available.", status_code=409
            )

        limit = await RateLimiter(self._redis).hit(
            bucket="report",
            identity=str(session.id),
            limit=self._settings.report_rate_limit,
            window_seconds=self._settings.report_rate_window_seconds,
        )
        if not limit.allowed:
            raise rate_limited(limit.retry_after_ms)

        cleaned_note: str | None = None
        if note:
            try:
                cleaned_note = sanitize_message(note)[:500]
            except ValueError:
                cleaned_note = None

        repo = MatchRepository(db)
        evidence = await self._evidence(db, match, session.id)
        await repo.add_report(
            match_id=match.id,
            reporter_session_id=session.id,
            reported_session_id=partner.id,
            category=category.value,
            note=cleaned_note,
            blocked_partner=block,
            evidence=evidence,
        )
        if block:
            await repo.add_block(
                blocker_session_id=session.id, blocked_session_id=partner.id
            )
            await ConnectionService(self._redis).sever_between(
                db, session.id, partner.id
            )
        else:
            await ConnectionService(self._redis).freeze_between(
                db, session.id, partner.id
            )
        await self._lifecycle.end(
            db,
            match,
            by_session_id=session.id,
            reason=EndReason.REPORTED.value,
        )
        logger.info(
            "conversation reported",
            extra={"match_id": str(match.id), "session_id": str(session.id)},
        )
        return match

    async def block(self, db: AsyncSession, session: AnonymousSession) -> Match:
        match = await self._active_match(db, session.id)
        partner = await SessionRepository(db).partner_for(match, session.id)
        if partner is None:
            raise AppError(
                "NOT_IN_MATCH", "Your partner is no longer available.", status_code=409
            )
        await MatchRepository(db).add_block(
            blocker_session_id=session.id, blocked_session_id=partner.id
        )
        await ConnectionService(self._redis).sever_between(db, session.id, partner.id)
        await self._lifecycle.end(
            db, match, by_session_id=session.id, reason=EndReason.BLOCKED.value
        )
        return match

    async def mark_activity(self, db: AsyncSession, match: Match) -> None:
        await MatchRepository(db).touch(match)
        await db.commit()

    async def _evidence(
        self, db: AsyncSession, match: Match, reporter_id
    ) -> dict:
        """Freeze context at report time; the conversation may be gone in 30 days."""
        messages = await MatchRepository(db).history(match.id, limit=20)
        return {
            "captured_at": now_utc().isoformat(),
            "match_started_at": match.started_at.isoformat(),
            "reporter_session_id": str(reporter_id),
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

    @staticmethod
    def utcnow():
        return now_utc()
