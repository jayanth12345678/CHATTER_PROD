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


class InterestSlug(StrEnum):
    """Curated interests only. No free-text tags means no moderation surface."""

    MUSIC = "music"
    FILMS = "films"
    GAMES = "games"
    BOOKS = "books"
    ART = "art"
    FOOD = "food"
    TRAVEL = "travel"
    FITNESS = "fitness"
    NATURE = "nature"
    TECH = "tech"
    COMEDY = "comedy"
    ANIMALS = "animals"
    ASTROLOGY = "astrology"
    LANGUAGES = "languages"
    NIGHTLIFE = "nightlife"
    DEEP_TALK = "deep-talk"


class VibeIntent(StrEnum):
    CHAT = "chat"
    FRIENDS = "friends"
    DEEP = "deep"
    FLIRTING = "flirting"
    COMPANY = "company"


class VibeMood(StrEnum):
    COZY = "cozy"
    CURIOUS = "curious"
    PLAYFUL = "playful"
    LOWKEY = "lowkey"
    BOLD = "bold"
