"""Publish the shipped legal content into the database.

Usage:
    python -m scripts.seed_legal              # publish anything missing
    python -m scripts.seed_legal --if-missing # same, explicitly for containers

The database is the source of truth. This file is only the initial publication
and a convenient local bootstrap; real policy changes use `publish_legal` with a
JSON file so the change is reviewable.
"""

from __future__ import annotations

import argparse
import asyncio
import logging

from sqlalchemy import select

from app.core.logging import configure_logging
from app.db.session import dispose_engine, get_session_factory
from app.legal_content import LEGAL_CONTENT
from app.models.legal import LegalDocument
from app.repositories.legal import LegalRepository
from app.schemas import LegalPublishInput
from app.services.legal_service import LegalService
from app.settings import get_settings

logger = logging.getLogger("chatter.scripts.seed_legal")


async def seed(*, if_missing: bool) -> int:
    published = 0
    async with get_session_factory()() as db:
        current = await LegalRepository(db).list_current()
        current_by_slug = {document.slug: document for document in current}
        required = set(get_settings().required_legal_slugs)

        if if_missing and required.issubset(current_by_slug):
            logger.info("legal documents already present; nothing to do")
            return 0

        for raw in LEGAL_CONTENT:
            document = LegalPublishInput.model_validate(raw)
            existing = current_by_slug.get(document.slug)
            if if_missing and existing is not None:
                continue
            repo = LegalRepository(db)
            if await repo.version_exists(document.slug, document.version):
                logger.info(
                    "version already published; skipping",
                    extra={"event": f"{document.slug}@{document.version}"},
                )
                continue
            await LegalService().publish(db, document)
            published += 1
            logger.info(
                "published legal document",
                extra={"event": f"{document.slug}@{document.version}"},
            )

        if published == 0:
            # A migration may have left nothing. Fail loudly rather than serve 503s.
            rows = await db.execute(
                select(LegalDocument.slug).where(LegalDocument.is_current.is_(True))
            )
            present = {row[0] for row in rows.all()}
            if not required.issubset(present):
                missing = sorted(required - present)
                raise SystemExit(
                    f"Required legal documents are missing: {', '.join(missing)}"
                )
    return published


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed versioned legal content.")
    parser.add_argument(
        "--if-missing",
        action="store_true",
        help="Do nothing when every required policy already has a current version.",
    )
    args = parser.parse_args()
    configure_logging()
    asyncio.run(_run(args.if_missing))


async def _run(if_missing: bool) -> None:
    try:
        count = await seed(if_missing=if_missing)
        print(f"Seeded {count} legal document version(s).")
    finally:
        await dispose_engine()


if __name__ == "__main__":
    main()
