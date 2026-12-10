"""Publish one or more new legal versions from a JSON file.

Usage:
    python -m scripts.publish_legal --file policies/2027-01.json

The file is a JSON array (or a single object) in the shape of
`LegalPublishInput`. Publishing sets older versions of the same slug to
non-current, so every session is asked to accept the new version before it can
join the queue again.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
from pathlib import Path

from app.core.logging import configure_logging
from app.db.session import dispose_engine, get_session_factory
from app.schemas import LegalPublishInput
from app.services.legal_service import LegalService

logger = logging.getLogger("chatter.scripts.publish_legal")


async def publish_file(path: Path) -> list[str]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = raw if isinstance(raw, list) else [raw]
    documents = [LegalPublishInput.model_validate(item) for item in items]
    published: list[str] = []
    async with get_session_factory()() as db:
        for document in documents:
            await LegalService().publish(db, document)
            published.append(f"{document.slug}@{document.version}")
    return published


def main() -> None:
    parser = argparse.ArgumentParser(description="Publish versioned legal content.")
    parser.add_argument(
        "--file", required=True, type=Path, help="JSON file to publish."
    )
    args = parser.parse_args()
    configure_logging()
    if not args.file.is_file():
        raise SystemExit(f"No such file: {args.file}")
    asyncio.run(_run(args.file))


async def _run(path: Path) -> None:
    try:
        published = await publish_file(path)
        print("Published: " + ", ".join(published))
    finally:
        await dispose_engine()


if __name__ == "__main__":
    main()
