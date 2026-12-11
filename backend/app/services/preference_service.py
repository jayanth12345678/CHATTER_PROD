"""Private match preferences and the mutual-consent filter.

Why this lives in one small service: gender preference is the most safety-sensitive
input in the product. The rules are easier to audit when they are pure functions:
nobody is matched unless *both* sides' filters accept the other. A fallback only
expands the side that opted into it; it never overrides the other person's choice.

Storage is intentionally boring: one optional gender string, one canonical CSV of
looking-for values, and two booleans on the session row. No profile is created and
gender never reaches a partner payload.
"""

from __future__ import annotations

from app.models.enums import MatchGender
from app.models.sessions import AnonymousSession
from app.schemas import MatchPreferencesView, VibeOption

GENDER_LABELS: dict[str, str] = {
    MatchGender.WOMAN.value: "Woman",
    MatchGender.MAN.value: "Man",
    MatchGender.NONBINARY.value: "Non-binary",
}

LOOKING_FOR_LABELS: dict[str, str] = {
    MatchGender.WOMAN.value: "Women",
    MatchGender.MAN.value: "Men",
    MatchGender.NONBINARY.value: "Non-binary people",
}


class PreferenceService:
    """Pure preference parsing, display, and matching rules."""

    def catalog_genders(self) -> list[VibeOption]:
        return [
            VibeOption(value=value, label=label)
            for value, label in GENDER_LABELS.items()
        ]

    def catalog_looking_for(self) -> list[VibeOption]:
        return [
            VibeOption(value=value, label=label)
            for value, label in LOOKING_FOR_LABELS.items()
        ]

    def parse_looking_for(self, raw: str | None) -> list[MatchGender]:
        """Unknown or duplicated values are dropped; empty means everyone."""
        if not raw:
            return []
        seen: set[MatchGender] = set()
        values: list[MatchGender] = []
        for part in raw.split(","):
            try:
                value = MatchGender(part.strip())
            except ValueError:
                continue
            if value in seen:
                continue
            seen.add(value)
            values.append(value)
        return values

    def serialize_looking_for(self, values: list[MatchGender]) -> str | None:
        """Canonical order keeps equality checks stable across instances."""
        unique = {value for value in values if value in MatchGender}
        if not unique:
            return None
        ordered = [gender.value for gender in MatchGender if gender in unique]
        return ",".join(ordered)

    def view(self, session: AnonymousSession) -> MatchPreferencesView:
        try:
            gender = MatchGender(session.gender) if session.gender else None
        except ValueError:
            gender = None
        return MatchPreferencesView(
            gender=gender,
            looking_for=self.parse_looking_for(session.looking_for),
            open_to_fallback=bool(session.open_to_fallback),
            safe_lane=bool(session.safe_lane),
        )

    def fallback_active(
        self,
        *,
        open_to_fallback: bool,
        waited_ms: float,
        threshold_seconds: int,
    ) -> bool:
        if not open_to_fallback:
            return False
        return waited_ms >= max(0, threshold_seconds) * 1000

    def queue_score(
        self,
        *,
        now_ms: int,
        safe_lane: bool,
        priority_seconds: int,
    ) -> int:
        """A Safe Lane waiter enters ahead of an otherwise equal wait."""
        if not safe_lane:
            return now_ms
        return now_ms - max(0, priority_seconds) * 1000

    def mutual_match(
        self,
        *,
        viewer_gender: MatchGender | str | None,
        viewer_looking_for: list[MatchGender],
        viewer_fallback_active: bool,
        partner_gender: MatchGender | str | None,
        partner_looking_for: list[MatchGender],
        partner_fallback_active: bool,
    ) -> bool:
        """Both filters must accept. Fallback is never applied to the other side."""
        return self._accepts(
            viewer_looking_for, partner_gender, viewer_fallback_active
        ) and self._accepts(partner_looking_for, viewer_gender, partner_fallback_active)

    @staticmethod
    def _accepts(
        looking_for: list[MatchGender],
        partner_gender: MatchGender | str | None,
        fallback_active: bool,
    ) -> bool:
        if not looking_for:
            return True
        if partner_gender is None:
            return fallback_active
        try:
            value = MatchGender(partner_gender)
        except ValueError:
            return fallback_active
        return value in looking_for or fallback_active
