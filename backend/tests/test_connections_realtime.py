"""Saved connections: mutual keeps, private rooms, streaks, and safety hooks."""

from __future__ import annotations

import asyncio
import json
import uuid

import asyncpg
import pytest
from sqlalchemy.engine import make_url
from websockets.sync.client import connect

from conftest import (
    API_PORT,
    TEST_DATABASE_URL,
    make_session,
    ws_headers,
    Socket,
)

pytestmark = pytest.mark.usefixtures("api")

WS_URL = f"ws://127.0.0.1:{API_PORT}/ws"


def open_socket(http, name: str) -> Socket:
    ws = connect(
        WS_URL,
        additional_headers=ws_headers(http),
        max_size=16 * 1024,
        open_timeout=10,
    )
    socket = Socket(ws, name)
    socket.send("hello", {"client_version": "1.0"})
    hello = socket.until("hello.ack")
    assert hello["payload"]["session"]["display_name"]
    socket.hello = hello
    return socket


def match_pair(a: Socket, b: Socket) -> dict:
    a.send("queue.join")
    a.until("queue.joined")
    b.send("queue.join")
    matched_b = b.until("queue.matched")
    matched_a = a.until("queue.matched")
    assert matched_a["payload"]["match_id"] == matched_b["payload"]["match_id"]
    return matched_a["payload"]


def send_message(socket: Socket, body: str) -> None:
    socket.send(
        "chat.message",
        {"client_msg_id": str(uuid.uuid4()), "body": body},
    )


def collect(socket: Socket, required: set[str], *, limit: int = 15) -> list[dict]:
    seen: list[dict] = []
    for _ in range(limit):
        frame = socket.recv()
        seen.append(frame)
        if required <= {item["type"] for item in seen}:
            return seen
    raise AssertionError(f"{socket.name} never received {required}: {seen}")


async def fetchval(query: str, *args):
    url = make_url(TEST_DATABASE_URL)
    connection = await asyncpg.connect(
        host=url.host,
        port=url.port,
        user=url.username,
        password=url.password,
        database=url.database,
    )
    try:
        return await connection.fetchval(query, *args)
    finally:
        await connection.close()


def make_spark(a: Socket, b: Socket) -> str:
    """Run a full short chat, end it, and complete the mutual yes."""
    match = match_pair(a, b)
    match_id = match["match_id"]

    send_message(a, "one message from A")
    b.until("chat.message")
    a.until("chat.message")
    send_message(b, "one message from B")
    a.until("chat.message")
    b.until("chat.message")

    a.send("chat.end", {"reason": "leave"})
    a.until("chat.ended")
    b.until("chat.ended")

    a.send("vibe.rate", {"match_id": match_id, "verdict": "would", "tags": []})
    collect(a, {"ack", "vibe.rated"})
    b.send("vibe.rate", {"match_id": match_id, "verdict": "would", "tags": []})
    collect(b, {"ack", "vibe.rated", "spark.created"})
    a.until("spark.created")
    return match_id


def keep(http, match_id: str):
    return http.post("/v1/connections/keep", json={"match_id": match_id})


