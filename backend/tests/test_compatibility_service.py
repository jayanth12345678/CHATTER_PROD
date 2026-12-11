"""Unit tests for the compatibility scorer. Pure functions, no database."""

from __future__ import annotations

from app.services.compatibility_service import (
    WAIT_BONUS_WINDOW_MS,
    WILDCARD_SUMMARY,
    score_pair,
)


def test_shared_interests_dominate_and_explain_the_match():
    result = score_pair(
        viewer_interests=["music", "films", "games"],
        viewer_intent="deep",
        viewer_mood="curious",
        partner_interests=["films", "music", "books"],
        partner_intent="friends",
        partner_mood="cozy",
    )
    # Two shared interests at 2 points each. Viewer order is the display order.
    assert result.score == 4.0
    assert result.shared_interests == ["Music", "Films & TV"]
    assert result.summary == "You both like Music and Films & TV."
    assert not result.same_intent
    assert not result.same_mood


def test_same_intent_outscores_same_mood_and_reads_naturally():
    result = score_pair(
        viewer_interests=[],
        viewer_intent="deep",
        viewer_mood="curious",
        partner_interests=[],
        partner_intent="deep",
        partner_mood="cozy",
    )
    assert result.score == 2.0
    assert result.same_intent
    assert not result.same_mood
    assert result.summary == "You're both here for deep talks."


def test_same_mood_is_the_fallback_explanation():
    result = score_pair(
        viewer_interests=["music"],
        viewer_intent="chat",
        viewer_mood="lowkey",
        partner_interests=["books"],
        partner_intent="friends",
        partner_mood="lowkey",
    )
    assert result.score == 1.0
    assert result.summary == "You're both in a low-key mood."


def test_wildcard_is_honest_when_nothing_is_shared():
    result = score_pair(
        viewer_interests=["music"],
        viewer_intent="chat",
        viewer_mood="cozy",
        partner_interests=["tech"],
        partner_intent="friends",
        partner_mood="bold",
    )
    assert result.score == 0.0
    assert result.summary == WILDCARD_SUMMARY


def test_wait_bonus_is_monotonic_and_capped():
    short = score_pair(
        viewer_interests=[],
        viewer_intent=None,
        viewer_mood=None,
        partner_interests=[],
        partner_intent=None,
        partner_mood=None,
        waited_ms=WAIT_BONUS_WINDOW_MS / 2,
    )
    capped = score_pair(
        viewer_interests=[],
        viewer_intent=None,
        viewer_mood=None,
        partner_interests=[],
        partner_intent=None,
        partner_mood=None,
        waited_ms=WAIT_BONUS_WINDOW_MS * 10,
    )
    assert short.wait_bonus == 0.5
    assert capped.wait_bonus == 1.0
    assert capped.score == 1.0


def test_unknown_slugs_are_ignored_not_crashing():
    result = score_pair(
        viewer_interests=["music", "free-text"],
        viewer_intent="not-an-intent",
        viewer_mood=None,
        partner_interests=["music", "free-text"],
        partner_intent="not-an-intent",
        partner_mood=None,
    )
    assert result.shared_interests == ["Music"]
    # Unknown labels have no display text, so they earn no intent points.
    assert result.same_intent
    assert result.summary == "You both like Music."
