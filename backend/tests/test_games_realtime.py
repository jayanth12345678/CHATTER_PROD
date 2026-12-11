"""Connect 4 lives inside the match and never blocks the conversation."""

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


def play_move(
    a: Socket, b: Socket, game_id: str, column: int
) -> tuple[dict, dict]:
    a.send("game.move", {"game_id": game_id, "column": column})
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


def test_connect4_invite_play_win_then_decline():
    http_a, _ = make_session("GameA")
    http_b, _ = make_session("GameB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)

        a.send("game.invite", {"game": "connect4"})
        collect(a, {"ack", "game.invited"})
        invited = b.until("game.invited")["payload"]
        assert invited["status"] == "invited"
        assert invited["host_session_id"] == a.hello["payload"]["session"]["id"]
        assert invited["guest_session_id"] == b.hello["payload"]["session"]["id"]
        game_id = invited["game_id"]

        b.send("game.accept", {"game_id": game_id})
        collect(b, {"ack", "game.started"})
        started = a.until("game.started")["payload"]
        assert started["status"] == "active"
        assert started["turn_session_id"] == a.hello["payload"]["session"]["id"]
        assert started["board"] == [0] * 42

        # A drops in column 0 three times, B answers in column 1.
        for _ in range(3):
            play_move(a, b, game_id, 0)
            play_move(b, a, game_id, 1)

        # It is A's turn; B cannot jump the queue.
        b.send("game.move", {"game_id": game_id, "column": 2})
        error = b.until("error")
        assert error["payload"]["code"] == "GAME_NOT_YOUR_TURN"

        a.send("game.move", {"game_id": game_id, "column": 0})
        seen_a = collect(a, {"ack", "game.state", "game.result"})
        result_a = next(
            frame["payload"] for frame in seen_a if frame["type"] == "game.result"
        )
        result_b = b.until("game.result")["payload"]
        assert result_a["status"] == "won"
        assert result_a["winner_session_id"] == a.hello["payload"]["session"]["id"]
        assert result_b["winner_session_id"] == a.hello["payload"]["session"]["id"]
        assert result_b["reason"] == "finished"
        assert asyncio.run(
            fetchval("select status from games where id = $1", uuid.UUID(game_id))
        ) == "won"

        # Play again, decline, and the chat still works afterwards.
        a.send("game.invite", {"game": "connect4"})
        collect(a, {"ack", "game.invited"})
        second = b.until("game.invited")["payload"]
        b.send("game.decline", {"game_id": second["game_id"]})
        collect(b, {"ack", "game.result"})
        declined = a.until("game.result")["payload"]
        assert declined["status"] == "declined"
        assert declined["reason"] == "declined"

        body = f"still here {uuid.uuid4().hex[:6]}"
        a.send(
            "chat.message",
            {"client_msg_id": str(uuid.uuid4()), "body": body},
        )
        echoed = b.until("chat.message")["payload"]
        assert echoed["body"] == body
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_expired_invite_does_not_block_a_fresh_invite():
    http_a, _ = make_session("GameExpiredA")
    http_b, _ = make_session("GameExpiredB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)

        a.send("game.invite", {"game": "connect4"})
        collect(a, {"ack", "game.invited"})
        first = b.until("game.invited")["payload"]

        asyncio.run(
            fetchval(
                "update games set expires_at = now() - interval '1 second' "
                "where id = $1 returning status",
                uuid.UUID(first["game_id"]),
            )
        )

        # The sweeper runs once a minute, so the invite path must close the
        # expired board itself instead of returning GAME_ALREADY_OPEN.
        a.send("game.invite", {"game": "connect4"})
        seen = collect(a, {"ack", "game.invited"})
        fresh = next(
            frame["payload"] for frame in seen if frame["type"] == "game.invited"
        )
        assert fresh["game_id"] != first["game_id"]
        assert b.until("game.invited")["payload"]["game_id"] == fresh["game_id"]
        assert asyncio.run(
            fetchval(
                "select status from games where id = $1", uuid.UUID(first["game_id"])
            )
        ) == "abandoned"
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_connect4_reconnect_restores_board_and_match_end_abandons_it():
    http_a, _ = make_session("GameReconnectA")
    http_b, _ = make_session("GameReconnectB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_id = match_pair(a, b)["match_id"]

        a.send("game.invite", {"game": "connect4"})
        collect(a, {"ack", "game.invited"})
        invited = b.until("game.invited")["payload"]
        b.send("game.accept", {"game_id": invited["game_id"]})
        collect(b, {"ack", "game.started"})
        a.until("game.started")
        play_move(a, b, invited["game_id"], 3)

        # The old socket is replaced, but the board survives with the match.
        a.close()
        a = open_socket(http_a, "A2")
        active = a.hello["payload"]["active_match"]
        assert active["match_id"] == match_id
        assert active["game"]["game_id"] == invited["game_id"]
        assert active["game"]["board"][3] == 1
        resumed = a.until("match.resumed")["payload"]
        assert resumed["game"]["board"] == active["game"]["board"]

        # Ending the conversation closes the board without a separate action.
        a.send("chat.end", {"reason": "leave"})
        a.until("chat.ended")
        b.until("chat.ended")
        status = asyncio.run(
            fetchval(
                "select status from games where id = $1", uuid.UUID(invited["game_id"])
            )
        )
        assert status == "abandoned"
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()
