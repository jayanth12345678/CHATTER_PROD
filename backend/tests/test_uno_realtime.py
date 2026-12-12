"""UNO inside a real match: two sockets, one authoritative private table."""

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


def start_game(a: Socket, b: Socket) -> dict:
    a.send("game.invite", {"game": "uno"})
    collect(a, {"ack", "game.invited"})
    invited = b.until("game.invited")["payload"]
    assert invited["status"] == "invited"
    assert invited["uno"]["phase"] == "mode_vote"
    assert invited["uno"]["hand"] == []
    assert invited["uno"]["mode"] is None
    b.send("game.accept", {"game_id": invited["game_id"]})
    collect(b, {"ack", "game.started"})
    started = a.until("game.started")["payload"]
    assert started["uno"]["phase"] == "mode_vote"
    assert started["uno"]["hand"] == []
    return started


def vote_both_views(
    first: Socket,
    second: Socket,
    game_id: str,
    mode: str = "stacking",
    *,
    second_mode: str | None = None,
) -> tuple[dict, dict]:
    """Vote from both people and return each person's own final frame."""
    first.send("game.uno.mode", {"game_id": game_id, "mode": mode})
    collect(first, {"ack", "game.state"})
    second.until("game.state")
    second.send(
        "game.uno.mode",
        {"game_id": game_id, "mode": second_mode or mode},
    )
    b_seen = collect(second, {"ack", "game.state"})
    b_state = next(
        frame["payload"] for frame in b_seen if frame["type"] == "game.state"
    )
    a_state = first.until("game.state")["payload"]
    return a_state, b_state


def vote_both(
    first: Socket,
    second: Socket,
    game_id: str,
    mode: str = "stacking",
    *,
    second_mode: str | None = None,
) -> dict:
    return vote_both_views(
        first, second, game_id, mode, second_mode=second_mode
    )[0]


def started_table(a: Socket, b: Socket, mode: str = "stacking") -> dict:
    started = start_game(a, b)
    state = vote_both(a, b, started["game_id"], mode)
    assert state["uno"]["phase"] == "playing"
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


def table_state(
    *,
    host_id: str,
    guest_id: str,
    host_hand: list[dict],
    guest_hand: list[dict],
    top: dict,
    turn_id: str,
    mode: str = "basic",
    draw_pile: list[dict] | None = None,
) -> dict:
    return {
        "version": 1,
        "mode": mode,
        "phase": "playing",
        "votes": [],
        "mode_reason": "agreed",
        "hands": {host_id: host_hand, guest_id: guest_hand},
        "draw_pile": draw_pile or [],
        "discard": [top],
        "active_color": top["color"],
        "turn_session_id": turn_id,
        "pending_draw": 0,
        "pending_kind": None,
        "last_draw_by": None,
        "drawn_card_id": None,
        "drawn_by": None,
        "turn_count": 0,
        "timeouts": 0,
        "history": [],
        "winner_session_id": None,
        "end_reason": None,
        "cards_left": {host_id: len(host_hand), guest_id: len(guest_hand)},
    }


def rewrite_table(game_id: str, state: dict, *, turn_id: str) -> None:
    asyncio.run(
        fetchrow(
            "update games set state = $2::json, turn_session_id = $3, "
            "turn_deadline_at = now() + interval '60 seconds' where id = $1",
            uuid.UUID(game_id),
            json.dumps(state),
            uuid.UUID(turn_id),
        )
    )


