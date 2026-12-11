"""Public runtime configuration and health/status surfaces."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, Request, Response
from fastapi.responses import PlainTextResponse

from app.core.metrics import metrics
from app.core.security import now_utc
from app.db.redis import check_redis, get_redis
from app.db.session import check_database
from app.schemas import FeatureFlags, PublicConfig, PublicStatus
from app.services.presence_service import QUEUE_KEY
from app.settings import get_settings

router = APIRouter(tags=["system"])
VERSION = "1.1.0"


def _features() -> FeatureFlags:
    settings = get_settings()
    return FeatureFlags(
        chat=settings.feature_chat_enabled,
        matching=settings.feature_matching_enabled,
        connections=settings.feature_connections_enabled,
        games=settings.feature_games_enabled,
    )


@router.get("/v1/config", response_model=PublicConfig)
async def public_config(response: Response) -> PublicConfig:
    """Let the SPA hide a disabled action without guessing.

    The server still enforces every flag. This endpoint is intentionally public
    and contains no secret: only booleans and the public Turnstile site key.
    """
    settings = get_settings()
    response.headers["Cache-Control"] = "no-store"
    return PublicConfig(
        features=_features(),
        turnstile_required=settings.turnstile_required,
        turnstile_site_key=(
            settings.turnstile_site_key if settings.turnstile_enabled else None
        ),
        legal_version=settings.legal_seed_version,
        server_time=now_utc(),
    )


@router.get("/status", response_model=PublicStatus)
async def status(request: Request, response: Response) -> PublicStatus:
    """A status-page friendly summary with no operational detail.

    It reports only the service, version, uptime and whether dependencies answer a
    cheap ping. Incident dashboards can poll this without reading internal data.
    """
    response.headers["Cache-Control"] = "no-store"
    healthy = True
    try:
        await check_database()
    except Exception:
        healthy = False
    try:
        await check_redis()
    except Exception:
        healthy = False
    started_at: datetime = getattr(
        request.app.state,
        "started_at",
        datetime.fromtimestamp(metrics.started_at, UTC),
    )
    uptime = max(0, int((now_utc() - started_at).total_seconds()))
    return PublicStatus(
        status="ok" if healthy else "degraded",
        service="chatter-api",
        version=VERSION,
        started_at=started_at,
        uptime_seconds=uptime,
        server_time=now_utc(),
        features=_features(),
    )


@router.get("/metrics", response_class=PlainTextResponse)
async def prometheus_metrics(request: Request) -> Response:
    """Prometheus text exposition. A configured token makes it private."""
    settings = get_settings()
    if not settings.metrics_enabled:
        return Response(status_code=404)
    if settings.metrics_token:
        header = request.headers.get("authorization", "")
        expected = f"Bearer {settings.metrics_token}"
        if not secrets.compare_digest(header, expected):
            return Response(status_code=404)

    hub = getattr(request.app.state, "hub", None)
    metrics.set_gauge(
        "chatter_ws_connections_local",
        float(getattr(hub, "local_connections", 0) or 0),
    )
    try:
        depth = await get_redis().zcard(QUEUE_KEY)
        metrics.set_gauge("chatter_queue_depth", float(depth))
    except Exception:
        metrics.set_gauge("chatter_queue_depth", -1)
    metrics.set_gauge(
        "chatter_process_uptime_seconds",
        max(0.0, now_utc().timestamp() - metrics.started_at),
    )
    return PlainTextResponse(
        metrics.render(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
        headers={"Cache-Control": "no-store"},
    )
