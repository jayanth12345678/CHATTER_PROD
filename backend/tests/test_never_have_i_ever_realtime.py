"""Never Have I Ever inside a real match: private answers, shared reveal, scrub.

These tests use two real sockets and the real database. They prove the three
properties the game depends on: a partner never receives the other person's
answer before both are locked in, a timed-out prompt never reveals the lone
answer and never freezes the chat, and completion scrubs every prompt and
answer while keeping only the neutral counts.
"""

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


def collect(socket: Socket, required: set[str], *, limit: int = 20) -> list[dict]:
    seen: list[dict] = []
    for _ in range(limit):
        frame = socket.recv()
        seen.append(frame)
        if required <= {item["type"] for item in seen}:
            return seen
    raise AssertionError(f"{socket.name} never received {required}: {seen}")


def payload_of(seen: list[dict], event: str) -> dict:
    return next(frame["payload"] for frame in seen if frame["type"] == event)


def start_game(a: Socket, b: Socket, *, tone: str = "playful") -> dict:
    a.send("game.invite", {"game": "never_have_i_ever", "tone": tone})
    collect(a, {"ack", "game.invited"})
    invited = b.until("game.invited")["payload"]
    assert invited["status"] == "invited"
    assert invited["game"] == "never_have_i_ever"
    preview = invited["never_have_i_ever"]
    assert preview["tone"] == tone
    assert preview["phase"] == "answering"
    assert preview["prompt"] is None
    assert preview["answers"] == []
    assert preview["answered_session_ids"] == []
    assert preview["history"] == []

    b.send("game.accept", {"game_id": invited["game_id"]})
    collect(b, {"ack", "game.started"})
    started = a.until("game.started")["payload"]
    assert started["status"] == "active"
    assert started["turn_session_id"] is None
    assert started["turn_deadline_at"] is not None
    game = started["never_have_i_ever"]
    assert game["tone"] == tone
    assert game["phase"] == "answering"
    assert game["round"] == 1
    assert game["prompt"] is not None
    assert game["prompt"]["tone"] == tone
    assert game["answers"] == []
    assert game["answered_session_ids"] == []
    assert game["result"] is None
    return started


def answer(
    socket: Socket,
    other: Socket,
    game_id: str,
    choice: str,
) -> dict:
    socket.send("game.nhie.answer", {"game_id": game_id, "answer": choice})
    seen = collect(socket, {"ack", "game.state"})
    state = payload_of(seen, "game.state")
    other.until("game.state")
    return state


def advance(
    socket: Socket,
    other: Socket,
    game_id: str,
    *,
    final: bool = False,
) -> dict:
    socket.send("game.nhie.next", {"game_id": game_id})
    event = "game.result" if final else "game.state"
    seen = collect(socket, {"ack", event})
    state = payload_of(seen, event)
    other.until(event)
    return state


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


def expire_deadline(game_id: str) -> None:
    asyncio.run(
        fetchrow(
            "update games set turn_deadline_at = now() - interval '1 second' "
            "where id = $1 returning id",
            uuid.UUID(game_id),
        )
    )


