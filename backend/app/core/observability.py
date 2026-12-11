"""Optional error reporting.

Sentry is a deployment choice, not a hard dependency for local tests. The SDK is
imported lazily; without a DSN (or without the package installed) this is a no-op
and the structured JSON logs plus `/metrics` remain the source of truth.
"""

from __future__ import annotations

import logging

from app.settings import get_settings

logger = logging.getLogger("chatter.observability")


def init_error_reporting() -> None:
    settings = get_settings()
    if not settings.sentry_dsn or not settings.is_production:
        return
    try:
        import sentry_sdk
        from sentry_sdk.integrations.asgi import SentryAsgiMiddleware  # noqa: F401
    except ImportError:
        logger.warning("SENTRY_DSN is set but sentry-sdk is not installed")
        return

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.app_env,
        traces_sample_rate=settings.sentry_traces_sample_rate,
        send_default_pii=False,
        max_breadcrumbs=25,
        before_send=_scrub_event,
    )
    logger.info("sentry error reporting enabled")


def _scrub_event(event, hint):  # pragma: no cover - exercised by the SDK
    """Never send cookies, auth headers or message bodies to a third party."""
    request = event.get("request") or {}
    headers = request.get("headers") or {}
    for key in list(headers):
        if key.lower() in {"cookie", "authorization", "proxy-authorization"}:
            headers.pop(key, None)
    request.pop("data", None)
    request.pop("cookies", None)
    return event
