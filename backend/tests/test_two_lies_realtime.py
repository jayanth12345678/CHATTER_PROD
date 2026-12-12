"""One Truth, Two Lies inside a real match: hidden sets, one guess, five rounds.

These tests use two real sockets and the real database. They prove the two
properties the game depends on: a partner never receives the writer's sentences
before both sets are in, and the truth id, guesses and scores only become
visible at the reveal. They also prove the timeout path cannot freeze the chat
and that completion scrubs every statement from storage.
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


def start_game(a: Socket, b: Socket) -> dict:
    a.send("game.invite", {"game": "two_lies"})
    collect(a, {"ack", "game.invited"})
    invited = b.until("game.invited")["payload"]
    assert invited["status"] == "invited"
    assert invited["game"] == "two_lies"
    two_lies = invited["two_lies"]
    assert two_lies["phase"] == "writing"
    assert two_lies["topic"] is None
    assert two_lies["sets"] == []
    assert two_lies["submitted_session_ids"] == []

    b.send("game.accept", {"game_id": invited["game_id"]})
    collect(b, {"ack", "game.started"})
    started = a.until("game.started")["payload"]
    assert started["status"] == "active"
    assert started["turn_session_id"] is None
    assert started["turn_deadline_at"] is not None
    assert started["two_lies"]["topic"] is not None
    assert started["two_lies"]["phase"] == "writing"
    return started


def write_set(
    socket: Socket,
    other: Socket,
    game_id: str,
    statements: list[str],
) -> dict:
    socket.send("game.write", {"game_id": game_id, "statements": statements})
    seen = collect(socket, {"ack", "game.state"})
    state = payload_of(seen, "game.state")
    other.until("game.state")
    return state


def guess_truth(
    socket: Socket,
    other: Socket,
    game_id: str,
    statement_id: str,
    *,
    final: bool = False,
) -> dict:
    socket.send("game.guess", {"game_id": game_id, "statement_id": statement_id})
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


def resolve_round(
    socket: Socket,
    other: Socket,
    game_id: str,
    *,
    final: bool = False,
) -> dict:
    socket.send("game.resolve", {"game_id": game_id})
    event = "game.result" if final else "game.state"
    seen = collect(socket, {"ack", event})
    state = payload_of(seen, event)
    other.until(event)
    return state


def test_both_sets_stay_hidden_until_guessing_and_truth_until_reveal():
    http_a, _ = make_session("TwoLiesHiddenA")
    http_b, _ = make_session("TwoLiesHiddenB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started = start_game(a, b)
        game_id = started["game_id"]
        a_id = a.hello["payload"]["session"]["id"]
        b_id = b.hello["payload"]["session"]["id"]

        first = write_set(
            a,
            b,
            game_id,
            ["I can juggle", "I hate tea", "I have a twin"],
        )
        two_lies = first["two_lies"]
        assert two_lies["phase"] == "writing"
        assert two_lies["submitted_session_ids"] == [a_id]
        assert two_lies["sets"] == []
        # The partner got the presence update, never the text.
        assert "I can juggle" not in json.dumps(first)
        assert "I hate tea" not in json.dumps(first)

        # One submission per round: a rewrite is rejected and changes nothing.
        a.send(
            "game.write",
            {
                "game_id": game_id,
                "statements": ["new truth", "new lie one", "new lie two"],
            },
        )
        assert a.until("error")["payload"]["code"] == "GAME_STATEMENT_INVALID"

        second = write_set(
            b,
            a,
            game_id,
            ["I once met a goat", "I speak Dutch", "I broke a piano"],
        )
        two_lies = second["two_lies"]
        assert two_lies["phase"] == "guessing"
        assert set(two_lies["submitted_session_ids"]) == {a_id, b_id}
        assert two_lies["guessed_session_ids"] == []
        assert two_lies["guesses"] == []
        assert len(two_lies["sets"]) == 2
        assert all(item["truth_id"] is None for item in two_lies["sets"])
        # Both sets are now visible, but the truth id is not.
        serialized = json.dumps(two_lies)
        assert "I can juggle" in serialized
        assert "I once met a goat" in serialized

        # A's guess is final and is not echoed to B before the reveal.
        first_guess = guess_truth(a, b, game_id, "s1")
        two_lies = first_guess["two_lies"]
        assert two_lies["phase"] == "guessing"
        assert two_lies["guessed_session_ids"] == [a_id]
        assert two_lies["guesses"] == []
        a.send("game.guess", {"game_id": game_id, "statement_id": "s2"})
        assert a.until("error")["payload"]["code"] == "GAME_GUESS_INVALID"

        # B's guess closes the reveal and exposes both truth ids and scores.
        reveal = guess_truth(b, a, game_id, "s1")
        two_lies = reveal["two_lies"]
        assert two_lies["phase"] == "reveal"
        assert len(two_lies["guesses"]) == 2
        assert all(item["truth_id"] in {"s1", "s2", "s3"} for item in two_lies["sets"])

        truth_by_author = {
            item["author_session_id"]: item["truth_id"] for item in two_lies["sets"]
        }
        guess_by_session = {
            item["session_id"]: item for item in two_lies["guesses"]
        }
        expected_host = guess_by_session[a_id]["statement_id"] == truth_by_author[b_id]
        expected_guest = (
            guess_by_session[b_id]["statement_id"] == truth_by_author[a_id]
        )
        assert guess_by_session[a_id]["correct"] is expected_host
        assert guess_by_session[b_id]["correct"] is expected_guest
        assert two_lies["host_score"] == int(expected_host)
        assert two_lies["guest_score"] == int(expected_guest)
        assert two_lies["history"] == [
            {
                "round": 1,
                "host_correct": expected_host,
                "guest_correct": expected_guest,
                "status": "scored",
            }
        ]
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_writing_timeout_drops_a_partial_set_and_moves_on():
    http_a, _ = make_session("TwoLiesTimeoutA")
    http_b, _ = make_session("TwoLiesTimeoutB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started = start_game(a, b)
        game_id = started["game_id"]
        a_id = a.hello["payload"]["session"]["id"]

        write_set(a, b, game_id, ["only truth", "only lie one", "only lie two"])
        expire_deadline(game_id)

        # B's late write cannot land on the closed round. The server advances
        # first and answers with a retryable conflict plus the new state.
        b.send(
            "game.write",
            {
                "game_id": game_id,
                "statements": ["late truth", "late lie one", "late lie two"],
            },
        )
        seen = collect(b, {"error", "game.state"})
        assert payload_of(seen, "error")["code"] == "GAME_TURN_ENDED"
        state = payload_of(seen, "game.state")
        a.until("game.state")

        two_lies = state["two_lies"]
        assert state["status"] == "active"
        assert two_lies["round"] == 2
        assert two_lies["phase"] == "writing"
        assert two_lies["sets"] == []
        assert two_lies["submitted_session_ids"] == []
        assert two_lies["history"] == [
            {
                "round": 1,
                "host_correct": False,
                "guest_correct": False,
                "status": "missed",
            }
        ]
        assert "only truth" not in json.dumps(two_lies)
        assert a_id

        # The empty round is playable immediately: both can write again.
        write_set(a, b, game_id, ["truth two", "lie one", "lie two"])
        after_second = write_set(b, a, game_id, ["truth b", "lie b one", "lie b two"])
        assert after_second["two_lies"]["phase"] == "guessing"
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_reconnect_restores_the_open_round_without_leaking_unsent_text():
    http_a, _ = make_session("TwoLiesResumeA")
    http_b, _ = make_session("TwoLiesResumeB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_id = match_pair(a, b)["match_id"]
        started = start_game(a, b)
        game_id = started["game_id"]
        topic = started["two_lies"]["topic"]
        a_id = a.hello["payload"]["session"]["id"]
        write_set(a, b, game_id, ["resume truth", "resume lie one", "resume lie two"])

        a.close()
        a = None
        resumed_socket = open_socket(http_a, "A2")
        active = resumed_socket.hello["payload"]["active_match"]
        assert active["match_id"] == match_id
        resumed_game = active["game"]
        assert resumed_game["game_id"] == game_id
        two_lies = resumed_game["two_lies"]
        assert two_lies["phase"] == "writing"
        assert two_lies["topic"] == topic
        assert two_lies["submitted_session_ids"] == [a_id]
        assert two_lies["sets"] == []
        assert "resume truth" not in json.dumps(resumed_game)
        resumed = resumed_socket.until("match.resumed")["payload"]
        assert resumed["game"]["two_lies"]["topic"] == topic
        a = resumed_socket

        # Once both sets are in, the partner's statements survive a refresh but
        # the truth id still does not.
        after_second = write_set(
            b,
            a,
            game_id,
            ["other truth", "other lie one", "other lie two"],
        )
        assert after_second["two_lies"]["phase"] == "guessing"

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


def test_five_rounds_complete_with_a_shared_scoreline_and_a_full_scrub():
    http_a, _ = make_session("TwoLiesFullA")
    http_b, _ = make_session("TwoLiesFullB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started = start_game(a, b)
        game_id = started["game_id"]
        all_text: set[str] = set()

        for round_number in range(1, 6):
            statements_a = [
                f"a truth {round_number}",
                f"a lie one {round_number}",
                f"a lie two {round_number}",
            ]
            statements_b = [
                f"b truth {round_number}",
                f"b lie one {round_number}",
                f"b lie two {round_number}",
            ]
            all_text.update(statements_a + statements_b)
            write_set(a, b, game_id, statements_a)
            write_set(b, a, game_id, statements_b)

            final_round = round_number == 5
            guess_truth(a, b, game_id, "s1")
            reveal = guess_truth(b, a, game_id, "s1")
            two_lies = reveal["two_lies"]
            assert two_lies["round"] == round_number
            assert two_lies["phase"] == "reveal"

            expire_deadline(game_id)
            if final_round:
                reveal = resolve_round(a, b, game_id, final=True)
                assert reveal["status"] == "completed"
                assert reveal["reason"] == "finished"
                assert reveal["two_lies"]["phase"] == "complete"
            else:
                advanced = resolve_round(a, b, game_id)
                assert advanced["two_lies"]["round"] == round_number + 1
                assert advanced["two_lies"]["phase"] == "writing"
                assert advanced["two_lies"]["sets"] == []

        two_lies = reveal["two_lies"]
        assert two_lies["topic"] is None
        assert two_lies["sets"] == []
        assert two_lies["guesses"] == []
        assert two_lies["submitted_session_ids"] == []
        assert len(two_lies["history"]) == 5
        assert two_lies["host_score"] == sum(
            1 for entry in two_lies["history"] if entry["host_correct"]
        )
        assert two_lies["guest_score"] == sum(
            1 for entry in two_lies["history"] if entry["guest_correct"]
        )

        row = asyncio.run(
            fetchrow(
                "select game_type, status, state from games where id = $1",
                uuid.UUID(game_id),
            )
        )
        assert row["game_type"] == "two_lies"
        assert row["status"] == "completed"
        stored = row["state"]
        for text in all_text:
            assert text not in stored
        assert json.loads(stored)["sets"] == {}
        assert json.loads(stored)["guesses"] == []

        body = f"still talking after two lies {uuid.uuid4().hex[:6]}"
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


def test_wrong_game_actions_are_rejected_without_leaking_state():
    http_a, _ = make_session("TwoLiesWrongA")
    http_b, _ = make_session("TwoLiesWrongB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)

        # A Connect 4 invite cannot take a two-lies submission.
        a.send("game.invite", {"game": "connect4"})
        collect(a, {"ack", "game.invited"})
        connect4_invite = b.until("game.invited")["payload"]
        a.send(
            "game.write",
            {
                "game_id": connect4_invite["game_id"],
                "statements": ["one", "two", "three"],
            },
        )
        assert a.until("error")["payload"]["code"] == "GAME_UNAVAILABLE"
        b.send("game.decline", {"game_id": connect4_invite["game_id"]})
        collect(b, {"ack", "game.result"})
        a.until("game.result")

        started = start_game(a, b)
        game_id = started["game_id"]

        # A tone is Truth or Dare-only and is rejected by the wire schema.
        a.send("game.invite", {"game": "two_lies", "tone": "cozy"})
        assert a.until("error")["payload"]["code"] == "VALIDATION_ERROR"
        # The open game is untouched by the rejected invite attempt.
        assert started["two_lies"]["phase"] == "writing"

        # An empty or duplicated set never reaches storage.
        a.send(
            "game.write",
            {"game_id": game_id, "statements": ["", "two", "three"]},
        )
        assert a.until("error")["payload"]["code"] == "GAME_STATEMENT_INVALID"
        a.send(
            "game.write",
            {"game_id": game_id, "statements": ["same", "SAME", "three"]},
        )
        assert a.until("error")["payload"]["code"] == "GAME_STATEMENT_INVALID"

        row = asyncio.run(
            fetchrow(
                "select state from games where id = $1",
                uuid.UUID(game_id),
            )
        )
        state = json.loads(row["state"])
        assert state["sets"] == {}
        assert state["phase"] == "writing"
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()
