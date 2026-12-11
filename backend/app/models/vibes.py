"""Post-chat notes, positive stamps, and mutual Sparks.

A rating is private to the person who wrote it. The other side only learns about
the verdict through a mutual Spark, never through a rejection or a tag list.
Rows are tied to the anonymous sessions they describe and disappear with them;
this is not a public profile or a star rating.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin
from app.models.enums import VibeVerdict


def _verdict_enum() -> Enum:
    return Enum(
        VibeVerdict,
        native_enum=False,
        length=8,
        values_callable=lambda members: [member.value for member in members],
        validate_strings=True,
    )


class VibeRating(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """One private note per match per person. A retry returns this same row."""

    __tablename__ = "vibe_ratings"
    __table_args__ = (
        UniqueConstraint(
            "match_id", "rater_session_id", name="uq_vibe_ratings_match_rater"
        ),
        CheckConstraint(
            "rater_session_id <> ratee_session_id", name="different_sessions"
        ),
        Index("ix_vibe_ratings_ratee_created", "ratee_session_id", "created_at"),
        Index("ix_vibe_ratings_rater_created", "rater_session_id", "created_at"),
    )

    match_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), nullable=False
    )
    rater_session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
    ratee_session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
    verdict: Mapped[VibeVerdict] = mapped_column(
        _verdict_enum(), default=VibeVerdict.UNSURE, nullable=False
    )


class VibeRatingTag(Base):
    """Curated stamp attached to a rating. At most two are stored by the service."""

    __tablename__ = "vibe_rating_tags"
    __table_args__ = (Index("ix_vibe_rating_tags_tag", "tag"),)

    rating_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vibe_ratings.id", ondelete="CASCADE"), primary_key=True
    )
    tag: Mapped[str] = mapped_column(String(24), primary_key=True)


class Spark(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A mutual yes. There is no row for a one-sided yes, by design."""

    __tablename__ = "sparks"
    __table_args__ = (
        UniqueConstraint("match_id", name="uq_sparks_match"),
        CheckConstraint("session_a_id <> session_b_id", name="different_sessions"),
        Index("ix_sparks_session_a_expires_at", "session_a_id", "expires_at"),
        Index("ix_sparks_session_b_expires_at", "session_b_id", "expires_at"),
    )

    match_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), nullable=False
    )
    session_a_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
    session_b_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
