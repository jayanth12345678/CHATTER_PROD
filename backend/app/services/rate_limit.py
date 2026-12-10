"""Redis counters for abuse limits. Failures open the gate and are logged."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from redis.asyncio import Redis
from redis.exceptions import RedisError

logger = logging.getLogger("chatter.rate_limit")


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    retry_after_ms: int | None = None


class RateLimiter:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def hit(
        self,
        *,
        bucket: str,
        identity: str,
        limit: int,
        window_seconds: int,
    ) -> RateLimitResult:
        key = f"chatter:rate:{bucket}:{identity}"
        try:
            pipe = self._redis.pipeline()
            pipe.incr(key)
            pipe.ttl(key)
            count, ttl = await pipe.execute()
            if int(ttl) < 0:
                await self._redis.expire(key, window_seconds)
                ttl = window_seconds
            if int(count) > limit:
                retry_ms = max(int(ttl), 1) * 1000
                return RateLimitResult(allowed=False, retry_after_ms=retry_ms)
            return RateLimitResult(allowed=True)
        except RedisError:
            logger.warning("rate limiter unavailable; allowing request", exc_info=True)
            return RateLimitResult(allowed=True)
