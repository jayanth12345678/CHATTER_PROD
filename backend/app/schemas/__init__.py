"""Pydantic contracts for legal pages, sessions, presence, and WebSocket frames."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.security import validate_display_name
from app.models.enums import (
    SAFE_LANE_GENDERS,
    InterestSlug,
    MatchGender,
    ReportCategory,
    VibeIntent,
    VibeMood,
    VibeStamp,
    VibeVerdict,
)

IcebreakerTone = Literal["cozy", "playful", "deep"]


class LegalHighlight(BaseModel):
    icon: str = Field(min_length=1, max_length=32)
    title: str = Field(min_length=1, max_length=80)
    body: str = Field(min_length=1, max_length=300)


class LegalSection(BaseModel):
    heading: str = Field(min_length=1, max_length=160)
    paragraphs: list[str] = Field(default_factory=list)
    bullets: list[str] = Field(default_factory=list)


class LegalDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    slug: str
    title: str
    summary: str
    version: str
    requires_consent: bool
    effective_at: datetime
    published_at: datetime
    highlights: list[LegalHighlight]
    sections: list[LegalSection]


class LegalBundle(BaseModel):
    documents: list[LegalDocumentOut]
    required: list[str]
    server_time: datetime


class LegalPublishInput(BaseModel):
    slug: str = Field(pattern=r"^[a-z][a-z0-9_-]{1,39}$")
    title: str = Field(min_length=1, max_length=120)
    summary: str = Field(min_length=1, max_length=1000)
    version: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,19}$")
    requires_consent: bool = True
    effective_at: datetime
    highlights: list[LegalHighlight]
    sections: list[LegalSection]


class Acceptance(BaseModel):
    slug: str = Field(pattern=r"^[a-z][a-z0-9_-]{1,39}$")
    version: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,19}$")


class SessionCreateRequest(BaseModel):
    display_name: str = Field(min_length=2, max_length=24)
    age_confirmed: bool
    guidelines_accepted: bool
    accepted: list[Acceptance] = Field(min_length=1, max_length=12)
    interests: list[InterestSlug] = Field(default_factory=list, max_length=5)
    intent: VibeIntent | None = None
    mood: VibeMood | None = None
    gender: MatchGender | None = None
    looking_for: list[MatchGender] = Field(default_factory=list, max_length=3)
    open_to_fallback: bool = True
    safe_lane: bool = False

    @field_validator("display_name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        return validate_display_name(value)

    @field_validator("interests")
    @classmethod
    def _dedupe_interests(cls, value: list[InterestSlug]) -> list[InterestSlug]:
        unique: list[InterestSlug] = []
        for item in value:
            if item not in unique:
                unique.append(item)
        return unique

    @field_validator("looking_for")
    @classmethod
    def _dedupe_looking_for(cls, value: list[MatchGender]) -> list[MatchGender]:
        unique: list[MatchGender] = []
        for item in value:
            if item not in unique:
                unique.append(item)
        return unique

    @model_validator(mode="after")
    def _complete_vibe(self) -> "SessionCreateRequest":
        """Vibe is optional, but a half-filled vibe is never stored."""
        if not self.interests and self.intent is None and self.mood is None:
            return self
        if not 3 <= len(self.interests) <= 5:
            raise ValueError("Pick between 3 and 5 interests.")
        if self.intent is None or self.mood is None:
            raise ValueError("Choose what you are here for and a mood.")
        return self

    @model_validator(mode="after")
    def _safe_lane_needs_eligible_gender(self) -> "SessionCreateRequest":
        """Safe Lane is a safety tool for women and non-binary people.

        A man selecting it would invert the feature's purpose, so the server
        rejects it even if a client sends the flag directly.
        """
        if self.safe_lane and self.gender not in SAFE_LANE_GENDERS:
            raise ValueError("Safe Lane is available to women and non-binary people.")
        return self

    @field_validator("age_confirmed")
    @classmethod
    def _adult(cls, value: bool) -> bool:
        if not value:
            raise ValueError("You must confirm that you are 18 or older.")
        return value

    @field_validator("guidelines_accepted")
    @classmethod
    def _guidelines(cls, value: bool) -> bool:
        if not value:
            raise ValueError("You must accept the community guidelines.")
        return value


class SessionConsentRequest(BaseModel):
    accepted: list[Acceptance] = Field(min_length=1, max_length=12)


class SessionPatchRequest(BaseModel):
    display_name: str = Field(min_length=2, max_length=24)

    @field_validator("display_name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        return validate_display_name(value)


class SessionPreferencesRequest(BaseModel):
    """Full replacement of the private matching inputs.

    Deliberately not a partial patch: the client always sends the complete
    preference set, so there is no way to leave Safe Lane on while switching to
    an ineligible gender.
    """

    gender: MatchGender | None = None
    looking_for: list[MatchGender] = Field(default_factory=list, max_length=3)
    open_to_fallback: bool = True
    safe_lane: bool = False

    @field_validator("looking_for")
    @classmethod
    def _dedupe_looking_for(cls, value: list[MatchGender]) -> list[MatchGender]:
        unique: list[MatchGender] = []
        for item in value:
            if item not in unique:
                unique.append(item)
        return unique

    @model_validator(mode="after")
    def _safe_lane_needs_eligible_gender(self) -> "SessionPreferencesRequest":
        if self.safe_lane and self.gender not in SAFE_LANE_GENDERS:
            raise ValueError("Safe Lane is available to women and non-binary people.")
        return self


class VibeInterestOption(BaseModel):
    slug: InterestSlug
    label: str


class VibeOption(BaseModel):
    value: str
    label: str


class VibeCatalog(BaseModel):
    interests: list[VibeInterestOption]
    intents: list[VibeOption]
    moods: list[VibeOption]
    stamps: list[VibeOption]
    genders: list[VibeOption]
    looking_for: list[VibeOption]
    # Server-owned eligibility rule so the client never invents its own.
    safe_lane_genders: list[MatchGender]


class MatchPreferencesView(BaseModel):
    """The session's own private preferences. Never used as a partner payload."""

    gender: MatchGender | None = None
    looking_for: list[MatchGender] = Field(default_factory=list)
    open_to_fallback: bool = True
    safe_lane: bool = False


