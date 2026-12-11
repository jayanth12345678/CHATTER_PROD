"""Truth or Dare inside a real match: two sockets, one authoritative round."""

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


def start_game(a: Socket, b: Socket, tone: str = "playful") -> dict:
    a.send("game.invite", {"game": "truth_or_dare", "tone": tone})
    collect(a, {"ack", "game.invited"})
    invited = b.until("game.invited")["payload"]
    assert invited["status"] == "invited"
    assert invited["truth_or_dare"]["tone"] == tone
    assert invited["truth_or_dare"]["chooser_session_id"] == b.hello["payload"]["session"]["id"]
    b.send("game.accept", {"game_id": invited["game_id"]})
    collect(b, {"ack", "game.started"})
    started = a.until("game.started")["payload"]
    return started


def draw_and_choose(
    actor: Socket, partner: Socket, game_id: str, mode: str = "truth"
) -> dict:
    actor.send("game.draw", {"game_id": game_id, "mode": mode})
    collect(actor, {"ack", "game.state"})
    picking = partner.until("game.state")["payload"]
    assert picking["truth_or_dare"]["phase"] == "picking"
    options = picking["truth_or_dare"]["options"]
    assert len(options) == 3
    assert all(option["mode"] == mode for option in options)
    actor.send(
        "game.choose",
        {"game_id": game_id, "prompt_id": options[0]["id"]},
    )
    collect(actor, {"ack", "game.state"})
    answering = partner.until("game.state")["payload"]
    assert answering["truth_or_dare"]["phase"] == "answering"
    assert answering["truth_or_dare"]["prompt"]["text"] == options[0]["text"]
    return answering


def finish(
    actor: Socket,
    partner: Socket,
    game_id: str,
    *,
    event: str = "game.done",
    final: bool = False,
) -> dict:
    actor.send(event, {"game_id": game_id})
    if final:
        seen = collect(actor, {"ack", "game.state", "game.result"})
        partner.until("game.result")
        return next(
            frame["payload"] for frame in seen if frame["type"] == "game.result"
        )
    collect(actor, {"ack", "game.state"})
    return partner.until("game.state")["payload"]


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


