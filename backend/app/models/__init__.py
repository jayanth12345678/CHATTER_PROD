"""Import every model so Alembic and `Base.metadata` see the whole schema."""

from app.db.base import Base
from app.models.chat import Block, Match, Message, Report
from app.models.enums import (
    EndReason,
    MatchStatus,
    ReportCategory,
    ReportStatus,
    SessionStatus,
)
from app.models.legal import LegalDocument
from app.models.sessions import AnonymousSession, Consent

__all__ = [
    "AnonymousSession",
    "Base",
    "Block",
    "Consent",
    "EndReason",
    "LegalDocument",
    "Match",
    "MatchStatus",
    "Message",
    "Report",
    "ReportCategory",
    "ReportStatus",
    "SessionStatus",
]
