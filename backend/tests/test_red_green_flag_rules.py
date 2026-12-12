"""Pure Red Flag / Green Flag rules.

The deck, the ten-second statement, both private choices and the final score
are server-owned. These tests exercise every transition without a database or
a socket.
"""

from __future__ import annotations

import random
import uuid

import pytest

from app.games import red_green_flag as rgf


def invite(*, rounds: int = 6) -> tuple[dict, str, str]:
    host = uuid.uuid4()
    guest = uuid.uuid4()
    state = rgf.new_state(host, guest, max_rounds=rounds)
    return state, str(host), str(guest)


def started(*, rounds: int = 6) -> tuple[dict, str, str]:
    state, host, guest = invite(rounds=rounds)
    rgf.begin(state, rng=random.Random(7))
    return state, host, guest


def answer_round(state: dict, host: str, guest: str, first: str, second: str) -> None:
    rgf.choose(state, host, first)
    rgf.choose(state, guest, second)


def test_deck_is_curated_unique_and_phone_sized():
    assert len(rgf.STATEMENTS) >= rgf.MAX_ROUNDS
    assert len(rgf.STATEMENTS) == len({item.id for item in rgf.STATEMENTS})
    for statement in rgf.STATEMENTS:
        assert statement.id.startswith("rgf-")
        assert 0 < len(statement.text) <= rgf.MAX_STATEMENT_CHARS
        assert "\n" not in statement.text
        assert not statement.text.startswith(("http://", "https://", "www."))


def test_no_statement_asks_for_contact_details_or_explicit_content():
    forbidden = (
        "photo",
        "selfie",
        "phone number",
        "your number",
        "instagram",
        "snapchat",
        "home address",
        "nude",
    )
    for statement in rgf.STATEMENTS:
        lowered = statement.text.lower()
        assert not any(word in lowered for word in forbidden), statement.text


def test_new_state_is_an_invite_with_no_statement_and_no_running_score():
    state, host, guest = invite(rounds=99)
    assert state["max_rounds"] == rgf.MAX_ROUNDS
    assert state["round"] == 1
    assert state["phase"] == "voting"
    assert state["statements"] == []
    assert state["choices"] == []
    assert state["history"] == []
    assert state["host_session_id"] == host
    assert state["guest_session_id"] == guest
    assert state["counted_rounds"] == 0
    assert state["matched_rounds"] == 0
    assert state["match_percentage"] is None
    assert rgf.current_statement(state) is None
    assert rgf.state_from_payload(state) is not None


def test_begin_deals_the_whole_sequence_once_and_hides_every_other_statement():
    state, _, _ = invite()
    rgf.begin(state, rng=random.Random(3))
    assert len(state["statements"]) == state["max_rounds"]
    assert len({item["id"] for item in state["statements"]}) == state["max_rounds"]
    assert rgf.current_statement(state) == state["statements"][0]

    # A duplicate accept must not redeal or reshuffle the deck.
    first_deck = [item["id"] for item in state["statements"]]
    rgf.begin(state, rng=random.Random(9))
    assert [item["id"] for item in state["statements"]] == first_deck

    # Only the statement on the table is exposed by the pure accessor.
    exposed = rgf.current_statement(state)
    assert exposed == state["statements"][0]
    assert all(
        item["text"] not in str(exposed)
        for item in state["statements"][1:]
    )


def test_both_choices_close_the_statement_immediately():
    state, host, guest = started()
    rgf.choose(state, host, "green")
    assert rgf.closed_rounds(state) == 0
    assert state["round"] == 1
    assert len(state["choices"]) == 1
    assert state["choices"][0]["session_id"] == host
    assert state["match_percentage"] is None

    rgf.choose(state, guest, "green")
    assert rgf.closed_rounds(state) == 1
    assert state["round"] == 2
    assert state["choices"] == []
    assert state["history"] == [{"round": 1, "status": "matched"}]
    assert state["counted_rounds"] == 1
    assert state["matched_rounds"] == 1
    assert state["match_percentage"] == 100
    assert rgf.current_statement(state) == state["statements"][1]


