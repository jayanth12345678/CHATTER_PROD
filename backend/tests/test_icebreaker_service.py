"""Conversation deck: stable daily selection without a database."""

from __future__ import annotations

import uuid
from datetime import date

from app.services.icebreaker_service import IcebreakerService


def test_deck_is_stable_for_a_session_and_day() -> None:
    service = IcebreakerService()
    session_id = uuid.uuid4()
    today = date(2026, 12, 11)

    first = service.deck(session_id, "cozy", 6, today=today)
    second = service.deck(session_id, "cozy", 6, today=today)

    assert [prompt.id for prompt in first.prompts] == [
        prompt.id for prompt in second.prompts
    ]
    assert len(first.prompts) == 6
    assert all(prompt.tone == "cozy" for prompt in first.prompts)


def test_deck_rotates_on_a_new_day() -> None:
    service = IcebreakerService()
    session_id = uuid.uuid4()

    today = service.deck(session_id, "playful", 12, today=date(2026, 12, 11))
    tomorrow = service.deck(session_id, "playful", 12, today=date(2026, 12, 12))

    assert [prompt.id for prompt in today.prompts] != [
        prompt.id for prompt in tomorrow.prompts
    ]


def test_deck_respects_limit_and_tone() -> None:
    service = IcebreakerService()
    session_id = uuid.uuid4()

    deck = service.deck(session_id, "deep", 3, today=date(2026, 12, 11))

    assert len(deck.prompts) == 3
    assert {prompt.tone for prompt in deck.prompts} == {"deep"}
    assert len({prompt.id for prompt in deck.prompts}) == 3


def test_deck_bounds_unsafe_limits() -> None:
    service = IcebreakerService()
    session_id = uuid.uuid4()

    tiny = service.deck(session_id, "cozy", 0, today=date(2026, 12, 11))
    huge = service.deck(session_id, "cozy", 500, today=date(2026, 12, 11))

    assert len(tiny.prompts) == 1
    assert len(huge.prompts) == 12
