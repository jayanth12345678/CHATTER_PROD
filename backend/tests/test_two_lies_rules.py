"""Pure One Truth, Two Lies rules.

The topic deck, the shuffled statements, the hidden truth id and the score are
server-owned. These tests exercise every transition without a database or a
socket.
"""

from __future__ import annotations

import random
import uuid

import pytest

from app.games import two_lies as tl


def invite(*, rounds: int = 5) -> tuple[dict, str, str]:
    host = uuid.uuid4()
    guest = uuid.uuid4()
    state = tl.new_state(host, guest, max_rounds=rounds)
    return state, str(host), str(guest)


def started(*, rounds: int = 5) -> tuple[dict, str, str]:
    state, host, guest = invite(rounds=rounds)
    tl.begin(state, rng=random.Random(7))
    return state, host, guest


def write(
    state: dict,
    session_id: str,
    truth: str,
    lie_one: str,
    lie_two: str,
    *,
    seed: int = 1,
) -> None:
    tl.submit(
        state,
        session_id,
        [truth, lie_one, lie_two],
        rng=random.Random(seed),
    )


def write_both(state: dict, host: str, guest: str) -> None:
    write(state, host, "host truth", "host lie one", "host lie two", seed=1)
    write(state, guest, "guest truth", "guest lie one", "guest lie two", seed=2)


def truth_id(state: dict, author: str) -> str:
    return state["sets"][author]["truth_id"]


def lie_id(state: dict, author: str) -> str:
    statement_truth = truth_id(state, author)
    return next(
        item["id"]
        for item in state["sets"][author]["statements"]
        if item["id"] != statement_truth
    )


def test_deck_is_curated_unique_and_size_safe():
    assert len(tl.TOPICS) >= tl.MAX_ROUNDS
    assert len(tl.TOPICS) == len({topic.id for topic in tl.TOPICS})
    for topic in tl.TOPICS:
        assert topic.id.startswith("tl-")
        assert 0 < len(topic.text) <= 120
        assert "\n" not in topic.text
        assert not topic.text.lower().startswith(("http", "www."))


def test_new_state_is_an_invite_with_no_topic_and_no_statements():
    state, host, guest = invite(rounds=99)
    assert state["max_rounds"] == tl.MAX_ROUNDS
    assert state["round"] == 1
    assert state["phase"] == "writing"
    assert state["topics"] == []
    assert state["sets"] == {}
    assert state["guesses"] == []
    assert state["history"] == []
    assert state["host_session_id"] == host
    assert state["guest_session_id"] == guest
    assert state["host_score"] == 0
    assert state["guest_score"] == 0
    assert tl.current_topic(state) is None
    assert tl.state_from_payload(state) is not None


def test_begin_deals_the_whole_topic_sequence_once():
    state, _, _ = invite(rounds=5)
    tl.begin(state, rng=random.Random(7))
    topics = state["topics"]
    assert len(topics) == 5
    assert len({item["id"] for item in topics}) == 5
    assert tl.current_topic(state) == topics[0]
    assert tl.state_from_payload(state) is not None

    # A duplicate accept cannot redeal the deck or move the round.
    tl.begin(state, rng=random.Random(99))
    assert state["topics"] == topics
    assert state["round"] == 1


def test_first_writer_stays_hidden_and_does_not_open_guessing():
    state, host, guest = started()
    write(state, host, "I can juggle", "I hate tea", "I have a twin")
    assert state["phase"] == "writing"
    assert tl.submitted_session_ids(state) == [host]
    assert tl.guessed_session_ids(state) == []
    assert tl.state_from_payload(state) is not None

    stored = state["sets"][host]
    assert len(stored["statements"]) == 3
    ids = {item["id"] for item in stored["statements"]}
    assert ids == {"s1", "s2", "s3"}
    assert stored["truth_id"] in ids
    texts = {item["text"] for item in stored["statements"]}
    assert texts == {"I can juggle", "I hate tea", "I have a twin"}


def test_second_writer_opens_guessing_with_no_truth_id_in_the_view_shape():
    state, host, guest = started()
    write_both(state, host, guest)
    assert state["phase"] == "guessing"
    assert set(state["sets"]) == {host, guest}
    assert tl.guessed_session_ids(state) == []
    assert tl.state_from_payload(state) is not None


def test_truth_is_shuffled_to_a_neutral_id():
    state, host, _ = started()
    write(state, host, "I can juggle", "I hate tea", "I have a twin", seed=3)
    stored = state["sets"][host]
    by_text = {item["text"]: item["id"] for item in stored["statements"]}
    assert stored["truth_id"] == by_text["I can juggle"]
    assert stored["truth_id"] in {"s1", "s2", "s3"}


def test_guesses_are_final_and_both_correct_guesses_score():
    state, host, guest = started()
    write_both(state, host, guest)

    tl.guess(state, host, truth_id(state, guest))
    assert state["phase"] == "guessing"
    assert tl.guessed_session_ids(state) == [host]

    # The same guess is idempotent; a different one is rejected.
    tl.guess(state, host, truth_id(state, guest))
    with pytest.raises(ValueError):
        tl.guess(state, host, lie_id(state, guest))

    tl.guess(state, guest, truth_id(state, host))
    assert state["phase"] == "reveal"
    assert state["host_score"] == 1
    assert state["guest_score"] == 1
    assert state["history"] == [
        {
            "round": 1,
            "host_correct": True,
            "guest_correct": True,
            "status": "scored",
        }
    ]
    assert tl.state_from_payload(state) is not None


def test_a_wrong_guess_scores_zero_and_the_report_is_shared():
    state, host, guest = started()
    write_both(state, host, guest)
    tl.guess(state, host, lie_id(state, guest))
    tl.guess(state, guest, truth_id(state, host))
    assert state["phase"] == "reveal"
    assert state["host_score"] == 0
    assert state["guest_score"] == 1
    entry = state["history"][0]
    assert entry["host_correct"] is False
    assert entry["guest_correct"] is True


