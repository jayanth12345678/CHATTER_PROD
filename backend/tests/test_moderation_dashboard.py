"""The internal moderation queue: auth, CSRF, evidence, decisions, audit."""

from __future__ import annotations

import uuid

import httpx
import pytest
from websockets.sync.client import connect

from conftest import (
    API_PORT,
    TEST_MODERATION_TOKEN,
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
    socket.hello = hello
    return socket


def match_pair(a: Socket, b: Socket) -> str:
    a.send("queue.join")
    a.until("queue.joined")
    b.send("queue.join")
    b.until("queue.matched")
    return a.until("queue.matched")["payload"]["match_id"]


def moderator_client() -> httpx.Client:
    return httpx.Client(
        base_url=f"http://127.0.0.1:{API_PORT}",
        timeout=10.0,
        auth=("moderator", TEST_MODERATION_TOKEN),
    )


def test_dashboard_requires_auth_and_csrf_for_changes():
    with httpx.Client(base_url=f"http://127.0.0.1:{API_PORT}") as anonymous:
        assert anonymous.get("/internal/moderation").status_code == 401
        assert anonymous.get("/internal/moderation/api/reports").status_code == 401

    with httpx.Client(
        base_url=f"http://127.0.0.1:{API_PORT}",
        auth=("moderator", "wrong-token"),
    ) as wrong:
        assert wrong.get("/internal/moderation").status_code == 401

    with moderator_client() as dash:
        page = dash.get("/internal/moderation")
        assert page.status_code == 200
        assert "Chatter moderation" in page.text
        assert "chatter_mod_csrf" in dash.cookies
        assert dash.get("/internal/moderation/api/reports").status_code == 200

        report_id = uuid.uuid4()
        blocked = dash.post(
            f"/internal/moderation/api/reports/{report_id}/resolve",
            json={"action": "reviewed", "note": None, "ban": False},
        )
        assert blocked.status_code == 403
        assert blocked.json()["error"]["code"] == "FORBIDDEN"


def test_report_evidence_review_ban_and_append_only_audit():
    http_a, _ = make_session("ModA")
    http_b, _ = make_session("ModB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_id = match_pair(a, b)
        marker = f"evidence-{uuid.uuid4().hex[:8]}"

        a.send(
            "chat.message",
            {"client_msg_id": str(uuid.uuid4()), "body": marker},
        )
        b.until("chat.message")
        a.until("chat.message")

        a.send(
            "chat.report",
            {"category": "harassment", "note": "please review", "block": False},
        )
        a.until("chat.ended")
        b.until("chat.ended")

        with moderator_client() as dash:
            dash.get("/internal/moderation")
            queue = dash.get("/internal/moderation/api/reports?status=open&limit=100")
            assert queue.status_code == 200, queue.text
            body = queue.json()
            report = next(
                item
                for item in body["reports"]
                if item["match_id"] == match_id
            )
            report_id = report["id"]
            assert report["category"] == "harassment"
            assert report["note"] == "please review"
            assert report["reporter_name"] == "ModA"
            assert report["reported_name"] == "ModB"
            evidence = report["evidence"]
            assert evidence is not None
            assert any(message["body"] == marker for message in evidence["messages"])

            csrf = dash.cookies.get("chatter_mod_csrf")
            assert csrf
            resolved = dash.post(
                f"/internal/moderation/api/reports/{report_id}/resolve",
                headers={"x-moderation-csrf": csrf},
                json={
                    "action": "reviewed",
                    "note": "actioned by test",
                    "ban": True,
                },
            )
            assert resolved.status_code == 200, resolved.text
            decision = resolved.json()
            assert decision["status"] == "reviewed"
            assert decision["banned_session_id"] == b.hello["payload"]["session"]["id"]

            actions = dash.get(
                f"/internal/moderation/api/reports/{report_id}/actions"
            ).json()
            names = [action["action"] for action in actions]
            assert "report.reviewed" in names
            assert "session.banned" in names
            assert all(action["actor"] == "moderator" for action in actions)

            open_queue = dash.get(
                "/internal/moderation/api/reports?status=open&limit=100"
            ).json()
            assert all(item["id"] != report_id for item in open_queue["reports"])

        # The banned session is ended at the door, not just in the queue.
        assert http_b.get("/v1/sessions/me").status_code == 401
    finally:
        for socket in (a, b):
            if socket is not None:
                socket.close()
        http_a.close()
        http_b.close()
