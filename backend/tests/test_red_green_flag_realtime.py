"""Red Flag / Green Flag inside a real match: two sockets, one hidden vote."""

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
    Socket,
    make_session,
    ws_headers,
)

WS_URL = f"ws://127.0.0.1:{API_PORT}/ws"

pytestmark = pytest.mark.usefixtures("api")


def open_socket(http, name: str) -> Socket:
    ws = connect(
        WS_URL,
        additional_headers=ws_headers(http),
        max_size=64 * 1024,
        open_timeout=10,
    )
    socket = Socket(ws, name)
    socket.send("hello", {"client_version": "1.0"})
    hello = socket.until("hello.ack")
    assert hello["payload"]["session"]["id"]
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


def collect(socket: Socket, required: set[str], *, limit: int = 15) -> list[dict]:
    seen: list[dict] = []
    for _ in range(limit):
        frame = socket.recv()
        seen.append(frame)
        if required <= {item["type"] for item in seen}:
            return seen
    raise AssertionError(f"{socket.name} never received {required}: {seen}")


def start_game(a: Socket, b: Socket) -> dict:
    a.send("game.invite", {"game": "red_green_flag"})
    collect(a, {"ack", "game.invited"})
    invited = b.until("game.invited")["payload"]
    assert invited["status"] == "invited"
    rgf = invited["red_green_flag"]
    assert rgf["phase"] == "voting"
    assert rgf["round"] == 1
    assert rgf["statement"] is None
    assert rgf["answered_session_ids"] == []
    assert rgf["match_percentage"] is None
    assert rgf["results"] == []

    b.send("game.accept", {"game_id": invited["game_id"]})
    collect(b, {"ack", "game.started"})
    started = a.until("game.started")["payload"]
    assert started["red_green_flag"]["statement"] is not None
    assert started["turn_session_id"] is None
    assert started["turn_deadline_at"] is not None
    return started


def send_flag(
    socket: Socket,
    other: Socket,
    game_id: str,
    choice: str,
    *,
    final: bool = False,
) -> dict:
    socket.send("game.flag", {"game_id": game_id, "choice": choice})
    required = {"ack", "game.result" if final else "game.state"}
    seen = collect(socket, required)
    event = "game.result" if final else "game.state"
    payload = next(frame["payload"] for frame in seen if frame["type"] == event)
    other.until(event)
    return payload


def flag_both(
    a: Socket,
    b: Socket,
    game_id: str,
    first: str,
    second: str,
    *,
    final: bool = False,
) -> dict:
    first_state = send_flag(a, b, game_id, first)
    assert "choices" not in json.dumps(first_state)
    assert "choice" not in json.dumps(first_state)
    return send_flag(b, a, game_id, second, final=final)


async def fetchrow(query: str, *args):
    url = make_url(TEST_DATABASE_URL)
    connection = await asyncpg.connect(
        host=url.host,
        port=url.port,
        user=url.username,
        password=url.password,
        database=url.database,
    )
    try:
        return await connection.fetchrow(query, *args)
    finally:
        await connection.close()