def test_a_choice_is_final_and_only_participants_can_answer():
    state, host, guest = started()
    assert rgf.choose(state, host, "red") is state
    assert rgf.choose(state, host, "red") is state
    with pytest.raises(ValueError, match="locked"):
        rgf.choose(state, host, "green")
    with pytest.raises(ValueError, match="not part of this game"):
        rgf.choose(state, uuid.uuid4(), "green")
    with pytest.raises(ValueError, match="Pick red flag or green flag"):
        rgf.choose(state, guest, "yellow")


def test_choices_cannot_be_cast_before_the_deal_or_after_the_game():
    state, host, _ = invite()
    with pytest.raises(ValueError, match="has not started"):
        rgf.choose(state, host, "red")

    finished, host, guest = started(rounds=1)
    answer_round(finished, host, guest, "red", "green")
    with pytest.raises(ValueError, match="already finished"):
        rgf.choose(finished, host, "red")


def test_different_choices_are_counted_as_a_mismatch():
    state, host, guest = started()
    answer_round(state, host, guest, "red", "green")
    assert state["history"] == [{"round": 1, "status": "different"}]
    assert state["counted_rounds"] == 1
    assert state["matched_rounds"] == 0
    assert state["match_percentage"] == 0


def test_timeout_records_a_missed_statement_and_does_not_count_a_lone_choice():
    state, host, _ = started(rounds=1)
    rgf.choose(state, host, "green")
    rgf.timeout_round(state)
    assert state["history"] == [{"round": 1, "status": "missed"}]
    assert state["counted_rounds"] == 0
    assert state["matched_rounds"] == 0
    assert state["match_percentage"] is None
    assert state["choices"] == []
    assert state["phase"] == "complete"

    with pytest.raises(ValueError, match="already over"):
        rgf.timeout_round(state)


def test_percentage_rounds_to_the_nearest_whole_number():
    state, host, guest = started(rounds=6)
    outcomes = [
        ("red", "red"),
        ("red", "red"),
        ("green", "red"),
        ("green", "green"),
        ("red", "green"),
        ("green", "green"),
    ]
    for first, second in outcomes:
        answer_round(state, host, guest, first, second)
    assert state["phase"] == "complete"
    assert state["counted_rounds"] == 6
    assert state["matched_rounds"] == 4
    assert state["match_percentage"] == 67
    assert state["history"] == [
        {"round": 1, "status": "matched"},
        {"round": 2, "status": "matched"},
        {"round": 3, "status": "different"},
        {"round": 4, "status": "matched"},
        {"round": 5, "status": "different"},
        {"round": 6, "status": "matched"},
    ]


def test_last_round_completes_and_clears_both_seats():
    state, host, guest = started(rounds=1)
    answer_round(state, host, guest, "green", "green")
    assert rgf.is_complete(state)
    assert state["phase"] == "complete"
    assert state["round"] == 1
    assert state["host_session_id"] is None
    assert state["guest_session_id"] is None
    assert state["statements"] == []
    assert state["choices"] == []
    assert state["match_percentage"] == 100
    assert rgf.state_from_payload(state) is not None


def test_no_counted_rounds_completes_with_a_null_percentage():
    state, host, guest = started(rounds=5)
    for _ in range(5):
        rgf.timeout_round(state)
    assert state["phase"] == "complete"
    assert state["counted_rounds"] == 0
    assert state["matched_rounds"] == 0
    assert state["match_percentage"] is None
    assert rgf.results(state) == ["missed"] * 5
    assert rgf.state_from_payload(state) is not None


