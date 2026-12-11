"""The realtime contract: match, message, reconnect, end, report, block."""

from __future__ import annotations

import asyncio
import time

import asyncpg
import pytest
from sqlalchemy.engine import make_url
from websockets.exceptions import ConnectionClosed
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


def match_pair(a: Socket, b: Socket, expected_b: str) -> dict:
    a.send("queue.join")
    joined = a.until("queue.joined")
    assert joined["payload"]["position"] >= 1

    b.send("queue.join")
    matched_b = b.until("queue.matched")
    matched_a = a.until("queue.matched")
    assert matched_a["payload"]["match_id"] == matched_b["payload"]["match_id"]
    assert matched_a["payload"]["partner"]["display_name"] == expected_b
    return matched_a["payload"]


def test_match_message_reconnect_and_end():
    http_a, _ = make_session("ReconA")
    http_b, _ = make_session("ReconB")
    a = b = a2 = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match = match_pair(a, b, "ReconB")
        assert match["partner"]["display_name"] == "ReconB"

        first_body = "first message before the drop"
        a.send(
            "chat.message",
            {
                "client_msg_id": "11111111-1111-4111-8111-111111111111",
                "body": first_body,
            },
        )
        seen_by_b = b.until("chat.message")
        assert seen_by_b["payload"]["sender"] == "stranger"
        assert seen_by_b["payload"]["body"] == first_body
        echo = a.until("chat.message")
        assert echo["payload"]["sender"] == "you"

        a.close()
        a = None
        offline = b.until("presence.update")
        assert offline["payload"]["online"] is False
        assert offline["payload"]["grace_seconds"] >= 20

        a2 = open_socket(http_a, "A2")
        resumed = a2.until("match.resumed")
        assert resumed["payload"]["partner"]["display_name"] == "ReconB"
        assert resumed["payload"]["match_id"] == match["match_id"]
        bodies = [message["body"] for message in resumed["payload"]["messages"]]
        assert first_body in bodies
        assert resumed["payload"]["messages"][0]["sender"] == "you"

        second_body = "still here after reconnect"
        a2.send(
            "chat.message",
            {
                "client_msg_id": "22222222-2222-4222-8222-222222222222",
                "body": second_body,
            },
        )
        seen_again = b.until("chat.message")
        assert seen_again["payload"]["body"] == second_body

        b.send("chat.end", {"reason": "leave"})
        ended_b = b.until("chat.ended")
        ended_a = a2.until("chat.ended")
        assert ended_b["payload"]["by"] == "you"
        assert ended_b["payload"]["reason"] == "left"
        assert ended_a["payload"]["by"] == "stranger"
        assert ended_a["payload"]["reason"] == "left"
    finally:
        for socket in (a, a2, b):
            if socket is not None:
                socket.close()
        http_a.close()
        http_b.close()


def test_queue_restores_after_reconnect_and_leave_is_final():
    http_a, _ = make_session("QueueRefresh")
    a = a2 = a3 = None
    try:
        a = open_socket(http_a, "QueueRefresh1")
        a.send("queue.join")
        joined = a.until("queue.joined")
        assert joined["payload"]["position"] >= 1
        queued_at = joined["payload"]["queued_at"]
        assert queued_at

        a.close()
        a = None

        a2 = open_socket(http_a, "QueueRefresh2")
        assert a2.hello["payload"]["active_match"] is None
        restored = a2.until("queue.joined")
        assert restored["payload"]["position"] >= 1
        assert restored["payload"]["queued_at"] == queued_at

        # A reconnect may also send queue.join; it must not move the waiter back.
        a2.send("queue.join")
        rejoined = a2.until("queue.joined")
        assert rejoined["payload"]["queued_at"] == queued_at

        a2.send("queue.leave")
        a2.until("queue.left")
        a2.close()
        a2 = None

        a3 = open_socket(http_a, "QueueRefresh3")
        assert a3.hello["payload"]["active_match"] is None
        a3.expect_no("queue.joined", timeout=0.5)
    finally:
        for socket in (a, a2, a3):
            if socket is not None:
                socket.close()
        http_a.close()


def test_queue_entry_is_dropped_after_disconnect_grace():
    http_a, _ = make_session("QueueExpiry")
    a = b = None
    try:
        a = open_socket(http_a, "QueueExpiry1")
        a.send("queue.join")
        a.until("queue.joined")
        a.close()
        a = None

        time.sleep(2.5)
        b = open_socket(http_a, "QueueExpiry2")
        assert b.hello["payload"]["active_match"] is None
        b.expect_no("queue.joined", timeout=0.5)
    finally:
        for socket in (a, b):
            if socket is not None:
                socket.close()
        http_a.close()


