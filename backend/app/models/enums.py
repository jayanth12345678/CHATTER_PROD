"""Stable string enums shared by models, services and the wire contract."""

from enum import StrEnum


class SessionStatus(StrEnum):
    ACTIVE = "active"
    ENDED = "ended"
    BANNED = "banned"


class MatchStatus(StrEnum):
    ACTIVE = "active"
    ENDED = "ended"


class EndReason(StrEnum):
    LEFT = "left"
    PARTNER_LOST = "partner_lost"
    REPORTED = "reported"
    BLOCKED = "blocked"
    TIMEOUT = "timeout"
    SHUTDOWN = "shutdown"


class ReportCategory(StrEnum):
    HARASSMENT = "harassment"
    HATE = "hate"
    SEXUAL = "sexual"
    SPAM = "spam"
    SCAM = "scam"
    SELF_HARM = "self_harm"
    OTHER = "other"


class ReportStatus(StrEnum):
    OPEN = "open"
    REVIEWED = "reviewed"
    DISMISSED = "dismissed"
