"""Pure Truth or Dare rules, deck and state transitions.

The server owns the whole round: a client can pick a dealt card or send a short
custom prompt, but it can never invent a card, skip the other person's turn, or
decide that a round is finished. Nothing in this module touches the database or
the network, so every transition can be tested without a running app.

A round looks like this:

    choosing -> picking -> answering -> (next round | complete)

The chooser picks truth or dare, the server deals three cards from the tone deck,
the chooser picks one (or writes a custom prompt), and the responder answers in
the real chat before tapping done or pass. Rounds alternate, so both people get
to ask and answer. Timers are enforced by the game service; `advance` is the one
function that closes a round, whether it was done, passed or timed out.
"""

from __future__ import annotations

import random
import re
import uuid
from dataclasses import dataclass
from typing import Any, Literal

Tone = Literal["cozy", "playful", "bold"]
Mode = Literal["truth", "dare"]
Phase = Literal["choosing", "picking", "answering", "complete"]
HistoryStatus = Literal["done", "passed", "timeout"]

TONES: tuple[Tone, ...] = ("cozy", "playful", "bold")
MODES: tuple[Mode, ...] = ("truth", "dare")
PHASES = frozenset({"choosing", "picking", "answering", "complete"})
HISTORY_STATUSES = frozenset({"done", "passed", "timeout"})
DEFAULT_ROUNDS = 6
MAX_ROUNDS = 12
OPTION_COUNT = 3
MAX_PROMPT_CHARS = 180
MAX_HISTORY = MAX_ROUNDS

_TONE_COPY: dict[Tone, str] = {
    "cozy": "Soft, warm, low pressure.",
    "playful": "Silly, curious, a little chaotic.",
    "bold": "Flirty, honest, a bit daring.",
}

_URL_RE = re.compile(r"(?:https?://|www\.)", re.IGNORECASE)
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_HANDLE_RE = re.compile(r"(?<![\w])@[A-Za-z0-9_]{2,}")
_PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{6,}\d)")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


@dataclass(frozen=True)
class Prompt:
    id: str
    mode: Mode
    tone: Tone
    text: str

    def as_option(self) -> dict[str, str]:
        return {"id": self.id, "mode": self.mode, "text": self.text}

    def as_prompt(self) -> dict[str, str]:
        return {
            "id": self.id,
            "mode": self.mode,
            "text": self.text,
            "source": "deck",
        }


def _p(
    tone: Tone,
    mode: Mode,
    number: int,
    text: str,
) -> Prompt:
    return Prompt(
        id=f"{tone}-{mode}-{number:02d}",
        mode=mode,
        tone=tone,
        text=text,
    )


