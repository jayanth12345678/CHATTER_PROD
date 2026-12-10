"""Legal documents are read from PostgreSQL on every request: update the DB, not code."""

from __future__ import annotations

from fastapi import APIRouter, Response

from app.api.deps import DbSession
from app.core.errors import not_found
from app.repositories.legal import LegalRepository
from app.schemas import LegalBundle, LegalDocumentOut
from app.services.legal_service import LegalService

router = APIRouter(prefix="/v1/legal", tags=["legal"])


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


@router.get("", response_model=LegalBundle)
async def legal_bundle(db: DbSession, response: Response) -> LegalBundle:
    _no_store(response)
    return await LegalService().bundle(db)


@router.get("/{slug}", response_model=LegalDocumentOut)
async def legal_document(
    slug: str, db: DbSession, response: Response
) -> LegalDocumentOut:
    _no_store(response)
    document = await LegalRepository(db).get_current(slug)
    if document is None:
        raise not_found("That policy page does not exist.")
    return LegalDocumentOut.model_validate(document)
