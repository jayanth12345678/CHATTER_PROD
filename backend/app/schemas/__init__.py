"""Pydantic contracts for legal pages, sessions, presence, and WebSocket frames."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.security import validate_display_name
from app.models.enums import ReportCategory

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

    @field_validator("display_name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        return validate_display_name(value)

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


class PartnerView(BaseModel):
    display_name: str
    online: bool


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


class SessionMe(BaseModel):
    session: SessionView
    active_match: ActiveMatchView | None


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
}

ACKED_EVENTS = frozenset(
    {
        "queue.join",
        "queue.leave",
        "chat.message",
        "chat.end",
        "chat.report",
        "chat.block",
    }
)