def test_scrub_erases_statements_choices_and_seats_but_keeps_the_recap():
    state, host, guest = started(rounds=6)
    answer_round(state, host, guest, "red", "red")
    answer_round(state, host, guest, "green", "red")
    rgf.choose(state, host, "green")
    secrets = {item["text"] for item in state["statements"]}
    scrubbed = rgf.scrub_state(state)

    assert scrubbed["phase"] == "complete"
    assert scrubbed["statements"] == []
    assert scrubbed["choices"] == []
    assert scrubbed["host_session_id"] is None
    assert scrubbed["guest_session_id"] is None
    assert scrubbed["counted_rounds"] == 2
    assert scrubbed["matched_rounds"] == 1
    assert scrubbed["match_percentage"] == 50
    assert scrubbed["history"] == [
        {"round": 1, "status": "matched"},
        {"round": 2, "status": "different"},
    ]
    serialized = str(scrubbed)
    assert all(text not in serialized for text in secrets)
    assert rgf.state_from_payload(scrubbed) is not None


def test_scrubbing_an_unplayed_invite_keeps_no_deck():
    state, _, _ = invite()
    scrubbed = rgf.scrub_state(state)
    assert scrubbed["statements"] == []
    assert scrubbed["history"] == []
    assert scrubbed["match_percentage"] is None
    assert rgf.state_from_payload(scrubbed) is not None


def test_state_from_payload_rejects_malformed_json():
    valid, host, guest = started()
    assert rgf.state_from_payload(valid) is not None
    assert rgf.state_from_payload(None) is None
    assert rgf.state_from_payload({**valid, "version": 99}) is None
    assert rgf.state_from_payload({**valid, "phase": "paused"}) is None
    assert rgf.state_from_payload({**valid, "host_session_id": "nope"}) is None
    assert rgf.state_from_payload({**valid, "host_session_id": guest}) is None
    assert rgf.state_from_payload({**valid, "round": 0}) is None
    assert rgf.state_from_payload({**valid, "round": 99}) is None
    assert rgf.state_from_payload({**valid, "counted_rounds": -1}) is None
    assert rgf.state_from_payload({**valid, "matched_rounds": 2}) is None
    assert rgf.state_from_payload({**valid, "match_percentage": 50}) is None
    assert rgf.state_from_payload({**valid, "statements": [{"id": "x"}]}) is None
    assert (
        rgf.state_from_payload(
            {**valid, "statements": valid["statements"][:2]}
        )
        is None
    )
    assert (
        rgf.state_from_payload(
            {
                **valid,
                "statements": [
                    {**valid["statements"][0], "text": "x" * (rgf.MAX_STATEMENT_CHARS + 1)}
                ]
                + valid["statements"][1:],
            }
        )
        is None
    )
    assert (
        rgf.state_from_payload(
            {
                **valid,
                "statements": [
                    {**valid["statements"][0], "text": "line\nbreak"}
                ]
                + valid["statements"][1:],
            }
        )
        is None
    )
    assert (
        rgf.state_from_payload(
            {**valid, "choices": [{"session_id": "nope", "choice": "red"}]}
        )
        is None
    )
    assert (
        rgf.state_from_payload(
            {
                **valid,
                "choices": [
                    {"session_id": host, "choice": "red"},
                    {"session_id": host, "choice": "green"},
                ],
            }
        )
        is None
    )
    assert (
        rgf.state_from_payload(
            {**valid, "history": [{"round": 1, "status": "matched"}]}
        )
        is None
    )
    assert (
        rgf.state_from_payload(
            {
                **valid,
                "history": [{"round": 0, "status": "matched"}],
            }
        )
        is None
    )


def test_state_from_payload_accepts_a_complete_scrubbed_game():
    state, host, guest = started(rounds=2)
    answer_round(state, host, guest, "red", "green")
    answer_round(state, host, guest, "green", "green")
    scrubbed = rgf.scrub_state(state)
    parsed = rgf.state_from_payload(scrubbed)
    assert parsed is not None
    assert parsed["phase"] == "complete"
    assert parsed["match_percentage"] == 50
    assert rgf.results(parsed) == ["different", "matched"]
