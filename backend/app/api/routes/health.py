"""Liveness and readiness. Readiness fails loudly instead of lying with 200."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Response, status

from app.db.redis import check_redis
from app.db.session import check_database

logger = logging.getLogger("chatter.health")
router = APIRouter(tags=["health"])


@router.get("/health/live")
async def live() -> dict[str, str]:
    return {"status": "ok", "service": "chatter-api"}


@router.get("/health/ready")
async def ready(response: Response) -> dict[str, str]:
    checks: dict[str, str] = {}
    healthy = True
    try:
        await check_database()
        checks["database"] = "ok"
    except Exception:
        logger.exception("database readiness failed")
        checks["database"] = "unavailable"
        healthy = False
    try:
        await check_redis()
        checks["redis"] = "ok"
    except Exception:
        logger.exception("redis readiness failed")
        checks["redis"] = "unavailable"
        healthy = False

    response.status_code = (
        status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE
    )
    response.headers["Cache-Control"] = "no-store"
    return {"status": "ok" if healthy else "degraded", **checks}
