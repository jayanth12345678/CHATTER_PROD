"""Anonymous sessions and the immutable consent trail."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.security import now_utc
from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin
from app.models.enums import SessionStatus


def _status_enum() -> Enum:
    return Enum(
        SessionStatus,
        native_enum=False,
        length=16,
        values_callable=lambda members: [member.value for member in members],
        validate_strings=True,
    )


class AnonymousSession(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "sessions"
    __table_args__ = (
        Index("ix_sessions_status_expires_at", "status", "expires_at"),
        Index("ix_sessions_last_seen_at", "last_seen_at"),
    )

    token_hash: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[SessionStatus] = mapped_column(
        _status_enum(), default=SessionStatus.ACTIVE, nullable=False
    )
    age_confirmed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now_utc, nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now_utc, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_reason: Mapped[str | None] = mapped_column(String(32))
    intent: Mapped[str | None] = mapped_column(String(16))
    mood: Mapped[str | None] = mapped_column(String(16))
    # Private matching inputs. Not a public profile and never sent to a partner.
    gender: Mapped[str | None] = mapped_column(String(16))
    looking_for: Mapped[str | None] = mapped_column(String(48))
    open_to_fallback: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )
    safe_lane: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )


class SessionInterest(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Ordered vibe tags for one session. Curated slugs only, deleted with the session."""

    __tablename__ = "session_interests"
    __table_args__ = (
        UniqueConstraint(
            "session_id", "slug", name="uq_session_interests_session_slug"
        ),
        Index("ix_session_interests_session_id", "session_id"),
        Index("ix_session_interests_slug", "slug"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(24), nullable=False)
    position: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False)


class Consent(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Proof that this session accepted a particular document version."""

    __tablename__ = "consents"
    __table_args__ = (
        UniqueConstraint(
            "session_id", "document_id", name="uq_consents_session_document"
        ),
        Index("ix_consents_session_id", "session_id"),
        Index("ix_consents_document_id", "document_id"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legal_documents.id", ondelete="RESTRICT"), nullable=False
    )
    document_slug: Mapped[str] = mapped_column(String(40), nullable=False)
    document_version: Mapped[str] = mapped_column(String(20), nullable=False)
    accepted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now_utc, nullable=False
    )
