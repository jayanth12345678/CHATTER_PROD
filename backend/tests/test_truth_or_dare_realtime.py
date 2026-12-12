"""Truth or Dare inside a real match: two sockets, one authoritative game."""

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


def start_game(a: Socket, b: Socket, tone: str = "playful") -> dict:
    """Invite, accept and return the `game.started` payload.

    The game is in `mode_vote`, so the caller must vote promptly: the test
    environment runs the maintenance sweep every second and the real deadline
    is five seconds.
    """
    a.send("game.invite", {"game": "truth_or_dare", "tone": tone})
    collect(a, {"ack", "game.invited"})
    invited = b.until("game.invited")["payload"]
    assert invited["status"] == "invited"
    assert invited["truth_or_dare"]["tone"] == tone
    assert invited["truth_or_dare"]["phase"] == "mode_vote"
    assert invited["truth_or_dare"]["format"] is None
    assert invited["truth_or_dare"]["giver_session_id"] == (
        a.hello["payload"]["session"]["id"]
    )
    b.send("game.accept", {"game_id": invited["game_id"]})
    collect(b, {"ack", "game.started"})
    started = a.until("game.started")["payload"]
    assert started["truth_or_dare"]["phase"] == "mode_vote"
    return started


def vote_both(
    first: Socket,
    second: Socket,
    game_id: str,
    fmt: str,
    *,
    second_format: str | None = None,
) -> dict:
    """Vote from both people and return the locked state from `first`."""
    first.send("game.vote", {"game_id": game_id, "format": fmt})
    collect(first, {"ack", "game.state"})
    second.until("game.state")
    second.send(
        "game.vote",
        {"game_id": game_id, "format": second_format or fmt},
    )
    collect(second, {"ack", "game.state"})
    return first.until("game.state")["payload"]


def give_curated(
    giver: Socket, taker: Socket, game_id: str, mode: str = "truth"
) -> tuple[dict, list[dict]]:
    taker.send("game.draw", {"game_id": game_id, "mode": mode})
    collect(taker, {"ack", "game.state"})
    giving = giver.until("game.state")["payload"]
    assert giving["truth_or_dare"]["phase"] == "giving"
    assert giving["truth_or_dare"]["round_mode"] == mode
    options = giving["truth_or_dare"]["options"]
    assert len(options) == 3
    assert all(option["mode"] == mode for option in options)
    giver.send("game.choose", {"game_id": game_id, "prompt_id": options[0]["id"]})
    collect(giver, {"ack", "game.state"})
    answering = taker.until("game.state")["payload"]
    assert answering["truth_or_dare"]["phase"] == "answering"
    assert answering["truth_or_dare"]["prompt"]["text"] == options[0]["text"]
    return answering, options


def give_custom(
    giver: Socket,
    taker: Socket,
    game_id: str,
    *,
    mode: str = "truth",
    text: str = "What is a tiny thing that made you smile today?",
) -> dict:
    taker.send("game.draw", {"game_id": game_id, "mode": mode})
    collect(taker, {"ack", "game.state"})
    giving = giver.until("game.state")["payload"]
    assert giving["truth_or_dare"]["options"] == []
    giver.send("game.choose", {"game_id": game_id, "custom_text": text})
    collect(giver, {"ack", "game.state"})
    answering = taker.until("game.state")["payload"]
    assert answering["truth_or_dare"]["prompt"] == {
        "id": "custom",
        "mode": mode,
        "text": text,
        "source": "custom",
    }
    return answering


def answer(
    taker: Socket,
    giver: Socket,
    game_id: str,
    text: str,
    *,
    final: bool = False,
) -> dict:
    taker.send("game.answer", {"game_id": game_id, "text": text})
    if final:
        seen = collect(taker, {"ack", "game.result"})
        giver.until("game.result")
        return next(frame["payload"] for frame in seen if frame["type"] == "game.result")
    collect(taker, {"ack", "game.state"})
    return giver.until("game.state")["payload"]


def pass_round(taker: Socket, giver: Socket, game_id: str) -> dict:
    taker.send("game.pass", {"game_id": game_id})
    collect(taker, {"ack", "game.state"})
    return giver.until("game.state")["payload"]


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