def test_truth_or_dare_full_rounds_and_chat_survives():
    http_a, _ = make_session("TodA")
    http_b, _ = make_session("TodB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started = start_game(a, b)
        game_id = started["game_id"]
        a_id = a.hello["payload"]["session"]["id"]
        b_id = b.hello["payload"]["session"]["id"]

        # The host picked the tone, so the guest chooses first.
        assert started["status"] == "active"
        assert started["turn_session_id"] == b_id
        assert started["truth_or_dare"]["chooser_session_id"] == b_id
        assert started["truth_or_dare"]["responder_session_id"] == a_id

        # The chooser draws; the partner sees three cards but not who will
        # choose. The answer is due from the other person.
        answering = draw_and_choose(b, a, game_id, "truth")
        assert answering["turn_session_id"] == a_id
        assert answering["truth_or_dare"]["responder_session_id"] == a_id

        # Only the responder can finish the round. The chooser must not be able
        # to close their own prompt.
        b.send("game.done", {"game_id": game_id})
        assert b.until("error")["payload"]["code"] == "GAME_NOT_YOUR_TURN"

        state = finish(a, b, game_id)
        assert state["truth_or_dare"]["round"] == 2
        assert state["truth_or_dare"]["phase"] == "choosing"
        assert state["truth_or_dare"]["chooser_session_id"] == a_id
        assert state["truth_or_dare"]["completed_rounds"] == 1

        # A custom prompt is normalized and stored; the other person passes.
        a.send("game.draw", {"game_id": game_id, "mode": "dare"})
        collect(a, {"ack", "game.state"})
        b.until("game.state")
        a.send(
            "game.choose",
            {
                "game_id": game_id,
                "custom_text": "Send a one-line poem about snacks.",
            },
        )
        collect(a, {"ack", "game.state"})
        custom = b.until("game.state")["payload"]
        assert custom["truth_or_dare"]["prompt"] == {
            "id": "custom",
            "mode": "dare",
            "text": "Send a one-line poem about snacks.",
            "source": "custom",
        }
        state = finish(b, a, game_id, event="game.pass")
        assert state["truth_or_dare"]["passes"] == 1
        assert state["truth_or_dare"]["round"] == 3

        # Play out the remaining rounds. The chooser alternates each round and
        # the final game.result is a cooperative completion, not a win.
        for round_number in range(3, 7):
            chooser = state["truth_or_dare"]["chooser_session_id"]
            chooser_socket = b if chooser == b_id else a
            responder_socket = a if chooser_socket is b else b
            answering = draw_and_choose(
                chooser_socket, responder_socket, game_id, "truth"
            )
            state = finish(
                responder_socket,
                chooser_socket,
                game_id,
                final=round_number == 6,
            )
            if round_number < 6:
                assert state["truth_or_dare"]["round"] == round_number + 1
                assert answering["truth_or_dare"]["mode"] == "truth"

        assert state["status"] == "completed"
        assert state["reason"] == "finished"
        assert state["truth_or_dare"]["phase"] == "complete"
        assert state["truth_or_dare"]["completed_rounds"] == 5
        assert state["truth_or_dare"]["passes"] == 1
        assert len(state["truth_or_dare"]["history"]) == 6

        row = asyncio.run(
            fetchrow(
                "select game_type, status, state from games where id = $1",
                uuid.UUID(game_id),
            )
        )
        assert row["game_type"] == "truth_or_dare"
        assert row["status"] == "completed"
        assert '"phase": "complete"' in str(row["state"])

        # The conversation is untouched by the game ending.
        body = f"still talking after the game {uuid.uuid4().hex[:6]}"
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


def test_bad_custom_prompt_is_rejected_without_advancing():
    http_a, _ = make_session("TodBadA")
    http_b, _ = make_session("TodBadB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started = start_game(a, b, tone="cozy")
        game_id = started["game_id"]

        b.send("game.draw", {"game_id": game_id, "mode": "truth"})
        collect(b, {"ack", "game.state"})
        a.until("game.state")
        b.send(
            "game.choose",
            {"game_id": game_id, "custom_text": "find me at https://example.com"},
        )
        error = b.until("error")["payload"]
        assert error["code"] == "GAME_PROMPT_INVALID"

        # The same table is still open, so a safe custom prompt works.
        b.send(
            "game.choose",
            {"game_id": game_id, "custom_text": "What is your comfort meal?"},
        )
        collect(b, {"ack", "game.state"})
        state = a.until("game.state")["payload"]
        assert state["truth_or_dare"]["phase"] == "answering"
        assert state["truth_or_dare"]["prompt"]["text"] == "What is your comfort meal?"
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_reconnect_restores_truth_or_dare_then_chat_end_abandons_it():
    http_a, _ = make_session("TodReconnectA")
    http_b, _ = make_session("TodReconnectB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_id = match_pair(a, b)["match_id"]
        started = start_game(a, b)
        game_id = started["game_id"]
        draw_and_choose(b, a, game_id, "dare")

        a.close()
        a = None
        resumed_socket = open_socket(http_a, "A2")
        active = resumed_socket.hello["payload"]["active_match"]
        assert active["match_id"] == match_id
        assert active["game"]["game_id"] == game_id
        assert active["game"]["truth_or_dare"]["phase"] == "answering"
        assert active["game"]["truth_or_dare"]["prompt"]["mode"] == "dare"
        resumed = resumed_socket.until("match.resumed")["payload"]
        assert resumed["game"]["truth_or_dare"]["prompt"] == active["game"]["truth_or_dare"]["prompt"]
        a = resumed_socket

        a.send("chat.end", {"reason": "leave"})
        a.until("chat.ended")
        b.until("chat.ended")
        row = asyncio.run(
            fetchrow(
                "select status from games where id = $1", uuid.UUID(game_id)
            )
        )
        assert row["status"] == "abandoned"
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_expired_round_is_auto_passed_by_the_sweep():
    http_a, _ = make_session("TodTimeoutA")
    http_b, _ = make_session("TodTimeoutB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started = start_game(a, b)
        game_id = started["game_id"]

        asyncio.run(
            fetchrow(
                "update games set turn_deadline_at = now() - interval '1 second' "
                "where id = $1 returning status",
                uuid.UUID(game_id),
            )
        )

        # The test env runs the maintenance sweep every second. The expired
        # choosing phase must advance, not abandon the game.
        state = a.until("game.state")["payload"]
        assert state["truth_or_dare"]["round"] == 2
        assert state["truth_or_dare"]["phase"] == "choosing"
        assert state["truth_or_dare"]["history"][-1]["status"] == "timeout"
        assert state["status"] == "active"
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_nudge_reaches_the_partner_and_is_rate_limited():
    http_a, _ = make_session("TodNudgeA")
    http_b, _ = make_session("TodNudgeB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started = start_game(a, b)
        game_id = started["game_id"]

        a.send("game.nudge", {"game_id": game_id})
        collect(a, {"ack", "game.nudged"})
        nudged = b.until("game.nudged")["payload"]
        assert nudged["game_id"] == game_id
        assert nudged["by_session_id"] == a.hello["payload"]["session"]["id"]

        a.send("game.nudge", {"game_id": game_id})
        assert a.until("error")["payload"]["code"] == "RATE_LIMITED"
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()
