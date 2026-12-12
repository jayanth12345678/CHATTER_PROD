"""Pure UNO rules.

The deck, both hands, the turn, colour choice, stacking and the winner are
server-owned. These tests exercise every transition without a database or a
socket, including the private-hand view and the scrubbed recap.
"""

from __future__ import annotations

import copy
import json
import random
import uuid
from collections import Counter

import pytest

from app.games import uno


def invite() -> tuple[dict, str, str]:
    host = uuid.uuid4()
    guest = uuid.uuid4()
    return uno.new_state(host, guest), str(host), str(guest)


def card(card_id: str, color: str | None, kind: str, value: int | None = None) -> dict:
    return {"id": card_id, "color": color, "kind": kind, "value": value}


def started(
    mode: str = "basic", *, seed: int = 7
) -> tuple[dict, str, str]:
    state, host, guest = invite()
    uno.cast_mode_vote(state, host, mode, rng=random.Random(seed))
    uno.cast_mode_vote(state, guest, mode, rng=random.Random(seed + 1))
    assert state["phase"] == "playing"
    return state, host, guest


def playing(
    *,
    host_hand: list[dict],
    guest_hand: list[dict],
    top: dict | None = None,
    draw_pile: list[dict] | None = None,
    mode: str = "basic",
    turn: str = "host",
) -> tuple[dict, str, str]:
    """A deterministic table with hand-picked cards instead of a shuffle."""
    state, host, guest = invite()
    state.update(
        {
            "mode": mode,
            "phase": "playing",
            "mode_reason": "agreed",
            "hands": {host: copy.deepcopy(host_hand), guest: copy.deepcopy(guest_hand)},
            "draw_pile": copy.deepcopy(draw_pile or []),
            "discard": [copy.deepcopy(top or card("r5", "red", "number", 5))],
            "active_color": (top or {"color": "red"})["color"],
            "turn_session_id": host if turn == "host" else guest,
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
            "cards_left": {host: len(host_hand), guest: len(guest_hand)},
        }
    )
    return state, host, guest


def test_deck_has_108_unique_cards_and_the_standard_mix():
    deck = uno.build_deck()
    assert len(deck) == 108
    assert len({item["id"] for item in deck}) == 108
    kinds = Counter(item["kind"] for item in deck)
    assert kinds["number"] == 76
    assert kinds["skip"] == 8
    assert kinds["reverse"] == 8
    assert kinds["draw_two"] == 8
    assert kinds["wild"] == 4
    assert kinds["wild_draw_four"] == 4
    for color in uno.COLORS:
        colored = [item for item in deck if item["color"] == color]
        assert len(colored) == 25
        assert sum(1 for item in colored if item["kind"] == "number") == 19
    assert [item for item in deck if item["kind"] == "wild"][0]["color"] is None


def test_new_state_is_a_mode_vote_with_no_card():
    state, host, guest = invite()
    assert state["phase"] == "mode_vote"
    assert state["mode"] is None
    assert state["hands"] == {host: [], guest: []}
    assert state["draw_pile"] == [] and state["discard"] == []
    view = uno.view_state(state, viewer_session_id=host)
    assert view["phase"] == "mode_vote"
    assert view["hand"] == []
    assert view["top_card"] is None
    assert view["mode"] is None
    assert view["votes"] == []


def test_matching_votes_lock_the_mode_and_deal_seven_each_to_the_host():
    state, host, guest = invite()
    uno.cast_mode_vote(state, host, "stacking", rng=random.Random(1))
    assert state["phase"] == "mode_vote"
    assert state["votes"] == [{"session_id": host, "mode": "stacking"}]
    uno.cast_mode_vote(state, guest, "stacking", rng=random.Random(2))
    assert state["phase"] == "playing"
    assert state["mode"] == "stacking"
    assert state["mode_reason"] == "agreed"
    assert len(state["hands"][host]) == 7
    assert len(state["hands"][guest]) == 7
    assert state["turn_session_id"] == host
    assert state["discard"][0]["kind"] == "number"
    assert state["active_color"] == state["discard"][0]["color"]
    assert len(state["draw_pile"]) == 108 - 15
    seen = (
        [item["id"] for item in state["hands"][host]]
        + [item["id"] for item in state["hands"][guest]]
        + [item["id"] for item in state["draw_pile"]]
        + [state["discard"][0]["id"]]
    )
    assert len(seen) == len(set(seen)) == 108