def test_mode_vote_agreement_locks_the_format_and_guest_chooses_first():
    http_a, _ = make_session("TodVoteA")
    http_b, _ = make_session("TodVoteB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started = start_game(a, b)
        game_id = started["game_id"]
        a_id = a.hello["payload"]["session"]["id"]
        b_id = b.hello["payload"]["session"]["id"]

        assert started["truth_or_dare"]["phase"] == "mode_vote"
        assert started["truth_or_dare"]["giver_session_id"] == a_id
        assert started["truth_or_dare"]["taker_session_id"] == b_id
        assert started["turn_session_id"] is None

        locked = vote_both(b, a, game_id, "custom")
        tod = locked["truth_or_dare"]
        assert tod["format"] == "custom"
        assert tod["mode_reason"] == "agreed"
        assert tod["phase"] == "choosing"
        assert tod["giver_session_id"] == a_id
        assert tod["taker_session_id"] == b_id
        assert {vote["format"] for vote in tod["votes"]} == {"custom"}
        assert locked["turn_session_id"] == b_id
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_only_the_taker_chooses_and_only_the_giver_gives():
    http_a, _ = make_session("TodRoleA")
    http_b, _ = make_session("TodRoleB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started = start_game(a, b)
        game_id = started["game_id"]
        vote_both(b, a, game_id, "custom")

        # The host is the giver, so the host cannot choose the round kind.
        a.send("game.draw", {"game_id": game_id, "mode": "truth"})
        assert a.until("error")["payload"]["code"] == "GAME_NOT_YOUR_TURN"

        b.send("game.draw", {"game_id": game_id, "mode": "truth"})
        collect(b, {"ack", "game.state"})
        a.until("game.state")

        # The guest is the taker, so the guest cannot write the prompt.
        b.send("game.choose", {"game_id": game_id, "custom_text": "Not mine to give."})
        assert b.until("error")["payload"]["code"] == "GAME_NOT_YOUR_TURN"

        a.send("game.choose", {"game_id": game_id, "custom_text": "What is your comfort meal?"})
        seen = collect(a, {"ack", "game.state"})
        state = next(
            frame["payload"] for frame in seen if frame["type"] == "game.state"
        )
        assert state["truth_or_dare"]["phase"] == "answering"
        assert state["truth_or_dare"]["prompt"]["text"] == "What is your comfort meal?"
        b.until("game.state")
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_different_votes_are_decided_by_the_first_voter():
    http_a, _ = make_session("TodSplitA")
    http_b, _ = make_session("TodSplitB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started = start_game(a, b)
        game_id = started["game_id"]

        # The guest votes custom first; the host's curated vote does not win.
        locked = vote_both(b, a, game_id, "custom", second_format="curated")
        tod = locked["truth_or_dare"]
        assert tod["format"] == "custom"
        assert tod["mode_reason"] == "first_vote"
        assert tod["votes"][0]["format"] == "custom"
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_curated_game_plays_all_rounds_inside_the_panel_and_scrubs_on_finish():
    http_a, _ = make_session("TodFullA")
    http_b, _ = make_session("TodFullB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started = start_game(a, b)
        game_id = started["game_id"]
        a_id = a.hello["payload"]["session"]["id"]
        b_id = b.hello["payload"]["session"]["id"]

        locked = vote_both(b, a, game_id, "curated")
        assert locked["truth_or_dare"]["format"] == "curated"

        # Round 1: the host gives, the guest answers. The prompt stays in the panel.
        answering, options = give_curated(a, b, game_id, "truth")
        assert answering["turn_session_id"] == b_id
        assert answering["truth_or_dare"]["taker_session_id"] == b_id
        assert answering["truth_or_dare"]["options"] == []
        assert answering["truth_or_dare"]["prompt"]["id"] == options[0]["id"]

        # The giver cannot answer their own prompt.
        a.send("game.answer", {"game_id": game_id, "text": "Sneaky answer."})
        assert a.until("error")["payload"]["code"] == "GAME_NOT_YOUR_TURN"

        state = answer(b, a, game_id, "A real answer, typed in the panel.")
        tod = state["truth_or_dare"]
        assert tod["round"] == 2
        assert tod["phase"] == "choosing"
        assert tod["giver_session_id"] == b_id
        assert tod["taker_session_id"] == a_id
        assert tod["completed_rounds"] == 1
        assert tod["history"][-1]["status"] == "answered"
        assert tod["history"][-1]["answer_text"] == "A real answer, typed in the panel."

        # Round 2: roles swap. The taker chooses dare, then the giver gives.
        taker = a if state["truth_or_dare"]["taker_session_id"] == a_id else b
        giver = b if taker is a else a
        taker.send("game.draw", {"game_id": game_id, "mode": "dare"})
        drawn = collect(taker, {"ack", "game.state"})
        state = next(
            frame["payload"] for frame in drawn if frame["type"] == "game.state"
        )
        giver.until("game.state")
        options = state["truth_or_dare"]["options"]
        assert state["truth_or_dare"]["phase"] == "giving"
        giver.send("game.choose", {"game_id": game_id, "custom_text": "Not allowed."})
        assert giver.until("error")["payload"]["code"] == "GAME_PROMPT_INVALID"

        # Pick a real card, then pass it privately. The round advances and the
        # roles swap; a pass is never a penalty and never blocks the chat.
        giver.send("game.choose", {"game_id": game_id, "prompt_id": options[0]["id"]})
        collect(giver, {"ack", "game.state"})
        taker.until("game.state")
        state = pass_round(taker, giver, game_id)
        assert state["truth_or_dare"]["passes"] == 1
        assert state["truth_or_dare"]["round"] == 3
        assert state["truth_or_dare"]["giver_session_id"] == a_id

        for round_number in range(3, 6):
            giver = b if state["truth_or_dare"]["giver_session_id"] == b_id else a
            taker = a if giver is b else b
            give_curated(giver, taker, game_id, "truth")
            state = answer(taker, giver, game_id, f"Answer for round {round_number}.")
            assert state["truth_or_dare"]["round"] == round_number + 1

        giver = b if state["truth_or_dare"]["giver_session_id"] == b_id else a
        taker = a if giver is b else b
        give_curated(giver, taker, game_id, "truth")
        final = answer(taker, giver, game_id, "The last answer.", final=True)

        assert final["status"] == "completed"
        assert final["reason"] == "finished"
        assert final["truth_or_dare"]["phase"] == "complete"
        assert final["truth_or_dare"]["completed_rounds"] == 5
        assert final["truth_or_dare"]["passes"] == 1
        assert final["truth_or_dare"]["history"] == []
        assert final["truth_or_dare"]["prompt"] is None
        assert final["truth_or_dare"]["giver_session_id"] is None

        row = asyncio.run(
            fetchrow(
                "select game_type, status, state from games where id = $1",
                uuid.UUID(game_id),
            )
        )
        assert row["game_type"] == "truth_or_dare"
        assert row["status"] == "completed"
        assert json.loads(row["state"])["history"] == []
        assert "Answer for round" not in str(row["state"])
        assert "last answer" not in str(row["state"]).lower()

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


def test_custom_mode_keeps_every_answer_inside_the_panel():
    http_a, _ = make_session("TodCustomA")
    http_b, _ = make_session("TodCustomB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started = start_game(a, b, tone="cozy")
        game_id = started["game_id"]

        vote_both(b, a, game_id, "custom")
        answering = give_custom(
            a,
            b,
            game_id,
            text="Tell me one small thing that made you smile today.",
        )
        assert answering["truth_or_dare"]["format"] == "custom"
        assert answering["truth_or_dare"]["prompt"]["source"] == "custom"

        state = answer(b, a, game_id, "A stranger's dog chose me on the bus.")
        tod = state["truth_or_dare"]
        assert tod["phase"] == "choosing"
        assert tod["giver_session_id"] == b.hello["payload"]["session"]["id"]
        assert tod["history"][-1]["answer_text"] == "A stranger's dog chose me on the bus."

        # Bad prompts and bad answers are rejected without advancing.
        a.send("game.draw", {"game_id": game_id, "mode": "truth"})
        collect(a, {"ack", "game.state"})
        b.until("game.state")
        b.send("game.choose", {"game_id": game_id, "custom_text": "find me at https://example.com"})
        assert b.until("error")["payload"]["code"] == "GAME_PROMPT_INVALID"
        b.send(
            "game.choose",
            {"game_id": game_id, "custom_text": "What is your comfort meal?"},
        )
        collect(b, {"ack", "game.state"})
        a.until("game.state")
        a.send("game.answer", {"game_id": game_id, "text": "call me on +1 (555) 123-4567"})
        assert a.until("error")["payload"]["code"] == "GAME_ANSWER_INVALID"

        # A timeout is a private pass and swaps roles without freezing the chat.
        state = pass_round(a, b, game_id)
        assert state["truth_or_dare"]["round"] == 3
        assert state["truth_or_dare"]["passes"] == 1
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_reconnect_restores_the_transcript_and_chat_end_erases_it():
    http_a, _ = make_session("TodReconnectA")
    http_b, _ = make_session("TodReconnectB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_id = match_pair(a, b)["match_id"]
        started = start_game(a, b)
        game_id = started["game_id"]
        vote_both(b, a, game_id, "custom")
        give_custom(a, b, game_id, text="What is your secret comfort show?")

        a.close()
        a = None
        resumed_socket = open_socket(http_a, "A2")
        active = resumed_socket.hello["payload"]["active_match"]
        assert active["match_id"] == match_id
        assert active["game"]["game_id"] == game_id
        assert active["game"]["truth_or_dare"]["phase"] == "answering"
        assert (
            active["game"]["truth_or_dare"]["prompt"]["text"]
            == "What is your secret comfort show?"
        )
        resumed = resumed_socket.until("match.resumed")["payload"]
        assert (
            resumed["game"]["truth_or_dare"]["prompt"]
            == active["game"]["truth_or_dare"]["prompt"]
        )
        a = resumed_socket

        # Answer once so the transcript has real text, then end the chat.
        state = answer(b, a, game_id, "It is a cooking show from 2009.")
        assert state["truth_or_dare"]["history"][-1]["answer_text"]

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


def test_leaving_scrubs_custom_text_before_publishing_the_result():
    http_a, _ = make_session("TodLeaveA")
    http_b, _ = make_session("TodLeaveB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started = start_game(a, b)
        game_id = started["game_id"]
        vote_both(b, a, game_id, "custom")
        give_custom(a, b, game_id, text="Secret custom prompt text")

        b.send("game.leave", {"game_id": game_id})
        seen = collect(b, {"ack", "game.result"})
        result = next(frame["payload"] for frame in seen if frame["type"] == "game.result")
        assert result["reason"] == "left"
        assert result["truth_or_dare"]["phase"] == "complete"
        assert result["truth_or_dare"]["history"] == []
        assert result["truth_or_dare"]["prompt"] is None
        a.until("game.result")

        row = asyncio.run(
            fetchrow(
                "select status, state from games where id = $1",
                uuid.UUID(game_id),
            )
        )
        assert row["status"] == "abandoned"
        assert "Secret custom prompt text" not in str(row["state"])
        assert json.loads(row["state"])["history"] == []
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_declining_an_invite_scrubs_the_prepared_state():
    http_a, _ = make_session("TodDeclineA")
    http_b, _ = make_session("TodDeclineB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        a.send("game.invite", {"game": "truth_or_dare", "tone": "bold"})
        collect(a, {"ack", "game.invited"})
        invited = b.until("game.invited")["payload"]
        b.send("game.decline", {"game_id": invited["game_id"]})
        seen = collect(b, {"ack", "game.result"})
        result = next(frame["payload"] for frame in seen if frame["type"] == "game.result")
        assert result["reason"] == "declined"
        assert result["truth_or_dare"]["phase"] == "complete"
        assert result["truth_or_dare"]["history"] == []
        a.until("game.result")
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_expired_giving_round_is_auto_passed_by_the_sweep():
    http_a, _ = make_session("TodTimeoutA")
    http_b, _ = make_session("TodTimeoutB")
    a = b = None
    try:
        a = open_socket(http_a, "A")
        b = open_socket(http_b, "B")
        match_pair(a, b)
        started = start_game(a, b)
        game_id = started["game_id"]
        b_id = b.hello["payload"]["session"]["id"]
        a_id = a.hello["payload"]["session"]["id"]
        vote_both(b, a, game_id, "curated")
        b.send("game.draw", {"game_id": game_id, "mode": "truth"})
        collect(b, {"ack", "game.state"})
        a.until("game.state")

        asyncio.run(
            fetchrow(
                "update games set turn_deadline_at = now() - interval '1 second' "
                "where id = $1 returning status",
                uuid.UUID(game_id),
            )
        )

        # The test env runs the maintenance sweep every second. The giver
        # timed out, so the round is a private pass and roles swap.
        state = a.until("game.state")["payload"]
        assert state["status"] == "active"
        assert state["truth_or_dare"]["round"] == 2
        assert state["truth_or_dare"]["phase"] == "choosing"
        assert state["truth_or_dare"]["passes"] == 1
        assert state["truth_or_dare"]["history"][-1]["status"] == "timeout"
        assert state["truth_or_dare"]["giver_session_id"] == b_id
        assert state["truth_or_dare"]["taker_session_id"] == a_id
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_expired_mode_vote_defaults_to_the_curated_deck():
    http_a, _ = make_session("TodVoteTimeoutA")
    http_b, _ = make_session("TodVoteTimeoutB")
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

        state = a.until("game.state")["payload"]
        tod = state["truth_or_dare"]
        assert tod["phase"] == "choosing"
        assert tod["format"] == "curated"
        assert tod["mode_reason"] == "default"
        assert tod["votes"] == []
        assert state["turn_session_id"] == tod["taker_session_id"]
    finally:
        if a is not None:
            a.close()
        if b is not None:
            b.close()
        http_a.close()
        http_b.close()


def test_client_resolve_advances_an_expired_vote_without_an_error():
    http_a, _ = make_session("TodResolveA")
    http_b, _ = make_session("TodResolveB")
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

        a.send("game.resolve", {"game_id": game_id})
        seen = collect(a, {"ack", "game.state"})
        state = next(
            frame["payload"] for frame in seen if frame["type"] == "game.state"
        )
        assert state["truth_or_dare"]["phase"] == "choosing"
        assert state["truth_or_dare"]["format"] == "curated"
        assert state["truth_or_dare"]["mode_reason"] == "default"
        b.until("game.state")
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
