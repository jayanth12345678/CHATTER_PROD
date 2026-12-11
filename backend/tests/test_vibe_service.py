"""Unit tests for the curated vibe taxonomy. No database or server needed."""

from __future__ import annotations

from app.models.enums import InterestSlug
from app.services.vibe_service import VibeService


def test_catalog_is_curated_and_unique():
    catalog = VibeService().catalog()
    assert len(catalog.interests) == len(InterestSlug)
    assert len(catalog.intents) == 5
    assert len(catalog.moods) == 5

    slugs = [option.slug for option in catalog.interests]
    assert len(set(slugs)) == len(slugs)
    assert all(
        option.label
        for option in [*catalog.interests, *catalog.intents, *catalog.moods]
    )


def test_view_preserves_choice_order_and_labels():
    view = VibeService().view(
        intent="deep",
        mood="cozy",
        interests=["games", "music", "books"],
    )
    assert view.interests == ["Games", "Music", "Books"]
    assert view.intent == "deep talks"
    assert view.mood == "cozy"


def test_view_is_empty_when_onboarding_was_skipped():
    view = VibeService().view(intent=None, mood=None, interests=[])
    assert view.interests == []
    assert view.intent is None
    assert view.mood is None


def test_view_ignores_unknown_values_instead_of_crashing():
    view = VibeService().view(
        intent="not-a-real-intent",
        mood="not-a-real-mood",
        interests=["music", "free-text"],
    )
    assert view.interests == ["Music"]
    assert view.intent is None
    assert view.mood is None
