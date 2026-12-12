"""Pure Truth or Dare rules. The deck and every transition are server-owned."""

from __future__ import annotations

import random
import uuid

import pytest

from app.games import truth_or_dare as tod


def state(*, rounds: int = 3) -> dict:
    return tod.new_state(
        "playful",
        uuid.uuid4(),
        uuid.uuid4(),
        max_rounds=rounds,
    )


def voting(
    fmt: str = "curated",
    *,
    rounds: int = 3,
) -> tuple[dict, str, str]:
    game = state(rounds=rounds)
    giver = game["giver_session_id"]
    taker = game["taker_session_id"]
    tod.cast_vote(game, giver, fmt)
    tod.cast_vote(game, taker, fmt)
    return game, giver, taker


def giving(
    mode: str = "truth",
    *,
    fmt: str = "curated",
    rounds: int = 3,
) -> tuple[dict, str, str]:
    game, giver, taker = voting(fmt, rounds=rounds)
    tod.draw(game, mode)
    return game, giver, taker


def ready_to_answer(
    mode: str = "truth",
    *,
    fmt: str = "curated",
    rounds: int = 3,
) -> tuple[dict, str, str]:
    game, giver, taker = giving(mode, fmt=fmt, rounds=rounds)
    if fmt == "curated":
        prompt = tod.choose_prompt(game, game["options"][0]["id"])
    else:
        prompt = tod.choose_prompt(
            game, None, custom_text="Tell me one small thing that made you smile today."
        )
    game.update({"phase": "answering", "prompt": prompt, "options": []})
    return game, giver, taker


def test_deck_covers_every_tone_and_mode_with_unique_ids():
    assert len(tod.PROMPTS) == len({prompt.id for prompt in tod.PROMPTS})
    for tone in tod.TONES:
        for mode in tod.MODES:
            prompts = [
                prompt
                for prompt in tod.PROMPTS
                if prompt.tone == tone and prompt.mode == mode
            ]
            assert len(prompts) >= 12
            for prompt in prompts:
                assert 0 < len(prompt.text) <= tod.MAX_PROMPT_CHARS
                assert "\n" not in prompt.text
                assert not prompt.text.startswith(("http://", "https://", "www."))
    assert all(tod.tone_copy(tone) for tone in tod.TONES)


def test_no_curated_card_asks_for_contact_details_or_a_photo():
    forbidden = ("photo", "selfie", "number", "phone", "instagram", "snapchat", "address")
    for prompt in tod.PROMPTS:
        lowered = prompt.text.lower()
        assert not any(word in lowered for word in forbidden), prompt.text


def test_new_state_opens_the_mode_vote_with_both_seats_seated():
    giver = uuid.uuid4()
    taker = uuid.uuid4()
    game = tod.new_state("cozy", giver, taker, max_rounds=99)
    assert game["tone"] == "cozy"
    assert game["round"] == 1
    assert game["max_rounds"] == tod.MAX_ROUNDS
    assert game["phase"] == "mode_vote"
    assert game["format"] is None
    assert game["votes"] == []
    assert game["giver_session_id"] == str(giver)
    assert game["taker_session_id"] == str(taker)
    assert game["history"] == []
    assert tod.state_from_payload(game) is not None


def test_matching_votes_lock_the_format_immediately():
    game, giver, taker = voting("custom")
    assert game["format"] == "custom"
    assert game["phase"] == "choosing"
    assert game["mode_reason"] == "agreed"
    assert [vote["session_id"] for vote in game["votes"]] == [giver, taker]
    assert tod.state_from_payload(game) is not None


def test_different_votes_are_decided_by_the_first_voter():
    game = state()
    giver = game["giver_session_id"]
    taker = game["taker_session_id"]
    tod.cast_vote(game, taker, "custom")
    tod.cast_vote(game, giver, "curated")
    assert game["format"] == "custom"
    assert game["mode_reason"] == "first_vote"


def test_a_lone_vote_wins_at_the_deadline_and_no_votes_default_to_curated():
    lone = state()
    tod.cast_vote(lone, lone["giver_session_id"], "custom")
    tod.resolve_vote_timeout(lone)
    assert lone["format"] == "custom"
    assert lone["mode_reason"] == "only_vote"

    silent = state()
    tod.resolve_vote_timeout(silent)
    assert silent["format"] == "curated"
    assert silent["mode_reason"] == "default"
    assert silent["phase"] == "choosing"


def test_a_vote_is_final_and_only_participants_can_vote():
    game = state()
    giver = game["giver_session_id"]
    tod.cast_vote(game, giver, "custom")
    # Same vote is an idempotent retry; a different one is rejected.
    assert tod.cast_vote(game, giver, "custom") is game
    with pytest.raises(ValueError, match="already in"):
        tod.cast_vote(game, giver, "curated")
    with pytest.raises(ValueError, match="not part of this game"):
        tod.cast_vote(game, uuid.uuid4(), "custom")


def test_votes_cannot_be_cast_after_the_format_locks():
    game, _, _ = voting()
    with pytest.raises(ValueError, match="closed"):
        tod.cast_vote(game, game["giver_session_id"], "custom")


