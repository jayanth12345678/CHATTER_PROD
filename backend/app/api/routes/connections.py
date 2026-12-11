"""Saved connections over HTTP.

Keeps and rings are not chat frames: they happen while the lobby is open and
must work even if a socket is reconnecting. The realtime side only announces a
completed connection and opens the private room, so this router stays thin.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentSession, DbSession
from app.schemas import (
    ConnectionKeepRequest,
    ConnectionKeepView,
    ConnectionReportRequest,
    ConnectionReportView,
    ConnectionRingView,
    ConnectionView,
)
from app.services.connection_service import ConnectionService

router = APIRouter(prefix="/v1/connections", tags=["connections"])


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


@router.get("", response_model=list[ConnectionView])
async def list_connections(
    response: Response,
    db: DbSession,
    session: CurrentSession,
) -> list[ConnectionView]:
    """The lobby shelf: active links, their live streak and presence only."""
    _no_store(response)
    return await ConnectionService().views(db, session.id)


@router.post("/keep", response_model=ConnectionKeepView)
async def keep_spark(
    payload: ConnectionKeepRequest,
    response: Response,
    db: DbSession,
    session: CurrentSession,
) -> ConnectionKeepView:
    """Store one private keep.

    Returning `keeping` is the same response whether the other person has not
    answered yet or answered first. That is deliberate: the API must never leak
    a one-sided answer. A full list is a neutral capacity message, not a
    rejection from the other person.
    """
    _no_store(response)
    result = await ConnectionService().keep(db, session, payload.match_id)
    return ConnectionKeepView(
        state=result.state,
        connection_id=result.connection_id,
        message=result.message,
    )


@router.post("/{connection_id}/ring", response_model=ConnectionRingView)
async def ring_connection(
    connection_id: UUID,
    response: Response,
    db: DbSession,
    session: CurrentSession,
) -> ConnectionRingView:
    """Open a normal private room for an active connection.

    Connection rooms are not queue matches. Both people must be online and free,
    so a ring cannot create an empty room or pull someone out of another chat.
    """
    _no_store(response)
    match_id = await ConnectionService().ring(db, session, connection_id)
    return ConnectionRingView(match_id=match_id)


@router.post(
    "/{connection_id}/report", response_model=ConnectionReportView
)
async def report_connection(
    connection_id: UUID,
    payload: ConnectionReportRequest,
    response: Response,
    db: DbSession,
    session: CurrentSession,
) -> ConnectionReportView:
    """Report or block a saved connection without an open chat.

    A saved link is still a relationship with a person. Safety must be reachable
    from the lobby even after the original conversation ended. The report uses
    the latest room's evidence snapshot; a block also prevents future pairing.
    """
    _no_store(response)
    state = await ConnectionService().report(
        db,
        session,
        connection_id,
        category=payload.category,
        note=payload.note,
        block=payload.block,
    )
    return ConnectionReportView(state=state)


@router.delete("/{connection_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_connection(
    connection_id: UUID,
    response: Response,
    db: DbSession,
    session: CurrentSession,
) -> Response:
    """Remove a saved link silently for both people.

    "Silent" is the product promise: no rejection event reaches the other person.
    A pending keep is withdrawn (the Spark becomes open again); an active link is
    tombstoned so the same Spark cannot re-open for the pair. Removal is blocked
    while a room opened from this connection is active, so nobody loses a live
    chat by accident.
    """
    _no_store(response)
    await ConnectionService().remove(db, session, connection_id)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response
