"""Small helpers that keep secrets and user text out of unsafe shapes."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import unicodedata
from datetime import UTC, datetime

from app.settings import get_settings

_DISPLAY_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _-]{0,22}[A-Za-z0-9]$")
_RESERVED_NAMES = {
    "admin",
    "administrator",
    "chatter",
    "moderator",
    "mod",
    "official",
    "staff",
    "support",
    "system",
    "you",
    "stranger",
}

_ADJECTIVES = (
    "quiet",
    "velvet",
    "sunny",
    "clever",
    "cosmic",
    "amber",
    "mellow",
    "brave",
    "lunar",
    "peachy",
    "soft",
    "wild",
    "cozy",
    "electric",
    "misty",
    "golden",
)

_NOUNS = (
    "comet",
    "mango",
    "sparrow",
    "cloud",
    "ember",
    "otter",
    "willow",
    "signal",
    "pebble",
    "harbor",
    "finch",
    "meadow",
    "cactus",
    "orbit",
    "ripple",
    "pixel",
)


def now_utc() -> datetime:
    return datetime.now(UTC)


def generate_session_token() -> str:
    """256 bits of entropy, URL-safe. The raw value only ever lives in the cookie."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_rate_limit_identity(value: str) -> str:
    """Transient Redis key only. The raw value is never persisted."""
    salt = get_settings().app_name.lower().encode("utf-8")
    return hmac.new(salt, value.encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def random_display_name() -> str:
    return f"{secrets.choice(_ADJECTIVES).title()}{secrets.choice(_NOUNS).title()}"


def normalize_display_name(raw: str) -> str:
    normalized = unicodedata.normalize("NFC", raw).strip()
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized


def validate_display_name(raw: str) -> str:
    normalized = normalize_display_name(raw)
    if not (2 <= len(normalized) <= 24):
        raise ValueError("Display name must be between 2 and 24 characters.")
    if not _DISPLAY_NAME_RE.match(normalized):
        raise ValueError(
            "Use letters, numbers, spaces, hyphens or underscores. "
            "Start and end with a letter or number."
        )
    if normalized.casefold() in _RESERVED_NAMES:
        raise ValueError("That name is reserved. Pick another one.")
    return normalized


def sanitize_message(raw: str) -> str:
    """Normalise text, strip control characters, keep intentional line breaks."""
    text = unicodedata.normalize("NFC", raw)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = "".join(
        character
        for character in text
        if character in "\n\t" or unicodedata.category(character) != "Cc"
    )
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    if not cleaned:
        raise ValueError("Message cannot be empty.")
    return cleaned


def client_ip(headers: dict[str, str] | None, peer_host: str | None) -> str:
    """Honour X-Forwarded-For only when the deployment explicitly trusts a proxy."""
    settings = get_settings()
    if settings.trust_proxy_headers and headers:
        forwarded = headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return peer_host or "unknown"
