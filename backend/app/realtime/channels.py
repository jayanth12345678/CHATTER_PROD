"""Redis pub/sub channel names and one serializer for server events."""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

from redis.asyncio import Redis

USER_PREFIX = "chatter:user:"
ROOM_PREFIX = "chatter:room:"


def user_channel(session_id: uuid.UUID | str) -> str:
    return f"{USER_PREFIX}{session_id}"


def room_channel(match_id: uuid.UUID | str) -> str:
    return f"{ROOM_PREFIX}{match_id}"


def _json_default(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"Cannot serialize {type(value)!r}")


async def publish(
    redis: Redis,
    channel: str,
    event: str,
    payload: dict[str, Any],
) -> None:
    await redis.publish(
        channel,
        json.dumps(
            {"event": event, "payload": payload},
            default=_json_default,
            ensure_ascii=False,
            separators=(",", ":"),
        ),
    )


def message_event(message: Any) -> tuple[str, dict[str, Any]]:
    """Internal room event; the connection resolves `you` vs `stranger` per socket."""
    return (
        "chat.message",
        {
            "message_id": message.seq,
            "seq": message.seq,
            "client_msg_id": message.client_msg_id,
            "sender_session_id": str(message.sender_session_id),
            "body": message.body,
            "ts": message.created_at,
        },
    )


def ended_event(
    *,
    match_id: uuid.UUID,
    reason: str,
    ended_by_session_id: uuid.UUID | None,
    ended_at: datetime,
    from_connection: bool = False,
) -> tuple[str, dict[str, Any]]:
    return (
        "chat.ended",
        {
            "match_id": str(match_id),
            "reason": reason,
            "ended_by_session_id": str(ended_by_session_id)
            if ended_by_session_id
            else None,
            "ended_at": ended_at,
            "from_connection": from_connection,
        },
    )
