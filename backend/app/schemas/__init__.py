"""Pydantic contracts for legal pages, sessions, presence, and WebSocket frames."""

from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.security import validate_display_name
from app.models.enums import (
    SAFE_LANE_GENDERS,
    GameStatus,
    GameType,
    InterestSlug,
    MatchGender,
    ReportCategory,
    ReportStatus,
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
    # Optional when Turnstile is disabled; required and verified server-side when
    # enabled. Never logged.
    turnstile_token: str | None = Field(default=None, max_length=2048)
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


class ConnectionReportRequest(BaseModel):
    """A report from the lobby shelf, where there may not be an open room."""

    category: ReportCategory
    note: str | None = Field(default=None, max_length=500)
    block: bool = False


class ConnectionReportView(BaseModel):
    state: Literal["reported", "blocked"]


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


class FeatureFlags(BaseModel):
    chat: bool
    matching: bool
    connections: bool
    games: bool


class PublicConfig(BaseModel):
    """Runtime switches the SPA needs before it renders an action.

    The server still enforces every flag; this is only so the UI does not offer a
    button that is guaranteed to fail.
    """

    features: FeatureFlags
    turnstile_required: bool
    turnstile_site_key: str | None = None
    legal_version: str
    server_time: datetime


class PublicStatus(BaseModel):
    status: Literal["ok", "degraded"]
    service: str
    version: str
    started_at: datetime
    uptime_seconds: int
    server_time: datetime
    features: FeatureFlags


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


TodTone = Literal["cozy", "playful", "bold"]
TodFormat = Literal["custom", "curated"]
TodMode = Literal["truth", "dare"]
TodPhase = Literal["mode_vote", "choosing", "giving", "answering", "complete"]
TodHistoryStatus = Literal["answered", "passed", "timeout"]
TodModeReason = Literal["agreed", "first_vote", "only_vote", "default"]


class TodOption(BaseModel):
    """One card on the table. Only the giver sees the text before choosing."""

    id: str = Field(min_length=1, max_length=80)
    mode: TodMode
    text: str = Field(min_length=1, max_length=300)


class TodPrompt(BaseModel):
    id: str = Field(min_length=1, max_length=80)
    mode: TodMode
    text: str = Field(min_length=1, max_length=300)
    source: Literal["deck", "custom"]


class TodVote(BaseModel):
    session_id: UUID
    format: TodFormat


class TodHistory(BaseModel):
    round: int = Field(ge=1, le=12)
    mode: TodMode | None
    prompt_text: str | None = Field(default=None, max_length=300)
    prompt_source: Literal["deck", "custom"] | None = None
    answer_text: str | None = Field(default=None, max_length=800)
    status: TodHistoryStatus
    giver_session_id: UUID | None
    taker_session_id: UUID | None


class TruthOrDareView(BaseModel):
    """The authoritative game. Clients render it; they never advance it."""

    tone: TodTone
    round: int = Field(ge=1, le=12)
    max_rounds: int = Field(ge=1, le=12)
    phase: TodPhase
    format: TodFormat | None
    votes: list[TodVote]
    mode_reason: TodModeReason | None
    giver_session_id: UUID | None
    taker_session_id: UUID | None
    round_mode: TodMode | None
    options: list[TodOption]
    prompt: TodPrompt | None
    history: list[TodHistory]
    completed_rounds: int = Field(ge=0, le=12)
    passes: int = Field(ge=0, le=12)


RgfChoice = Literal["red", "green"]
RgfPhase = Literal["voting", "complete"]
RgfResult = Literal["matched", "different", "missed"]


class RedGreenFlagStatement(BaseModel):
    """The single curated statement both people are looking at right now."""

    id: str = Field(min_length=1, max_length=40)
    text: str = Field(min_length=1, max_length=120)


class RedGreenFlagView(BaseModel):
    """The authoritative flag game. Private choices are never in this shape."""

    round: int = Field(ge=1, le=7)
    max_rounds: int = Field(ge=1, le=7)
    phase: RgfPhase
    statement: RedGreenFlagStatement | None
    answered_session_ids: list[UUID]
    counted_rounds: int = Field(ge=0, le=7)
    matched_rounds: int = Field(ge=0, le=7)
    match_percentage: int | None = Field(default=None, ge=0, le=100)
    results: list[RgfResult]


TwoLiesPhase = Literal["writing", "guessing", "reveal", "complete"]
TwoLiesRoundStatus = Literal["scored", "missed"]


class TwoLiesTopic(BaseModel):
    """The curated round topic both people write about."""

    id: str = Field(min_length=1, max_length=20)
    text: str = Field(min_length=1, max_length=120)


class TwoLiesStatement(BaseModel):
    """One shuffled statement. The id carries no truth-position information."""

    id: str = Field(min_length=2, max_length=2)
    text: str = Field(min_length=2, max_length=90)


class TwoLiesSet(BaseModel):
    """One person's three statements. truth_id is null until the reveal."""

    author_session_id: UUID
    statements: list[TwoLiesStatement] = Field(min_length=3, max_length=3)
    truth_id: str | None = Field(default=None, min_length=2, max_length=2)


class TwoLiesGuess(BaseModel):
    session_id: UUID
    statement_id: str = Field(min_length=2, max_length=2)
    correct: bool


class TwoLiesRound(BaseModel):
    round: int = Field(ge=1, le=7)
    host_correct: bool
    guest_correct: bool
    status: TwoLiesRoundStatus


class TwoLiesView(BaseModel):
    """The shared view never carries statement text before both sets are in."""

    round: int = Field(ge=1, le=7)
    max_rounds: int = Field(ge=1, le=7)
    phase: TwoLiesPhase
    topic: TwoLiesTopic | None
    submitted_session_ids: list[UUID]
    sets: list[TwoLiesSet]
    guessed_session_ids: list[UUID]
    guesses: list[TwoLiesGuess]
    host_score: int = Field(ge=0, le=7)
    guest_score: int = Field(ge=0, le=7)
    history: list[TwoLiesRound]


NhieTone = Literal["cozy", "playful", "bold"]
NhieAnswer = Literal["have", "never"]
NhiePhase = Literal["answering", "reveal", "complete"]
NhieResult = Literal["both_have", "one_has", "both_never", "missed"]


class NeverHaveIEverPrompt(BaseModel):
    """The one curated prompt both people are looking at right now."""

    id: str = Field(min_length=1, max_length=40)
    tone: NhieTone
    text: str = Field(min_length=1, max_length=120)


class NeverHaveIEverAnswer(BaseModel):
    """One person's reveal-time answer. Never serialized while answering."""

    session_id: UUID
    answer: NhieAnswer


class NeverHaveIEverRound(BaseModel):
    """One closed round. The result is neutral and carries no answer detail."""

    round: int = Field(ge=1, le=10)
    result: NhieResult


class NeverHaveIEverView(BaseModel):
    """The authoritative game. Answers only exist once both are locked in."""

    tone: NhieTone
    round: int = Field(ge=1, le=10)
    max_rounds: int = Field(ge=1, le=10)
    phase: NhiePhase
    prompt: NeverHaveIEverPrompt | None
    answered_session_ids: list[UUID]
    answers: list[NeverHaveIEverAnswer]
    result: NhieResult | None
    both_have_rounds: int = Field(ge=0, le=10)
    one_has_rounds: int = Field(ge=0, le=10)
    both_never_rounds: int = Field(ge=0, le=10)
    missed_rounds: int = Field(ge=0, le=10)
    history: list[NeverHaveIEverRound]


class DoodleStrokeView(BaseModel):
    """One committed stroke. Points are normalised to a 1000×1000 paper."""

    id: int = Field(ge=0)
    color: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    width: int = Field(ge=1, le=40)
    tool: Literal["pen", "eraser"]
    points: list[tuple[int, int]]


class DoodleGuessView(BaseModel):
    """One guess in the round feed. A correct guess closes the round."""

    session_id: UUID
    text: str = Field(min_length=1, max_length=40)
    correct: bool


class DoodleRoundView(BaseModel):
    """A neutral closed round. The word and the drawing do not survive here."""

    round: int = Field(ge=1, le=20)
    result: Literal["guessed", "missed"]
    artist_session_id: UUID
    guessed_by_session_id: UUID | None
    points: int = Field(ge=0, le=150)
    guesses: int = Field(ge=0, le=40)
    seconds: int = Field(ge=0, le=120)


class GuessTheDrawingView(BaseModel):
    """The authoritative round. `word` is only set for the artist or the reveal."""

    round: int = Field(ge=1, le=20)
    max_rounds: int = Field(ge=2, le=6)
    phase: Literal["drawing", "reveal", "complete"]
    artist_session_id: UUID
    guesser_session_id: UUID
    category: str | None = Field(default=None, max_length=24)
    word: str | None = Field(default=None, max_length=40)
    word_length: int = Field(ge=0, le=40)
    hint: str = Field(default="", max_length=120)
    strokes: list[DoodleStrokeView]
    guesses: list[DoodleGuessView]
    host_score: int = Field(ge=0)
    guest_score: int = Field(ge=0)
    reveal_reason: Literal["guessed", "missed", "skipped"] | None
    guessed_by_session_id: UUID | None
    round_points: int = Field(ge=0, le=150)
    history: list[DoodleRoundView]


UnoColor = Literal["red", "yellow", "green", "blue"]
UnoMode = Literal["basic", "stacking"]
UnoPhase = Literal["mode_vote", "playing", "complete"]
UnoKind = Literal[
    "number",
    "skip",
    "reverse",
    "draw_two",
    "wild",
    "wild_draw_four",
]
UnoEndReason = Literal["won", "timeout"]


class UnoCardView(BaseModel):
    """One card. Wild cards carry no colour until their owner chooses one."""

    id: str = Field(min_length=1, max_length=24)
    color: UnoColor | None
    kind: UnoKind
    value: int | None = Field(default=None, ge=0, le=9)


class UnoVoteView(BaseModel):
    session_id: UUID
    mode: UnoMode


class UnoHistoryView(BaseModel):
    """A short public log. It never includes the partner's unplayed cards."""

    by: UUID
    kind: Literal["play", "draw", "draw_pass", "take_draw", "pass", "timeout"]
    card: UnoCardView | None = None
    color: UnoColor | None = None
    pending_draw: int = Field(ge=0)


class UnoView(BaseModel):
    """The authoritative table. `hand` is always the viewer's own cards."""

    mode: UnoMode | None
    phase: UnoPhase
    votes: list[UnoVoteView]
    mode_reason: Literal["agreed", "first_vote", "only_vote", "default"] | None
    hand: list[UnoCardView]
    hand_count: int = Field(ge=0, le=108)
    opponent_hand_count: int = Field(ge=0, le=108)
    top_card: UnoCardView | None
    active_color: UnoColor | None
    draw_pile_count: int = Field(ge=0, le=108)
    discard_count: int = Field(ge=0, le=108)
    turn_session_id: UUID | None
    pending_draw: int = Field(ge=0, le=108)
    pending_kind: Literal["draw_two", "wild_draw_four"] | None
    drawn_card_id: str | None = Field(default=None, max_length=24)
    can_draw: bool
    can_pass: bool
    playable_card_ids: list[str]
    winner_session_id: UUID | None
    end_reason: UnoEndReason | None
    cards_left: dict[str, int]
    history: list[UnoHistoryView]


DoodleCoordinate = Annotated[int, Field(ge=0, le=1000)]
DoodlePoint = tuple[DoodleCoordinate, DoodleCoordinate]


class GameDoodleRoundPayload(BaseModel):
    """A doodle action carries its round so a stale tap cannot hit the next one."""

    game_id: UUID
    round: int = Field(strict=True, ge=1, le=20)


class GameDoodleLivePayload(GameDoodleRoundPayload):
    """A transient chunk of the stroke currently under the artist's pointer."""

    stroke_id: int = Field(strict=True, ge=0, le=5000)
    seq: int = Field(strict=True, ge=0, le=100000)
    color: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    width: int = Field(strict=True, ge=1, le=40)
    tool: Literal["pen", "eraser"]
    points: list[DoodlePoint] = Field(min_length=1, max_length=120)


class GameDoodleStrokePayload(GameDoodleRoundPayload):
    """One completed stroke. It is stored and replayed after a reconnect."""

    stroke_id: int = Field(strict=True, ge=0, le=5000)
    color: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    width: int = Field(strict=True, ge=1, le=40)
    tool: Literal["pen", "eraser"]
    points: list[DoodlePoint] = Field(min_length=1, max_length=600)


class GameDoodleGuessPayload(GameDoodleRoundPayload):
    """One guess at the artist's secret word."""

    text: str = Field(min_length=2, max_length=40)


class GameInvitePayload(BaseModel):
    game: GameType = GameType.CONNECT4
    tone: TodTone | None = None

    @model_validator(mode="after")
    def _tone_is_for_toned_games(self) -> "GameInvitePayload":
        toned = (GameType.TRUTH_OR_DARE, GameType.NEVER_HAVE_I_EVER)
        if self.game in toned and self.tone is None:
            raise ValueError("That game needs a tone.")
        if self.game not in toned and self.tone is not None:
            raise ValueError("A tone is only used by toned games.")
        return self


class GameIdPayload(BaseModel):
    game_id: UUID


class GameMovePayload(BaseModel):
    """A column is the only Connect 4 move a client can make. It never sends a board."""

    game_id: UUID
    column: int = Field(strict=True, ge=0, le=6)


class GameCellPayload(BaseModel):
    """A square is the only Tic Tac Toe move a client can make."""

    game_id: UUID
    cell: int = Field(strict=True, ge=0, le=8)


class GameDrawPayload(BaseModel):
    game_id: UUID
    mode: TodMode


class GameVotePayload(BaseModel):
    game_id: UUID
    format: TodFormat


class GameFlagPayload(BaseModel):
    """One private red/green choice for the current statement."""

    game_id: UUID
    choice: RgfChoice


class GameWritePayload(BaseModel):
    """Exactly three statements: the writer's truth first, then two lies."""

    game_id: UUID
    statements: list[Annotated[str, Field(max_length=200)]] = Field(
        min_length=3, max_length=3
    )


class GameGuessPayload(BaseModel):
    """One guess at which shuffled statement is the partner's truth."""

    game_id: UUID
    statement_id: str = Field(pattern=r"^s[1-3]$")


class GameUnoModePayload(BaseModel):
    """One final classic/stacking vote."""

    game_id: UUID
    mode: UnoMode


class GameUnoPlayPayload(BaseModel):
    """One card id from the caller's own hand, plus a colour for a wild."""

    game_id: UUID
    card_id: str = Field(min_length=1, max_length=24)
    color: UnoColor | None = None


class GameNhieAnswerPayload(BaseModel):
    """One private Never Have I Ever answer for the open prompt."""

    game_id: UUID
    answer: NhieAnswer


class GameChoosePayload(BaseModel):
    """A dealt card id or a short custom prompt, never both."""

    game_id: UUID
    prompt_id: str | None = Field(default=None, min_length=1, max_length=80)
    custom_text: str | None = Field(default=None, min_length=1, max_length=300)

    @model_validator(mode="after")
    def _exactly_one_prompt(self) -> "GameChoosePayload":
        if (self.prompt_id is None) == (self.custom_text is None):
            raise ValueError("Choose a card or write a prompt.")
        return self


class GameAnswerPayload(BaseModel):
    """The taker's in-panel answer. It never becomes a chat message."""

    game_id: UUID
    text: str = Field(min_length=1, max_length=800)


class GameView(BaseModel):
    """Authoritative game state. Connect 4 and Tic Tac Toe use `board`; Truth or
    Dare uses `truth_or_dare`; Red Flag / Green Flag uses `red_green_flag`; One
    Truth, Two Lies uses `two_lies`; Never Have I Ever uses `never_have_i_ever`;
    Guess the Drawing uses `guess_the_drawing`; UNO uses `uno`."""

    game_id: UUID
    game: GameType
    status: GameStatus
    board: list[int]
    moves: int
    host_session_id: UUID
    guest_session_id: UUID
    turn_session_id: UUID | None
    winner_session_id: UUID | None
    turn_deadline_at: datetime | None
    started_at: datetime | None
    ended_at: datetime | None
    truth_or_dare: TruthOrDareView | None = None
    red_green_flag: RedGreenFlagView | None = None
    two_lies: TwoLiesView | None = None
    never_have_i_ever: NeverHaveIEverView | None = None
    guess_the_drawing: GuessTheDrawingView | None = None
    uno: UnoView | None = None


class ModerationReportView(BaseModel):
    """A safety queue item. Names are snapshots; ids remain for enforcement."""

    id: UUID
    created_at: datetime
    status: ReportStatus
    category: str
    note: str | None
    blocked_partner: bool
    match_id: UUID | None
    reporter_session_id: UUID | None
    reported_session_id: UUID | None
    reporter_name: str | None
    reported_name: str | None
    evidence: dict[str, Any] | None


class ModerationQueueView(BaseModel):
    reports: list[ModerationReportView]
    open_count: int
    server_time: datetime


class ModerationResolveRequest(BaseModel):
    action: Literal["reviewed", "dismissed"]
    note: str | None = Field(default=None, max_length=1000)
    ban: bool = False


class ModerationActionView(BaseModel):
    id: UUID
    created_at: datetime
    actor: str
    action: str
    report_id: UUID | None
    subject_session_id: UUID | None
    note: str | None


class ModerationResolvedView(BaseModel):
    report_id: UUID
    status: ReportStatus
    banned_session_id: UUID | None
    action: ModerationActionView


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
    "game.invite": GameInvitePayload,
    "game.accept": GameIdPayload,
    "game.decline": GameIdPayload,
    "game.move": GameMovePayload,
    "game.cell": GameCellPayload,
    "game.vote": GameVotePayload,
    "game.flag": GameFlagPayload,
    "game.write": GameWritePayload,
    "game.guess": GameGuessPayload,
    "game.uno.mode": GameUnoModePayload,
    "game.uno.play": GameUnoPlayPayload,
    "game.uno.draw": GameIdPayload,
    "game.uno.pass": GameIdPayload,
    "game.nhie.answer": GameNhieAnswerPayload,
    "game.nhie.next": GameIdPayload,
    "game.resolve": GameIdPayload,
    "game.draw": GameDrawPayload,
    "game.choose": GameChoosePayload,
    "game.answer": GameAnswerPayload,
    "game.pass": GameIdPayload,
    "game.nudge": GameIdPayload,
    "game.doodle.live": GameDoodleLivePayload,
    "game.doodle.stroke": GameDoodleStrokePayload,
    "game.doodle.undo": GameDoodleRoundPayload,
    "game.doodle.clear": GameDoodleRoundPayload,
    "game.doodle.guess": GameDoodleGuessPayload,
    "game.doodle.skip": GameDoodleRoundPayload,
    "game.doodle.next": GameDoodleRoundPayload,
    "game.doodle.peek": GameDoodleRoundPayload,
    "game.leave": GameIdPayload,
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
        "game.invite",
        "game.accept",
        "game.decline",
        "game.move",
        "game.cell",
        "game.vote",
        "game.flag",
        "game.write",
        "game.guess",
        "game.uno.mode",
        "game.uno.play",
        "game.uno.draw",
        "game.uno.pass",
        "game.nhie.answer",
        "game.nhie.next",
        "game.resolve",
        "game.draw",
        "game.choose",
        "game.answer",
        "game.pass",
        "game.nudge",
        "game.doodle.stroke",
        "game.doodle.undo",
        "game.doodle.clear",
        "game.doodle.guess",
        "game.doodle.skip",
        "game.doodle.next",
        "game.doodle.peek",
        "game.leave",
    }
)