def test_first_choice_is_hidden_and_both_choices_advance_immediately():
    http_a, _ = make_session("RgfHiddenA")
    http_b, _ = make_session("RgfHiddenB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started = start_game(a, b)
        game_id = started["game_id"]
        a_id = a.hello["payload"]["session"]["id"]
        b_id = b.hello["payload"]["session"]["id"]
        opening = started["red_green_flag"]["statement"]
        assert opening["text"]

        state = send_flag(a, b, game_id, "red")
        rgf = state["red_green_flag"]
        assert rgf["round"] == 1
        assert rgf["statement"] == opening
        assert rgf["answered_session_ids"] == [a_id]
        assert rgf["counted_rounds"] == 0
        assert rgf["matched_rounds"] == 0
        assert rgf["match_percentage"] is None
        assert rgf["results"] == []
        # The choice never appears in the frame, only the presence of an answer.
        serialized = json.dumps(state)
        assert "choices" not in serialized
        assert '"choice"' not in serialized

        # A repeat is an idempotent retry; changing the answer is rejected.
        again = send_flag(a, b, game_id, "red")
        assert again["red_green_flag"]["answered_session_ids"] == [a_id]
        a.send("game.flag", {"game_id": game_id, "choice": "green"})
        assert a.until("error")["payload"]["code"] == "GAME_CHOICE_INVALID"

        advanced = send_flag(b, a, game_id, "red")
        rgf = advanced["red_green_flag"]
        assert rgf["round"] == 2
        assert rgf["answered_session_ids"] == []
        assert rgf["statement"] == advanced["red_green_flag"]["statement"]
        assert rgf["statement"] != opening
        # The running score stays hidden even after a match.
        assert rgf["counted_rounds"] == 0
        assert rgf["matched_rounds"] == 0
        assert rgf["match_percentage"] is None
        assert rgf["results"] == []
        assert advanced["turn_deadline_at"] is not None
        assert advanced["status"] == "active"
        assert b_id
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_full_game_reveals_the_percentage_and_scrubs_every_statement():
    http_a, _ = make_session("RgfFullA")
    http_b, _ = make_session("RgfFullB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started = start_game(a, b)
        game_id = started["game_id"]
        opening_text = started["red_green_flag"]["statement"]["text"]
        seen_statements = {opening_text}

        state = started
        for round_number in range(1, 7):
            final = round_number == 6
            # Round 3 is a mismatch; every other round is a match.
            second = "green" if round_number != 3 else "red"
            state = flag_both(a, b, game_id, "green", second, final=final)
            if not final:
                assert state["red_green_flag"]["round"] == round_number + 1
                text = state["red_green_flag"]["statement"]["text"]
                assert text not in seen_statements
                seen_statements.add(text)

        assert state["status"] == "completed"
        assert state["reason"] == "finished"
        rgf = state["red_green_flag"]
        assert rgf["phase"] == "complete"
        assert rgf["statement"] is None
        assert rgf["answered_session_ids"] == []
        assert rgf["counted_rounds"] == 6
        assert rgf["matched_rounds"] == 5
        assert rgf["match_percentage"] == 83
        assert rgf["results"] == [
            "matched",
            "matched",
            "different",
            "matched",
            "matched",
            "matched",
        ]

        row = asyncio.run(
            fetchrow(
                "select game_type, status, state from games where id = $1",
                uuid.UUID(game_id),
            )
        )
        assert row["game_type"] == "red_green_flag"
        assert row["status"] == "completed"
        stored = json.loads(row["state"])
        assert stored["statements"] == []
        assert stored["choices"] == []
        assert stored["host_session_id"] is None
        assert stored["guest_session_id"] is None
        for text in seen_statements:
            assert text not in str(row["state"])

        body = f"still talking after the reveal {uuid.uuid4().hex[:6]}"
        a.send(
            "chat.message",
            {"client_msg_id": str(uuid.uuid4()), "body": body},
        )
        assert b.until("chat.message")["payload"]["body"] == body
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_timeout_is_a_missed_statement_and_a_late_choice_is_rejected():
    http_a, _ = make_session("RgfLateA")
    http_b, _ = make_session("RgfLateB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started = start_game(a, b)
        game_id = started["game_id"]
        a_id = a.hello["payload"]["session"]["id"]

        # One private answer followed by an expired clock is a missed statement.
        send_flag(a, b, game_id, "green")
        asyncio.run(
            fetchrow(
                "update games set turn_deadline_at = now() - interval '1 second' "
                "where id = $1 returning status",
                uuid.UUID(game_id),
            )
        )
        b.send("game.flag", {"game_id": game_id, "choice": "green"})
        seen = collect(b, {"error", "game.state"})
        error = next(frame["payload"] for frame in seen if frame["type"] == "error")
        assert error["code"] == "GAME_TURN_ENDED"
        state = next(
            frame["payload"] for frame in seen if frame["type"] == "game.state"
        )
        a.until("game.state")
        rgf = state["red_green_flag"]
        assert state["status"] == "active"
        assert rgf["round"] == 2
        assert rgf["answered_session_ids"] == []
        assert rgf["counted_rounds"] == 0
        assert rgf["matched_rounds"] == 0
        assert rgf["match_percentage"] is None
        assert rgf["results"] == []

        # A safe resolve before the deadline is a no-op, not an error.
        a.send("game.resolve", {"game_id": game_id})
        collect(a, {"ack"})
        b.expect_no("game.state", timeout=0.5)

        # At the deadline the same call closes the statement as missed.
        asyncio.run(
            fetchrow(
                "update games set turn_deadline_at = now() - interval '1 second' "
                "where id = $1 returning status",
                uuid.UUID(game_id),
            )
        )
        a.send("game.resolve", {"game_id": game_id})
        seen = collect(a, {"ack", "game.state"})
        state = next(
            frame["payload"] for frame in seen if frame["type"] == "game.state"
        )
        b.until("game.state")
        rgf = state["red_green_flag"]
        assert rgf["round"] == 3
        assert rgf["counted_rounds"] == 0
        assert rgf["match_percentage"] is None
        assert a_id
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_reconnect_restores_the_round_but_never_the_private_choice():
    http_a, _ = make_session("RgfResumeA")
    http_b, _ = make_session("RgfResumeB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_id = match_pair(a, b)["match_id"]
        started = start_game(a, b)
        game_id = started["game_id"]
        statement = started["red_green_flag"]["statement"]
        send_flag(a, b, game_id, "red")

        a.close()
        a = None
        resumed_socket = open_socket(http_a, "A2")
        active = resumed_socket.hello["payload"]["active_match"]
        assert active["match_id"] == match_id
        resumed_game = active["game"]
        assert resumed_game["game_id"] == game_id
        assert resumed_game["red_green_flag"]["statement"] == statement
        assert len(resumed_game["red_green_flag"]["answered_session_ids"]) == 1
        assert "choices" not in json.dumps(resumed_game)
        resumed = resumed_socket.until("match.resumed")["payload"]
        assert resumed["game"]["red_green_flag"]["statement"] == statement
        a = resumed_socket

        # Ending the room drops the whole stateful game, text included.
        a.send("chat.end", {"reason": "leave"})
        a.until("chat.ended")
        b.until("chat.ended")
        row = asyncio.run(
            fetchrow(
                "select status, state from games where id = $1",
                uuid.UUID(game_id),
            )
        )
        assert row["status"] == "abandoned"
        assert row["state"] is None
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_decline_and_wrong_game_actions_are_rejected_without_leaking_state():
    http_a, _ = make_session("RgfDeclineA")
    http_b, _ = make_session("RgfDeclineB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)

        # A Truth or Dare invite cannot accept a flag choice.
        a.send("game.invite", {"game": "truth_or_dare", "tone": "cozy"})
        collect(a, {"ack", "game.invited"})
        tod_invite = b.until("game.invited")["payload"]
        a.send("game.flag", {"game_id": tod_invite["game_id"], "choice": "red"})
        assert a.until("error")["payload"]["code"] == "GAME_UNAVAILABLE"

        b.send("game.decline", {"game_id": tod_invite["game_id"]})
        seen = collect(b, {"ack", "game.result"})
        result = next(
            frame["payload"] for frame in seen if frame["type"] == "game.result"
        )
        assert result["reason"] == "declined"
        assert result["truth_or_dare"]["phase"] == "complete"
        a.until("game.result")

        # A declined invite cannot be accepted or answered later.
        b.send("game.accept", {"game_id": tod_invite["game_id"]})
        assert b.until("error")["payload"]["code"] == "GAME_UNAVAILABLE"

        # An invalid choice is rejected by the payload schema.
        started = start_game(a, b)
        a.send(
            "game.flag",
            {"game_id": started["game_id"], "choice": "yellow"},
        )
        assert a.until("error")["payload"]["code"] == "VALIDATION_ERROR"
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()
