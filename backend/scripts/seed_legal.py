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
        shipped = {
            raw["slug"]: LegalPublishInput.model_validate(raw) for raw in LEGAL_CONTENT
        }

        # `--if-missing` is the container bootstrap: it skips work only when every
        # shipped version is already current. A version bump in this file therefore
        # reaches an existing deployment on the next restart instead of being
        # silently ignored because the slug already existed.
        if if_missing and all(
            slug in current_by_slug
            and current_by_slug[slug].version == document.version
            for slug, document in shipped.items()
        ):
            logger.info("shipped legal versions are already current; nothing to do")
            return 0

        for slug, document in shipped.items():
            existing = current_by_slug.get(slug)
            if existing is not None and existing.version == document.version:
                logger.info(
                    "version already current; skipping",
                    extra={"event": f"{slug}@{document.version}"},
                )
                continue
            if await LegalRepository(db).version_exists(slug, document.version):
                logger.info(
                    "version already published in history; leaving the current version in place",
                    extra={"event": f"{slug}@{document.version}"},
                )
                continue
            await LegalService().publish(db, document)
            published += 1
            logger.info(
                "published legal document",
                extra={"event": f"{slug}@{document.version}"},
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