class VibeView(BaseModel):
    """Display-ready vibe. Labels only, so no free text ever reaches the wire."""

    interests: list[str] = Field(default_factory=list)
    intent: str | None = None
    mood: str | None = None


class StampView(BaseModel):
    """One aggregated positive stamp. Only the recipient ever sees their own."""

    tag: VibeStamp
    label: str
    count: int


class SparkView(BaseModel):
    """A mutual yes, reduced to what the recipient needs to see."""

    match_id: UUID
    partner_name: str
    created_at: datetime
    expires_at: datetime
    # The Spark is the offer. "connecting" here would reveal the other person's
    # private answer, so a one-sided keep is always reported as "keeping" only
    # to the person who kept it.
    connection_state: Literal["open", "keeping", "connected"] = "open"
    connection_id: UUID | None = None


class ConnectionView(BaseModel):
    """One saved connection as its own participant sees it."""

    id: UUID
    partner_name: str
    created_at: datetime
    streak_days: int
    streak_today: bool
    online: bool


class ConnectionKeepRequest(BaseModel):
    """A Spark is identified by the match that produced it."""

    match_id: UUID


class ConnectionKeepView(BaseModel):
    state: Literal["open", "keeping", "connected"]
    connection_id: UUID | None = None
    message: str | None = None


class ConnectionRingView(BaseModel):
    match_id: UUID


class PartnerView(BaseModel):
    display_name: str
    online: bool
    vibe: VibeView = Field(default_factory=VibeView)


class ActiveMatchView(BaseModel):
    match_id: UUID
    started_at: datetime
    partner: PartnerView


class SessionView(BaseModel):
    display_name: str
    created_at: datetime
    expires_at: datetime
    consent_current: bool
    missing_consents: list[str]
    vibe: VibeView = Field(default_factory=VibeView)
    preferences: MatchPreferencesView = Field(default_factory=MatchPreferencesView)
    stamps: list[StampView] = Field(default_factory=list)
    stamp_count: int = 0


class SessionMe(BaseModel):
    session: SessionView
    active_match: ActiveMatchView | None
    spark: SparkView | None = None
    connections: list[ConnectionView] = Field(default_factory=list)


class PublicStats(BaseModel):
    online_count: int
    queued_count: int
    matches_today: int
    server_time: datetime


class IcebreakerPrompt(BaseModel):
    id: str
    tone: IcebreakerTone
    text: str


class IcebreakerDeck(BaseModel):
    tone: IcebreakerTone
    prompts: list[IcebreakerPrompt]
    server_time: datetime


class WsEnvelope(BaseModel):
    type: str = Field(min_length=1, max_length=40)
    seq: int = Field(ge=1, le=2**31 - 1)
    payload: dict[str, Any] = Field(default_factory=dict)


class HelloPayload(BaseModel):
    client_version: str = Field(default="1.0", max_length=16)


class EmptyPayload(BaseModel):
    pass


class MessagePayload(BaseModel):
    client_msg_id: UUID
    body: str = Field(min_length=1, max_length=2000)


class TypingPayload(BaseModel):
    is_typing: bool


class EndPayload(BaseModel):
    reason: Literal["leave", "skip"] = "leave"


class ReportPayload(BaseModel):
    category: ReportCategory
    note: str | None = Field(default=None, max_length=500)
    block: bool = False


class VibeRatePayload(BaseModel):
    """The only post-chat write a person can make about another person.

    Verdict is required so "not sure" is explicit rather than an empty submit.
    Tags are positive-only curated slugs; duplicates collapse instead of
    consuming the two-tag budget twice.
    """

    match_id: UUID
    verdict: VibeVerdict
    tags: list[VibeStamp] = Field(default_factory=list, max_length=2)

    @field_validator("tags")
    @classmethod
    def _dedupe_tags(cls, value: list[VibeStamp]) -> list[VibeStamp]:
        unique: list[VibeStamp] = []
        for item in value:
            if item not in unique:
                unique.append(item)
        return unique


class RatedView(BaseModel):
    """The writer's own confirmation. The partner never receives this shape."""

    match_id: UUID
    verdict: VibeVerdict
    tags: list[str]
    already_rated: bool


PAYLOAD_MODELS: dict[str, type[BaseModel]] = {
    "hello": HelloPayload,
    "ping": EmptyPayload,
    "queue.join": EmptyPayload,
    "queue.leave": EmptyPayload,
    "chat.message": MessagePayload,
    "chat.typing": TypingPayload,
    "chat.end": EndPayload,
    "chat.report": ReportPayload,
    "chat.block": EmptyPayload,
    "vibe.rate": VibeRatePayload,
}

ACKED_EVENTS = frozenset(
    {
        "queue.join",
        "queue.leave",
        "chat.message",
        "chat.end",
        "chat.report",
        "chat.block",
        "vibe.rate",
    }
)