def test_spark_keep_ring_streak_and_remove():
    http_a, _ = make_session("ConnA")
    http_b, _ = make_session("ConnB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_id = make_spark(a, b)

        # One-sided keep is stored but invisible to the other person.
        kept_a = keep(http_a, match_id)
        assert kept_a.status_code == 200
        body_a = kept_a.json()
        assert body_a["state"] == "keeping"
        connection_id = body_a["connection_id"]
        assert connection_id

        me_a = http_a.get("/v1/sessions/me").json()
        me_b = http_b.get("/v1/sessions/me").json()
        assert me_a["spark"]["connection_state"] == "keeping"
        assert me_a["connections"] == []
        assert me_b["spark"]["connection_state"] == "open"
        assert me_b["spark"]["connection_id"] is None
        assert me_b["connections"] == []
        b.expect_no("connection.ready", timeout=0.4)

        # The second keep activates the same row for both people.
        kept_b = keep(http_b, match_id)
        assert kept_b.status_code == 200
        body_b = kept_b.json()
        assert body_b["state"] == "connected"
        assert body_b["connection_id"] == connection_id

        ready_a = a.until("connection.ready")
        ready_b = b.until("connection.ready")
        assert ready_a["payload"]["connection_id"] == connection_id
        assert ready_b["payload"]["connection_id"] == connection_id
        assert ready_a["payload"]["partner"]["display_name"] == "ConnB"
        assert ready_b["payload"]["partner"]["display_name"] == "ConnA"

        list_a = http_a.get("/v1/connections").json()
        list_b = http_b.get("/v1/connections").json()
        assert len(list_a) == len(list_b) == 1
        assert list_a[0]["id"] == connection_id
        assert list_a[0]["partner_name"] == "ConnB"
        assert list_a[0]["streak_days"] == 0
        assert list_a[0]["streak_today"] is False
        assert list_a[0]["online"] is True

        # Ringing opens a normal private room without touching the queue.
        ring = http_a.post(f"/v1/connections/{connection_id}/ring")
        assert ring.status_code == 200, ring.text
        ring_match_id = ring.json()["match_id"]
        room_a = a.until("connection.matched")
        room_b = b.until("connection.matched")
        assert room_a["payload"]["match_id"] == ring_match_id
        assert room_b["payload"]["match_id"] == ring_match_id
        assert room_a["payload"]["context"]["connection"] is True
        assert room_b["payload"]["context"]["connection"] is True

        # A UTC day counts only after both people spoke in the room.
        send_message(a, "hello again")
        b.until("chat.message")
        a.until("chat.message")
        send_message(b, "hey again")
        a.until("chat.message")
        b.until("chat.message")

        list_a = http_a.get("/v1/connections").json()
        list_b = http_b.get("/v1/connections").json()
        assert list_a[0]["streak_days"] == 1
        assert list_a[0]["streak_today"] is True
        assert list_b[0]["streak_days"] == 1
        assert list_b[0]["streak_today"] is True

        # A connection room closes like any chat but never asks for a note.
        a.send("chat.end", {"reason": "leave"})
        ended_a = a.until("chat.ended")
        ended_b = b.until("chat.ended")
        assert ended_a["payload"]["from_connection"] is True
        assert ended_b["payload"]["from_connection"] is True
        assert ended_a["payload"]["rating_eligible"] is False
        assert ended_b["payload"]["rating_eligible"] is False
        assert ended_a["payload"]["rating_reason"] == "connection_chat"

        # The saved link and streak survive the room.
        list_a = http_a.get("/v1/connections").json()
        assert len(list_a) == 1
        assert list_a[0]["streak_days"] == 1

        removed = http_a.delete(f"/v1/connections/{connection_id}")
        assert removed.status_code == 204
        assert http_a.get("/v1/connections").json() == []
        assert http_b.get("/v1/connections").json() == []
        # Removal is final for the pair, not a way to re-open the same Spark.
        assert http_a.get("/v1/sessions/me").json()["spark"] is None
        assert http_b.get("/v1/sessions/me").json()["spark"] is None
        revived = keep(http_a, match_id)
        assert revived.status_code == 409
        assert revived.json()["error"]["code"] == "CONNECTION_UNAVAILABLE"
    finally:
        for socket in (a, b):
            if socket is not None:
                socket.close()
        http_a.close()
        http_b.close()


def test_report_freezes_the_connection_and_ringing_stops():
    http_a, _ = make_session("FreezeA")
    http_b, _ = make_session("FreezeB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_id = make_spark(a, b)
        assert keep(http_a, match_id).json()["state"] == "keeping"
        kept_b = keep(http_b, match_id)
        assert kept_b.json()["state"] == "connected"
        connection_id = kept_b.json()["connection_id"]
        a.until("connection.ready")
        b.until("connection.ready")

        ring = http_a.post(f"/v1/connections/{connection_id}/ring")
        assert ring.status_code == 200, ring.text
        a.until("connection.matched")
        b.until("connection.matched")

        a.send(
            "chat.report",
            {"category": "spam", "note": "connection safety test", "block": False},
        )
        ended_a = a.until("chat.ended")
        ended_b = b.until("chat.ended")
        assert ended_a["payload"]["from_connection"] is True
        assert ended_b["payload"]["from_connection"] is True

        # Frozen means gone from both shelves and unusable for a new room.
        assert http_a.get("/v1/connections").json() == []
        assert http_b.get("/v1/connections").json() == []
        assert http_a.get("/v1/sessions/me").json()["spark"] is None
        status = asyncio.run(
            fetchval(
                "SELECT status FROM saved_connections WHERE id = $1",
                connection_id,
            )
        )
        assert status == "frozen"
        blocked_ring = http_b.post(f"/v1/connections/{connection_id}/ring")
        assert blocked_ring.status_code == 409
        assert blocked_ring.json()["error"]["code"] == "CONNECTION_UNAVAILABLE"
    finally:
        for socket in (a, b):
            if socket is not None:
                socket.close()
        http_a.close()
        http_b.close()


def test_lobby_report_freezes_without_an_open_room():
    http_a, _ = make_session("LobbyReportA")
    http_b, _ = make_session("LobbyReportB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_id = make_spark(a, b)
        keep(http_a, match_id)
        connection_id = keep(http_b, match_id).json()["connection_id"]
        a.until("connection.ready")
        b.until("connection.ready")

        # Safety stays reachable from the shelf after the room ended.
        response = http_a.post(
            f"/v1/connections/{connection_id}/report",
            json={
                "category": "harassment",
                "note": "shelf report",
                "block": False,
            },
        )
        assert response.status_code == 200, response.text
        assert response.json()["state"] == "reported"
        assert http_a.get("/v1/connections").json() == []
        assert http_b.get("/v1/connections").json() == []
        assert http_a.get("/v1/sessions/me").json()["spark"] is None

        evidence = asyncio.run(
            fetchval(
                "SELECT evidence FROM reports WHERE match_id = $1 "
                "ORDER BY created_at DESC LIMIT 1",
                match_id,
            )
        )
        assert evidence is not None
        if isinstance(evidence, str):
            evidence = json.loads(evidence)
        assert "messages" in evidence
    finally:
        for socket in (a, b):
            if socket is not None:
                socket.close()
        http_a.close()
        http_b.close()


def test_lobby_block_severs_the_connection_and_blocks_the_partner():
    http_a, _ = make_session("LobbyBlockA")
    http_b, _ = make_session("LobbyBlockB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_id = make_spark(a, b)
        keep(http_a, match_id)
        kept_b = keep(http_b, match_id)
        connection_id = kept_b.json()["connection_id"]
        a.until("connection.ready")
        b.until("connection.ready")

        response = http_a.post(
            f"/v1/connections/{connection_id}/report",
            json={"category": "spam", "note": None, "block": True},
        )
        assert response.status_code == 200, response.text
        assert response.json()["state"] == "blocked"
        assert http_a.get("/v1/connections").json() == []
        assert http_b.get("/v1/connections").json() == []
        assert asyncio.run(
            fetchval(
                "SELECT count(*) FROM saved_connections WHERE id = $1",
                connection_id,
            )
        ) == 0
        assert asyncio.run(
            fetchval(
                "SELECT count(*) FROM blocks WHERE blocker_session_id = $1",
                uuid.UUID(a.hello["payload"]["session"]["id"]),
            )
        ) == 1
    finally:
        for socket in (a, b):
            if socket is not None:
                socket.close()
        http_a.close()
        http_b.close()


def test_block_severs_the_connection_row():
    http_a, _ = make_session("SeverA")
    http_b, _ = make_session("SeverB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_id = make_spark(a, b)
        keep(http_a, match_id)
        kept_b = keep(http_b, match_id)
        connection_id = kept_b.json()["connection_id"]
        a.until("connection.ready")
        b.until("connection.ready")

        ring = http_a.post(f"/v1/connections/{connection_id}/ring")
        assert ring.status_code == 200, ring.text
        a.until("connection.matched")
        b.until("connection.matched")

        a.send("chat.block", {})
        a.until("chat.ended")
        b.until("chat.ended")

        remaining = asyncio.run(
            fetchval(
                "SELECT count(*) FROM saved_connections WHERE id = $1",
                connection_id,
            )
        )
        assert remaining == 0
        assert http_a.get("/v1/connections").json() == []
        assert http_b.get("/v1/connections").json() == []
    finally:
        for socket in (a, b):
            if socket is not None:
                socket.close()
        http_a.close()
        http_b.close()


def test_pending_keep_is_private_and_can_be_withdrawn():
    http_a, _ = make_session("WithdrawA")
    http_b, _ = make_session("WithdrawB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_id = make_spark(a, b)

        kept = keep(http_a, match_id)
        assert kept.status_code == 200
        connection_id = kept.json()["connection_id"]
        assert connection_id

        # The other person cannot see or delete a keep they do not own.
        hidden = http_b.delete(f"/v1/connections/{connection_id}")
        assert hidden.status_code == 404
        assert hidden.json()["error"]["code"] == "CONNECTION_NOT_FOUND"
        me_b = http_b.get("/v1/sessions/me").json()
        assert me_b["spark"]["connection_state"] == "open"
        assert me_b["spark"]["connection_id"] is None

        # Withdrawing is private and returns the Spark to its open offer state.
        withdrawn = http_a.delete(f"/v1/connections/{connection_id}")
        assert withdrawn.status_code == 204
        me_a = http_a.get("/v1/sessions/me").json()
        assert me_a["spark"]["connection_state"] == "open"
        assert me_a["spark"]["connection_id"] is None
        assert http_a.get("/v1/connections").json() == []

        # Both can keep again later; a fresh row is created.
        first = keep(http_a, match_id)
        second = keep(http_b, match_id)
        assert first.json()["state"] == "keeping"
        assert second.json()["state"] == "connected"
        assert second.json()["connection_id"] != connection_id
        a.until("connection.ready")
        b.until("connection.ready")
    finally:
        for socket in (a, b):
            if socket is not None:
                socket.close()
        http_a.close()
        http_b.close()


def test_ringing_stops_when_either_person_is_busy():
    http_a, _ = make_session("BusyA")
    http_b, _ = make_session("BusyB")
    http_c, _ = make_session("BusyC")
    a = b = c = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        c = open_socket(http_c, "C")
        match_id = make_spark(a, b)
        keep(http_a, match_id)
        connected = keep(http_b, match_id)
        connection_id = connected.json()["connection_id"]
        a.until("connection.ready")
        b.until("connection.ready")

        # A is now in an ordinary queue chat, so B cannot pull them out.
        a.send("queue.join")
        a.until("queue.joined")
        c.send("queue.join")
        c.until("queue.matched")
        a.until("queue.matched")

        busy = http_b.post(f"/v1/connections/{connection_id}/ring")
        assert busy.status_code == 409
        assert busy.json()["error"]["code"] == "PARTNER_BUSY"

        a.send("chat.end", {"reason": "leave"})
        a.until("chat.ended")
        c.until("chat.ended")

        # Once A is free again the same connection opens a fresh private room.
        ring = http_b.post(f"/v1/connections/{connection_id}/ring")
        assert ring.status_code == 200, ring.text
        room_a = a.until("connection.matched")
        room_b = b.until("connection.matched")
        assert room_a["payload"]["match_id"] == ring.json()["match_id"]
        assert room_b["payload"]["match_id"] == ring.json()["match_id"]
        assert room_a["payload"]["context"]["connection"] is True
    finally:
        for socket in (a, b, c):
            if socket is not None:
                socket.close()
        http_a.close()
        http_b.close()
        http_c.close()
