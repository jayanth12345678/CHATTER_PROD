"""Periodic cleanup for stale presence, queue entries and abandoned matches."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta

from app.core.security import now_utc
from app.db.session import get_session_factory
from app.models.enums import MatchStatus
from app.repositories.connections import ConnectionRepository
from app.repositories.matches import MatchRepository
from app.services.matchmaking_service import MatchmakingService

logger = logging.getLogger("chatter.maintenance")


async def maintenance_loop(stop: asyncio.Event) -> None:
    service = MatchmakingService()
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=60)
            break
        except TimeoutError:
            pass

        try:
            presence_removed, queue_removed = await service.purge_stale()
            ended = 0
            connections_removed = 0
            cutoff = now_utc() - timedelta(minutes=3)
            async with get_session_factory()() as db:
                connections_removed = await ConnectionRepository(db).purge_dead(
                    now_utc()
                )
                await db.commit()
                matches = await MatchRepository(db).stale_active_matches(cutoff)
                for match in matches:
                    if match.status != MatchStatus.ACTIVE:
                        continue
                    if await service.end_if_both_offline(db, match):
                        ended += 1
            if (
                presence_removed
                or queue_removed
                or ended
                or connections_removed
            ):
                logger.info(
                    "maintenance sweep",
                    extra={
                        "event": (
                            f"presence={presence_removed} "
                            f"queue={queue_removed} matches={ended} "
                            f"connections={connections_removed}"
                        )
                    },
                )
        except Exception:
            logger.exception("maintenance sweep failed")