def test_curated_draw_deals_three_cards_and_custom_draw_does_not():
    curated, _, _ = voting("curated")
    options = tod.draw(curated, "truth")
    assert len(options) == 3
    assert {option["mode"] for option in options} == {"truth"}
    assert curated["round_mode"] == "truth"
    assert curated["options"] == options
    assert curated["phase"] == "giving"

    custom, _, _ = voting("custom")
    assert tod.draw(custom, "dare") == []
    assert custom["round_mode"] == "dare"
    assert custom["options"] == []
    assert custom["phase"] == "giving"


def test_draw_is_final_and_only_valid_during_the_choosing_phase():
    game, _, _ = voting("curated")
    options = tod.draw(game, "truth")
    assert game["phase"] == "giving"
    with pytest.raises(ValueError, match="choosing"):
        tod.draw(game, "dare")
    assert {option["mode"] for option in options} == {"truth"}
    assert game["round_mode"] == "truth"


def test_deal_is_tone_and_mode_specific_and_avoids_seen_cards():
    game = state()
    first = tod.deal(game, "truth", rng=random.Random(1))
    assert len(first) == 3
    assert {option["mode"] for option in first} == {"truth"}
    expected = {
        prompt.id
        for prompt in tod.PROMPTS
        if prompt.tone == "playful" and prompt.mode == "truth"
    }
    assert {option["id"] for option in first} <= expected

    tod.remember_options(game, first)
    second = tod.deal(game, "truth", rng=random.Random(2))
    assert {option["id"] for option in second}.isdisjoint(
        {option["id"] for option in first}
    )


def test_choose_must_match_the_locked_format():
    curated, _, _ = voting("curated")
    tod.draw(curated, "truth")
    with pytest.raises(ValueError, match="uses the deck"):
        tod.choose_prompt(curated, None, custom_text="Write me a poem.")
    with pytest.raises(ValueError, match="not on the table"):
        tod.choose_prompt(curated, "cozy-truth-01")

    custom, _, _ = voting("custom")
    tod.draw(custom, "dare")
    with pytest.raises(ValueError, match="your own prompt"):
        tod.choose_prompt(custom, "playful-dare-01")
    assert custom["phase"] == "giving"


def test_choose_accepts_a_dealt_card_or_a_normalized_custom_prompt():
    curated, _, _ = giving("dare", fmt="curated")
    chosen = tod.choose_prompt(curated, curated["options"][0]["id"])
    assert chosen["source"] == "deck"
    assert chosen["text"] == curated["options"][0]["text"]

    custom, _, _ = giving("dare", fmt="custom")
    prompt = tod.choose_prompt(
        custom, None, custom_text="  Tell   me your favorite   snack.  "
    )
    assert prompt == {
        "id": "custom",
        "mode": "dare",
        "text": "Tell me your favorite snack.",
        "source": "custom",
    }


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "   ",
        "x" * (tod.MAX_PROMPT_CHARS + 1),
        "visit https://example.com",
        "mail me at hello@example.com",
        "follow @somebody",
        "call +1 (555) 123-4567",
    ],
)
def test_custom_prompt_rejects_links_and_contact_details(bad):
    with pytest.raises(ValueError):
        tod.validate_custom_prompt(bad)


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "x" * (tod.MAX_ANSWER_CHARS + 1),
        "my number is +1 (555) 123-4567",
        "find me at www.example.com",
    ],
)
def test_answer_rejects_links_and_contact_details(bad):
    with pytest.raises(ValueError):
        tod.validate_answer_text(bad)


def test_answers_allow_ordinary_numbers_and_paragraphs():
    answer = (
        "I would take 3 things: coffee, a blanket, and a book. "
        "The number 7 always feels lucky to me."
    )
    assert tod.validate_answer_text(f"  {answer}  ") == answer


def test_only_the_taker_can_answer_or_pass():
    game, _, taker = ready_to_answer()
    giver = game["giver_session_id"]
    with pytest.raises(ValueError, match="other person"):
        tod.answer_round(game, giver, "This should not land.")
    with pytest.raises(ValueError, match="other person"):
        tod.pass_round(game, giver)
    assert tod.answer_round(game, taker, "A real answer.")["phase"] == "choosing"


def test_answering_closes_the_round_and_swaps_roles():
    game, giver, taker = ready_to_answer()
    nxt = tod.answer_round(game, taker, "I feel most at home around water.")
    assert nxt["round"] == 2
    assert nxt["phase"] == "choosing"
    assert nxt["giver_session_id"] == taker
    assert nxt["taker_session_id"] == giver
    assert nxt["completed_rounds"] == 1
    assert nxt["passes"] == 0
    entry = nxt["history"][-1]
    assert entry["status"] == "answered"
    assert entry["answer_text"] == "I feel most at home around water."
    assert entry["giver_session_id"] == giver
    assert entry["taker_session_id"] == taker


