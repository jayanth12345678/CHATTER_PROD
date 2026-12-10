"""Async Redis clients.

Two clients exist for one reason: pub/sub `listen()` blocks indefinitely, so it
must not inherit the 5-second command timeout used to fail fast on normal calls.
"""

from __future__ import annotations

from redis.asyncio import Redis

from app.settings import get_settings

_client: Redis | None = None
_pubsub_client: Redis | None = None


def get_redis() -> Redis:
    global _client
    if _client is None:
        _client = Redis.from_url(
            get_settings().redis_url,
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
            health_check_interval=30,
        )
    return _client


def get_pubsub_redis() -> Redis:
    global _pubsub_client
    if _pubsub_client is None:
        _pubsub_client = Redis.from_url(
            get_settings().redis_url,
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=None,
            health_check_interval=30,
        )
    return _pubsub_client


async def check_redis() -> None:
    await get_redis().ping()


async def close_redis() -> None:
    global _client, _pubsub_client
    if _client is not None:
        await _client.aclose()
    if _pubsub_client is not None:
        await _pubsub_client.aclose()
    _client = None
    _pubsub_client = None
