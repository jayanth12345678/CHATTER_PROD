"""HTTP dependencies: one database session per request, one cookie identity."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.cookies import session_token_from
from app.core.errors import unauthorized
from app.db.session import get_db
from app.models.sessions import AnonymousSession
from app.services.session_service import SessionService

DbSession = Annotated[AsyncSession, Depends(get_db)]


async def current_session(
    request: Request,
    db: DbSession,
) -> AnonymousSession:
    token = session_token_from(request)
    session = await SessionService().authenticate(db, token)
    if session is None:
        raise unauthorized("Your anonymous session has ended. Start a new one.")
    return session


CurrentSession = Annotated[AnonymousSession, Depends(current_session)]