def test_passing_closes_the_round_without_storing_an_answer():
    game, giver, taker = ready_to_answer()
    nxt = tod.pass_round(game, taker)
    assert nxt["completed_rounds"] == 0
    assert nxt["passes"] == 1
    assert nxt["history"][-1]["status"] == "passed"
    assert nxt["history"][-1]["answer_text"] is None
    assert nxt["giver_session_id"] == taker
    assert nxt["taker_session_id"] == giver


def test_timeout_before_a_choice_still_advances():
    game, giver, taker = voting("curated")
    nxt = tod.timeout_turn(game)
    assert nxt["round"] == 2
    assert nxt["phase"] == "choosing"
    assert nxt["passes"] == 1
    entry = nxt["history"][-1]
    assert entry["status"] == "timeout"
    assert entry["prompt_text"] is None
    assert entry["mode"] is None
    assert nxt["giver_session_id"] == taker
    assert nxt["taker_session_id"] == giver


def test_timeout_during_giving_records_the_chosen_mode():
    game, giver, taker = giving("truth", fmt="curated")
    nxt = tod.timeout_turn(game)
    assert nxt["phase"] == "choosing"
    assert nxt["passes"] == 1
    entry = nxt["history"][-1]
    assert entry["status"] == "timeout"
    assert entry["mode"] == "truth"
    assert entry["prompt_text"] is None
    assert nxt["giver_session_id"] == taker
    assert nxt["taker_session_id"] == giver


def test_last_round_completes_and_clears_both_seats():
    game, _, taker = ready_to_answer(rounds=1)
    finished = tod.answer_round(game, taker, "One last answer.")
    assert finished["phase"] == "complete"
    assert finished["round"] == 2
    assert finished["giver_session_id"] is None
    assert finished["taker_session_id"] is None
    assert tod.is_complete(finished)
    assert len(finished["history"]) == 1


def test_scrub_erases_every_prompt_and_answer_but_keeps_counts():
    game, _, taker = ready_to_answer(fmt="custom", rounds=2)
    game["history"] = [
        {
            "round": 1,
            "mode": "truth",
            "prompt_text": "Secret prompt text",
            "prompt_source": "custom",
            "answer_text": "Secret answer text",
            "status": "answered",
            "giver_session_id": game["giver_session_id"],
            "taker_session_id": game["taker_session_id"],
        }
    ]
    game["prompt"] = {
        "id": "custom",
        "mode": "truth",
        "text": "Another secret",
        "source": "custom",
    }
    game["completed_rounds"] = 1
    scrubbed = tod.scrub_state(game)
    assert scrubbed["phase"] == "complete"
    assert scrubbed["completed_rounds"] == 1
    assert scrubbed["history"] == []
    assert scrubbed["prompt"] is None
    assert scrubbed["options"] == []
    assert scrubbed["giver_session_id"] is None
    assert scrubbed["taker_session_id"] is None
    assert "Secret" not in str(scrubbed)
    assert tod.state_from_payload(scrubbed) is not None


def test_state_from_payload_rejects_malformed_json():
    valid = state()
    assert tod.state_from_payload(valid) is not None
    assert tod.state_from_payload(None) is None
    assert tod.state_from_payload({**valid, "tone": "spicy"}) is None
    assert tod.state_from_payload({**valid, "phase": "paused"}) is None
    assert tod.state_from_payload({**valid, "giver_session_id": "nope"}) is None
    assert tod.state_from_payload({**valid, "giver_session_id": None}) is None
    assert tod.state_from_payload({**valid, "round": 99}) is None
    assert tod.state_from_payload({**valid, "completed_rounds": -1}) is None
    assert tod.state_from_payload({**valid, "options": [{"id": "x"}]}) is None
    assert tod.state_from_payload({**valid, "prompt": {"text": "x"}}) is None
    assert tod.state_from_payload({**valid, "format": "curated"}) is None
    assert tod.state_from_payload({**valid, "votes": [{"session_id": "x"}]}) is None
    assert tod.state_from_payload({**valid, "phase": "choosing"}) is None
    assert (
        tod.state_from_payload(
            {
                **valid,
                "phase": "giving",
                "format": "curated",
                "round_mode": None,
            }
        )
        is None
    )
    assert (
        tod.state_from_payload(
            {
                **valid,
                "phase": "giving",
                "format": "curated",
                "round_mode": "truth",
            }
        )
        is None
    )
    assert (
        tod.state_from_payload(
            {
                **valid,
                "phase": "answering",
                "format": "curated",
                "round_mode": "truth",
            }
        )
        is None
    )


def test_state_from_payload_accepts_a_complete_scrubbed_game():
    game, _, taker = ready_to_answer(rounds=1)
    finished = tod.scrub_state(tod.answer_round(game, taker, "Done."))
    assert tod.state_from_payload(finished) is not None


def test_seen_cards_are_bounded_by_the_real_deck_size():
    game = state()
    game["seen_prompt_ids"] = [prompt.id for prompt in tod.PROMPTS]
    options = tod.deal(game, "truth", rng=random.Random(5))
    # A very long forced game eventually reuses the deck instead of failing.
    assert len(options) == 3
