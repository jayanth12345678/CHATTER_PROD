"""Pure Guess the Drawing rules.

The word deck, the round clock, the stroke validation, the scoring and the
secret-word visibility are server-owned. These tests exercise every transition
without a database or a socket.
"""

from __future__ import annotations

import uuid

import pytest

from app.games import doodle as gd


def invite(*, rounds: int = 4) -> tuple[dict, str, str]:
    host = uuid.uuid4()
    guest = uuid.uuid4()
    return gd.new_state(host, guest, max_rounds=rounds), str(host), str(guest)


def started(*, rounds: int = 4) -> tuple[dict, str, str]:
    state, host, guest = invite(rounds=rounds)
    gd.begin(state, now_epoch=1000, word=gd.WORDS[0])
    return state, host, guest


def valid_stroke(
    stroke_id: int = 0,
    *,
    points: list[list[int]] | None = None,
) -> dict:
    return {
        "stroke_id": stroke_id,
        "color": gd.COLORS[0],
        "width": gd.WIDTHS[0],
        "tool": "pen",
        "points": points or [[100, 100], [200, 240]],
    }


def add(state: dict, artist: str, **kwargs) -> tuple[dict, bool]:
    payload = valid_stroke(**kwargs)
    return gd.add_stroke(
        state,
        artist,
        stroke_id=payload["stroke_id"],
        color=payload["color"],
        width=payload["width"],
        tool=payload["tool"],
        points=payload["points"],
    )


def test_deck_is_curated_unique_and_drawable():
    assert len(gd.WORDS) >= gd.MAX_ROUNDS * 4
    assert len(gd.WORDS) == len({word.id for word in gd.WORDS})
    for word in gd.WORDS:
        assert word.id.startswith("gd-")
        assert 2 <= len(word.text) <= 20
        assert word.category
        assert "\n" not in word.text
        assert "\n" not in word.category


def test_new_state_is_an_invite_without_a_word_or_a_stroke():
    state, host, guest = invite(rounds=99)
    assert state["phase"] == "drawing"
    assert state["max_rounds"] == gd.MAX_ROUNDS
    assert state["round"] == 1
    assert state["host_session_id"] == host
    assert state["guest_session_id"] == guest
    assert state["artist_session_id"] == host
    assert state["guesser_session_id"] == guest
    assert state["word"] is None
    assert state["word_id"] is None
    assert state["strokes"] == []
    assert state["guesses"] == []
    assert state["host_score"] == 0
    assert state["guest_score"] == 0
    assert gd.state_from_payload(state) is not None


def test_begin_deals_one_word_and_starts_the_artist_clock():
    state, host, _ = started()
    assert state["phase"] == "drawing"
    assert state["word"] == gd.WORDS[0].text
    assert state["category"] == gd.WORDS[0].category
    assert state["round_started_at"] == 1000
    assert state["artist_session_id"] == host
    assert state["used_word_ids"] == [gd.WORDS[0].id]
    assert gd.state_from_payload(state) is not None

    # `begin` is called once on accept; the badge is the only guard against a
    # double accept. A new word here is still a valid state, not a crash.
    gd.begin(state, now_epoch=2000, word=gd.WORDS[5])
    assert state["word"] == gd.WORDS[5].text


def test_the_guesser_never_sees_the_word_while_drawing():
    state, host, guest = started()
    artist_view = gd.view_state(
        state, viewer_session_id=host, now_epoch=1001, drawing_seconds=60
    )
    guesser_view = gd.view_state(
        state, viewer_session_id=guest, now_epoch=1001, drawing_seconds=60
    )
    room_view = gd.view_state(
        state, viewer_session_id=None, now_epoch=1001, drawing_seconds=60
    )
    assert artist_view["word"] == gd.WORDS[0].text
    assert guesser_view["word"] is None
    assert room_view["word"] is None
    assert guesser_view["word_length"] == len(gd.WORDS[0].text)
    assert guesser_view["category"] == gd.WORDS[0].category

    # The reveal is the only shared frame that carries the word.
    gd.skip_round(state, host, now_epoch=1002, drawing_seconds=60)
    reveal = gd.view_state(
        state, viewer_session_id=guest, now_epoch=1003, drawing_seconds=60
    )
    assert reveal["word"] == gd.WORDS[0].text


def test_hint_masks_the_word_and_reveals_the_first_letter_halfway():
    state, _, _ = started()
    assert (
        gd.hint_for(state, now_epoch=1001, drawing_seconds=60)
        == "_ _ _ _ _"
    )
    assert (
        gd.hint_for(state, now_epoch=1030, drawing_seconds=60)
        == "P _ _ _ _"
    )
    gd.skip_round(state, state["artist_session_id"], now_epoch=1031)
    assert gd.hint_for(state, now_epoch=1032, drawing_seconds=60) == "PIZZA"