def test_a_split_vote_uses_the_first_voter_and_a_lone_vote_wins_at_the_deadline():
    split, host, guest = invite()
    uno.cast_mode_vote(split, guest, "basic", rng=random.Random(3))
    uno.cast_mode_vote(split, host, "stacking", rng=random.Random(4))
    assert split["mode"] == "basic"
    assert split["mode_reason"] == "first_vote"

    lone, lone_host, _ = invite()
    uno.cast_mode_vote(lone, lone_host, "stacking", rng=random.Random(5))
    assert lone["phase"] == "mode_vote"
    uno.resolve_mode_vote(lone, rng=random.Random(6))
    assert lone["phase"] == "playing"
    assert lone["mode"] == "stacking"
    assert lone["mode_reason"] == "only_vote"

    empty, empty_host, empty_guest = invite()
    uno.resolve_mode_vote(empty, rng=random.Random(7))
    assert empty["mode"] == "basic"
    assert empty["mode_reason"] == "default"
    assert len(empty["hands"][empty_host]) == 7
    assert len(empty["hands"][empty_guest]) == 7


def test_a_duplicate_vote_is_a_retry_but_a_changed_vote_is_final():
    state, host, guest = invite()
    uno.cast_mode_vote(state, host, "basic")
    uno.cast_mode_vote(state, host, "basic")
    assert len(state["votes"]) == 1
    with pytest.raises(ValueError, match="already in"):
        uno.cast_mode_vote(state, host, "stacking")
    with pytest.raises(ValueError, match="not part"):
        uno.cast_mode_vote(state, uuid.uuid4(), "basic")


def test_only_the_turn_owner_can_play_and_only_their_own_card():
    state, host, guest = playing(
        host_hand=[card("r7a", "red", "number", 7), card("b3a", "blue", "number", 3)],
        guest_hand=[card("g2a", "green", "number", 2)],
        top=card("r5", "red", "number", 5),
    )
    with pytest.raises(ValueError, match="other person's turn"):
        uno.play_card(state, guest, "g2a")
    with pytest.raises(ValueError, match="not in your hand"):
        uno.play_card(state, host, "g2a")
    with pytest.raises(ValueError, match="does not match"):
        uno.play_card(state, host, "b3a")
    with pytest.raises(ValueError, match="Pick a card"):
        uno.play_card(state, host, None)


def test_a_wild_needs_a_colour_and_changes_the_active_colour():
    state, host, guest = playing(
        host_hand=[card("wa", None, "wild"), card("b3a", "blue", "number", 3)],
        guest_hand=[card("g2a", "green", "number", 2)],
        top=card("r5", "red", "number", 5),
    )
    with pytest.raises(ValueError, match="Choose a colour"):
        uno.play_card(state, host, "wa")
    with pytest.raises(ValueError, match="Choose a colour"):
        uno.play_card(state, host, "wa", color="orange")
    uno.play_card(state, host, "wa", color="blue")
    assert state["active_color"] == "blue"
    assert state["turn_session_id"] == guest
    assert state["discard"][-1]["kind"] == "wild"


def test_basic_draw_two_hits_the_opponent_and_keeps_the_turn():
    state, host, guest = playing(
        host_hand=[card("r2a", "red", "draw_two"), card("b7a", "blue", "number", 7)],
        guest_hand=[card("g9a", "green", "number", 9), card("y3a", "yellow", "number", 3)],
        draw_pile=[
            card("b1a", "blue", "number", 1),
            card("b2a", "blue", "number", 2),
            card("b3a", "blue", "number", 3),
        ],
        top=card("r5", "red", "number", 5),
    )
    uno.play_card(state, host, "r2a")
    assert len(state["hands"][guest]) == 4
    assert len(state["hands"][host]) == 1
    assert state["turn_session_id"] == host
    assert state["pending_draw"] == 0
    assert state["cards_left"][guest] == 4


