"""Post-chat notes over the real WebSocket: private by default, mutual-only Spark."""

from __future__ import annotations

import asyncio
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


def collect(socket: Socket, required: set[str], *, limit: int = 12) -> list[dict]:
    """Read frames until every required event type has arrived."""
    seen: list[dict] = []
    for _ in range(limit):
        frame = socket.recv()
        seen.append(frame)
        if required <= {item["type"] for item in seen}:
            return seen
    raise AssertionError(f"{socket.name} never received {required}: {seen}")


async def scalar(query: str, *args) -> int:
    url = make_url(TEST_DATABASE_URL)
    connection = await asyncpg.connect(
        host=url.host,
        port=url.port,
        user=url.username,
        password=url.password,
        database=url.database,
    )
    try:
        return int(await connection.fetchval(query, *args))
    finally:
        await connection.close()


def test_mutual_would_creates_one_private_spark_and_one_side_stays_silent():
    http_a, _ = make_session("StampsA")
    http_b, _ = make_session("StampsB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match = match_pair(a, b)
        match_id = match["match_id"]

        send_message(a, "one message from A")
        b.until("chat.message")
        a.until("chat.message")
        send_message(b, "one message from B")
        a.until("chat.message")
        b.until("chat.message")

        a.send("chat.end", {"reason": "leave"})
        ended_a = a.until("chat.ended")
        ended_b = b.until("chat.ended")
        assert ended_a["payload"]["match_id"] == match_id
        assert ended_b["payload"]["match_id"] == match_id
        assert ended_a["payload"]["rating_eligible"] is True
        assert ended_b["payload"]["rating_eligible"] is True
        assert "rating_reason" not in ended_a["payload"]

        # A says yes with two stamps. B must learn nothing.
        a.send(
            "vibe.rate",
            {
                "match_id": match_id,
                "verdict": "would",
                "tags": ["funny", "kind"],
            },
        )
        a_frames = collect(a, {"ack", "vibe.rated"})
        rated_a = next(f for f in a_frames if f["type"] == "vibe.rated")
        assert rated_a["payload"]["verdict"] == "would"
        assert rated_a["payload"]["tags"] == ["funny", "kind"]
        assert rated_a["payload"]["already_rated"] is False
        assert "spark" not in rated_a["payload"]
        b.expect_no("spark.created", timeout=0.6)
        b.expect_no("vibe.rated", timeout=0.1)

        # B says yes too, with a quiet stamp. Now both get the Spark.
        b.send(
            "vibe.rate",
            {
                "match_id": match_id,
                "verdict": "would",
                "tags": ["calm"],
            },
        )
        b_frames = collect(b, {"ack", "vibe.rated", "spark.created"})
        a_frames = collect(a, {"spark.created"})
        spark_b = next(f for f in b_frames if f["type"] == "spark.created")
        spark_a = next(f for f in a_frames if f["type"] == "spark.created")
        assert spark_b["payload"]["match_id"] == match_id
        assert spark_b["payload"]["partner"]["display_name"] == "StampsA"
        assert spark_a["payload"]["partner"]["display_name"] == "StampsB"
        assert spark_a["payload"]["expires_at"]
        assert "verdict" not in spark_a["payload"]
        assert "tags" not in spark_a["payload"]

        # A retry returns the stored note and must not notify either person again.
        a.send(
            "vibe.rate",
            {
                "match_id": match_id,
                "verdict": "would",
                "tags": ["funny", "kind"],
            },
        )
        retry_frames = collect(a, {"ack", "vibe.rated"})
        retry = next(f for f in retry_frames if f["type"] == "vibe.rated")
        assert retry["payload"]["already_rated"] is True
        assert retry["payload"]["tags"] == ["funny", "kind"]
        a.expect_no("spark.created", timeout=0.4)
        b.expect_no("spark.created", timeout=0.2)

        assert asyncio.run(
            scalar("SELECT count(*) FROM vibe_ratings WHERE match_id = $1", match_id)
        ) == 2
        assert asyncio.run(
            scalar(
                """
                SELECT count(*)
                FROM vibe_rating_tags t
                JOIN vibe_ratings r ON r.id = t.rating_id
                WHERE r.match_id = $1
                """,
                match_id,
            )
        ) == 3
        assert asyncio.run(
            scalar("SELECT count(*) FROM sparks WHERE match_id = $1", match_id)
        ) == 1

        me_a = http_a.get("/v1/sessions/me").json()
        assert me_a["session"]["stamp_count"] == 1
        assert me_a["session"]["stamps"] == [
            {"tag": "calm", "label": "Calm", "count": 1}
        ]
        assert me_a["spark"]["partner_name"] == "StampsB"
        assert me_a["spark"]["match_id"] == match_id
        assert "verdict" not in me_a["spark"]

        me_b = http_b.get("/v1/sessions/me").json()
        assert me_b["session"]["stamp_count"] == 2
        assert [stamp["tag"] for stamp in me_b["session"]["stamps"]] == [
            "funny",
            "kind",
        ]
        assert me_b["spark"]["partner_name"] == "StampsA"
    finally:
        for socket in (a, b):
            if socket is not None:
                socket.close()
        http_a.close()
        http_b.close()


def test_a_one_sided_would_never_creates_or_announces_a_spark():
    http_a, _ = make_session("SoloYesA")
    http_b, _ = make_session("SoloYesB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match = match_pair(a, b)
        match_id = match["match_id"]

        send_message(a, "hello there")
        b.until("chat.message")
        a.until("chat.message")
        send_message(b, "hi back")
        a.until("chat.message")
        b.until("chat.message")

        b.send("chat.end", {"reason": "leave"})
        b.until("chat.ended")
        a.until("chat.ended")

        a.send(
            "vibe.rate",
            {"match_id": match_id, "verdict": "would", "tags": ["interesting"]},
        )
        collect(a, {"ack", "vibe.rated"})
        b.expect_no("spark.created", timeout=0.6)
        b.expect_no("vibe.rated", timeout=0.1)

        assert asyncio.run(
            scalar("SELECT count(*) FROM sparks WHERE match_id = $1", match_id)
        ) == 0
        me_b = http_b.get("/v1/sessions/me").json()
        assert me_b["spark"] is None
    finally:
        for socket in (a, b):
            if socket is not None:
                socket.close()
        http_a.close()
        http_b.close()


def test_report_makes_the_match_unratable():
    http_a, _ = make_session("ReportRateA")
    http_b, _ = make_session("ReportRateB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)

        send_message(a, "hello before reporting")
        b.until("chat.message")
        a.until("chat.message")
        send_message(b, "replying before reporting")
        a.until("chat.message")
        b.until("chat.message")

        a.send(
            "chat.report",
            {"category": "spam", "note": "test", "block": False},
        )
        ended_a = a.until("chat.ended")
        ended_b = b.until("chat.ended")
        assert ended_a["payload"]["rating_eligible"] is False
        assert ended_a["payload"]["rating_reason"] == "reported"
        assert ended_b["payload"]["rating_eligible"] is False
        assert ended_b["payload"]["rating_reason"] == "reported"
    finally:
        for socket in (a, b):
            if socket is not None:
                socket.close()
        http_a.close()
        http_b.close()