def test_artist_can_commit_strokes_and_a_duplicate_is_idempotent():
    state, host, guest = started()
    state, created = add(state, host)
    assert created is True
    assert len(state["strokes"]) == 1
    assert state["strokes"][0]["points"] == [[100, 100], [200, 240]]

    state, created = add(state, host)
    assert created is False
    assert len(state["strokes"]) == 1

    # Only the artist draws, and a fresh id may not arrive below the last one.
    with pytest.raises(ValueError):
        add(state, guest, stroke_id=2)
    state, _ = add(state, host, stroke_id=2)
    with pytest.raises(ValueError):
        add(state, host, stroke_id=1)
    assert [stroke["id"] for stroke in state["strokes"]] == [0, 2]

    view = gd.view_state(
        state, viewer_session_id=guest, now_epoch=1001, drawing_seconds=60
    )
    assert [stroke["id"] for stroke in view["strokes"]] == [0, 2]
    assert gd.state_from_payload(state) is not None


def test_strokes_are_clamped_and_invalid_styles_are_rejected():
    state, host, _ = started()
    state, created = add(state, host, points=[[-50, 1200], [500, 500]])
    assert created is True
    assert state["strokes"][0]["points"] == [[0, 1000], [500, 500]]

    with pytest.raises(ValueError):
        gd.add_stroke(
            state,
            host,
            stroke_id=1,
            color="#123456",
            width=gd.WIDTHS[0],
            tool="pen",
            points=[[1, 2]],
        )
    with pytest.raises(ValueError):
        gd.add_stroke(
            state,
            host,
            stroke_id=1,
            color=gd.COLORS[0],
            width=gd.WIDTHS[0],
            tool="spray",
            points=[[1, 2]],
        )


def test_undo_and_clear_remove_committed_strokes_only():
    state, host, _ = started()
    with pytest.raises(ValueError):
        gd.undo_stroke(state, host)
    assert gd.clear_strokes(state, host) is False

    state, _ = add(state, host, stroke_id=0)
    state, _ = add(state, host, stroke_id=1)
    assert gd.undo_stroke(state, host) == 1
    assert [stroke["id"] for stroke in state["strokes"]] == [0]
    assert gd.clear_strokes(state, host) is True
    assert state["strokes"] == []


def test_a_wrong_guess_stays_private_and_keeps_the_round_open():
    state, host, guest = started()
    state, correct = gd.guess(
        state, guest, "burger", now_epoch=1010, drawing_seconds=60
    )
    assert correct is False
    assert state["phase"] == "drawing"
    assert state["guesses"] == [
        {"session_id": guest, "text": "burger", "correct": False}
    ]
    assert state["host_score"] == 0
    assert state["guest_score"] == 0

    # The artist cannot guess their own word.
    with pytest.raises(ValueError):
        gd.guess(state, host, "pizza", now_epoch=1011)


def test_a_correct_alias_closes_the_round_and_scores_the_guesser():
    state, host, guest = started()
    state, correct = gd.guess(
        state, guest, "  PIZZA!! ", now_epoch=1010, drawing_seconds=60
    )
    assert correct is True
    assert state["phase"] == "reveal"
    assert state["reveal_reason"] == "guessed"
    assert state["guessed_by_session_id"] == guest
    assert 100 <= state["round_points"] <= 150
    assert state["host_score"] == 0
    assert state["guest_score"] == state["round_points"]
    assert state["history"] == [
        {
            "round": 1,
            "result": "guessed",
            "artist_session_id": host,
            "guessed_by_session_id": guest,
            "points": state["round_points"],
            "guesses": 1,
            "seconds": 10,
        }
    ]

    # An alias lands just as well.
    gd.next_round(state, now_epoch=1011, word=gd.WORDS[0])
    alias_state, correct = gd.guess(
        state, state["guesser_session_id"], "slice", now_epoch=1012
    )
    assert correct is True
    assert alias_state["phase"] == "reveal"


def test_skip_requires_the_artist_and_records_a_missed_round():
    state, host, guest = started()
    with pytest.raises(ValueError):
        gd.skip_round(state, guest, now_epoch=1001)
    gd.skip_round(state, host, now_epoch=1001, drawing_seconds=60)
    assert state["phase"] == "reveal"
    assert state["reveal_reason"] == "skipped"
    assert state["round_points"] == 0
    assert state["history"][0]["result"] == "missed"
    assert state["host_score"] == 0
    assert state["guest_score"] == 0


def test_a_drawing_timeout_opens_the_reveal_and_a_reveal_timeout_rotates():
    state, host, guest = started(rounds=2)
    gd.timeout_round(state, now_epoch=1060, drawing_seconds=60)
    assert state["phase"] == "reveal"
    assert state["reveal_reason"] == "missed"
    assert state["round_points"] == 0

    gd.timeout_round(state, now_epoch=1061, drawing_seconds=60)
    assert state["phase"] == "drawing"
    assert state["round"] == 2
    assert state["artist_session_id"] == guest
    assert state["guesser_session_id"] == host
    assert state["word"] is not None
    assert state["strokes"] == []
    assert state["guesses"] == []
    assert state["round_started_at"] == 1061
    assert len(state["history"]) == 1

    # The last reveal completes instead of dealing a third round.
    gd.skip_round(state, guest, now_epoch=1062, drawing_seconds=60)
    gd.timeout_round(state, now_epoch=1063, drawing_seconds=60)
    assert state["phase"] == "complete"
    assert state["round"] == 2
    assert state["word"] is None
    assert state["strokes"] == []
    assert len(state["history"]) == 2