# The deck is intentionally curated: no free-text tags, no photos, no links and
# nothing that requires leaving the chat. Dares are text-first so they still work
# on a phone at a bus stop. Bold is flirty, never explicit or coercive.
PROMPTS: tuple[Prompt, ...] = (
    _p("cozy", "truth", 1, "What is a small thing that instantly makes you trust someone?"),
    _p("cozy", "truth", 2, "What is the kindest thing a stranger has done for you?"),
    _p("cozy", "truth", 3, "What is a comfort habit you never want to lose?"),
    _p("cozy", "truth", 4, "When did you last feel truly proud of yourself?"),
    _p("cozy", "truth", 5, "What is something you miss about being a kid?"),
    _p("cozy", "truth", 6, "What is the best compliment you have ever received?"),
    _p("cozy", "truth", 7, "What is a quiet joy most people overlook?"),
    _p("cozy", "truth", 8, "What is one thing you would like more of in your life right now?"),
    _p("cozy", "dare", 1, "Send a two-line poem about the mood of this chat."),
    _p("cozy", "dare", 2, "Describe your perfect rainy afternoon in exactly five words."),
    _p("cozy", "dare", 3, "Give the other person a cozy nickname and explain it in one line."),
    _p("cozy", "dare", 4, "Send a compliment about something they said in this chat."),
    _p("cozy", "dare", 5, "Tell them the last thing that made you smile today."),
    _p("cozy", "dare", 6, "Write a one-sentence review of your day, like a bookstore blurb."),
    _p("cozy", "dare", 7, "Use three emoji to describe your week; let them guess the story."),
    _p("cozy", "dare", 8, "Recommend one small thing they should try this week."),
    _p("playful", "truth", 1, "What is your most irrational food opinion?"),
    _p("playful", "truth", 2, "What is the weirdest thing you believed as a child?"),
    _p("playful", "truth", 3, "What is the last thing you googled?"),
    _p("playful", "truth", 4, "What is your worst harmless habit?"),
    _p("playful", "truth", 5, "If your week had a theme song, what would it be?"),
    _p("playful", "truth", 6, "What is the most dramatic thing you have done over a snack?"),
    _p("playful", "truth", 7, "What is a talent you have that is completely useless?"),
    _p("playful", "truth", 8, "What is the pettiest reason you have ever disliked something?"),
    _p("playful", "dare", 1, "Tell a joke. If they do not laugh, you owe them a truth."),
    _p("playful", "dare", 2, "Describe your morning like a movie trailer."),
    _p("playful", "dare", 3, "Send a message as a nature documentary narrator observing the chat."),
    _p("playful", "dare", 4, "Give them a dramatic nickname and a one-line origin story."),
    _p("playful", "dare", 5, "Type your next message with your eyes closed, then explain it."),
    _p("playful", "dare", 6, "Rank three everyday foods and defend the top pick in one sentence."),
    _p("playful", "dare", 7, "Write a one-star review of your own day."),
    _p("playful", "dare", 8, "Invent a fake holiday and tell them how to celebrate it."),
    _p("bold", "truth", 1, "What is something you find attractive that has nothing to do with looks?"),
    _p("bold", "truth", 2, "What is the most impulsive thing you have done this year?"),
    _p("bold", "truth", 3, "What is a boundary you learned the hard way?"),
    _p("bold", "truth", 4, "What is something you want but have not admitted out loud?"),
    _p("bold", "truth", 5, "What is your type, in three words, and why?"),
    _p("bold", "truth", 6, "What is the boldest thing you have ever said to someone you liked?"),
    _p("bold", "truth", 7, "What is a risk you are glad you took?"),
    _p("bold", "truth", 8, "What does confidence look like to you?"),
    _p("bold", "dare", 1, "Send a flirty line and keep a completely straight face."),
    _p("bold", "dare", 2, "Describe your ideal first date in one sentence."),
    _p("bold", "dare", 3, "Give them an honest compliment about their energy."),
    _p("bold", "dare", 4, "Say one thing you would want to know about them by the end of this chat."),
    _p("bold", "dare", 5, "Write a two-line text you would send after a great date."),
    _p("bold", "dare", 6, "Admit one thing you are surprisingly competitive about."),
    _p("bold", "dare", 7, "Tell them a hot take you would defend in public."),
    _p("bold", "dare", 8, "Send the most dramatic good-morning text you can imagine."),
)

_PROMPTS_BY_ID = {prompt.id: prompt for prompt in PROMPTS}


def tone_copy(tone: Tone) -> str:
    return _TONE_COPY[tone]


def normalize_tone(value: object) -> Tone | None:
    if isinstance(value, str) and value in TONES:
        return value  # type: ignore[return-value]
    return None


def normalize_mode(value: object) -> Mode | None:
    if isinstance(value, str) and value in MODES:
        return value  # type: ignore[return-value]
    return None


def prompt_by_id(prompt_id: object) -> Prompt | None:
    if not isinstance(prompt_id, str):
        return None
    return _PROMPTS_BY_ID.get(prompt_id)


def validate_custom_prompt(raw: object, *, max_chars: int = MAX_PROMPT_CHARS) -> str:
    """Normalize a custom prompt or raise ValueError with user-facing copy.

    This is not a content filter. It removes the highest-risk contact/link
    patterns and control characters, then applies a short length cap. The chat
    already carries user text, so the goal is to keep the game from becoming an
    address/contact exchange prompt.
    """
    if not isinstance(raw, str):
        raise ValueError("Write a prompt first.")
    cleaned = " ".join(raw.split()).strip()
    if not cleaned:
        raise ValueError("Write a prompt first.")
    if len(cleaned) > max_chars:
        raise ValueError(f"Keep the prompt under {max_chars} characters.")
    if _CONTROL_RE.search(cleaned):
        raise ValueError("That prompt has characters we cannot use.")
    if (
        _URL_RE.search(cleaned)
        or _EMAIL_RE.search(cleaned)
        or _HANDLE_RE.search(cleaned)
        or _PHONE_RE.search(cleaned)
    ):
        raise ValueError("No links, handles, or contact details in a prompt.")
    return cleaned


def new_state(
    tone: Tone,
    chooser_session_id: uuid.UUID | str,
    responder_session_id: uuid.UUID | str,
    *,
    max_rounds: int = DEFAULT_ROUNDS,
) -> dict[str, Any]:
    rounds = max(1, min(int(max_rounds), MAX_ROUNDS))
    return {
        "tone": tone,
        "round": 1,
        "max_rounds": rounds,
        "phase": "choosing",
        "chooser_session_id": str(chooser_session_id),
        "responder_session_id": str(responder_session_id),
        "mode": None,
        "options": [],
        "prompt": None,
        "history": [],
        "completed_rounds": 0,
        "passes": 0,
        "seen_prompt_ids": [],
    }


