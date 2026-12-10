"""Public, anonymous counters used by the landing page."""

from __future__ import annotations

from fastapi import APIRouter, Response

from app.api.deps import DbSession
from app.schemas import PublicStats
from app.services.matchmaking_service import MatchmakingService

router = APIRouter(prefix="/v1/presence", tags=["presence"])


@router.get("/summary", response_model=PublicStats)
async def summary(db: DbSession, response: Response) -> PublicStats:
    response.headers["Cache-Control"] = "no-store"
    return await MatchmakingService().public_stats(db)