def test_guessing_timeout_scores_the_lone_correct_guess():
    state, host, guest = started()
    write_both(state, host, guest)
    tl.guess(state, host, truth_id(state, guest))
    tl.timeout_round(state)
    assert state["phase"] == "reveal"
    assert state["host_score"] == 1
    assert state["guest_score"] == 0
    entry = state["history"][0]
    assert entry["status"] == "scored"
    assert entry["host_correct"] is True
    assert entry["guest_correct"] is False


def test_writing_timeout_drops_a_partial_set_and_records_a_missed_round():
    state, host, guest = started()
    write(state, host, "host truth", "host lie one", "host lie two")
    tl.timeout_round(state)
    assert state["phase"] == "writing"
    assert state["round"] == 2
    assert state["sets"] == {}
    assert state["guesses"] == []
    assert state["host_score"] == 0
    assert state["guest_score"] == 0
    assert state["history"] == [
        {
            "round": 1,
            "host_correct": False,
            "guest_correct": False,
            "status": "missed",
        }
    ]
    assert tl.state_from_payload(state) is not None


def test_reveal_timeout_advances_and_the_last_round_completes():
    state, host, guest = started(rounds=3)
    for round_number in range(1, 4):
        write_both(state, host, guest)
        tl.guess(state, host, truth_id(state, guest))
        tl.guess(state, guest, truth_id(state, host))
        assert state["phase"] == "reveal"
        assert state["history"][-1]["round"] == round_number
        tl.timeout_round(state)

    assert state["phase"] == "complete"
    assert state["round"] == 3
    assert state["topics"] == []
    assert state["sets"] == {}
    assert state["guesses"] == []
    assert state["host_session_id"] is None
    assert state["guest_session_id"] is None
    assert state["host_score"] == 3
    assert state["guest_score"] == 3
    assert len(state["history"]) == 3
    assert tl.is_complete(state)
    assert tl.state_from_payload(state) is not None


def test_scrub_drops_every_topic_and_statement_but_keeps_the_scoreline():
    state, host, guest = started(rounds=3)
    for _ in range(2):
        write_both(state, host, guest)
        tl.guess(state, host, lie_id(state, guest))
        tl.guess(state, guest, truth_id(state, host))
        tl.timeout_round(state)

    # A third round in progress carries text that must not survive.
    write(state, host, "secret truth", "secret lie one", "secret lie two")
    scrubbed = tl.scrub_state(state)
    assert scrubbed["phase"] == "complete"
    assert scrubbed["topics"] == []
    assert scrubbed["sets"] == {}
    assert scrubbed["guesses"] == []
    assert scrubbed["host_session_id"] is None
    assert scrubbed["guest_session_id"] is None
    assert scrubbed["host_score"] == 0
    assert scrubbed["guest_score"] == 2
    assert len(scrubbed["history"]) == 2
    assert "secret" not in repr(scrubbed)
    assert tl.state_from_payload(scrubbed) is not None


@pytest.mark.parametrize(
    "statements",
    [
        ["", "a lie", "another lie"],
        ["a", "a lie", "another lie"],
        ["x" * 91, "a lie", "another lie"],
        ["line\nbreak", "a lie", "another lie"],
        ["visit https://example.com", "a lie", "another lie"],
        ["mail me at a@b.com", "a lie", "another lie"],
        ["follow @someone", "a lie", "another lie"],
        ["call +1 555 123 4567", "a lie", "another lie"],
        ["same", "SAME", "another lie"],
    ],
)
def test_invalid_statements_are_rejected(statements):
    state, host, _ = started()
    with pytest.raises(ValueError):
        tl.submit(state, host, statements)
    assert state["phase"] == "writing"
    assert state["sets"] == {}


def test_a_third_statement_or_duplicate_submission_is_rejected():
    state, host, _ = started()
    with pytest.raises(ValueError):
        tl.submit(state, host, ["one", "two"])
    with pytest.raises(ValueError):
        tl.submit(state, host, ["one", "two", "three", "four"])

    write(state, host, "host truth", "host lie one", "host lie two")
    with pytest.raises(ValueError):
        write(state, host, "new truth", "new lie one", "new lie two")


def test_guess_rejects_a_missing_partner_set_and_unknown_ids():
    state, host, guest = started()
    with pytest.raises(ValueError):
        tl.guess(state, host, "s1")

    write(state, host, "host truth", "host lie one", "host lie two")
    with pytest.raises(ValueError):
        tl.guess(state, guest, "s1")

    write(state, guest, "guest truth", "guest lie one", "guest lie two", seed=2)
    with pytest.raises(ValueError):
        tl.guess(state, host, "s9")
    assert state["phase"] == "guessing"


def test_state_from_payload_rejects_tampering_and_unknown_topics():
    state, host, guest = started()
    write_both(state, host, guest)
    assert tl.state_from_payload(state) is not None

    tampered = {**state, "host_score": 4}
    assert tl.state_from_payload(tampered) is None

    tampered = {**state, "topics": [{"id": "tl-01", "text": "a made-up topic"}]}
    assert tl.state_from_payload(tampered) is None

    broken = {**state["sets"][host], "truth_id": "s9"}
    tampered_sets = {host: broken, guest: state["sets"][guest]}
    assert tl.state_from_payload({**state, "sets": tampered_sets}) is None

    tampered = {
        **state,
        "history": [
            {
                "round": 1,
                "host_correct": True,
                "guest_correct": False,
                "status": "scored",
            }
        ],
    }
    assert tl.state_from_payload(tampered) is None
