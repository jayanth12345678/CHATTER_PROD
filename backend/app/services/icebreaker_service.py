"""Curated conversation prompts served to the chat composer.

Why a curated deck instead of generated prompts: it costs nothing to run, needs no
third-party model, cannot produce unsafe content, and can be shipped today. The
deck rotates once per session per day so it feels fresh without needing a database.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from app.core.security import now_utc
from app.schemas import IcebreakerDeck, IcebreakerPrompt, IcebreakerTone

DEFAULT_LIMIT = 8
MAX_LIMIT = 12


@dataclass(frozen=True)
class _Prompt:
    id: str
    text: str


_DECKS: dict[str, tuple[_Prompt, ...]] = {
    "cozy": (
        _Prompt("cozy-01", "What's a small thing that made you feel at home this week?"),
        _Prompt("cozy-02", "What's the last thing you did just for yourself?"),
        _Prompt("cozy-03", "What's a comfort show or song you never get tired of?"),
        _Prompt("cozy-04", "What's a tiny ritual you have before bed?"),
        _Prompt("cozy-05", "What's the best cup of coffee or tea you've had lately?"),
        _Prompt("cozy-06", "If today had a weather forecast, what would it be?"),
        _Prompt("cozy-07", "What's something you're quietly proud of?"),
        _Prompt("cozy-08", "Who's someone who made you laugh recently?"),
        _Prompt("cozy-09", "What's a place you go when you need to reset?"),
        _Prompt("cozy-10", "What's a smell that instantly takes you somewhere?"),
        _Prompt("cozy-11", "What's the nicest thing someone said to you this month?"),
        _Prompt("cozy-12", "What's something you'd like more of this week?"),
    ),
    "playful": (
        _Prompt("playful-01", "What's your most useless talent?"),
        _Prompt("playful-02", "What's the weirdest food combination you'd defend?"),
        _Prompt("playful-03", "If your life had a theme song, what plays when you walk in?"),
        _Prompt("playful-04", "What's the worst haircut you've ever had?"),
        _Prompt("playful-05", "What's a completely irrational hill you'd die on?"),
        _Prompt("playful-06", "If you could rename yourself, what name would you pick?"),
        _Prompt("playful-07", "What's the most chaotic thing in your camera roll?"),
        _Prompt("playful-08", "What's your go-to karaoke song, no shame?"),
        _Prompt("playful-09", "What's the dumbest argument you've ever won?"),
        _Prompt("playful-10", "What trend do you secretly miss?"),
        _Prompt("playful-11", "What's the best worst idea you've ever had?"),
        _Prompt("playful-12", "What would your pet say if it could talk for one minute?"),
    ),
    "deep": (
        _Prompt("deep-01", "What's something you've changed your mind about recently?"),
        _Prompt("deep-02", "What do you wish people understood about you faster?"),
        _Prompt("deep-03", "What's a lesson you learned the hard way?"),
        _Prompt("deep-04", "What does a good life look like to you right now?"),
        _Prompt("deep-05", "When do you feel most like yourself?"),
        _Prompt("deep-06", "What's something you're still figuring out?"),
        _Prompt("deep-07", "What's a fear you're working on?"),
        _Prompt("deep-08", "What's a kindness you've never forgotten?"),
        _Prompt("deep-09", "What's a question you wish people asked you?"),
        _Prompt("deep-10", "What's something you used to believe about love?"),
        _Prompt("deep-11", "What's a part of your past you've made peace with?"),
        _Prompt("deep-12", "What would you tell yourself five years ago?"),
    ),
}


class IcebreakerService:
    """Selects a stable daily deck from the curated library.

    The order is deterministic for a session, tone and day. That means a user can
    close and reopen the sheet without seeing a different list, but still gets a
    fresh order tomorrow. No prompt is sent automatically: the client fills the
    composer so the sender stays in control.
    """

    def deck(
        self,
        session_id: UUID,
        tone: IcebreakerTone,
        limit: int = DEFAULT_LIMIT,
        *,
        today: date | None = None,
    ) -> IcebreakerDeck:
        bounded = max(1, min(limit, MAX_LIMIT))
        day = (today or now_utc().date()).isoformat()

        def rank(prompt: _Prompt) -> bytes:
            material = f"{session_id}:{tone}:{day}:{prompt.id}".encode()
            return hashlib.sha256(material).digest()

        ordered = sorted(_DECKS[tone], key=rank)[:bounded]
        return IcebreakerDeck(
            tone=tone,
            prompts=[
                IcebreakerPrompt(id=prompt.id, tone=tone, text=prompt.text)
                for prompt in ordered
            ],
            server_time=now_utc(),
        )
