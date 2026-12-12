"""Tic Tac Toe lives inside the match and stays server-authoritative."""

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


def play_cell(
    a: Socket, b: Socket, game_id: str, cell: int
) -> tuple[dict, dict]:
    a.send("game.cell", {"game_id": game_id, "cell": cell})
    seen = collect(a, {"ack", "game.state"})
    state_a = next(
        frame["payload"] for frame in seen if frame["type"] == "game.state"
    )
    state_b = b.until("game.state")["payload"]
    assert state_a["board"] == state_b["board"]
    return state_a, state_b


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


def test_tic_tac_toe_invite_play_win_and_reconnect():
    http_a, _ = make_session("TicA")
    http_b, _ = make_session("TicB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_id = match_pair(a, b)["match_id"]

        a.send("game.invite", {"game": "tic_tac_toe"})
        collect(a, {"ack", "game.invited"})
        invited = b.until("game.invited")["payload"]
        assert invited["status"] == "invited"
        assert invited["game"] == "tic_tac_toe"
        assert invited["host_session_id"] == a.hello["payload"]["session"]["id"]
        assert invited["guest_session_id"] == b.hello["payload"]["session"]["id"]
        game_id = invited["game_id"]

        b.send("game.accept", {"game_id": game_id})
        collect(b, {"ack", "game.started"})
        started = a.until("game.started")["payload"]
        assert started["status"] == "active"
        assert started["board"] == [0] * 9
        assert started["turn_session_id"] == a.hello["payload"]["session"]["id"]

        # Only the host opens; the guest cannot jump the turn.
        b.send("game.cell", {"game_id": game_id, "cell": 4})
        error = b.until("error")
        assert error["payload"]["code"] == "GAME_NOT_YOUR_TURN"

        first, _ = play_cell(a, b, game_id, 0)
        assert first["board"][0] == 1
        assert first["moves"] == 1

        # A taken square is rejected without changing the board.
        b.send("game.cell", {"game_id": game_id, "cell": 0})
        error = b.until("error")
        assert error["payload"]["code"] == "GAME_CELL_TAKEN"
        assert asyncio.run(
            fetchval(
                "select board->>0 from games where id = $1", uuid.UUID(game_id)
            )
        ) == "1"

        play_cell(b, a, game_id, 3)

        # A reconnect restores the same nine-cell board in the invite/board
        # branch, not the conversation-game state branch.
        a.close()
        a = open_socket(http_a, "A2")
        active = a.hello["payload"]["active_match"]
        assert active["match_id"] == match_id
        assert active["game"]["game_id"] == game_id
        assert active["game"]["game"] == "tic_tac_toe"
        assert active["game"]["board"] == [1, 0, 0, 2, 0, 0, 0, 0, 0]
        resumed = a.until("match.resumed")["payload"]
        assert resumed["game"]["board"] == active["game"]["board"]

        play_cell(a, b, game_id, 1)
        play_cell(b, a, game_id, 4)
        a.send("game.cell", {"game_id": game_id, "cell": 2})
        seen_a = collect(a, {"ack", "game.state", "game.result"})
        result_a = next(
            frame["payload"] for frame in seen_a if frame["type"] == "game.result"
        )
        result_b = b.until("game.result")["payload"]
        assert result_a["status"] == "won"
        assert result_a["winner_session_id"] == a.hello["payload"]["session"]["id"]
        assert result_b["winner_session_id"] == a.hello["payload"]["session"]["id"]
        assert result_b["reason"] == "finished"
        assert result_b["board"] == [1, 1, 1, 2, 2, 0, 0, 0, 0]
        assert asyncio.run(
            fetchval("select status from games where id = $1", uuid.UUID(game_id))
        ) == "won"

        # A closed board accepts no more moves.
        b.send("game.cell", {"game_id": game_id, "cell": 5})
        error = b.until("error")
        assert error["payload"]["code"] == "GAME_UNAVAILABLE"
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_expired_turn_abandons_the_board_before_a_late_move():
    http_a, _ = make_session("TicLateA")
    http_b, _ = make_session("TicLateB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)

        a.send("game.invite", {"game": "tic_tac_toe"})
        collect(a, {"ack", "game.invited"})
        game_id = b.until("game.invited")["payload"]["game_id"]
        b.send("game.accept", {"game_id": game_id})
        collect(b, {"ack", "game.started"})
        a.until("game.started")

        # Force the clock closed without waiting 120 seconds. A late click must
        # abandon the board first, never revive a turn the deadline ended.
        expired = asyncio.run(
            fetchval(
                "update games set turn_deadline_at = now() - interval '1 second' "
                "where id = $1 returning status",
                uuid.UUID(game_id),
            )
        )
        assert expired == "active"

        a.send("game.cell", {"game_id": game_id, "cell": 4})
        error = a.until("error")
        assert error["payload"]["code"] == "GAME_TIMED_OUT"

        closed = b.until("game.result")["payload"]
        assert closed["status"] == "abandoned"
        assert closed["reason"] == "timeout"
        assert closed["turn_session_id"] is None
        assert closed["board"] == [0] * 9
        assert asyncio.run(
            fetchval("select status from games where id = $1", uuid.UUID(game_id))
        ) == "abandoned"
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()
