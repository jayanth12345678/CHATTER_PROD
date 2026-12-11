"""Periodic cleanup for stale presence, queue entries and abandoned matches."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta

from app.core.security import now_utc
from app.db.redis import get_redis
from app.db.session import get_session_factory
from app.models.enums import MatchStatus
from app.repositories.connections import ConnectionRepository
from app.repositories.matches import MatchRepository
from app.services.game_service import GameService
from app.services.matchmaking_service import MatchmakingService
from app.services.retention_service import RetentionService
from app.settings import get_settings

logger = logging.getLogger("chatter.maintenance")


async def _claim_retention(now) -> bool:
    settings = get_settings()
    if (
        not settings.retention_enabled
        or settings.is_test
        or now.hour < settings.retention_sweep_hour_utc
    ):
        return False
    key = f"chatter:retention:{now.date().isoformat()}"
    try:
        claimed = await get_redis().set(key, "1", nx=True, ex=3 * 24 * 60 * 60)
    except Exception:
        logger.warning("retention claim failed", exc_info=True)
        return False
    return bool(claimed)


async def maintenance_loop(stop: asyncio.Event) -> None:
    service = MatchmakingService()
    settings = get_settings()
    while not stop.is_set():
        try:
            await asyncio.wait_for(
                stop.wait(), timeout=settings.maintenance_interval_seconds
            )
            break
        except TimeoutError:
            pass

        try:
            presence_removed, queue_removed = await service.purge_stale()
            now = now_utc()
            retention_counts: dict[str, int] | None = None
            if await _claim_retention(now):
                async with get_session_factory()() as db:
                    retention_counts = await RetentionService().run(db, now=now)
                    await db.commit()
                logger.info(
                    "daily retention complete",
                    extra={
                        "event": " ".join(
                            f"{key}={value}"
                            for key, value in retention_counts.items()
                        )
                    },
                )
            ended = 0
            connections_removed = 0
            games_closed = 0
            cutoff = now - timedelta(minutes=3)
            async with get_session_factory()() as db:
                connections_removed = await ConnectionRepository(db).purge_dead(
                    now_utc()
                )
                await db.commit()
                games_closed = await GameService().sweep(db)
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
                or games_closed
                or retention_counts
            ):
                logger.info(
                    "maintenance sweep",
                    extra={
                        "event": (
                            f"presence={presence_removed} "
                            f"queue={queue_removed} matches={ended} "
                            f"connections={connections_removed} "
                            f"games={games_closed}"
                        )
                    },
                )
        except Exception:
            logger.exception("maintenance sweep failed")
