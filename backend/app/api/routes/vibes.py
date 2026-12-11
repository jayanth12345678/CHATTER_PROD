"""Curated vibe catalog for onboarding.

Public because onboarding runs before a session cookie exists. The catalog is the
same for everyone and contains no personal data, so there is nothing to authorize.
"""

from __future__ import annotations

from fastapi import APIRouter, Response

from app.schemas import VibeCatalog
from app.services.vibe_service import VibeService

router = APIRouter(prefix="/v1/vibes", tags=["vibes"])


@router.get("", response_model=VibeCatalog)
async def read_vibe_catalog(response: Response) -> VibeCatalog:
    """Serving labels from one place keeps chips and match payloads in sync."""
    response.headers["Cache-Control"] = "no-store"
    return VibeService().catalog()