def test_answers_stay_private_until_both_are_locked_in_then_reveal_together():
    http_a, _ = make_session("NhiePrivateA")
    http_b, _ = make_session("NhiePrivateB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started = start_game(a, b)
        game_id = started["game_id"]
        a_id = a.hello["payload"]["session"]["id"]
        b_id = b.hello["payload"]["session"]["id"]
        first_prompt = started["never_have_i_ever"]["prompt"]

        # The first answer is acknowledged but only the lock is published.
        state = answer(a, b, game_id, "have")
        game = state["never_have_i_ever"]
        assert game["phase"] == "answering"
        assert game["answered_session_ids"] == [a_id]
        assert game["answers"] == []
        assert game["result"] is None
        assert '"answer"' not in json.dumps(game)
        assert '"have"' not in json.dumps(game)

        # A repeated identical answer is idempotent; a changed one is refused.
        a.send("game.nhie.answer", {"game_id": game_id, "answer": "have"})
        collect(a, {"ack", "game.state"})
        b.until("game.state")
        a.send("game.nhie.answer", {"game_id": game_id, "answer": "never"})
        error = a.until("error")["payload"]
        assert error["code"] == "GAME_ANSWER_INVALID"

        # The second answer reveals both choices in the same frame.
        reveal = answer(b, a, game_id, "never")
        game = reveal["never_have_i_ever"]
        assert game["phase"] == "reveal"
        assert game["result"] == "one_has"
        assert {item["session_id"]: item["answer"] for item in game["answers"]} == {
            a_id: "have",
            b_id: "never",
        }
        assert game["answered_session_ids"] == [a_id, b_id]
        assert game["history"] == [{"round": 1, "result": "one_has"}]
        assert game["one_has_rounds"] == 1
        assert game["missed_rounds"] == 0

        # Either person can move the pair to the next prompt immediately.
        advanced = advance(b, a, game_id)
        game = advanced["never_have_i_ever"]
        assert game["round"] == 2
        assert game["phase"] == "answering"
        assert game["prompt"]["id"] != first_prompt["id"]
        assert game["answers"] == []
        assert game["answered_session_ids"] == []

        # A duplicate advance is a harmless conflict, not a second prompt.
        b.send("game.nhie.next", {"game_id": game_id})
        assert b.until("error")["payload"]["code"] == "GAME_PHASE"
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_timeout_drops_the_lone_answer_and_never_freezes_the_chat():
    http_a, _ = make_session("NhieTimeoutA")
    http_b, _ = make_session("NhieTimeoutB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started = start_game(a, b)
        game_id = started["game_id"]
        first_prompt = started["never_have_i_ever"]["prompt"]
        answer(a, b, game_id, "have")
        expire_deadline(game_id)

        # The late answer cannot land on the closed prompt. The server first
        # advances to a fresh prompt and then answers with a retryable conflict.
        b.send("game.nhie.answer", {"game_id": game_id, "answer": "never"})
        seen = collect(b, {"error", "game.state"})
        assert payload_of(seen, "error")["code"] == "GAME_TURN_ENDED"
        state = payload_of(seen, "game.state")
        a.until("game.state")

        game = state["never_have_i_ever"]
        assert state["status"] == "active"
        assert game["round"] == 2
        assert game["phase"] == "answering"
        assert game["prompt"]["id"] != first_prompt["id"]
        assert game["answers"] == []
        assert game["answered_session_ids"] == []
        assert game["history"] == [{"round": 1, "result": "missed"}]
        assert game["missed_rounds"] == 1
        assert game["result"] is None
        assert '"have"' not in json.dumps(game)

        row = asyncio.run(
            fetchrow(
                "select state from games where id = $1",
                uuid.UUID(game_id),
            )
        )
        stored = json.loads(row["state"])
        assert stored["answers"] == []
        assert stored["history"] == [{"round": 1, "result": "missed"}]

        # The next prompt is playable immediately.
        answer(a, b, game_id, "never")
        reveal = answer(b, a, game_id, "never")
        assert reveal["never_have_i_ever"]["result"] == "both_never"
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_full_game_completes_with_counts_and_scrubs_every_answer():
    http_a, _ = make_session("NhieFullA")
    http_b, _ = make_session("NhieFullB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started = start_game(a, b)
        game_id = started["game_id"]
        rounds = started["never_have_i_ever"]["max_rounds"]
        assert 3 <= rounds <= 10

        prompts: set[str] = set()
        state = started
        for round_number in range(1, rounds + 1):
            game = state["never_have_i_ever"]
            assert game["round"] == round_number
            assert game["phase"] == "answering"
            prompts.add(game["prompt"]["text"])
            answer(a, b, game_id, "have")
            reveal = answer(b, a, game_id, "never")
            assert reveal["never_have_i_ever"]["phase"] == "reveal"
            state = advance(a, b, game_id, final=round_number == rounds)

        # The recap is neutral: counts and result kinds only, no winner.
        assert state["status"] == "completed"
        assert state["reason"] == "finished"
        game = state["never_have_i_ever"]
        assert game["phase"] == "complete"
        assert game["prompt"] is None
        assert game["answers"] == []
        assert game["answered_session_ids"] == []
        assert game["result"] is None
        assert game["one_has_rounds"] == rounds
        assert game["both_have_rounds"] == 0
        assert game["both_never_rounds"] == 0
        assert game["missed_rounds"] == 0
        assert len(game["history"]) == rounds
        assert {entry["result"] for entry in game["history"]} == {"one_has"}

        row = asyncio.run(
            fetchrow(
                "select game_type, status, state from games where id = $1",
                uuid.UUID(game_id),
            )
        )
        assert row["game_type"] == "never_have_i_ever"
        assert row["status"] == "completed"
        stored_text = row["state"]
        for text in prompts:
            assert text not in stored_text
        stored = json.loads(stored_text)
        assert stored["prompts"] == []
        assert stored["answers"] == []
        assert stored["host_session_id"] is None
        assert stored["guest_session_id"] is None
        assert len(stored["history"]) == rounds
        assert "have" not in json.dumps(stored["answers"])
        assert "never" not in json.dumps(stored["answers"])

        # The chat keeps working after the recap.
        body = f"still talking after never have i ever {uuid.uuid4().hex[:6]}"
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


def test_reconnect_restores_the_open_prompt_without_the_locked_answer():
    http_a, _ = make_session("NhieResumeA")
    http_b, _ = make_session("NhieResumeB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_id = match_pair(a, b)["match_id"]
        started = start_game(a, b)
        game_id = started["game_id"]
        a_id = a.hello["payload"]["session"]["id"]
        prompt = started["never_have_i_ever"]["prompt"]
        answer(a, b, game_id, "have")

        a.close()
        a = None
        resumed_socket = open_socket(http_a, "A2")
        active = resumed_socket.hello["payload"]["active_match"]
        assert active["match_id"] == match_id
        resumed_game = active["game"]
        assert resumed_game["game_id"] == game_id
        game = resumed_game["never_have_i_ever"]
        assert game["phase"] == "answering"
        assert game["prompt"] == prompt
        assert game["answered_session_ids"] == [a_id]
        assert game["answers"] == []
        assert '"answer"' not in json.dumps(resumed_game)
        assert resumed_socket.until("match.resumed")["payload"]["game"][
            "never_have_i_ever"
        ]["prompt"] == prompt
        a = resumed_socket

        # Ending the room drops the whole stateful game, prompts included.
        b.send("game.nhie.answer", {"game_id": game_id, "answer": "never"})
        collect(b, {"ack", "game.state"})
        a.until("game.state")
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


def test_wrong_game_actions_and_missing_tone_are_rejected():
    http_a, _ = make_session("NhieWrongA")
    http_b, _ = make_session("NhieWrongB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)

        # A tone is required for this game and must be one of the deck tones.
        a.send("game.invite", {"game": "never_have_i_ever"})
        assert a.until("error")["payload"]["code"] == "VALIDATION_ERROR"
        a.send(
            "game.invite",
            {"game": "never_have_i_ever", "tone": "spicy"},
        )
        assert a.until("error")["payload"]["code"] == "VALIDATION_ERROR"

        # A Connect 4 board cannot take a Never Have I Ever answer.
        a.send("game.invite", {"game": "connect4"})
        collect(a, {"ack", "game.invited"})
        connect4_invite = b.until("game.invited")["payload"]
        a.send(
            "game.nhie.answer",
            {"game_id": connect4_invite["game_id"], "answer": "have"},
        )
        assert a.until("error")["payload"]["code"] == "GAME_UNAVAILABLE"
        b.send("game.decline", {"game_id": connect4_invite["game_id"]})
        collect(b, {"ack", "game.result"})
        a.until("game.result")

        started = start_game(a, b)
        game_id = started["game_id"]
        # Next is only valid on a reveal; answering is still open.
        a.send("game.nhie.next", {"game_id": game_id})
        assert a.until("error")["payload"]["code"] == "GAME_PHASE"
        # An unknown answer never reaches storage.
        a.send("game.nhie.answer", {"game_id": game_id, "answer": "maybe"})
        assert a.until("error")["payload"]["code"] == "VALIDATION_ERROR"

        row = asyncio.run(
            fetchrow(
                "select state from games where id = $1",
                uuid.UUID(game_id),
            )
        )
        stored = json.loads(row["state"])
        assert stored["phase"] == "answering"
        assert stored["answers"] == []
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()