def test_basic_wild_draw_four_hits_for_four_and_keeps_the_turn():
    state, host, guest = playing(
        host_hand=[card("w4a", None, "wild_draw_four"), card("b7a", "blue", "number", 7)],
        guest_hand=[card("g9a", "green", "number", 9)],
        draw_pile=[card(f"b{index}", "blue", "number", index) for index in range(1, 6)],
        top=card("r5", "red", "number", 5),
    )
    uno.play_card(state, host, "w4a", color="green")
    assert len(state["hands"][guest]) == 5
    assert state["turn_session_id"] == host
    assert state["active_color"] == "green"
    assert state["discard"][-1]["kind"] == "wild_draw_four"


def test_stacking_grows_the_pile_until_someone_takes_it():
    state, host, guest = playing(
        mode="stacking",
        host_hand=[card("r2a", "red", "draw_two"), card("b7a", "blue", "number", 7)],
        guest_hand=[card("g2a", "green", "draw_two"), card("y9a", "yellow", "number", 9)],
        draw_pile=[
            card(f"b{index}", "blue", "number", index) for index in range(1, 6)
        ],
        top=card("r5", "red", "number", 5),
    )
    uno.play_card(state, host, "r2a")
    assert state["pending_draw"] == 2
    assert state["turn_session_id"] == guest
    assert state["last_draw_by"] == host
    uno.play_card(state, guest, "g2a")
    assert state["pending_draw"] == 4
    assert state["turn_session_id"] == host
    assert state["last_draw_by"] == guest
    uno.draw_card(state, host)
    assert state["pending_draw"] == 0
    assert state["pending_kind"] is None
    assert len(state["hands"][host]) == 5
    assert state["turn_session_id"] == guest


def test_stacking_does_not_allow_a_plain_card_or_a_draw_two_on_a_draw_four():
    state, host, guest = playing(
        mode="stacking",
        host_hand=[
            card("r2a", "red", "draw_two"),
            card("r2b", "red", "draw_two"),
            card("b7a", "blue", "number", 7),
        ],
        guest_hand=[card("g9a", "green", "number", 9), card("w4a", None, "wild_draw_four")],
        top=card("r5", "red", "number", 5),
    )
    uno.play_card(state, host, "r2a")
    with pytest.raises(ValueError, match="cannot answer"):
        uno.play_card(state, guest, "g9a")
    uno.play_card(state, guest, "w4a", color="blue")
    assert state["pending_draw"] == 6
    with pytest.raises(ValueError, match="cannot answer"):
        uno.play_card(state, host, "r2b")
    with pytest.raises(ValueError, match="cannot answer"):
        uno.play_card(state, host, "b7a")


def test_skip_and_reverse_skip_the_other_person_so_the_same_player_goes_again():
    for kind, card_id in (("skip", "rsa"), ("reverse", "rva")):
        state, host, guest = playing(
            host_hand=[card(card_id, "red", kind), card("b7a", "blue", "number", 7)],
            guest_hand=[card("g9a", "green", "number", 9)],
            top=card("r5", "red", "number", 5),
        )
        uno.play_card(state, host, card_id)
        assert state["turn_session_id"] == host
        assert state["discard"][-1]["kind"] == kind


def test_a_drawn_playable_card_waits_and_an_unplayable_one_ends_the_turn():
    state, host, guest = playing(
        host_hand=[card("b7a", "blue", "number", 7)],
        guest_hand=[card("g9a", "green", "number", 9)],
        draw_pile=[card("r9a", "red", "number", 9)],
        top=card("r5", "red", "number", 5),
    )
    uno.draw_card(state, host)
    assert state["drawn_card_id"] == "r9a"
    assert state["turn_session_id"] == host
    assert uno.view_state(state, viewer_session_id=host)["can_pass"] is True
    with pytest.raises(ValueError, match="Play the card you drew"):
        uno.draw_card(state, host)
    with pytest.raises(ValueError, match="Play the card you just drew"):
        uno.play_card(state, host, "b7a")
    uno.pass_after_draw(state, host)
    assert state["drawn_card_id"] is None
    assert state["turn_session_id"] == guest

    state, host, guest = playing(
        host_hand=[card("b7a", "blue", "number", 7)],
        guest_hand=[card("g9a", "green", "number", 9)],
        draw_pile=[card("g1a", "green", "number", 1)],
        top=card("r5", "red", "number", 5),
    )
    uno.draw_card(state, host)
    assert state["drawn_card_id"] is None
    assert state["turn_session_id"] == guest
    assert len(state["hands"][host]) == 2