def test_roles_alternate_for_every_round_and_scores_follow_the_guesser():
    state, host, guest = started(rounds=2)
    # Round 1: host draws, guest guesses.
    state, correct = gd.guess(state, guest, "pizza", now_epoch=1005)
    assert correct is True
    first_points = state["guest_score"]
    assert first_points > 0
    gd.next_round(state, now_epoch=1006)

    # Round 2: guest draws, host guesses.
    assert state["artist_session_id"] == guest
    assert state["guesser_session_id"] == host
    state, correct = gd.guess(state, host, state["word"], now_epoch=1007)
    assert correct is True
    assert state["host_score"] > 0
    assert state["guest_score"] == first_points
    gd.next_round(state, now_epoch=1008)
    assert state["phase"] == "complete"


def test_scrub_drops_every_drawing_guess_and_word_but_keeps_the_scoreline():
    state, host, guest = started(rounds=2)
    state, _ = gd.guess(state, guest, "pizza", now_epoch=1005)
    gd.next_round(state, now_epoch=1006)
    state, _ = add(state, guest, stroke_id=0, points=[[9, 9], [10, 10]])
    state, _ = gd.guess(state, host, "not the word", now_epoch=1007)

    scrubbed = gd.scrub_state(state)
    assert scrubbed["phase"] == "complete"
    assert scrubbed["word"] is None
    assert scrubbed["word_id"] is None
    assert scrubbed["category"] is None
    assert scrubbed["strokes"] == []
    assert scrubbed["guesses"] == []
    assert scrubbed["host_score"] == 0
    assert scrubbed["guest_score"] > 0
    assert len(scrubbed["history"]) == 1
    assert "not the word" not in repr(scrubbed)
    assert scrubbed["host_session_id"] == host
    assert scrubbed["guest_session_id"] == guest
    assert gd.state_from_payload(scrubbed) is not None

    complete = gd.view_state(
        scrubbed, viewer_session_id=guest, now_epoch=1008, drawing_seconds=60
    )
    assert complete["word"] is None
    assert complete["strokes"] == []
    assert complete["guesses"] == []


def test_state_from_payload_rejects_malformed_seats_and_words():
    state, host, guest = started()
    starter = state
    assert gd.state_from_payload(starter) is not None

    assert gd.state_from_payload({**state, "version": 99}) is None
    missing_guest = {
        key: value for key, value in state.items() if key != "guest_session_id"
    }
    assert gd.state_from_payload(missing_guest) is None
    assert (
        gd.state_from_payload({**state, "guest_session_id": str(uuid.uuid4())})
        is None
    )
    assert (
        gd.state_from_payload({**state, "artist_session_id": "not-a-uuid"})
        is None
    )
    assert gd.state_from_payload({**state, "word_id": "gd-999"}) is None
    assert gd.state_from_payload({**state, "phase": "dancing"}) is None


def test_state_from_payload_drops_invalid_strokes_and_sanitises_guesses():
    state, host, guest = started()
    good = {
        "id": 0,
        "color": gd.COLORS[0],
        "width": gd.WIDTHS[0],
        "tool": "pen",
        "points": [[1, 2], [3, 4]],
    }
    bad = {
        "id": 1,
        "color": "#abcdef",
        "width": gd.WIDTHS[0],
        "tool": "pen",
        "points": [[1, 2]],
    }
    tampered = {
        **state,
        "strokes": [bad, good],
        "guesses": [
            {"session_id": guest, "text": "  hello   there ", "correct": False},
            {"session_id": "broken", "text": "nope", "correct": True},
        ],
    }
    parsed = gd.state_from_payload(tampered)
    assert parsed is not None
    assert [stroke["id"] for stroke in parsed["strokes"]] == [0]
    assert parsed["guesses"] == [
        {"session_id": guest, "text": "hello there", "correct": False}
    ]


@pytest.mark.parametrize(
    "text",
    [
        "",
        "a",
        "line\nbreak",
        "visit https://example.com",
        "mail me at a@b.com",
        "follow @someone",
        "call +1 555 123 4567",
        "message me on WhatsApp",
        "x" * 41,
    ],
)
def test_guess_text_is_one_short_safe_line(text):
    state, _, guest = started()
    with pytest.raises(ValueError):
        gd.guess(state, guest, text, now_epoch=1001)
    assert state["guesses"] == []


def test_guess_text_is_collapsed():
    state, _, guest = started()
    state, correct = gd.guess(state, guest, "   ice    cream  ", now_epoch=1001)
    # The first dealt word is pizza, so this is only text normalisation.
    assert correct is False
    assert state["guesses"][0]["text"] == "ice cream"


def test_pick_word_avoids_used_words_and_resets_when_exhausted():
    used = [word.id for word in gd.WORDS[:-1]]
    word = gd.pick_word(used)
    assert word.id == gd.WORDS[-1].id
    reset = gd.pick_word([word.id for word in gd.WORDS])
    assert reset.id in {word.id for word in gd.WORDS}
