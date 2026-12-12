"""Pure Never Have I Ever rules.

The prompt deck, the hidden answer locks and the reveal counts are server-owned.
These tests exercise every transition without a database or a socket.
"""

from __future__ import annotations

import random
import uuid

import pytest

from app.games import never_have_i_ever as nhie


def invite(*, rounds: int = 8, tone: str = "playful") -> tuple[dict, str, str]:
    host = uuid.uuid4()
    guest = uuid.uuid4()
    state = nhie.new_state(host, guest, tone, max_rounds=rounds)
    return state, str(host), str(guest)


def started(*, rounds: int = 8, tone: str = "playful") -> tuple[dict, str, str]:
    state, host, guest = invite(rounds=rounds, tone=tone)
    nhie.begin(state, rng=random.Random(7))
    return state, host, guest


def answer_both(
    state: dict, host: str, guest: str, host_answer: str, guest_answer: str
) -> None:
    nhie.answer(state, host, host_answer)
    nhie.answer(state, guest, guest_answer)


def test_deck_is_curated_unique_and_large_enough_for_every_tone():
    assert len(nhie.PROMPTS) == len({prompt.id for prompt in nhie.PROMPTS})
    for tone in nhie.TONES:
        deck = [prompt for prompt in nhie.PROMPTS if prompt.tone == tone]
        assert len(deck) >= nhie.MAX_ROUNDS
        assert len({prompt.id for prompt in deck}) == len(deck)
    for prompt in nhie.PROMPTS:
        assert prompt.id.startswith(f"nhie-{prompt.tone}-")
        assert 0 < len(prompt.text) <= nhie.MAX_PROMPT_CHARS
        assert "\n" not in prompt.text
        assert not prompt.text.lower().startswith(("http", "www."))


def test_new_state_is_an_invite_with_no_prompt_and_no_answer():
    state, host, guest = invite(rounds=99)
    assert state["max_rounds"] == nhie.MAX_ROUNDS
    assert state["round"] == 1
    assert state["phase"] == "answering"
    assert state["tone"] == "playful"
    assert state["prompts"] == []
    assert state["answers"] == []
    assert state["history"] == []
    assert state["host_session_id"] == host
    assert state["guest_session_id"] == guest
    assert nhie.current_prompt(state) is None
    assert nhie.state_from_payload(state) is not None


def test_new_state_clamps_rounds_and_rejects_an_unknown_tone():
    state, _, _ = invite(rounds=0)
    assert state["max_rounds"] == nhie.MIN_ROUNDS
    with pytest.raises(ValueError):
        nhie.new_state(uuid.uuid4(), uuid.uuid4(), "spicy")


def test_begin_deals_the_whole_prompt_sequence_once_for_the_chosen_tone():
    state, _, _ = invite(rounds=5, tone="cozy")
    nhie.begin(state, rng=random.Random(7))
    prompts = state["prompts"]
    assert len(prompts) == 5
    assert len({item["id"] for item in prompts}) == 5
    assert all(item["tone"] == "cozy" for item in prompts)
    assert nhie.current_prompt(state) == prompts[0]
    assert nhie.state_from_payload(state) is not None

    # A duplicate accept cannot redeal the deck or move the round.
    nhie.begin(state, rng=random.Random(99))
    assert state["prompts"] == prompts
    assert state["round"] == 1


def test_answer_cannot_happen_before_the_deck_is_dealt():
    state, host, _ = invite()
    with pytest.raises(ValueError):
        nhie.answer(state, host, "have")


def test_first_answer_stays_hidden_and_does_not_open_the_reveal():
    state, host, guest = started()
    nhie.answer(state, host, "have")
    assert state["phase"] == "answering"
    assert nhie.answered_session_ids(state) == [host]
    assert state["answers"] == [{"session_id": host, "answer": "have"}]
    assert nhie.current_result(state) is None
    assert nhie.state_from_payload(state) is not None

    # The same answer is an idempotent retry; a different one is rejected.
    nhie.answer(state, host, "have")
    with pytest.raises(ValueError):
        nhie.answer(state, host, "never")
    with pytest.raises(ValueError):
        nhie.answer(state, uuid.uuid4(), "never")


def test_second_answer_reveals_both_answers_and_the_shared_result():
    state, host, guest = started()
    answer_both(state, host, guest, "have", "never")
    assert state["phase"] == "reveal"
    assert nhie.current_result(state) == "one_has"
    assert nhie.counts(state) == {
        "both_have": 0,
        "one_has": 1,
        "both_never": 0,
        "missed": 0,
    }
    assert state["history"] == [{"round": 1, "result": "one_has"}]
    assert {item["session_id"] for item in state["answers"]} == {host, guest}
    assert nhie.state_from_payload(state) is not None


@pytest.mark.parametrize(
    ("host_answer", "guest_answer", "expected"),
    [
        ("have", "have", "both_have"),
        ("never", "never", "both_never"),
        ("have", "never", "one_has"),
        ("never", "have", "one_has"),
    ],
)
def test_result_is_neutral_and_derived_from_both_answers(
    host_answer: str, guest_answer: str, expected: str
):
    state, host, guest = started()
    answer_both(state, host, guest, host_answer, guest_answer)
    assert nhie.current_result(state) == expected
    assert state["history"] == [{"round": 1, "result": expected}]


