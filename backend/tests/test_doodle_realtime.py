"""Guess the Drawing in a real match: a hidden word, a live canvas, four rounds.

These tests prove the properties the game depends on: the secret word only ever
reaches the artist's own socket, completed strokes survive a reconnect, a guess
is decided by the server, roles rotate, and completion scrubs the drawing and
guesses from storage.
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


def start_game(a: Socket, b: Socket) -> tuple[dict, dict, dict]:
    a.send("game.invite", {"game": "guess_the_drawing"})
    collect(a, {"ack", "game.invited"})
    invited = b.until("game.invited")["payload"]
    assert invited["status"] == "invited"
    assert invited["game"] == "guess_the_drawing"
    assert invited["guess_the_drawing"]["word"] is None
    assert invited["guess_the_drawing"]["strokes"] == []
    game_id = invited["game_id"]

    b.send("game.accept", {"game_id": game_id})
    collect(b, {"ack", "game.started"})
    started = a.until("game.started")["payload"]
    assert started["status"] == "active"
    assert started["guess_the_drawing"]["word"] is None

    word_frame = a.until("game.doodle.word")["payload"]
    assert word_frame["game_id"] == game_id
    assert word_frame["round"] == 1
    assert word_frame["word"]
    assert word_frame["category"]
    # The word is targeted: the guesser never receives the user-channel event.
    b.expect_no("game.doodle.word")
    return started, word_frame, invited


def send_live(
    artist: Socket,
    game_id: str,
    *,
    round_number: int,
    stroke_id: int,
    seq: int,
    points: list[list[int]],
) -> None:
    artist.send(
        "game.doodle.live",
        {
            "game_id": game_id,
            "round": round_number,
            "stroke_id": stroke_id,
            "seq": seq,
            "color": "#17160f",
            "width": 4,
            "tool": "pen",
            "points": points,
        },
    )


def commit_stroke(
    artist: Socket,
    partner: Socket,
    game_id: str,
    *,
    round_number: int,
    stroke_id: int,
    points: list[list[int]],
) -> dict:
    artist.send(
        "game.doodle.stroke",
        {
            "game_id": game_id,
            "round": round_number,
            "stroke_id": stroke_id,
            "color": "#17160f",
            "width": 4,
            "tool": "pen",
            "points": points,
        },
    )
    seen = collect(artist, {"ack", "game.doodle.stroke"})
    echo = payload_of(seen, "game.doodle.stroke")
    partner_echo = partner.until("game.doodle.stroke")["payload"]
    assert echo["round"] == round_number
    assert partner_echo == echo
    return echo


def guess(socket: Socket, other: Socket, game_id: str, round_number: int, text: str):
    socket.send(
        "game.doodle.guess",
        {"game_id": game_id, "round": round_number, "text": text},
    )
    seen = collect(socket, {"ack", "game.state"}, limit=25)
    state = payload_of(seen, "game.state")
    assert other.until("game.state")["payload"] == state
    return state


def advance(socket: Socket, other: Socket, game_id: str, round_number: int):
    socket.send(
        "game.doodle.next", {"game_id": game_id, "round": round_number}
    )
    seen = collect(socket, {"ack", "game.state"}, limit=25)
    state = payload_of(seen, "game.state")
    assert other.until("game.state")["payload"] == state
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


def test_word_is_targeted_strokes_survive_reconnect_and_completion_scrubs():
    http_a, _ = make_session("DoodleA")
    http_b, _ = make_session("DoodleB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started, word_frame, invited = start_game(a, b)
        game_id = started["game_id"]
        host_id = a.hello["payload"]["session"]["id"]
        guest_id = b.hello["payload"]["session"]["id"]
        assert started["guess_the_drawing"]["artist_session_id"] == host_id
        assert started["guess_the_drawing"]["guesser_session_id"] == guest_id

        # Only the artist may draw.
        b.send(
            "game.doodle.stroke",
            {
                "game_id": game_id,
                "round": 1,
                "stroke_id": 0,
                "color": "#17160f",
                "width": 4,
                "tool": "pen",
                "points": [[1, 2], [3, 4]],
            },
        )
        assert b.until("error")["payload"]["code"] == "GAME_NOT_YOUR_TURN"

        send_live(
            a,
            game_id,
            round_number=1,
            stroke_id=0,
            seq=0,
            points=[[100, 100], [140, 150]],
        )
        live_b = b.until("game.doodle.live")["payload"]
        assert live_b["points"] == [[100, 100], [140, 150]]
        assert live_b["author_session_id"] == host_id
        a.until("game.doodle.live")

        stroke = commit_stroke(
            a,
            b,
            game_id,
            round_number=1,
            stroke_id=0,
            points=[[100, 100], [140, 150], [220, 300]],
        )
        assert stroke["author_session_id"] == host_id

        # A stale round id cannot draw on the current canvas.
        a.send(
            "game.doodle.stroke",
            {
                "game_id": game_id,
                "round": 2,
                "stroke_id": 1,
                "color": "#17160f",
                "width": 4,
                "tool": "pen",
                "points": [[1, 2]],
            },
        )
        assert a.until("error")["payload"]["code"] == "GAME_ROUND_STALE"

        # A wrong guess is shown to both people but never closes the round.
        state = guess(b, a, game_id, 1, "burger")
        doodle = state["guess_the_drawing"]
        assert doodle["phase"] == "drawing"
        assert doodle["word"] is None
        assert doodle["guesses"] == [
            {"session_id": guest_id, "text": "burger", "correct": False}
        ]
        assert word_frame["word"] not in json.dumps(state)

        # The guesser's reconnect snapshot restores the drawing but not the word.
        b.close()
        b = open_socket(http_b, "B2")
        active = b.hello["payload"]["active_match"]
        assert active["game"]["game_id"] == game_id
        restored = active["game"]["guess_the_drawing"]
        assert restored["word"] is None
        assert len(restored["strokes"]) == 1
        assert restored["strokes"][0]["points"] == [[100, 100], [140, 150], [220, 300]]
        b.until("match.resumed")

        # The server decides the win; the correct word opens the reveal.
        reveal = guess(b, a, game_id, 1, word_frame["word"].upper())
        doodle = reveal["guess_the_drawing"]
        assert state["status"] == "active"
        assert doodle["phase"] == "reveal"
        assert doodle["word"] == word_frame["word"]
        assert doodle["reveal_reason"] == "guessed"
        assert doodle["guest_score"] > 0
        assert doodle["host_score"] == 0
        assert doodle["guessed_by_session_id"] == guest_id

        # Either person may advance; roles rotate and the new artist gets the word.
        second = advance(a, b, game_id, 1)
        doodle = second["guess_the_drawing"]
        assert second["guess_the_drawing"]["round"] == 2
        assert doodle["artist_session_id"] == guest_id
        assert doodle["guesser_session_id"] == host_id
        assert doodle["word"] is None
        second_word = b.until("game.doodle.word")["payload"]
        assert second_word["round"] == 2
        assert second_word["word"]
        a.expect_no("game.doodle.word")

        # The artist can give up: the round reveals as missed with no points.
        b.send("game.doodle.skip", {"game_id": game_id, "round": 2})
        seen = collect(b, {"ack", "game.state"})
        skipped = payload_of(seen, "game.state")
        assert a.until("game.state")["payload"] == skipped
        doodle = skipped["guess_the_drawing"]
        assert doodle["phase"] == "reveal"
        assert doodle["reveal_reason"] == "skipped"
        assert doodle["round_points"] == 0
        assert doodle["guest_score"] == reveal["guess_the_drawing"]["guest_score"]

        a.send("game.doodle.next", {"game_id": game_id, "round": 2})
        seen = collect(
            a, {"ack", "game.state", "game.doodle.word"}, limit=25
        )
        third = payload_of(seen, "game.state")
        assert b.until("game.state")["payload"] == third
        assert third["guess_the_drawing"]["round"] == 3
        # Round 3 returns the pen to the host, so the host gets the word.
        third_word = payload_of(seen, "game.doodle.word")
        assert third_word["round"] == 3
        b.expect_no("game.doodle.word")

        a.send("game.doodle.skip", {"game_id": game_id, "round": 3})
        seen = collect(a, {"ack", "game.state"})
        skipped = payload_of(seen, "game.state")
        b.until("game.state")
        b.send("game.doodle.next", {"game_id": game_id, "round": 3})
        seen = collect(
            b, {"ack", "game.state", "game.doodle.word"}, limit=25
        )
        fourth = payload_of(seen, "game.state")
        a.until("game.state")
        assert fourth["guess_the_drawing"]["round"] == 4
        assert payload_of(seen, "game.doodle.word")["round"] == 4
        a.expect_no("game.doodle.word")

        b.send("game.doodle.skip", {"game_id": game_id, "round": 4})
        seen = collect(b, {"ack", "game.state"})
        a.until("game.state")
        a.send("game.doodle.next", {"game_id": game_id, "round": 4})
        seen = collect(a, {"ack", "game.result"}, limit=25)
        result = payload_of(seen, "game.result")
        result_b = b.until("game.result")["payload"]
        assert result == result_b
        assert result["status"] == "won"
        assert result["winner_session_id"] == guest_id
        assert result["reason"] == "finished"
        assert result["guess_the_drawing"]["phase"] == "complete"
        assert result["guess_the_drawing"]["word"] is None
        assert result["guess_the_drawing"]["strokes"] == []
        assert result["guess_the_drawing"]["guesses"] == []
        assert len(result["guess_the_drawing"]["history"]) == 4

        row = asyncio.run(
            fetchrow(
                "select status, state->>'word' as word, "
                "json_array_length(state->'strokes') as strokes, "
                "json_array_length(state->'guesses') as guesses "
                "from games where id = $1",
                uuid.UUID(game_id),
            )
        )
        assert row["status"] == "won"
        assert row["word"] is None
        assert row["strokes"] == 0
        assert row["guesses"] == 0
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_expired_drawing_reveals_and_rotates_without_freezing_the_chat():
    http_a, _ = make_session("DoodleLateA")
    http_b, _ = make_session("DoodleLateB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started, _, _ = start_game(a, b)
        game_id = started["game_id"]
        host_id = a.hello["payload"]["session"]["id"]
        guest_id = b.hello["payload"]["session"]["id"]

        # The guesser cannot ask to peek at a word they should not know.
        b.send("game.doodle.peek", {"game_id": game_id, "round": 1})
        assert b.until("error")["payload"]["code"] == "GAME_NOT_YOUR_TURN"

        commit_stroke(
            a,
            b,
            game_id,
            round_number=1,
            stroke_id=0,
            points=[[10, 10], [40, 40]],
        )

        # Force the clock closed. A resolve closes the drawing as missed and
        # opens the reveal instead of leaving the pair stuck on a dead round.
        expire_deadline(game_id)
        a.send("game.doodle.live", {
            "game_id": game_id,
            "round": 1,
            "stroke_id": 1,
            "seq": 0,
            "color": "#17160f",
            "width": 4,
            "tool": "pen",
            "points": [[1, 2]],
        })
        assert a.until("error")["payload"]["code"] == "GAME_TURN_ENDED"

        b.send("game.resolve", {"game_id": game_id})
        seen = collect(b, {"ack", "game.state"})
        reveal = payload_of(seen, "game.state")
        assert a.until("game.state")["payload"] == reveal
        doodle = reveal["guess_the_drawing"]
        assert doodle["phase"] == "reveal"
        assert doodle["reveal_reason"] == "missed"
        assert doodle["round_points"] == 0
        assert doodle["word"]
        assert len(doodle["strokes"]) == 1

        a.send("game.doodle.next", {"game_id": game_id, "round": 1})
        seen = collect(a, {"ack", "game.state"})
        second = payload_of(seen, "game.state")
        assert b.until("game.state")["payload"] == second
        assert second["guess_the_drawing"]["artist_session_id"] == guest_id
        assert second["guess_the_drawing"]["guesser_session_id"] == host_id
        word = b.until("game.doodle.word")["payload"]
        assert word["round"] == 2
        assert word["word"]
        a.expect_no("game.doodle.word")

        # A stale round id cannot act on the new drawing.
        a.send(
            "game.doodle.guess",
            {"game_id": game_id, "round": 1, "text": "late"},
        )
        assert a.until("error")["payload"]["code"] == "GAME_ROUND_STALE"
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()
