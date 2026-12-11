"""Session endpoints. Thin HTTP layer over SessionService."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response, status

from app.api.cookies import clear_session_cookie, set_session_cookie
from app.api.deps import CurrentSession, DbSession
from app.core.security import client_ip
from app.schemas import (
    SessionConsentRequest,
    SessionCreateRequest,
    SessionMe,
    SessionPatchRequest,
    SessionPreferencesRequest,
)
from app.services.session_service import SessionService

router = APIRouter(prefix="/v1/sessions", tags=["sessions"])


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


@router.post("", response_model=SessionMe, status_code=status.HTTP_201_CREATED)
async def create_session(
    payload: SessionCreateRequest,
    request: Request,
    response: Response,
    db: DbSession,
) -> SessionMe:
    peer = request.client.host if request.client else None
    ip = client_ip(dict(request.headers), peer)
    service = SessionService()
    session, token = await service.create(db, payload, client_ip=ip)
    set_session_cookie(response, token)
    return await service.me(db, session)


@router.get("/me", response_model=SessionMe)
async def read_me(
    response: Response,
    db: DbSession,
    session: CurrentSession,
) -> SessionMe:
    _no_store(response)
    return await SessionService().me(db, session)


@router.patch("/me", response_model=SessionMe)
async def rename_session(
    payload: SessionPatchRequest,
    response: Response,
    db: DbSession,
    session: CurrentSession,
) -> SessionMe:
    _no_store(response)
    return await SessionService().rename(db, session, payload.display_name)


@router.patch("/me/preferences", response_model=SessionMe)
async def update_preferences(
    payload: SessionPreferencesRequest,
    response: Response,
    db: DbSession,
    session: CurrentSession,
) -> SessionMe:
    """Replace private match preferences without touching the active chat.

    Preferences are editable at any time because Safe Lane must be reversible.
    They only influence queue joins made after this call.
    """
    _no_store(response)
    return await SessionService().set_preferences(db, session, payload)


@router.post("/consent", response_model=SessionMe)
async def accept_current_policies(
    payload: SessionConsentRequest,
    response: Response,
    db: DbSession,
    session: CurrentSession,
) -> SessionMe:
    _no_store(response)
    return await SessionService().reaccept(db, session, payload.accepted)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    db: DbSession,
    session: CurrentSession,
) -> Response:
    await SessionService().logout(db, session)
    clear_session_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response