def test_next_round_advances_only_from_the_reveal():
    state, host, guest = started(rounds=3)
    with pytest.raises(ValueError):
        nhie.next_round(state)

    answer_both(state, host, guest, "have", "never")
    nhie.next_round(state)
    assert state["phase"] == "answering"
    assert state["round"] == 2
    assert state["answers"] == []
    assert nhie.answered_session_ids(state) == []
    assert nhie.state_from_payload(state) is not None


def test_last_reveal_completes_and_clears_the_seats():
    state, host, guest = started(rounds=3)
    for round_number in range(1, 4):
        answer_both(state, host, guest, "have", "have")
        assert state["phase"] == "reveal"
        assert state["history"][-1] == {
            "round": round_number,
            "result": "both_have",
        }
        nhie.next_round(state)

    assert state["phase"] == "complete"
    assert state["round"] == 3
    assert state["prompts"] == []
    assert state["answers"] == []
    assert state["host_session_id"] is None
    assert state["guest_session_id"] is None
    assert nhie.counts(state)["both_have"] == 3
    assert nhie.current_prompt(state) is None
    assert nhie.is_complete(state)
    assert nhie.state_from_payload(state) is not None


def test_answering_timeout_drops_the_partial_answer_and_never_reveals_it():
    state, host, guest = started()
    nhie.answer(state, host, "have")
    nhie.timeout_round(state)
    assert state["phase"] == "answering"
    assert state["round"] == 2
    assert state["answers"] == []
    assert state["history"] == [{"round": 1, "result": "missed"}]
    assert nhie.current_result(state) is None
    assert nhie.counts(state)["missed"] == 1
    assert nhie.state_from_payload(state) is not None


def test_reveal_timeout_advances_and_the_last_round_completes():
    state, host, guest = started(rounds=3)
    for _ in range(3):
        answer_both(state, host, guest, "never", "never")
        assert state["phase"] == "reveal"
        nhie.timeout_round(state)

    assert state["phase"] == "complete"
    assert state["answers"] == []
    assert nhie.counts(state)["both_never"] == 3
    assert nhie.state_from_payload(state) is not None


def test_scrub_drops_every_prompt_and_answer_but_keeps_the_counts():
    state, host, guest = started(rounds=3)
    answer_both(state, host, guest, "have", "never")
    nhie.timeout_round(state)
    answer_both(state, host, guest, "never", "never")
    nhie.timeout_round(state)
    # A third round in progress carries answers that must not survive.
    nhie.answer(state, host, "have")

    scrubbed = nhie.scrub_state(state)
    assert scrubbed["phase"] == "complete"
    assert scrubbed["tone"] == "playful"
    assert scrubbed["prompts"] == []
    assert scrubbed["answers"] == []
    assert scrubbed["host_session_id"] is None
    assert scrubbed["guest_session_id"] is None
    assert scrubbed["history"] == [
        {"round": 1, "result": "one_has"},
        {"round": 2, "result": "both_never"},
    ]
    assert nhie.counts(scrubbed) == {
        "both_have": 0,
        "one_has": 1,
        "both_never": 1,
        "missed": 0,
    }
    assert "have" not in repr(scrubbed["answers"])
    assert nhie.state_from_payload(scrubbed) is not None


def test_state_from_payload_rejects_tampering_and_unknown_prompts():
    state, host, guest = started(rounds=3)
    answer_both(state, host, guest, "have", "never")
    assert nhie.state_from_payload(state) is not None

    tampered = {**state, "tone": "spicy"}
    assert nhie.state_from_payload(tampered) is None

    tampered = {
        **state,
        "prompts": [{"id": "nhie-playful-01", "tone": "playful", "text": "made up"}],
    }
    assert nhie.state_from_payload(tampered) is None

    tampered = {**state, "answers": [{"session_id": host, "answer": "maybe"}]}
    assert nhie.state_from_payload(tampered) is None

    tampered = {
        **state,
        "answers": [
            {"session_id": host, "answer": "have"},
            {"session_id": str(uuid.uuid4()), "answer": "never"},
        ],
    }
    assert nhie.state_from_payload(tampered) is None

    tampered = {
        **state,
        "history": [{"round": 2, "result": "one_has"}],
    }
    assert nhie.state_from_payload(tampered) is None

    # A reveal needs both answers; one lock is an answering state.
    tampered = {
        **state,
        "phase": "answering",
        "answers": [{"session_id": host, "answer": "have"}],
        "history": [],
    }
    assert nhie.state_from_payload(tampered) is not None
    tampered = {**tampered, "phase": "reveal"}
    assert nhie.state_from_payload(tampered) is None


def test_state_from_payload_rejects_inconsistent_history():
    state, host, guest = started(rounds=3)
    answer_both(state, host, guest, "have", "never")
    nhie.next_round(state)
    answer_both(state, host, guest, "never", "never")
    assert nhie.state_from_payload(state) is not None

    tampered = {**state, "history": [{"round": 1, "result": "one_has"}]}
    assert nhie.state_from_payload(tampered) is None

    tampered = {
        **state,
        "history": [
            {"round": 1, "result": "one_has"},
            {"round": 2, "result": "missed"},
        ],
    }
    assert nhie.state_from_payload(tampered) is None
