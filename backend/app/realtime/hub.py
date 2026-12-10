"""One Redis pub/sub listener per process, routed to local sockets only."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import TYPE_CHECKING

from redis.asyncio import Redis

from app.realtime.channels import ROOM_PREFIX, USER_PREFIX

if TYPE_CHECKING:
    from app.realtime.connection import SessionConnection

logger = logging.getLogger("chatter.hub")


class PubSubHub:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis
        self._connections: dict[str, SessionConnection] = {}
        self._rooms: dict[str, set[str]] = {}
        self._task: asyncio.Task | None = None
        self._stopping = asyncio.Event()
        self._pubsub = None

    @property
    def local_connections(self) -> int:
        return len(self._connections)

    def register(self, connection: "SessionConnection") -> None:
        self._connections[str(connection.session_id)] = connection

    def unregister(self, connection: "SessionConnection") -> None:
        self._connections.pop(str(connection.session_id), None)
        self.leave_room(connection)

    def join_room(self, connection: "SessionConnection") -> None:
        if connection.room_id is None:
            return
        room = self._rooms.setdefault(str(connection.room_id), set())
        room.add(str(connection.session_id))

    def leave_room(self, connection: "SessionConnection") -> None:
        if connection.room_id is None:
            return
        room = self._rooms.get(str(connection.room_id))
        if room is not None:
            room.discard(str(connection.session_id))
            if not room:
                self._rooms.pop(str(connection.room_id), None)

    async def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._listen_forever(), name="pubsub-hub")

    async def stop(self) -> None:
        self._stopping.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
            self._task = None
        if self._pubsub is not None:
            try:
                await self._pubsub.aclose()
            except Exception:
                pass
            self._pubsub = None

    async def _listen_forever(self) -> None:
        while not self._stopping.is_set():
            pubsub = self._redis.pubsub()
            try:
                await pubsub.psubscribe(f"{USER_PREFIX}*", f"{ROOM_PREFIX}*")
                self._pubsub = pubsub
                async for message in pubsub.listen():
                    if self._stopping.is_set():
                        break
                    if message.get("type") != "pmessage":
                        continue
                    await self._dispatch(str(message["channel"]), str(message["data"]))
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning("pub/sub listener disconnected; retrying", exc_info=True)
                await asyncio.sleep(1)
            finally:
                self._pubsub = None
                try:
                    await pubsub.aclose()
                except Exception:
                    pass

    async def _dispatch(self, channel: str, raw: str) -> None:
        try:
            data = json.loads(raw)
            event = str(data["event"])
            payload = data["payload"]
            if not isinstance(payload, dict):
                return
        except (ValueError, KeyError, TypeError):
            logger.warning(
                "ignored malformed pub/sub message", extra={"event": channel}
            )
            return

        if channel.startswith(USER_PREFIX):
            connection = self._connections.get(channel[len(USER_PREFIX) :])
            if connection is not None:
                await connection.handle_server_event(event, payload)
            return

        if channel.startswith(ROOM_PREFIX):
            room = list(self._rooms.get(channel[len(ROOM_PREFIX) :], ()))
            for session_id in room:
                connection = self._connections.get(session_id)
                if connection is not None:
                    await connection.handle_server_event(event, payload)