def deal(
    state: dict[str, Any],
    mode: Mode,
    *,
    rng: random.Random | None = None,
) -> list[dict[str, str]]:
    """Deal three cards for the tone/mode. Pure enough to test.

    Unseen cards go first. A long game can burn through the deck, so the deal
    fills the table from earlier cards instead of shrinking to one or two
    options. The current table is skipped during a mode swap, and a deck smaller
    than three cards is the only case that returns fewer.
    """
    tone = state.get("tone")
    if tone not in TONES:
        return []
    seen = set(state.get("seen_prompt_ids") or [])
    current = {
        option.get("id")
        for option in state.get("options") or []
        if isinstance(option, dict)
    }
    all_cards = [
        prompt for prompt in PROMPTS if prompt.tone == tone and prompt.mode == mode
    ]
    if not all_cards:
        return []
    generator = rng or random.SystemRandom()
    fresh = [prompt for prompt in all_cards if prompt.id not in seen]
    chosen = generator.sample(fresh, min(OPTION_COUNT, len(fresh)))
    if len(chosen) < OPTION_COUNT:
        picked_ids = {prompt.id for prompt in chosen}
        recycled = [
            prompt
            for prompt in all_cards
            if prompt.id not in picked_ids and prompt.id not in current
        ]
        if not recycled:
            recycled = [prompt for prompt in all_cards if prompt.id not in picked_ids]
        chosen += generator.sample(
            recycled, min(OPTION_COUNT - len(chosen), len(recycled))
        )
    return [prompt.as_option() for prompt in chosen]


def remember_options(state: dict[str, Any], options: list[dict[str, str]]) -> None:
    seen = list(state.get("seen_prompt_ids") or [])
    for option in options:
        prompt_id = option.get("id")
        if isinstance(prompt_id, str) and prompt_id not in seen:
            seen.append(prompt_id)
    state["seen_prompt_ids"] = seen


def find_option(state: dict[str, Any], prompt_id: object) -> dict[str, str] | None:
    if not isinstance(prompt_id, str):
        return None
    for option in state.get("options") or []:
        if isinstance(option, dict) and option.get("id") == prompt_id:
            return option
    return None


def choose_prompt(
    state: dict[str, Any],
    prompt_id: object,
    *,
    custom_text: object = None,
    max_chars: int = MAX_PROMPT_CHARS,
) -> dict[str, str]:
    """Return the chosen prompt payload or raise ValueError.

    Exactly one of a dealt prompt id or a custom prompt is accepted. A client
    cannot store arbitrary text under a deck prompt id.
    """
    if prompt_id is not None and custom_text is not None:
        raise ValueError("Pick a card or write your own, not both.")
    if prompt_id is not None:
        option = find_option(state, prompt_id)
        if option is None:
            raise ValueError("That card is not on the table any more.")
        mode = normalize_mode(option.get("mode"))
        text = option.get("text")
        if mode is None or not isinstance(text, str) or not text:
            raise ValueError("That card is not available.")
        return {"id": option["id"], "mode": mode, "text": text, "source": "deck"}
    text = validate_custom_prompt(custom_text, max_chars=max_chars)
    return {"id": "custom", "mode": state["mode"], "text": text, "source": "custom"}


def advance(
    state: dict[str, Any],
    *,
    status: HistoryStatus,
    actor_session_id: uuid.UUID | str | None,
) -> dict[str, Any]:
    """Close the current round and return a new state.

    `done` increments the answered count; `passed` and `timeout` increment the
    pass count. After the final round the state becomes `complete` and the
    chooser/responder fields are cleared. The caller persists and publishes.
    """
    if status not in HISTORY_STATUSES:
        raise ValueError("unknown round status")
    prompt = state.get("prompt")
    mode = state.get("mode")
    text = prompt.get("text") if isinstance(prompt, dict) else None
    if not isinstance(text, str) or not text:
        text = "No card was chosen before the round ended."
    if mode not in MODES:
        mode = None
    history = list(state.get("history") or [])
    history.append(
        {
            "round": int(state.get("round", 1)),
            "mode": mode,
            "text": text,
            "source": (prompt or {}).get("source", "deck")
            if isinstance(prompt, dict)
            else "deck",
            "status": status,
            "actor_session_id": str(actor_session_id) if actor_session_id else None,
        }
    )
    completed = int(state.get("completed_rounds", 0)) + (1 if status == "done" else 0)
    passes = int(state.get("passes", 0)) + (0 if status == "done" else 1)
    next_round = int(state.get("round", 1)) + 1
    next_state = {
        **state,
        "round": next_round,
        "history": history[-MAX_HISTORY:],
        "completed_rounds": completed,
        "passes": passes,
        "mode": None,
        "options": [],
        "prompt": None,
    }
    if next_round > int(state.get("max_rounds", DEFAULT_ROUNDS)):
        next_state.update(
            {
                "phase": "complete",
                "chooser_session_id": None,
                "responder_session_id": None,
            }
        )
    else:
        next_state.update(
            {
                "phase": "choosing",
                "chooser_session_id": state.get("responder_session_id"),
                "responder_session_id": state.get("chooser_session_id"),
            }
        )
    return next_state


