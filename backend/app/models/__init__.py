"""Import every model so Alembic and `Base.metadata` see the whole schema."""

from app.db.base import Base
from app.models.chat import Block, Match, Message, Report
from app.models.connections import SavedConnection
from app.models.enums import (
    ConnectionStatus,
    EndReason,
    MatchStatus,
    ReportCategory,
    ReportStatus,
    SessionStatus,
    VibeStamp,
    VibeVerdict,
)
from app.models.legal import LegalDocument
from app.models.sessions import AnonymousSession, Consent
from app.models.vibes import Spark, VibeRating, VibeRatingTag

__all__ = [
    "AnonymousSession",
    "Base",
    "Block",
    "ConnectionStatus",
    "Consent",
    "EndReason",
    "LegalDocument",
    "Match",
    "MatchStatus",
    "Message",
    "Report",
    "ReportCategory",
    "ReportStatus",
    "SavedConnection",
    "SessionStatus",
    "Spark",
    "VibeRating",
    "VibeRatingTag",
    "VibeStamp",
    "VibeVerdict",
]