def test_report_and_block_end_the_match_and_leave_a_record():
    http_a, _ = make_session("ReportA")
    http_b, _ = make_session("ReportB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b, "ReportB")

        a.send(
            "chat.report",
            {
                "category": "harassment",
                "note": "integration test report",
                "block": True,
            },
        )
        ended_a = a.until("chat.ended")
        ended_b = b.until("chat.ended")
        assert ended_a["payload"]["reason"] == "reported"
        assert ended_a["payload"]["by"] == "you"
        assert ended_b["payload"]["reason"] == "reported"
        assert ended_b["payload"]["by"] == "stranger"

        url = make_url(TEST_DATABASE_URL)

        async def fetch() -> tuple[asyncpg.Record | None, int]:
            connection = await asyncpg.connect(
                host=url.host,
                port=url.port,
                user=url.username,
                password=url.password,
                database=url.database,
            )
            try:
                report = await connection.fetchrow(
                    """
                    SELECT category, note, blocked_partner, status
                    FROM reports
                    ORDER BY created_at DESC
                    LIMIT 1
                    """
                )
                blocks = await connection.fetchval("SELECT count(*) FROM blocks")
                return report, int(blocks)
            finally:
                await connection.close()

        report, block_count = asyncio.run(fetch())
        assert report is not None
        assert report["category"] == "harassment"
        assert report["note"] == "integration test report"
        assert report["blocked_partner"] is True
        assert report["status"] == "open"
        assert block_count >= 1
    finally:
        for socket in (a, b):
            if socket is not None:
                socket.close()
        http_a.close()
        http_b.close()


def test_match_payload_carries_partner_vibe_and_survives_resume():
    http_a, _ = make_session(
        "VibeReconA",
        vibe={
            "interests": ["music", "films", "games"],
            "intent": "deep",
            "mood": "curious",
        },
    )
    http_b, _ = make_session(
        "VibeReconB",
        vibe={
            "interests": ["books", "nature", "animals"],
            "intent": "friends",
            "mood": "cozy",
        },
    )
    a = b = a2 = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")

        a.send("queue.join")
        a.until("queue.joined")
        b.send("queue.join")
        matched_b = b.until("queue.matched")
        matched_a = a.until("queue.matched")

        assert matched_a["payload"]["partner"]["vibe"] == {
            "interests": ["Books", "Nature", "Animals"],
            "intent": "making friends",
            "mood": "cozy",
        }
        assert matched_b["payload"]["partner"]["vibe"] == {
            "interests": ["Music", "Films & TV", "Games"],
            "intent": "deep talks",
            "mood": "curious",
        }

        a.close()
        a = None
        b.until("presence.update")

        a2 = open_socket(http_a, "A2")
        active = a2.hello["payload"]["active_match"]
        assert active["partner"]["vibe"]["intent"] == "making friends"
        resumed = a2.until("match.resumed")
        assert resumed["payload"]["partner"]["vibe"] == {
            "interests": ["Books", "Nature", "Animals"],
            "intent": "making friends",
            "mood": "cozy",
        }
    finally:
        for socket in (a, a2, b):
            if socket is not None:
                socket.close()
        http_a.close()
        http_b.close()


def test_match_context_explains_shared_interests_without_a_score():
    http_a, _ = make_session(
        "CompatA",
        vibe={
            "interests": ["music", "films", "games"],
            "intent": "deep",
            "mood": "curious",
        },
    )
    http_b, _ = make_session(
        "CompatB",
        vibe={
            "interests": ["films", "music", "books"],
            "intent": "deep",
            "mood": "cozy",
        },
    )
    a = b = a2 = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")

        a.send("queue.join")
        a.until("queue.joined")
        b.send("queue.join")
        matched_b = b.until("queue.matched")
        matched_a = a.until("queue.matched")

        expected = "You both like Music and Films & TV."
        assert matched_a["payload"]["context"]["summary"] == expected
        assert matched_b["payload"]["context"]["summary"] == expected
        assert "compatibility_score" not in matched_a["payload"]

        a.close()
        a = None
        b.until("presence.update")

        a2 = open_socket(http_a, "A2")
        resumed = a2.until("match.resumed")
        assert resumed["payload"]["context"]["summary"] == expected
    finally:
        for socket in (a, a2, b):
            if socket is not None:
                socket.close()
        http_a.close()
        http_b.close()


def test_mutual_gender_preference_blocks_an_unwanted_match():
    http_a, _ = make_session(
        "PrefWomanA",
        preferences={
            "gender": "woman",
            "looking_for": ["man"],
            "open_to_fallback": False,
        },
    )
    http_b, _ = make_session(
        "PrefManB",
        preferences={
            "gender": "man",
            "looking_for": ["woman"],
            "open_to_fallback": False,
        },
    )
    http_c, _ = make_session(
        "PrefWomanC",
        preferences={
            "gender": "woman",
            "looking_for": ["woman"],
            "open_to_fallback": False,
        },
    )
    http_d, _ = make_session(
        "PrefWomanD",
        preferences={
            "gender": "woman",
            "looking_for": ["man"],
            "open_to_fallback": False,
        },
    )
    a = b = c = d = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        c = open_socket(http_c, "C")
        d = open_socket(http_d, "D")

        a.send("queue.join")
        a.until("queue.joined")
        b.send("queue.join")
        b.until("queue.matched")
        a.until("queue.matched")

        a.send("chat.end", {"reason": "leave"})
        a.until("chat.ended")
        b.until("chat.ended")

        # B is waiting and open to women. C also wants a woman, so B must not
        # match C. C falls back into the queue instead.
        b.send("queue.join")
        b.until("queue.joined")
        c.send("queue.join")
        c.until("queue.joined")

        # D wants a man, so B's next candidate scan can finally pair them.
        d.send("queue.join")
        matched_b = b.until("queue.matched")
        matched_d = d.until("queue.matched")
        assert matched_b["payload"]["match_id"] == matched_d["payload"]["match_id"]
        assert matched_b["payload"]["partner"]["display_name"] == "PrefWomanD"
        assert "gender" not in matched_b["payload"]["partner"]
        assert "preferences" not in matched_b["payload"]["partner"]
    finally:
        for socket in (a, b, c, d):
            if socket is not None:
                socket.close()
        for http in (http_a, http_b, http_c, http_d):
            http.close()


def test_safe_lane_skips_a_user_with_an_open_report():
    http_a, _ = make_session("SafeReportA")
    http_b, _ = make_session("SafeReportB")
    http_c, _ = make_session(
        "SafeLaneC",
        preferences={
            "gender": "woman",
            "looking_for": [],
            "safe_lane": True,
        },
    )
    http_d, _ = make_session(
        "SafeReportD",
        preferences={
            "gender": "woman",
            "looking_for": [],
            "safe_lane": True,
        },
    )
    a = b = c = d = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        c = open_socket(http_c, "C")
        d = open_socket(http_d, "D")

        a.send("queue.join")
        a.until("queue.joined")
        b.send("queue.join")
        b.until("queue.matched")
        a.until("queue.matched")

        a.send(
            "chat.report",
            {"category": "harassment", "note": None, "block": False},
        )
        a.until("chat.ended")
        b.until("chat.ended")

        # B is back in the queue with an open report. Safe Lane C must skip B,
        # even though B is the only other person waiting.
        b.send("queue.join")
        b.until("queue.joined")
        c.send("queue.join")
        c.until("queue.joined")
        c.expect_no("queue.matched")
        b.expect_no("queue.matched")

        # A second Safe Lane user D joins. D scans C first (head start) and skips
        # the flagged B too, so C and D pair and B stays queued.
        d.send("queue.join")
        matched_c = c.until("queue.matched")
        matched_d = d.until("queue.matched")
        assert matched_c["payload"]["match_id"] == matched_d["payload"]["match_id"]
        assert matched_c["payload"]["partner"]["display_name"] == "SafeReportD"
        assert matched_d["payload"]["partner"]["display_name"] == "SafeLaneC"
        b.expect_no("queue.matched")
    finally:
        for socket in (a, b, c, d):
            if socket is not None:
                socket.close()
        for http in (http_a, http_b, http_c, http_d):
            http.close()


def test_websocket_requires_hello_and_cookie():
    http, _ = make_session("HandshakeTester")
    try:
        ws = connect(
            WS_URL,
            additional_headers=ws_headers(http),
            max_size=16 * 1024,
            open_timeout=10,
        )
        try:
            ws.send('{"type":"ping","seq":1,"payload":{}}')
            with pytest.raises(ConnectionClosed) as closing:
                ws.recv(timeout=10)
            assert closing.value.rcvd is not None
            assert closing.value.rcvd.code == 4006
        finally:
            ws.close()
    finally:
        http.close()

    anonymous = connect(WS_URL, max_size=16 * 1024, open_timeout=10)
    try:
        with pytest.raises(ConnectionClosed) as closing:
            anonymous.recv(timeout=10)
        assert closing.value.rcvd is not None
        assert closing.value.rcvd.code == 4002
    finally:
        anonymous.close()
