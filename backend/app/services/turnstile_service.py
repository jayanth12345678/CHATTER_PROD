"""Cloudflare Turnstile verification at the anonymous-session door.

The bot check is deliberately optional in local development and required by the
production config guard. It is verified with the standard library so the cheap
tier does not need another runtime dependency. The token is single-use, short
lived, and never written to logs or the database.
"""

from __future__ import annotations

import asyncio
import json
import logging
import urllib.parse
import urllib.request
from typing import Any

from app.core.errors import AppError, service_unavailable
from app.settings import Settings, get_settings

logger = logging.getLogger("chatter.turnstile")

SITEVERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


class TurnstileService:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    async def verify(self, token: str | None, *, client_ip: str) -> None:
        """Raise a stable error when the human check is missing or invalid."""
        if not self._settings.turnstile_enabled:
            return
        if not token:
            raise AppError(
                "TURNSTILE_REQUIRED",
                "Complete the human check before starting.",
                status_code=400,
            )
        if not self._settings.turnstile_secret_key:
            logger.error("turnstile enabled without a secret")
            raise service_unavailable("The human check is briefly unavailable.")

        payload = urllib.parse.urlencode(
            {
                "secret": self._settings.turnstile_secret_key,
                "response": token,
                "remoteip": client_ip,
            }
        ).encode("utf-8")
        try:
            result = await asyncio.to_thread(self._post, payload)
        except Exception as exc:
            logger.warning("turnstile verification request failed", exc_info=True)
            raise service_unavailable(
                "The human check could not be verified. Try again."
            ) from exc

        if not result.get("success"):
            codes = result.get("error-codes") or []
            logger.info(
                "turnstile rejected", extra={"event": ",".join(map(str, codes))[:120]}
            )
            raise AppError(
                "TURNSTILE_FAILED",
                "The human check expired or was rejected. Try again.",
                status_code=400,
            )

    def _post(self, payload: bytes) -> dict[str, Any]:
        request = urllib.request.Request(
            SITEVERIFY_URL,
            data=payload,
            method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            body = response.read(64 * 1024)
        data = json.loads(body.decode("utf-8"))
        return data if isinstance(data, dict) else {}
