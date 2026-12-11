"""Conversation Deck endpoint.

Icebreakers are content, not chat state: no row is written, no socket event is
needed, and a failure here can never break an active conversation. The endpoint
still requires a live session so the deck cannot be scraped anonymously and can
be personalised later.
"""

from __future__ import annotations

from fastapi import APIRouter, Query, Response

from app.api.deps import CurrentSession
from app.schemas import IcebreakerDeck, IcebreakerTone
from app.services.icebreaker_service import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    IcebreakerService,
)

router = APIRouter(prefix="/v1/icebreakers", tags=["icebreakers"])


@router.get("", response_model=IcebreakerDeck)
async def read_deck(
    response: Response,
    session: CurrentSession,
    tone: IcebreakerTone = "cozy",
    limit: int = Query(default=DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
) -> IcebreakerDeck:
    response.headers["Cache-Control"] = "no-store"
    return IcebreakerService().deck(session.id, tone, limit)
