"""Deterministic, explainable compatibility scoring for the launch queue.

Why this exists: FIFO alone pairs two people who happened to click "find someone"
at the same second. The curated vibe already contains enough signal to prefer a
shared interest, while still keeping the oldest waiter in play. Scores are stored
on the match for debugging but never shown as a number; the wire only carries one
human sentence.

Design rules:

- Interests carry the most weight (2 points each, capped at 4 interests).
- A shared intent is worth 2 points; a shared mood is worth 1.
- Waiting earns at most 1 bonus point so compatibility can break a tie but cannot
  starve the queue indefinitely.
- No gender, location, or popularity signals are used here.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.services.vibe_service import INTEREST_LABELS, INTENT_LABELS, MOOD_LABELS

SHARED_INTEREST_POINTS = 2.0
SAME_INTENT_POINTS = 2.0
SAME_MOOD_POINTS = 1.0
WAIT_BONUS_POINTS = 1.0
WAIT_BONUS_WINDOW_MS = 10 * 60 * 1000
MAX_SHARED_INTERESTS_SCORED = 4

WILDCARD_SUMMARY = "A wildcard match — different vibes, same curiosity."


@dataclass(frozen=True)
class Compatibility:
    """One pair's score plus the display sentence derived from the same inputs."""

    score: float
    shared_interests: list[str]
    same_intent: bool
    same_mood: bool
    wait_bonus: float
    summary: str

    @property
    def has_shared_signal(self) -> bool:
        return bool(self.shared_interests) or self.same_intent or self.same_mood


def _join_labels(labels: list[str]) -> str:
    if len(labels) == 1:
        return labels[0]
    if len(labels) == 2:
        return f"{labels[0]} and {labels[1]}"
    return f"{', '.join(labels[:-1])} and {labels[-1]}"


def _summary(
    shared_labels: list[str],
    *,
    same_intent: bool,
    same_mood: bool,
    intent: str | None,
    mood: str | None,
) -> str:
    if shared_labels:
        return f"You both like {_join_labels(shared_labels[:3])}."
    intent_label = INTENT_LABELS.get(intent or "")
    if same_intent and intent_label:
        return f"You're both here for {intent_label}."
    mood_label = MOOD_LABELS.get(mood or "")
    if same_mood and mood_label:
        return f"You're both in a {mood_label} mood."
    return WILDCARD_SUMMARY


def score_pair(
    *,
    viewer_interests: list[str],
    viewer_intent: str | None,
    viewer_mood: str | None,
    partner_interests: list[str],
    partner_intent: str | None,
    partner_mood: str | None,
    waited_ms: float = 0.0,
) -> Compatibility:
    """Score a possible pair.

    Shared labels use catalog order so the stored sentence is identical no matter
    which side triggered the match.
    """
    viewer_set = set(viewer_interests)
    partner_set = set(partner_interests)
    shared_labels = [
        label
        for slug, label in INTEREST_LABELS.items()
        if slug in viewer_set and slug in partner_set
    ][:MAX_SHARED_INTERESTS_SCORED]

    same_intent = bool(
        viewer_intent and partner_intent and viewer_intent == partner_intent
    )
    same_mood = bool(viewer_mood and partner_mood and viewer_mood == partner_mood)

    normalized_wait = max(0.0, min(waited_ms / WAIT_BONUS_WINDOW_MS, 1.0))
    wait_bonus = normalized_wait * WAIT_BONUS_POINTS
    score = (
        len(shared_labels) * SHARED_INTEREST_POINTS
        + (SAME_INTENT_POINTS if same_intent else 0.0)
        + (SAME_MOOD_POINTS if same_mood else 0.0)
        + wait_bonus
    )

    return Compatibility(
        score=score,
        shared_interests=shared_labels,
        same_intent=same_intent,
        same_mood=same_mood,
        wait_bonus=wait_bonus,
        summary=_summary(
            shared_labels,
            same_intent=same_intent,
            same_mood=same_mood,
            intent=viewer_intent if same_intent else None,
            mood=viewer_mood if same_mood else None,
        ),
    )
