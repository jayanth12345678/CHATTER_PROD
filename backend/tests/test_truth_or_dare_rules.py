"""Pure Truth or Dare rules. The deck and every turn transition are server-owned."""

from __future__ import annotations

import random
import uuid

import pytest

from app.games import truth_or_dare as tod


def state() -> dict:
    return tod.new_state(
        "playful",
        uuid.uuid4(),
        uuid.uuid4(),
        max_rounds=3,
    )


def ready_to_answer(mode: str = "truth") -> dict:
    game = state()
    options = tod.deal(game, mode, rng=random.Random(3))
    tod.remember_options(game, options)
    game.update(
        {
            "phase": "picking",
            "mode": mode,
            "options": options,
        }
    )
    prompt = tod.choose_prompt(game, options[0]["id"])
    game.update(
        {
            "phase": "answering",
            "prompt": prompt,
            "options": [],
        }
    )
    return game


def test_deck_covers_every_tone_and_mode_with_unique_ids():
    assert len(tod.PROMPTS) == len({prompt.id for prompt in tod.PROMPTS})
    for tone in tod.TONES:
        for mode in tod.MODES:
            prompts = [
                prompt
                for prompt in tod.PROMPTS
                if prompt.tone == tone and prompt.mode == mode
            ]
            assert len(prompts) >= 8
            for prompt in prompts:
                assert 0 < len(prompt.text) <= tod.MAX_PROMPT_CHARS
                assert "\n" not in prompt.text
                assert not prompt.text.startswith(("http://", "https://", "www."))
    assert all(tod.tone_copy(tone) for tone in tod.TONES)


def test_new_state_starts_with_the_correct_chooser():
    chooser = uuid.uuid4()
    responder = uuid.uuid4()
    game = tod.new_state("cozy", chooser, responder, max_rounds=99)
    assert game["tone"] == "cozy"
    assert game["round"] == 1
    assert game["max_rounds"] == tod.MAX_ROUNDS
    assert game["phase"] == "choosing"
    assert game["chooser_session_id"] == str(chooser)
    assert game["responder_session_id"] == str(responder)
    assert game["history"] == []
    assert tod.state_from_payload(game) is not None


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


def test_choose_accepts_a_dealt_card_or_a_short_custom_prompt():
    game = state()
    options = tod.deal(game, "dare", rng=random.Random(4))
    game.update({"phase": "picking", "mode": "dare", "options": options})
    chosen = tod.choose_prompt(game, options[0]["id"])
    assert chosen["source"] == "deck"
    assert chosen["text"] == options[0]["text"]

    custom = tod.choose_prompt(
        game, None, custom_text="  Tell   me your favorite   snack.  "
    )
    assert custom == {
        "id": "custom",
        "mode": "dare",
        "text": "Tell me your favorite snack.",
        "source": "custom",
    }

    with pytest.raises(ValueError, match="not on the table"):
        tod.choose_prompt(game, "playful-truth-01")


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


def test_custom_prompt_allows_ordinary_numbers():
    assert (
        tod.validate_custom_prompt("Tell me 3 things you would take to a desert island.")
        == "Tell me 3 things you would take to a desert island."
    )


def test_advance_alternates_chooser_and_completes_after_the_last_round():
    game = ready_to_answer()
    first_chooser = game["chooser_session_id"]
    first_responder = game["responder_session_id"]

    next_game = tod.advance(game, status="done", actor_session_id=first_responder)
    assert next_game["round"] == 2
    assert next_game["phase"] == "choosing"
    assert next_game["chooser_session_id"] == first_responder
    assert next_game["responder_session_id"] == first_chooser
    assert next_game["completed_rounds"] == 1
    assert next_game["passes"] == 0
    assert next_game["history"][-1]["status"] == "done"

    timeout = tod.advance(next_game, status="timeout", actor_session_id=None)
    assert timeout["round"] == 3
    assert timeout["completed_rounds"] == 1
    assert timeout["passes"] == 1
    assert timeout["history"][-1]["status"] == "timeout"

    # Round 3 is the last round in this test state (max_rounds=3).
    last = ready_to_answer()
    last.update(
        {
            "round": 3,
            "completed_rounds": 2,
            "chooser_session_id": timeout["chooser_session_id"],
            "responder_session_id": timeout["responder_session_id"],
        }
    )
    finished = tod.advance(last, status="passed", actor_session_id=None)
    assert finished["phase"] == "complete"
    assert finished["round"] == 4
    assert finished["chooser_session_id"] is None
    assert finished["responder_session_id"] is None
    assert tod.is_complete(finished)
    assert len(finished["history"]) == 1


def test_timeout_before_a_card_is_chosen_still_advances():
    game = state()
    advanced = tod.advance(game, status="timeout", actor_session_id=None)
    assert advanced["round"] == 2
    assert advanced["phase"] == "choosing"
    assert advanced["history"][-1]["text"] == "No card was chosen before the round ended."
    assert advanced["history"][-1]["mode"] is None


def test_state_from_payload_rejects_malformed_json():
    valid = state()
    assert tod.state_from_payload(valid) is not None
    assert tod.state_from_payload(None) is None
    assert tod.state_from_payload({**valid, "tone": "spicy"}) is None
    assert tod.state_from_payload({**valid, "phase": "paused"}) is None
    assert tod.state_from_payload({**valid, "chooser_session_id": "nope"}) is None
    assert tod.state_from_payload({**valid, "round": 99}) is None
    assert tod.state_from_payload({**valid, "completed_rounds": -1}) is None
    assert tod.state_from_payload({**valid, "options": [{"id": "x"}]}) is None
    assert tod.state_from_payload({**valid, "prompt": {"text": "x"}}) is None


def test_seen_cards_are_bounded_by_the_real_deck_size():
    game = state()
    game["seen_prompt_ids"] = [prompt.id for prompt in tod.PROMPTS]
    options = tod.deal(game, "truth", rng=random.Random(5))
    # A very long forced game eventually reuses the deck instead of failing.
    assert len(options) == 3
