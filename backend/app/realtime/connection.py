"""A single authenticated browser socket."""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import TYPE_CHECKING, Any

from fastapi import WebSocket
from redis.asyncio import Redis

from app.core.security import now_utc
from app.db.session import get_session_factory
from app.models.chat import Message
from app.realtime.channels import publish, room_channel
from app.realtime.envelope import encode
from app.services.game_service import GameService
from app.services.matchmaking_service import MatchSnapshot, MatchmakingService
from app.services.rating_service import RatingService
from app.settings import get_settings

if TYPE_CHECKING:
    from app.realtime.hub import PubSubHub

logger = logging.getLogger("chatter.ws")


class SessionConnection:
    def __init__(
        self,
        *,
        websocket: WebSocket,
        session_id: uuid.UUID,
        display_name: str,
        hub: "PubSubHub",
        redis: Redis,
    ) -> None:
        self.websocket = websocket
        self.session_id = session_id
        self.display_name = display_name
        self.hub = hub
        self.redis = redis
        self.connection_id = uuid.uuid4().hex
        self.room_id: uuid.UUID | None = None
        self.consent_current = True
        self._settings = get_settings()
        self._seq = 0
        self._outbound: asyncio.Queue[str | None] = asyncio.Queue(maxsize=300)
        self._sender_task: asyncio.Task | None = None
        self._closed = asyncio.Event()
        self._invalid_frames = 0

    async def start(self) -> None:
        self._sender_task = asyncio.create_task(
            self._sender(), name=f"sender-{self.connection_id[:8]}"
        )

    def _next_seq(self) -> int:
        self._seq += 1
        return self._seq

    async def send_event(
        self, event_type: str, payload: dict[str, Any] | None = None
    ) -> None:
        if self._closed.is_set():
            return
        frame = encode(event_type, self._next_seq(), payload or {})
        self._enqueue(frame)

    async def send_ack(self, client_seq: int, for_type: str) -> None:
        """Ack frames are the documented exception: envelope seq = client seq."""
        if self._closed.is_set():
            return
        self._enqueue(
            encode(
                "ack",
                client_seq,
                {"for": for_type, "accepted": True, "server_ts": now_utc()},
            )
        )

    async def send_error(
        self,
        code: str,
        message: str,
        *,
        for_seq: int | None = None,
        retryable: bool = False,
        retry_after_ms: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        payload: dict[str, Any] = {
            "code": code,
            "message": message,
            "retryable": retryable,
        }
        if for_seq is not None:
            payload["for_seq"] = for_seq
        if retry_after_ms is not None:
            payload["retry_after_ms"] = retry_after_ms
        if details:
            payload["details"] = details
        await self.send_event("error", payload)

    def register_invalid_frame(self) -> int:
        self._invalid_frames += 1
        return self._invalid_frames

    def _enqueue(self, frame: str) -> None:
        try:
            self._outbound.put_nowait(frame)
        except asyncio.QueueFull:
            logger.warning(
                "slow websocket consumer", extra={"session_id": str(self.session_id)}
            )
            asyncio.create_task(self.close(4003, "Too much outbound data."))

    async def _sender(self) -> None:
        while True:
            frame = await self._outbound.get()
            if frame is None:
                break
            try:
                await self.websocket.send_text(frame)
            except Exception:
                self._closed.set()
                break

    async def close(self, code: int, reason: str) -> None:
        if self._closed.is_set():
            return
        self._closed.set()
        try:
            await self.websocket.close(code=code, reason=reason)
        except Exception:
            pass
        try:
            self._outbound.put_nowait(None)
        except asyncio.QueueFull:
            pass

    async def handle_server_event(self, event: str, payload: dict[str, Any]) -> None:
        """Events arriving from Redis, already scoped to this session or room."""
        if event == "session.replaced":
            if payload.get("replaced_by") != self.connection_id:
                await self.close(4005, "Replaced by a newer connection.")
            return

        if event == "match.found":
            raw_match_id = payload.get("match_id")
            if not raw_match_id:
                return
            try:
                match_id = uuid.UUID(str(raw_match_id))
            except ValueError:
                return
            if self.room_id == match_id:
                return
            async with get_session_factory()() as db:
                snapshot = await MatchmakingService().snapshot(db, self.session_id)
            if snapshot is None:
                await self.send_error("NO_MATCH", "That match is no longer available.")
                return
            await self.activate(snapshot, resumed=False)
            return

        if event == "chat.message":
            if payload.get("sender_session_id") == str(self.session_id):
                return
            await self.send_event(
                "chat.message",
                {
                    "message_id": payload.get("message_id"),
                    "seq": payload.get("seq"),
                    "client_msg_id": payload.get("client_msg_id"),
                    "sender": "stranger",
                    "body": payload.get("body"),
                    "ts": payload.get("ts"),
                },
            )
            return

        if event == "chat.typing":
            if payload.get("sender_session_id") == str(self.session_id):
                return
            await self.send_event(
                "chat.typing", {"is_typing": bool(payload.get("is_typing"))}
            )
            return

        if event == "chat.ended":
            ended_by = payload.get("ended_by_session_id")
            if ended_by == str(self.session_id):
                # The actor gets a direct `chat.ended` from the request handler.
                # Receiving the room copy too would duplicate the transition.
                self.hub.leave_room(self)
                self.room_id = None
                return
            frame: dict[str, Any] = {
                "match_id": payload.get("match_id"),
                "reason": payload.get("reason"),
                "by": "system" if not ended_by else "stranger",
                "ended_at": payload.get("ended_at"),
                "from_connection": bool(payload.get("from_connection")),
            }
            frame.update(await self._rating_fields(payload.get("match_id")))
            await self.send_event("chat.ended", frame)
            self.hub.leave_room(self)
            self.room_id = None
            return

        if event == "spark.created":
            # A mutual yes is the only reveal. A one-sided yes never publishes.
            await self.send_event("spark.created", payload)
            return

        if event == "connection.ready":
            # Both people kept the Spark. The lobby can now show the link.
            await self.send_event("connection.ready", payload)
            return

        if event in {
            "game.invited",
            "game.started",
            "game.state",
            "game.result",
            "game.nudged",
            "game.doodle.live",
            "game.doodle.stroke",
            "game.doodle.undo",
            "game.doodle.clear",
            "game.doodle.word",
        }:
            # The state is server-authoritative and shared; the client only adds
            # its own seat by comparing host/guest ids from hello.ack. A nudge is
            # transient and does not touch stored state.
            await self.send_event(event, payload)
            return

        if event == "session.banned":
            await self.close(4007, "This session has been closed.")
            return

        if event == "presence.update":
            await self.send_event(
                "presence.update",
                {
                    "online": bool(payload.get("online")),
                    "grace_seconds": payload.get("grace_seconds"),
                },
            )
            return

        logger.debug("unhandled server event", extra={"event": event})

    async def _rating_fields(self, raw_match_id: Any) -> dict[str, Any]:
        """The partner's own eligibility, computed from stored rows only."""
        try:
            match_id = uuid.UUID(str(raw_match_id))
        except (TypeError, ValueError):
            return {"rating_eligible": False}
        async with get_session_factory()() as db:
            eligibility = await RatingService(self.redis).eligibility_for_match(
                db, match_id, self.session_id
            )
        fields: dict[str, Any] = {"rating_eligible": eligibility.eligible}
        if not eligibility.eligible and eligibility.reason:
            fields["rating_reason"] = eligibility.reason
        return fields

    async def activate(self, snapshot: MatchSnapshot, *, resumed: bool) -> None:
        self.room_id = snapshot.match.id
        self.hub.join_room(self)
        payload = snapshot.payload()
        try:
            async with get_session_factory()() as db:
                game = await GameService(self.redis).open_for_match(
                    db, snapshot.match.id, viewer_session_id=self.session_id
                )
        except Exception:
            logger.warning("could not load open game for resume", exc_info=True)
            game = None
        if game is not None:
            payload["game"] = game
        if resumed:
            await publish(
                self.redis,
                room_channel(snapshot.match.id),
                "presence.update",
                {
                    "online": True,
                    "grace_seconds": self._settings.match_disconnect_grace_seconds,
                },
            )
            await self.send_event("match.resumed", payload)
        elif snapshot.match.connection_id is not None:
            # A saved connection opens a private room directly, without the queue.
            await self.send_event("connection.matched", payload)
        else:
            await self.send_event("queue.matched", payload)

    async def send_chat_message(self, message: Message) -> None:
        await self.send_event(
            "chat.message",
            {
                "message_id": message.seq,
                "seq": message.seq,
                "client_msg_id": message.client_msg_id,
                "sender": "you",
                "body": message.body,
                "ts": message.created_at,
            },
        )

    async def wait_closed(self) -> None:
        await self._closed.wait()

    def finish_match_local(self) -> None:
        """The sender already got a direct `chat.ended`; stop room fan-out."""
        self.hub.leave_room(self)
        self.room_id = None
