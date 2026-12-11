"""Saved connections between two anonymous sessions.

A Spark is an offer, not a connection. This table stores each person's private
"keep" answer and only materializes a visible connection when both agree. The
sessions are stored in UUID order so there can never be two rows for one pair.

Rows are bound to anonymous sessions, not accounts: signing out ends them. The
streak belongs here, not to a single chat, because two people may open several
short private rooms over the life of a connection.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin
from app.models.enums import ConnectionStatus


def _connection_status_enum() -> Enum:
    return Enum(
        ConnectionStatus,
        native_enum=False,
        length=8,
        values_callable=lambda members: [member.value for member in members],
        validate_strings=True,
    )


class SavedConnection(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "saved_connections"
    __table_args__ = (
        CheckConstraint("session_a_id < session_b_id", name="ordered_sessions"),
        UniqueConstraint(
            "session_a_id", "session_b_id", name="uq_saved_connections_pair"
        ),
        Index("ix_saved_connections_session_a_status", "session_a_id", "status"),
        Index("ix_saved_connections_session_b_status", "session_b_id", "status"),
        Index("ix_saved_connections_status_expires_at", "status", "expires_at"),
    )

    session_a_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
    session_b_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[ConnectionStatus] = mapped_column(
        _connection_status_enum(),
        default=ConnectionStatus.PENDING,
        nullable=False,
    )
    # The Spark that offered this link. The ready event carries it so the client
    # can update the correct Spark even when two partners share a display name.
    source_match_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("matches.id", ondelete="SET NULL"), index=True
    )
    a_kept_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    b_kept_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    frozen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Only a pending offer expires. An active connection lives with its sessions.
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # A connection streak counts a UTC day only when both people spoke. The last
    # two day markers make the update idempotent for every message that day.
    streak_days: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    streak_last_date: Mapped[date | None] = mapped_column(Date)
    a_spoke_on: Mapped[date | None] = mapped_column(Date)
    b_spoke_on: Mapped[date | None] = mapped_column(Date)
