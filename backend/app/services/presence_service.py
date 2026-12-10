"""Presence and socket ownership, all transient and Redis-backed."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime

from redis.asyncio import Redis


logger = logging.getLogger("chatter.presence")

QUEUE_KEY = "chatter:queue:global"
ONLINE_KEY = "chatter:presence:online"
OWNER_PREFIX = "chatter:socket:"
MATCH_PREFIX = "chatter:match:"

_OWNER_SWAP = """
local old = redis.call('GET', KEYS[1])
redis.call('SET', KEYS[1], ARGV[1], 'EX', ARGV[2])
return old or ''
"""

_OWNER_REFRESH = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
  redis.call('EXPIRE', KEYS[1], ARGV[2])
  return 1
end
return 0
"""

_OWNER_RELEASE = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
  redis.call('DEL', KEYS[1])
  redis.call('ZREM', KEYS[2], ARGV[2])
  return 1
end
return 0
"""


class PresenceService:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis
        self._ttl = 75

    @staticmethod
    def owner_key(session_id: uuid.UUID | str) -> str:
        return f"{OWNER_PREFIX}{session_id}"

    @staticmethod
    def match_key(session_id: uuid.UUID | str) -> str:
        return f"{MATCH_PREFIX}{session_id}"

    async def claim_owner(
        self, session_id: uuid.UUID, connection_id: str
    ) -> str | None:
        old = await self._redis.eval(
            _OWNER_SWAP, 1, self.owner_key(session_id), connection_id, self._ttl
        )
        return str(old) if old else None

    async def mark_online(self, session_id: uuid.UUID) -> None:
        score = datetime.now(UTC).timestamp() + self._ttl
        await self._redis.zadd(ONLINE_KEY, {str(session_id): score})

    async def heartbeat(self, session_id: uuid.UUID, connection_id: str) -> bool:
        refreshed = await self._redis.eval(
            _OWNER_REFRESH, 1, self.owner_key(session_id), connection_id, self._ttl
        )
        if int(refreshed) == 1:
            await self.mark_online(session_id)
            return True
        return False

    async def release(self, session_id: uuid.UUID, connection_id: str) -> bool:
        released = await self._redis.eval(
            _OWNER_RELEASE,
            2,
            self.owner_key(session_id),
            ONLINE_KEY,
            connection_id,
            str(session_id),
        )
        return int(released) == 1

    async def is_online(self, session_id: uuid.UUID) -> bool:
        return bool(await self._redis.exists(self.owner_key(session_id)))

    async def online_map(self, session_ids: list[uuid.UUID]) -> dict[uuid.UUID, bool]:
        if not session_ids:
            return {}
        keys = [self.owner_key(session_id) for session_id in session_ids]
        values = await self._redis.mget(keys)
        return {
            session_id: value is not None
            for session_id, value in zip(session_ids, values, strict=True)
        }

    async def clear(self, session_id: uuid.UUID) -> None:
        pipe = self._redis.pipeline()
        pipe.delete(self.owner_key(session_id))
        pipe.zrem(ONLINE_KEY, str(session_id))
        await pipe.execute()

    async def online_count(self) -> int:
        now = datetime.now(UTC).timestamp()
        await self._redis.zremrangebyscore(ONLINE_KEY, "-inf", now)
        return int(await self._redis.zcard(ONLINE_KEY))

    async def queue_count(self) -> int:
        return int(await self._redis.zcard(QUEUE_KEY))

    async def online_count_safe(self) -> int:
        try:
            return await self.online_count()
        except Exception:
            logger.warning("presence count unavailable", exc_info=True)
            return 0

    async def queue_count_safe(self) -> int:
        try:
            return await self.queue_count()
        except Exception:
            logger.warning("queue count unavailable", exc_info=True)
            return 0

    @property
    def ttl_seconds(self) -> int:
        return self._ttl
