"""End a match only after a disconnected person fails to return in the grace window."""

from __future__ import annotations

import asyncio
import logging
import uuid

from app.db.redis import get_redis
from app.db.session import get_session_factory
from app.models.enums import MatchStatus
from app.repositories.matches import MatchRepository
from app.services.match_lifecycle import MatchLifecycle
from app.services.matchmaking_service import MatchmakingService
from app.services.presence_service import PresenceService

logger = logging.getLogger("chatter.grace")
_tasks: set[asyncio.Task] = set()


def schedule_disconnect_check(
    session_id: uuid.UUID,
    match_id: uuid.UUID,
    *,
    grace_seconds: int,
) -> None:
    task = asyncio.create_task(
        _run(session_id, match_id, grace_seconds),
        name=f"grace-{match_id}-{session_id}",
    )
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


def schedule_queue_disconnect_check(
    session_id: uuid.UUID,
    *,
    grace_seconds: int,
) -> None:
    """Hold a queue place through a refresh, but not through a closed tab."""
    task = asyncio.create_task(
        _run_queue(session_id, grace_seconds),
        name=f"queue-grace-{session_id}",
    )
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def _run_queue(session_id: uuid.UUID, grace_seconds: int) -> None:
    try:
        await asyncio.sleep(grace_seconds)
        redis = get_redis()
        if await PresenceService(redis).is_online(session_id):
            return
        # A match made while the browser was away already removed the entry;
        # this call is a no-op in that case.
        await MatchmakingService().dequeue(session_id)
        logger.info(
            "queue entry removed after disconnect grace",
            extra={"session_id": str(session_id)},
        )
    except Exception:
        logger.exception("queue disconnect grace check failed")


async def _run(session_id: uuid.UUID, match_id: uuid.UUID, grace_seconds: int) -> None:
    try:
        await asyncio.sleep(grace_seconds)
        redis = get_redis()
        if await PresenceService(redis).is_online(session_id):
            return
        async with get_session_factory()() as db:
            match = await MatchRepository(db).get(match_id)
            if match is None or match.status != MatchStatus.ACTIVE:
                return
            if session_id not in (match.session_a_id, match.session_b_id):
                return
            await MatchLifecycle(redis).end(
                db,
                match,
                by_session_id=None,
                reason="partner_lost",
            )
            logger.info(
                "match ended after disconnect grace",
                extra={"match_id": str(match_id), "session_id": str(session_id)},
            )
    except Exception:
        logger.exception("disconnect grace check failed")
