"""SQL for versioned legal documents."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import now_utc
from app.models.legal import LegalDocument
from app.schemas import LegalPublishInput


class LegalRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def list_current(self) -> list[LegalDocument]:
        result = await self._db.execute(
            select(LegalDocument)
            .where(LegalDocument.is_current.is_(True))
            .order_by(LegalDocument.slug)
        )
        return list(result.scalars().all())

    async def get_current(self, slug: str) -> LegalDocument | None:
        result = await self._db.execute(
            select(LegalDocument).where(
                LegalDocument.slug == slug,
                LegalDocument.is_current.is_(True),
            )
        )
        return result.scalar_one_or_none()

    async def version_exists(self, slug: str, version: str) -> bool:
        result = await self._db.execute(
            select(LegalDocument.id).where(
                LegalDocument.slug == slug,
                LegalDocument.version == version,
            )
        )
        return result.scalar_one_or_none() is not None

    async def publish(self, document: LegalPublishInput) -> LegalDocument:
        current = await self.list_current()
        for existing in current:
            if existing.slug == document.slug:
                existing.is_current = False

        row = LegalDocument(
            slug=document.slug,
            title=document.title,
            summary=document.summary,
            version=document.version,
            highlights=[highlight.model_dump() for highlight in document.highlights],
            sections=[section.model_dump() for section in document.sections],
            requires_consent=document.requires_consent,
            is_current=True,
            effective_at=document.effective_at,
            published_at=now_utc(),
        )
        self._db.add(row)
        await self._db.flush()
        return row

    async def all_versions(self, slug: str) -> list[LegalDocument]:
        result = await self._db.execute(
            select(LegalDocument)
            .where(LegalDocument.slug == slug)
            .order_by(LegalDocument.published_at.desc())
        )
        return list(result.scalars().all())
