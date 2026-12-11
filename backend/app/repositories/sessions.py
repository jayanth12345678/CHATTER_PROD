"""SQL for anonymous sessions and their consent trail."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import now_utc
from app.models.chat import Match
from app.models.enums import MatchStatus, SessionStatus
from app.models.legal import LegalDocument
from app.models.sessions import AnonymousSession, Consent, SessionInterest


class SessionRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def create(
        self,
        *,
        token_hash: str,
        display_name: str,
        expires_at: datetime,
        documents: list[LegalDocument],
        interests: list[str],
        intent: str | None,
        mood: str | None,
        gender: str | None,
        looking_for: str | None,
        open_to_fallback: bool,
        safe_lane: bool,
    ) -> AnonymousSession:
        session = AnonymousSession(
            token_hash=token_hash,
            display_name=display_name,
            status=SessionStatus.ACTIVE,
            age_confirmed_at=now_utc(),
            last_seen_at=now_utc(),
            expires_at=expires_at,
            intent=intent,
            mood=mood,
            gender=gender,
            looking_for=looking_for,
            open_to_fallback=open_to_fallback,
            safe_lane=safe_lane,
        )
        self._db.add(session)
        await self._db.flush()

        for document in documents:
            self._db.add(
                Consent(
                    session_id=session.id,
                    document_id=document.id,
                    document_slug=document.slug,
                    document_version=document.version,
                )
            )
        for position, slug in enumerate(interests):
            self._db.add(
                SessionInterest(
                    session_id=session.id,
                    slug=slug,
                    position=position,
                )
            )
        await self._db.flush()
        return session

    async def get_active_by_token_hash(
        self, token_hash: str
    ) -> AnonymousSession | None:
        result = await self._db.execute(
            select(AnonymousSession).where(
                AnonymousSession.token_hash == token_hash,
                AnonymousSession.status == SessionStatus.ACTIVE,
                AnonymousSession.expires_at > now_utc(),
            )
        )
        return result.scalar_one_or_none()

    async def get_by_id(self, session_id: uuid.UUID) -> AnonymousSession | None:
        return await self._db.get(AnonymousSession, session_id)

    async def get_many(
        self, session_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, AnonymousSession]:
        if not session_ids:
            return {}
        result = await self._db.execute(
            select(AnonymousSession).where(AnonymousSession.id.in_(session_ids))
        )
        return {row.id: row for row in result.scalars().all()}

    async def touch(self, session: AnonymousSession) -> None:
        session.last_seen_at = now_utc()

    async def extend(self, session: AnonymousSession, expires_at: datetime) -> None:
        session.expires_at = expires_at

    async def rename(self, session: AnonymousSession, display_name: str) -> None:
        session.display_name = display_name

    async def set_preferences(
        self,
        session: AnonymousSession,
        *,
        gender: str | None,
        looking_for: str | None,
        open_to_fallback: bool,
        safe_lane: bool,
    ) -> None:
        session.gender = gender
        session.looking_for = looking_for
        session.open_to_fallback = open_to_fallback
        session.safe_lane = safe_lane

    async def end(self, session: AnonymousSession, reason: str = "user_logout") -> None:
        if session.status == SessionStatus.ACTIVE:
            session.status = SessionStatus.ENDED
            session.ended_at = now_utc()
            session.end_reason = reason

    async def ban(self, session: AnonymousSession, reason: str = "moderation") -> None:
        session.status = SessionStatus.BANNED
        session.ended_at = now_utc()
        session.end_reason = reason

    async def interests_for(self, session_id: uuid.UUID) -> list[str]:
        """Chosen order is the display order; never re-sort curated chips."""
        result = await self._db.execute(
            select(SessionInterest.slug)
            .where(SessionInterest.session_id == session_id)
            .order_by(SessionInterest.position, SessionInterest.created_at)
        )
        return list(result.scalars().all())

    async def consents_for(self, session_id: uuid.UUID) -> list[Consent]:
        result = await self._db.execute(
            select(Consent).where(Consent.session_id == session_id)
        )
        return list(result.scalars().all())

    async def add_consents(
        self,
        session_id: uuid.UUID,
        documents: list[LegalDocument],
    ) -> None:
        existing = await self.consents_for(session_id)
        existing_ids = {consent.document_id for consent in existing}
        for document in documents:
            if document.id in existing_ids:
                continue
            self._db.add(
                Consent(
                    session_id=session_id,
                    document_id=document.id,
                    document_slug=document.slug,
                    document_version=document.version,
                )
            )
        await self._db.flush()

    async def active_match_for(self, session_id: uuid.UUID) -> Match | None:
        result = await self._db.execute(
            select(Match)
            .where(
                Match.status == MatchStatus.ACTIVE,
                (Match.session_a_id == session_id) | (Match.session_b_id == session_id),
            )
            .order_by(Match.started_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def partner_for(
        self, match: Match, session_id: uuid.UUID
    ) -> AnonymousSession | None:
        partner_id = (
            match.session_b_id
            if match.session_a_id == session_id
            else match.session_a_id
        )
        return await self.get_by_id(partner_id)

    async def count_since(self, since: datetime) -> int:
        from sqlalchemy import func

        result = await self._db.execute(
            select(func.count(AnonymousSession.id)).where(
                AnonymousSession.created_at >= since
            )
        )
        return int(result.scalar_one())

    async def commit(self) -> None:
        await self._db.commit()
