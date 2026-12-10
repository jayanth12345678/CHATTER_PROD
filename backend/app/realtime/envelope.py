"""Wire envelope. Keep in sync with docs/PROTOCOL.md."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class ClientEvent(StrEnum):
    HELLO = "hello"
    PING = "ping"
    QUEUE_JOIN = "queue.join"
    QUEUE_LEAVE = "queue.leave"
    CHAT_MESSAGE = "chat.message"
    CHAT_TYPING = "chat.typing"
    CHAT_END = "chat.end"
    CHAT_REPORT = "chat.report"
    CHAT_BLOCK = "chat.block"


class ServerEvent(StrEnum):
    HELLO_ACK = "hello.ack"
    MATCH_RESUMED = "match.resumed"
    PONG = "pong"
    ACK = "ack"
    QUEUE_JOINED = "queue.joined"
    QUEUE_LEFT = "queue.left"
    QUEUE_MATCHED = "queue.matched"
    CHAT_MESSAGE = "chat.message"
    CHAT_TYPING = "chat.typing"
    CHAT_ENDED = "chat.ended"
    PRESENCE_UPDATE = "presence.update"
    ERROR = "error"


class Envelope(BaseModel):
    type: str = Field(min_length=1, max_length=40)
    seq: int = Field(ge=1, le=2**31 - 1)
    payload: dict[str, Any] = Field(default_factory=dict)


def encode(event_type: str, seq: int, payload: dict[str, Any] | None = None) -> str:
    return Envelope(
        type=event_type,
        seq=seq,
        payload=payload if payload is not None else {},
    ).model_dump_json()


def decode(raw: str) -> Envelope:
    return Envelope.model_validate_json(raw)
