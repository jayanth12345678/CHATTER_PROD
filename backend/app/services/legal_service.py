"""Business rules for legal documents and consent versions."""

from __future__ import annotations

import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import consent_required, service_unavailable
from app.core.security import now_utc
from app.models.legal import LegalDocument
from app.repositories.legal import LegalRepository
from app.repositories.sessions import SessionRepository
from app.schemas import Acceptance, LegalBundle, LegalDocumentOut, LegalPublishInput
from app.settings import get_settings

logger = logging.getLogger("chatter.legal")


class LegalService:
    def __init__(self) -> None:
        self._settings = get_settings()

    async def bundle(self, db: AsyncSession) -> LegalBundle:
        documents = await LegalRepository(db).list_current()
        if not documents:
            raise service_unavailable("Policies have not been published yet.")

        available = {document.slug for document in documents}
        missing = [
            slug
            for slug in self._settings.required_legal_slugs
            if slug not in available
        ]
        if missing:
            logger.error(
                "required legal documents missing", extra={"event": ",".join(missing)}
            )
            raise service_unavailable("Required policies are temporarily unavailable.")

        required = [
            document.slug
            for document in documents
            if document.slug in self._settings.required_legal_slugs
        ]
        return LegalBundle(
            documents=[
                LegalDocumentOut.model_validate(document) for document in documents
            ],
            required=required,
            server_time=now_utc(),
        )

    async def document(self, db: AsyncSession, slug: str) -> LegalDocument | None:
        return await LegalRepository(db).get_current(slug)

    async def validate_acceptance(
        self, db: AsyncSession, accepted: list[Acceptance]
    ) -> list[LegalDocument]:
        documents = await LegalRepository(db).list_current()
        current_required = [
            document
            for document in documents
            if document.slug in self._settings.required_legal_slugs
        ]
        provided = {item.slug: item.version for item in accepted}
        missing = [
            document.slug
            for document in current_required
            if provided.get(document.slug) != document.version
        ]
        if missing:
            raise consent_required(sorted(missing))
        return current_required

    async def consent_status(
        self, db: AsyncSession, session_id: uuid.UUID
    ) -> tuple[bool, list[str]]:
        documents = await LegalRepository(db).list_current()
        required = [
            document
            for document in documents
            if document.slug in self._settings.required_legal_slugs
        ]
        consents = await SessionRepository(db).consents_for(session_id)
        accepted_ids = {consent.document_id for consent in consents}
        missing = [
            document.slug for document in required if document.id not in accepted_ids
        ]
        return (not missing, sorted(missing))

    async def assert_consent_current(
        self, db: AsyncSession, session_id: uuid.UUID
    ) -> None:
        current, missing = await self.consent_status(db, session_id)
        if not current:
            raise consent_required(missing)

    async def publish(
        self, db: AsyncSession, document: LegalPublishInput
    ) -> LegalDocument:
        repo = LegalRepository(db)
        if await repo.version_exists(document.slug, document.version):
            raise ValueError(
                f"Version {document.version} of {document.slug} already exists."
            )
        row = await repo.publish(document)
        await db.commit()
        logger.info(
            "legal document published",
            extra={"event": f"{document.slug}@{document.version}"},
        )
        return row