def is_complete(state: dict[str, Any]) -> bool:
    return state.get("phase") == "complete"


def state_from_payload(raw: object, *, max_rounds: int = DEFAULT_ROUNDS) -> dict[str, Any] | None:
    """Validate JSON read back from the database before any action uses it."""
    if not isinstance(raw, dict):
        return None
    tone = normalize_tone(raw.get("tone"))
    phase = raw.get("phase")
    if tone is None or phase not in PHASES:
        return None
    try:
        round_number = int(raw.get("round"))
        rounds = int(raw.get("max_rounds"))
        completed = int(raw.get("completed_rounds"))
        passes = int(raw.get("passes"))
    except (TypeError, ValueError):
        return None
    if not (1 <= rounds <= MAX_ROUNDS and 1 <= round_number <= rounds + 1):
        return None
    if completed < 0 or passes < 0 or completed + passes > rounds:
        return None
    chooser = raw.get("chooser_session_id")
    responder = raw.get("responder_session_id")
    if phase == "complete":
        chooser = None
        responder = None
    else:
        try:
            uuid.UUID(str(chooser))
            uuid.UUID(str(responder))
        except (TypeError, ValueError):
            return None
        if chooser == responder:
            return None
    mode = raw.get("mode")
    if mode is not None and mode not in MODES:
        return None
    options_raw = raw.get("options") or []
    if not isinstance(options_raw, list) or len(options_raw) > OPTION_COUNT:
        return None
    options: list[dict[str, str]] = []
    for option in options_raw:
        if not isinstance(option, dict):
            return None
        option_mode = normalize_mode(option.get("mode"))
        option_id = option.get("id")
        option_text = option.get("text")
        if (
            option_mode is None
            or not isinstance(option_id, str)
            or not isinstance(option_text, str)
            or not option_text
            or len(option_text) > 300
        ):
            return None
        options.append({"id": option_id, "mode": option_mode, "text": option_text})
    prompt_raw = raw.get("prompt")
    prompt = None
    if isinstance(prompt_raw, dict):
        prompt_mode = normalize_mode(prompt_raw.get("mode"))
        prompt_text = prompt_raw.get("text")
        prompt_source = prompt_raw.get("source")
        if (
            prompt_mode is None
            or not isinstance(prompt_text, str)
            or not prompt_text
            or len(prompt_text) > MAX_PROMPT_CHARS
            or prompt_source not in ("deck", "custom")
        ):
            return None
        prompt = {
            "id": str(prompt_raw.get("id") or "custom"),
            "mode": prompt_mode,
            "text": prompt_text,
            "source": prompt_source,
        }
    history_raw = raw.get("history") or []
    if not isinstance(history_raw, list) or len(history_raw) > MAX_HISTORY:
        return None
    history: list[dict[str, Any]] = []
    for entry in history_raw:
        if not isinstance(entry, dict):
            return None
        entry_status = entry.get("status")
        entry_text = entry.get("text")
        entry_mode = entry.get("mode")
        if (
            entry_status not in HISTORY_STATUSES
            or not isinstance(entry_text, str)
            or not entry_text
            or len(entry_text) > MAX_PROMPT_CHARS
            or (entry_mode is not None and entry_mode not in MODES)
        ):
            return None
        try:
            entry_round = int(entry.get("round", 0))
        except (TypeError, ValueError):
            return None
        history.append(
            {
                "round": entry_round,
                "mode": entry_mode,
                "text": entry_text,
                "source": entry.get("source")
                if entry.get("source") in ("deck", "custom")
                else "deck",
                "status": entry_status,
                "actor_session_id": entry.get("actor_session_id"),
            }
        )
    seen = raw.get("seen_prompt_ids") or []
    if not isinstance(seen, list) or len(seen) > len(PROMPTS):
        return None
    return {
        "tone": tone,
        "round": round_number,
        "max_rounds": rounds,
        "phase": phase,
        "chooser_session_id": chooser,
        "responder_session_id": responder,
        "mode": mode,
        "options": options,
        "prompt": prompt,
        "history": history,
        "completed_rounds": completed,
        "passes": passes,
        "seen_prompt_ids": [str(item) for item in seen if isinstance(item, str)],
    }
