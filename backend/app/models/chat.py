"""Durable matches, messages, reports and blocks."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Identity,
    Index,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.security import now_utc
from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin
from app.models.enums import MatchStatus, ReportStatus


def _match_status_enum() -> Enum:
    return Enum(
        MatchStatus,
        native_enum=False,
        length=16,
        values_callable=lambda members: [member.value for member in members],
        validate_strings=True,
    )


def _report_status_enum() -> Enum:
    return Enum(
        ReportStatus,
        native_enum=False,
        length=16,
        values_callable=lambda members: [member.value for member in members],
        validate_strings=True,
    )


class Match(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "matches"
    __table_args__ = (
        CheckConstraint("session_a_id <> session_b_id", name="different_sessions"),
        Index("ix_matches_session_a_status", "session_a_id", "status"),
        Index("ix_matches_session_b_status", "session_b_id", "status"),
        Index("ix_matches_status_last_activity", "status", "last_activity_at"),
    )

    session_a_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
    session_b_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
    # Set only for a room opened from a saved connection. The match keeps its
    # normal lifecycle and retention; the connection row owns the streak.
    connection_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("saved_connections.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[MatchStatus] = mapped_column(
        _match_status_enum(), default=MatchStatus.ACTIVE, nullable=False
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now_utc, nullable=False
    )
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now_utc, nullable=False
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_by_session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sessions.id", ondelete="SET NULL")
    )
    end_reason: Mapped[str | None] = mapped_column(String(32))
    # Stored for debugging and the human match intro; never exposed as a number.
    compatibility_score: Mapped[float | None] = mapped_column(Float)
    match_summary: Mapped[str | None] = mapped_column(String(200))


class Message(Base):
    """`seq` is a global monotonic id; per-match ordering follows it exactly."""

    __tablename__ = "messages"
    __table_args__ = (
        UniqueConstraint("match_id", "client_msg_id", name="uq_messages_match_client"),
        Index("ix_messages_match_id_seq", "match_id", "seq"),
    )

    seq: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    match_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), nullable=False
    )
    sender_session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
    client_msg_id: Mapped[str] = mapped_column(String(64), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now_utc, nullable=False
    )


class Report(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Reports outlive the anonymous sessions they mention, for human review."""

    __tablename__ = "reports"
    __table_args__ = (
        Index("ix_reports_status_created_at", "status", "created_at"),
        Index("ix_reports_reported_session_id", "reported_session_id"),
    )

    match_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("matches.id", ondelete="SET NULL")
    )
    reporter_session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sessions.id", ondelete="SET NULL")
    )
    reported_session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sessions.id", ondelete="SET NULL")
    )
    category: Mapped[str] = mapped_column(String(24), nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    blocked_partner: Mapped[bool] = mapped_column(default=False, nullable=False)
    # Last 20 messages copied at report time. The match itself is retained for 30
    # days, but the safety record lives for 180; the snapshot keeps review
    # possible after the conversation is gone.
    evidence: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[ReportStatus] = mapped_column(
        _report_status_enum(), default=ReportStatus.OPEN, nullable=False
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by: Mapped[str | None] = mapped_column(String(80))
    resolution_note: Mapped[str | None] = mapped_column(Text)


class ModerationAction(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Append-only audit for every human decision on a report or session."""

    __tablename__ = "moderation_actions"
    __table_args__ = (
        Index("ix_moderation_actions_report_id", "report_id"),
        Index("ix_moderation_actions_created_at", "created_at"),
    )

    report_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("reports.id", ondelete="SET NULL")
    )
    actor: Mapped[str] = mapped_column(String(80), nullable=False)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    subject_session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sessions.id", ondelete="SET NULL")
    )
    note: Mapped[str | None] = mapped_column(Text)



class Block(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Best-effort future-pairing prevention between two anonymous sessions."""

    __tablename__ = "blocks"
    __table_args__ = (
        UniqueConstraint(
            "blocker_session_id", "blocked_session_id", name="uq_blocks_pair"
        ),
        Index("ix_blocks_blocked_session_id", "blocked_session_id"),
    )

    blocker_session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
    blocked_session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