def test_emptying_the_hand_wins_and_the_recap_keeps_only_public_counts():
    state, host, guest = playing(
        host_hand=[card("r7a", "red", "number", 7)],
        guest_hand=[card("g9a", "green", "number", 9), card("y3a", "yellow", "number", 3)],
        top=card("r5", "red", "number", 5),
    )
    uno.play_card(state, host, "r7a")
    assert state["phase"] == "complete"
    assert state["winner_session_id"] == host
    assert state["end_reason"] == "won"
    assert uno.is_complete(state)
    scrubbed = uno.scrub_state(state)
    assert scrubbed["hands"] == {host: [], guest: []}
    assert scrubbed["draw_pile"] == []
    assert scrubbed["history"] == []
    assert scrubbed["cards_left"] == {host: 0, guest: 2}
    parsed = uno.state_from_payload(scrubbed)
    assert parsed is not None
    assert parsed["cards_left"] == {host: 0, guest: 2}
    view = uno.view_state(parsed, viewer_session_id=guest)
    assert view["hand"] == []
    assert view["cards_left"] == {host: 0, guest: 2}
    assert view["winner_session_id"] == host
    assert view["end_reason"] == "won"


def test_four_timeouts_abandon_the_table_but_one_is_only_a_nudge():
    state, host, guest = playing(
        host_hand=[card("b7a", "blue", "number", 7)],
        guest_hand=[card("g9a", "green", "number", 9)],
        draw_pile=[card(f"y{index}", "yellow", "number", index) for index in range(1, 9)],
        top=card("r5", "red", "number", 5),
    )
    assert uno.apply_timeout(state, abandon_after=4) is False
    assert state["timeouts"] == 1
    assert state["turn_session_id"] == guest
    assert len(state["hands"][host]) == 2
    assert uno.apply_timeout(state, abandon_after=4) is False
    assert uno.apply_timeout(state, abandon_after=4) is False
    assert state["phase"] == "playing"
    assert uno.apply_timeout(state, abandon_after=4) is True
    assert state["phase"] == "complete"
    assert state["winner_session_id"] is None
    assert state["end_reason"] == "timeout"

    vote, _, _ = invite()
    assert uno.apply_timeout(vote) is False
    assert vote["phase"] == "mode_vote"


def test_the_view_never_carries_the_partners_hand():
    state, host, guest = started()
    host_view = uno.view_state(state, viewer_session_id=host)
    guest_view = uno.view_state(state, viewer_session_id=guest)
    assert len(host_view["hand"]) == 7
    assert len(guest_view["hand"]) == 7
    assert host_view["opponent_hand_count"] == 7
    guest_ids = {item["id"] for item in state["hands"][guest]}
    host_ids = {item["id"] for item in host_view["hand"]}
    assert guest_ids.isdisjoint(host_ids)
    for guest_id in guest_ids:
        assert guest_id not in json.dumps(host_view)
    assert set(host_view["playable_card_ids"]) <= host_ids
    assert uno.view_state(state)["hand"] == []


def test_stored_state_is_validated_and_tampering_is_rejected():
    state, host, guest = started()
    parsed = uno.state_from_payload(copy.deepcopy(state))
    assert parsed is not None
    assert parsed["hands"] == state["hands"]

    duplicate = copy.deepcopy(state)
    duplicate["hands"][guest][0]["id"] = duplicate["hands"][host][0]["id"]
    assert uno.state_from_payload(duplicate) is None

    missing_top = copy.deepcopy(state)
    missing_top["discard"] = []
    assert uno.state_from_payload(missing_top) is None

    bad_vote = copy.deepcopy(state)
    bad_vote["votes"] = [{"session_id": host, "mode": "chaos"}]
    assert uno.state_from_payload(bad_vote) is None

    hidden_hand = copy.deepcopy(state)
    hidden_hand["phase"] = "complete"
    hidden_hand["turn_session_id"] = None
    hidden_hand["end_reason"] = "timeout"
    hidden_hand["winner_session_id"] = None
    assert uno.state_from_payload(hidden_hand) is None
