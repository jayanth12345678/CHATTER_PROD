"""Retention job. The API also runs this daily; the CLI is for manual and dry runs.

    python -m scripts.retention
    python -m scripts.retention --dry-run

The database work runs in one transaction. `--dry-run` deletes, reports counts,
then rolls back, so it is safe to point at production. Redis stale keys are
removed after a successful commit; Redis failures do not roll back database
retention.
"""

from __future__ import annotations

import argparse
import asyncio
import logging

from app.core.logging import configure_logging
from app.core.security import now_utc
from app.db.redis import close_redis
from app.db.session import dispose_engine, get_session_factory
from app.services.matchmaking_service import MatchmakingService
from app.services.retention_service import RetentionService

logger = logging.getLogger("chatter.scripts.retention")


async def run(*, dry_run: bool) -> dict[str, int]:
    now = now_utc()
    async with get_session_factory()() as db:
        counts = await RetentionService().run(db, now=now)
        if dry_run:
            await db.rollback()
        else:
            await db.commit()

    if not dry_run:
        try:
            presence_removed, queue_removed = await MatchmakingService().purge_stale()
            counts["presence_keys"] = presence_removed
            counts["queue_keys"] = queue_removed
        except Exception:
            logger.warning(
                "redis cleanup failed; database retention committed", exc_info=True
            )
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Delete data past its retention window."
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Report counts, change nothing."
    )
    args = parser.parse_args()
    configure_logging()
    asyncio.run(_run(args.dry_run))


async def _run(dry_run: bool) -> None:
    try:
        counts = await run(dry_run=dry_run)
        prefix = "Would delete" if dry_run else "Deleted"
        print(
            f"{prefix}: matches/messages={counts['messages_and_matches']}, "
            f"reports={counts['reports']}, sessions={counts['sessions']}"
        )
    finally:
        await close_redis()
        await dispose_engine()


if __name__ == "__main__":
    main()
