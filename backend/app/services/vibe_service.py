"""The curated vibe taxonomy and its display mapping.

Why curated: free-text interests would add a moderation surface, a spam vector, and
storage cost on the cheapest tier. Sixteen interests, five intents, and five moods
are enough to start better conversations, and every label is known at deploy time.
"""

from __future__ import annotations

from app.models.enums import (
    SAFE_LANE_GENDERS,
    InterestSlug,
    MatchGender,
    VibeIntent,
    VibeMood,
)
from app.schemas import (
    VibeCatalog,
    VibeInterestOption,
    VibeOption,
    VibeView,
)
from app.services.preference_service import PreferenceService
from app.services.stamp_taxonomy import STAMP_LABELS

INTEREST_LABELS: dict[str, str] = {
    InterestSlug.MUSIC.value: "Music",
    InterestSlug.FILMS.value: "Films & TV",
    InterestSlug.GAMES.value: "Games",
    InterestSlug.BOOKS.value: "Books",
    InterestSlug.ART.value: "Art & design",
    InterestSlug.FOOD.value: "Food & cooking",
    InterestSlug.TRAVEL.value: "Travel",
    InterestSlug.FITNESS.value: "Fitness",
    InterestSlug.NATURE.value: "Nature",
    InterestSlug.TECH.value: "Tech",
    InterestSlug.COMEDY.value: "Comedy",
    InterestSlug.ANIMALS.value: "Animals",
    InterestSlug.ASTROLOGY.value: "Astrology",
    InterestSlug.LANGUAGES.value: "Languages",
    InterestSlug.NIGHTLIFE.value: "Night life",
    InterestSlug.DEEP_TALK.value: "Deep talk",
}

INTENT_LABELS: dict[str, str] = {
    VibeIntent.CHAT.value: "just chatting",
    VibeIntent.FRIENDS.value: "making friends",
    VibeIntent.DEEP.value: "deep talks",
    VibeIntent.FLIRTING.value: "flirting",
    VibeIntent.COMPANY.value: "company tonight",
}

MOOD_LABELS: dict[str, str] = {
    VibeMood.COZY.value: "cozy",
    VibeMood.CURIOUS.value: "curious",
    VibeMood.PLAYFUL.value: "playful",
    VibeMood.LOWKEY.value: "low-key",
    VibeMood.BOLD.value: "bold",
}


class VibeService:
    """Read-only taxonomy helpers shared by onboarding, /me, and match payloads."""

    def catalog(self) -> VibeCatalog:
        """Order matters: the client renders chips in this order."""
        preferences = PreferenceService()
        return VibeCatalog(
            interests=[
                VibeInterestOption(slug=InterestSlug(slug), label=label)
                for slug, label in INTEREST_LABELS.items()
            ],
            intents=[
                VibeOption(value=value, label=label)
                for value, label in INTENT_LABELS.items()
            ],
            moods=[
                VibeOption(value=value, label=label)
                for value, label in MOOD_LABELS.items()
            ],
            stamps=[
                VibeOption(value=value, label=label)
                for value, label in STAMP_LABELS.items()
            ],
            genders=preferences.catalog_genders(),
            looking_for=preferences.catalog_looking_for(),
            safe_lane_genders=[
                gender for gender in MatchGender if gender in SAFE_LANE_GENDERS
            ],
        )

    def view(
        self,
        *,
        intent: str | None,
        mood: str | None,
        interests: list[str],
    ) -> VibeView:
        """Map stored slugs to labels, preserving the order the person chose."""
        return VibeView(
            interests=[
                INTEREST_LABELS[slug] for slug in interests if slug in INTEREST_LABELS
            ],
            intent=INTENT_LABELS.get(intent or "") or None,
            mood=MOOD_LABELS.get(mood or "") or None,
        )
