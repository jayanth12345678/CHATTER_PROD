"""The single place that ends a match, in PostgreSQL, Redis and both sockets."""

from __future__ import annotations

import logging
import uuid

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import now_utc
from app.models.chat import Match
from app.realtime.channels import ended_event, publish, room_channel
from app.repositories.games import GameRepository
from app.repositories.matches import MatchRepository
from app.services.presence_service import QUEUE_KEY, PresenceService

logger = logging.getLogger("chatter.matches")


class MatchLifecycle:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis
        self._presence = PresenceService(redis)

    async def end(
        self,
        db: AsyncSession,
        match: Match,
        *,
        by_session_id: uuid.UUID | None,
        reason: str,
    ) -> bool:
        ended = await MatchRepository(db).end(
            match, ended_by_session_id=by_session_id, reason=reason
        )
        if not ended:
            return False
        await GameRepository(db).abandon_active_for_match(
            match.id, ended_at=match.ended_at or now_utc()
        )
        await db.commit()

        try:
            pipe = self._redis.pipeline()
            pipe.delete(self._presence.match_key(match.session_a_id))
            pipe.delete(self._presence.match_key(match.session_b_id))
            pipe.zrem(QUEUE_KEY, str(match.session_a_id), str(match.session_b_id))
            await pipe.execute()
            await publish(
                self._redis,
                room_channel(match.id),
                *ended_event(
                    match_id=match.id,
                    reason=reason,
                    ended_by_session_id=by_session_id,
                    ended_at=match.ended_at,  # type: ignore[arg-type]
                    from_connection=match.connection_id is not None,
                ),
            )
        except RedisError:
            logger.error(
                "match ended in PostgreSQL but Redis notification failed",
                exc_info=True,
                extra={"event": "match_end_notify"},
            )
        return True

    async def end_active_for_session(
        self,
        db: AsyncSession,
        session_id: uuid.UUID,
        *,
        reason: str,
        by_session_id: uuid.UUID | None = None,
    ) -> Match | None:
        match = await MatchRepository(db).get_active_for(session_id)
        if match is None:
            return None
        await self.end(db, match, by_session_id=by_session_id, reason=reason)
        return match