def test_mode_vote_deals_private_hands_and_the_host_moves_first():
    http_a, _ = make_session("UnoVoteA")
    http_b, _ = make_session("UnoVoteB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started = start_game(a, b)
        game_id = started["game_id"]
        a_id = a.hello["payload"]["session"]["id"]

        first_vote, b_state = vote_both_views(a, b, game_id, "stacking")
        uno = first_vote["uno"]
        assert uno["mode"] == "stacking"
        assert uno["mode_reason"] == "agreed"
        assert uno["phase"] == "playing"
        assert len(uno["hand"]) == 7
        assert uno["opponent_hand_count"] == 7
        assert uno["top_card"]["kind"] == "number"
        assert uno["active_color"] == uno["top_card"]["color"]
        assert first_vote["turn_session_id"] == a_id
        assert first_vote["status"] == "active"

        assert len(b_state["uno"]["hand"]) == 7
        assert b_state["uno"]["opponent_hand_count"] == 7
        a_hand = {item["id"] for item in uno["hand"]}
        b_hand = {item["id"] for item in b_state["uno"]["hand"]}
        assert a_hand.isdisjoint(b_hand)
        assert all(card_id not in json.dumps(b_state) for card_id in a_hand)
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_draw_waits_for_a_private_decision_and_never_leaks_the_card():
    http_a, _ = make_session("UnoDrawA")
    http_b, _ = make_session("UnoDrawB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        state = started_table(a, b, "basic")
        game_id = state["game_id"]
        a_id = a.hello["payload"]["session"]["id"]
        b_id = b.hello["payload"]["session"]["id"]
        rewrite_table(
            game_id,
            table_state(
                host_id=a_id,
                guest_id=b_id,
                host_hand=[{"id": "b7a", "color": "blue", "kind": "number", "value": 7}],
                guest_hand=[{"id": "g9a", "color": "green", "kind": "number", "value": 9}],
                top={"id": "r5", "color": "red", "kind": "number", "value": 5},
                draw_pile=[
                    {"id": "b1a", "color": "blue", "kind": "number", "value": 1},
                    {"id": "r9a", "color": "red", "kind": "number", "value": 9},
                ],
                turn_id=a_id,
            ),
            turn_id=a_id,
        )

        a.send("game.uno.draw", {"game_id": game_id})
        seen = collect(a, {"ack", "game.state"})
        drawn = next(frame["payload"] for frame in seen if frame["type"] == "game.state")
        assert drawn["uno"]["drawn_card_id"] == "r9a"
        assert drawn["uno"]["can_pass"] is True
        assert drawn["uno"]["can_draw"] is False
        assert drawn["uno"]["hand_count"] == 2
        b_view = b.until("game.state")["payload"]
        assert b_view["uno"]["drawn_card_id"] is None
        assert b_view["uno"]["opponent_hand_count"] == 2

        a.send("game.uno.pass", {"game_id": game_id})
        collect(a, {"ack", "game.state"})
        passed = b.until("game.state")["payload"]
        assert passed["uno"]["turn_session_id"] == b_id
        assert passed["uno"]["drawn_card_id"] is None
        assert passed["turn_session_id"] == b_id
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_playing_the_last_card_publishes_a_scrubbed_win_to_both_people():
    http_a, _ = make_session("UnoWinA")
    http_b, _ = make_session("UnoWinB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        state = started_table(a, b, "basic")
        game_id = state["game_id"]
        a_id = a.hello["payload"]["session"]["id"]
        b_id = b.hello["payload"]["session"]["id"]
        rewrite_table(
            game_id,
            table_state(
                host_id=a_id,
                guest_id=b_id,
                host_hand=[{"id": "r7a", "color": "red", "kind": "number", "value": 7}],
                guest_hand=[
                    {"id": "g9a", "color": "green", "kind": "number", "value": 9},
                    {"id": "y3a", "color": "yellow", "kind": "number", "value": 3},
                ],
                top={"id": "r5", "color": "red", "kind": "number", "value": 5},
                turn_id=a_id,
            ),
            turn_id=a_id,
        )

        a.send(
            "game.uno.play",
            {"game_id": game_id, "card_id": "r7a"},
        )
        seen = collect(a, {"ack", "game.result"})
        result = next(
            frame["payload"] for frame in seen if frame["type"] == "game.result"
        )
        assert result["status"] == "won"
        assert result["winner_session_id"] == a_id
        assert result["uno"]["phase"] == "complete"
        assert result["uno"]["end_reason"] == "won"
        assert result["uno"]["hand"] == []
        assert result["uno"]["cards_left"] == {a_id: 0, b_id: 2}
        assert result["uno"]["history"] == []
        partner = b.until("game.result")["payload"]
        assert partner["uno"]["hand"] == []
        assert partner["uno"]["winner_session_id"] == a_id

        stored = asyncio.run(
            fetchrow(
                "select state, status from games where id = $1",
                uuid.UUID(game_id),
            )
        )
        assert stored["status"] == "won"
        saved = json.loads(stored["state"])
        assert saved["hands"] == {a_id: [], b_id: []}
        assert saved["history"] == []
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_expired_turn_auto_draws_and_an_expired_stack_is_taken():
    http_a, _ = make_session("UnoTimeoutA")
    http_b, _ = make_session("UnoTimeoutB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        state = started_table(a, b, "stacking")
        game_id = state["game_id"]
        a_id = a.hello["payload"]["session"]["id"]
        b_id = b.hello["payload"]["session"]["id"]
        rewrite_table(
            game_id,
            table_state(
                host_id=a_id,
                guest_id=b_id,
                host_hand=[
                    {"id": "r2a", "color": "red", "kind": "draw_two"},
                    {"id": "b7a", "color": "blue", "kind": "number", "value": 7},
                ],
                guest_hand=[{"id": "g9a", "color": "green", "kind": "number", "value": 9}],
                top={"id": "r5", "color": "red", "kind": "number", "value": 5},
                draw_pile=[
                    {"id": f"y{index}a", "color": "yellow", "kind": "number", "value": index}
                    for index in range(1, 6)
                ],
                mode="stacking",
                turn_id=a_id,
            ),
            turn_id=a_id,
        )
        a.send(
            "game.uno.play",
            {"game_id": game_id, "card_id": "r2a"},
        )
        collect(a, {"ack", "game.state"})
        pending = b.until("game.state")["payload"]
        assert pending["uno"]["pending_draw"] == 2
        assert pending["uno"]["turn_session_id"] == b_id

        asyncio.run(
            fetchrow(
                "update games set turn_deadline_at = now() - interval '1 second' "
                "where id = $1",
                uuid.UUID(game_id),
            )
        )
        a.send("game.resolve", {"game_id": game_id})
        seen = collect(a, {"ack", "game.state"})
        timed_out = next(
            frame["payload"] for frame in seen if frame["type"] == "game.state"
        )
        assert timed_out["uno"]["pending_draw"] == 0
        assert timed_out["uno"]["turn_session_id"] == a_id
        assert timed_out["uno"]["hand_count"] == 1
        assert timed_out["uno"]["hand"][0]["id"] == "b7a"
        assert timed_out["uno"]["history"][-1]["kind"] == "timeout"
        other = b.until("game.state")["payload"]
        assert other["uno"]["pending_draw"] == 0
        assert other["uno"]["hand_count"] == 3
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_reconnect_restores_only_the_reconnecting_hand():
    http_a, _ = make_session("UnoReconnectA")
    http_b, _ = make_session("UnoReconnectB")
    a = b = None
    restored = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started = start_game(a, b)
        game_id = started["game_id"]
        state, b_state = vote_both_views(a, b, game_id, "stacking")
        a_hand = {item["id"] for item in state["uno"]["hand"]}
        b_hand = {item["id"] for item in b_state["uno"]["hand"]}
        assert a_hand.isdisjoint(b_hand)

        a.close()
        a = None
        restored = open_socket(http_a, "A2")
        game = restored.hello["payload"]["active_match"]["game"]
        assert game["game_id"] == game_id
        assert game["uno"]["phase"] == "playing"
        assert {item["id"] for item in game["uno"]["hand"]} == a_hand
        assert game["uno"]["opponent_hand_count"] == 7
        assert all(card_id not in json.dumps(game) for card_id in b_hand)
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        if restored is not None:
            restored.close()
        http_a.close()
        http_b.close()


def test_decline_and_leave_close_without_touching_the_chat():
    http_a, _ = make_session("UnoLeaveA")
    http_b, _ = make_session("UnoLeaveB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        a.send("game.invite", {"game": "uno"})
        collect(a, {"ack", "game.invited"})
        invited = b.until("game.invited")["payload"]
        b.send("game.decline", {"game_id": invited["game_id"]})
        declined = collect(b, {"ack", "game.result"})
        result = next(
            frame["payload"] for frame in declined if frame["type"] == "game.result"
        )
        assert result["status"] == "declined"
        assert result["reason"] == "declined"
        assert result["uno"] is None
        a.until("game.result")

        a.send("game.invite", {"game": "uno"})
        collect(a, {"ack", "game.invited"})
        invited = b.until("game.invited")["payload"]
        b.send("game.accept", {"game_id": invited["game_id"]})
        collect(b, {"ack", "game.started"})
        a.until("game.started")
        started = vote_both(a, b, invited["game_id"], "basic")
        assert started["uno"]["phase"] == "playing"

        a.send("game.leave", {"game_id": invited["game_id"]})
        left = collect(a, {"ack", "game.result"})
        result = next(
            frame["payload"] for frame in left if frame["type"] == "game.result"
        )
        assert result["status"] == "abandoned"
        assert result["reason"] == "left"
        assert result["uno"]["phase"] == "complete"
        assert result["uno"]["hand"] == []
        assert result["uno"]["cards_left"][a.hello["payload"]["session"]["id"]] == 7
        assert result["uno"]["cards_left"][b.hello["payload"]["session"]["id"]] == 7
        b.until("game.result")
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()
