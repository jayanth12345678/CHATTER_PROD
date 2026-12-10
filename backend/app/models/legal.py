"""Versioned legal documents. The database is the source of truth for the UI."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.security import now_utc
from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin


class LegalDocument(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A published snapshot. Existing rows are immutable; publish a new version."""

    __tablename__ = "legal_documents"
    __table_args__ = (
        UniqueConstraint("slug", "version", name="uq_legal_documents_slug_version"),
        Index(
            "uq_legal_documents_current",
            "slug",
            unique=True,
            postgresql_where=text("is_current"),
        ),
        Index("ix_legal_documents_slug_current", "slug", "is_current"),
    )

    slug: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(String(20), nullable=False)
    highlights: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    sections: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    requires_consent: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    effective_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now_utc
    )
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now_utc, nullable=False
    )
