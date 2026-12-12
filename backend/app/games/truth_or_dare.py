"""Pure Truth or Dare rules, decks and state transitions.

The server owns the whole game: a client can vote on a format, choose a dealt
card or write a short custom prompt, and answer inside the panel, but it can
never invent a card, skip the other person's turn, or decide that a round is
finished. Nothing in this module touches the database or the network, so every
transition can be tested without a running app.

A game looks like this:

    mode_vote -> choosing -> giving -> answering -> (next round | complete)

After the guest accepts, both people get a five-second format vote: use the
curated deck or write prompts yourselves. Once the format is locked, the guest
chooses first. The taker picks truth or dare, the giver sees that choice and
then deals a card or writes a prompt, and the taker answers in the panel. The
round closes when the taker answers, passes, or the timer runs out, and the
roles swap.

The running transcript exists only while the game is active. `scrub_state`
removes every prompt and answer before the service publishes a completed,
abandoned or declined game, so custom content never outlives the game.
"""

from __future__ import annotations

import random
import re
import uuid
from dataclasses import dataclass
from typing import Any, Literal

Tone = Literal["cozy", "playful", "bold"]
Format = Literal["custom", "curated"]
Mode = Literal["truth", "dare"]
Phase = Literal["mode_vote", "choosing", "giving", "answering", "complete"]
HistoryStatus = Literal["answered", "passed", "timeout"]
ModeReason = Literal["agreed", "first_vote", "only_vote", "default"]

TONES: tuple[Tone, ...] = ("cozy", "playful", "bold")
FORMATS: tuple[Format, ...] = ("custom", "curated")
MODES: tuple[Mode, ...] = ("truth", "dare")
PHASES = frozenset({"mode_vote", "choosing", "giving", "answering", "complete"})
HISTORY_STATUSES = frozenset({"answered", "passed", "timeout"})
MODE_REASONS = frozenset({"agreed", "first_vote", "only_vote", "default"})
STATE_VERSION = 3
DEFAULT_ROUNDS = 6
MAX_ROUNDS = 12
OPTION_COUNT = 3
MAX_PROMPT_CHARS = 180
MAX_ANSWER_CHARS = 500
MAX_HISTORY = MAX_ROUNDS

_TONE_COPY: dict[Tone, str] = {
    "cozy": "Warm, tender and low pressure.",
    "playful": "Teasing, silly and a little flirty.",
    "bold": "Brave, honest and blush-worthy.",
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
# on a phone at a bus stop. Bold is flirty and honest, never explicit or coercive.
PROMPTS: tuple[Prompt, ...] = (
    # Cozy truths
    _p("cozy", "truth", 1, "What is a small thing someone does that makes you feel at home?"),
    _p("cozy", "truth", 2, "When did you last feel truly seen by someone?"),
    _p("cozy", "truth", 3, "What is a green flag you notice before anything else?"),
    _p("cozy", "truth", 4, "What is your favourite way to be cared for on a bad day?"),
    _p("cozy", "truth", 5, "What is a compliment you still think about?"),
    _p("cozy", "truth", 6, "What is something you wish someone would ask you?"),
    _p("cozy", "truth", 7, "What makes you feel safe enough to be silly?"),
    _p("cozy", "truth", 8, "What is a tiny tradition you would want in a relationship?"),
    _p("cozy", "truth", 9, "What is the most romantic thing you have seen someone do?"),
    _p("cozy", "truth", 10, "What is a song that feels like a hug?"),
    _p("cozy", "truth", 11, "What is something you are quietly proud of?"),
    _p("cozy", "truth", 12, "What is a small adventure you would take someone on?"),
    # Cozy dares
    _p("cozy", "dare", 1, "Give them a nickname that feels like a warm blanket, then explain it."),
    _p("cozy", "dare", 2, "Describe your perfect lazy morning with them in three sentences."),
    _p("cozy", "dare", 3, "Send the softest good-morning text you can write."),
    _p("cozy", "dare", 4, "Tell them one thing about their vibe that feels comforting."),
    _p("cozy", "dare", 5, "Write a two-line poem that uses the word 'you'."),
    _p("cozy", "dare", 6, "Recommend a song for the exact mood of this chat."),
    _p("cozy", "dare", 7, "Describe your ideal rainy-day date in exactly five words."),
    _p("cozy", "dare", 8, "Send a compliment you would be a little shy to say out loud."),
    _p("cozy", "dare", 9, "Tell them a small thing you are looking forward to this week."),
    _p("cozy", "dare", 10, "Give them a 'safe place' emoji and explain why."),
    _p("cozy", "dare", 11, "Write a one-sentence thank-you for this conversation so far."),
    _p("cozy", "dare", 12, "Describe the best hug in one line."),
    # Playful truths
    _p("playful", "truth", 1, "What is the most ridiculous thing you have done to get someone's attention?"),
    _p("playful", "truth", 2, "What is your most irrational dating dealbreaker?"),
    _p("playful", "truth", 3, "What is the last thing that made you laugh out loud alone?"),
    _p("playful", "truth", 4, "What is the worst flirty text you have ever sent?"),
    _p("playful", "truth", 5, "If our chat were a movie, what would the title be?"),
    _p("playful", "truth", 6, "What is your most useless talent, and how would you show it off?"),
    _p("playful", "truth", 7, "What is a harmless lie you tell people about yourself?"),
    _p("playful", "truth", 8, "What is the weirdest compliment you have ever received?"),
    _p("playful", "truth", 9, "What is your go-to karaoke song, and why that one?"),
    _p("playful", "truth", 10, "What is the most dramatic thing you have done for a snack?"),
    _p("playful", "truth", 11, "What is a trend you would secretly love to bring back?"),
    _p("playful", "truth", 12, "What is the fastest way to make you laugh?"),
    # Playful dares
    _p("playful", "dare", 1, "Give them a flirty nickname and use it in your next sentence."),
    _p("playful", "dare", 2, "Send a pickup line so bad it should be illegal."),
    _p("playful", "dare", 3, "Describe your dream date like a movie trailer."),
    _p("playful", "dare", 4, "Write your next message as a dramatic narrator observing this chat."),
    _p("playful", "dare", 5, "Invent a couple's handshake and describe it in one line."),
    _p("playful", "dare", 6, "Rank three flirty emoji and defend your top pick."),
    _p("playful", "dare", 7, "Send a fake 'we met at...' story about the two of you."),
    _p("playful", "dare", 8, "Write a one-star review of your own flirting."),
    _p("playful", "dare", 9, "Give them a superhero name based on their vibe."),
    _p("playful", "dare", 10, "Describe your perfect first date using only emoji."),
    _p("playful", "dare", 11, "Send the most dramatic goodnight text you can imagine."),
    _p("playful", "dare", 12, "Compliment them in the style of a cheesy rom-com trailer."),
    # Bold truths
    _p("bold", "truth", 1, "What is something you find attractive that has nothing to do with looks?"),
    _p("bold", "truth", 2, "What is the boldest flirty move you have ever made?"),
    _p("bold", "truth", 3, "What is a fantasy date you have never told anyone about?"),
    _p("bold", "truth", 4, "What makes you feel desired?"),
    _p("bold", "truth", 5, "What is your love language, and how do you show it?"),
    _p("bold", "truth", 6, "What is a boundary you have learned to say out loud?"),
    _p("bold", "truth", 7, "What is the most impulsive romantic thing you have done?"),
    _p("bold", "truth", 8, "What is something you want to know before a second date?"),
    _p("bold", "truth", 9, "What is the most attractive thing someone can say to you?"),
    _p("bold", "truth", 10, "What is a risk you are glad you took in love?"),
    _p("bold", "truth", 11, "What is your idea of a perfect midnight conversation?"),
    _p("bold", "truth", 12, "What is one thing you would want to do on a date with them?"),
    # Bold dares
    _p("bold", "dare", 1, "Send a flirty line that would make someone blush."),
    _p("bold", "dare", 2, "Describe your ideal first kiss in one sentence."),
    _p("bold", "dare", 3, "Give them three specific compliments in a row."),
    _p("bold", "dare", 4, "Tell them what you would wear on a date with them."),
    _p("bold", "dare", 5, "Send the most seductive text you can without being explicit."),
    _p("bold", "dare", 6, "Tell them one thing you would want to do on a second date."),
    _p("bold", "dare", 7, "Admit one thing you are surprisingly competitive about in love."),
    _p("bold", "dare", 8, "Write a two-line text you would send after a great date."),
    _p("bold", "dare", 9, "Give them a bold nickname and a reason."),
    _p("bold", "dare", 10, "Tell them what kind of tension makes a first date exciting."),
    _p("bold", "dare", 11, "Send a flirty 'what if' about the two of you."),
    _p("bold", "dare", 12, "Say the boldest honest thing you have wanted to say in this chat."),
)

_PROMPTS_BY_ID = {prompt.id: prompt for prompt in PROMPTS}


def tone_copy(tone: Tone) -> str:
    return _TONE_COPY[tone]


def normalize_tone(value: object) -> Tone | None:
    if isinstance(value, str) and value in TONES:
        return value  # type: ignore[return-value]
    return None


def normalize_format(value: object) -> Format | None:
    if isinstance(value, str) and value in FORMATS:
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


def _validate_text(
    raw: object,
    *,
    max_chars: int,
    empty_message: str,
    noun: str,
) -> str:
    if not isinstance(raw, str):
        raise ValueError(empty_message)
    cleaned = " ".join(raw.split()).strip()
    if not cleaned:
        raise ValueError(empty_message)
    if len(cleaned) > max_chars:
        raise ValueError(f"Keep the {noun} under {max_chars} characters.")
    if _CONTROL_RE.search(cleaned):
        raise ValueError(f"That {noun} has characters we cannot use.")
    if (
        _URL_RE.search(cleaned)
        or _EMAIL_RE.search(cleaned)
        or _HANDLE_RE.search(cleaned)
        or _PHONE_RE.search(cleaned)
    ):
        raise ValueError("No links, handles, or contact details in the game.")
    return cleaned


def validate_custom_prompt(raw: object, *, max_chars: int = MAX_PROMPT_CHARS) -> str:
    """Normalize a custom prompt or raise ValueError with user-facing copy.

    This is not a content filter. It removes the highest-risk contact/link
    patterns and control characters, then applies a short length cap. The goal
    is to keep the game from becoming an address/contact exchange prompt.
    """
    return _validate_text(
        raw,
        max_chars=max_chars,
        empty_message="Write a prompt first.",
        noun="prompt",
    )


def validate_answer_text(raw: object, *, max_chars: int = MAX_ANSWER_CHARS) -> str:
    """Normalize an in-panel answer with the same privacy guard as prompts."""
    return _validate_text(
        raw,
        max_chars=max_chars,
        empty_message="Write your answer first.",
        noun="answer",
    )


def new_state(
    tone: Tone,
    giver_session_id: uuid.UUID | str,
    taker_session_id: uuid.UUID | str,
    *,
    max_rounds: int = DEFAULT_ROUNDS,
) -> dict[str, Any]:
    """Create a game in `mode_vote` with the first giver and taker seated.

    The guest is the first taker, so the caller passes the host as giver and the
    guest as taker. Roles swap after every round.
    """
    rounds = max(1, min(int(max_rounds), MAX_ROUNDS))
    return {
        "version": STATE_VERSION,
        "tone": tone,
        "round": 1,
        "max_rounds": rounds,
        "phase": "mode_vote",
        "format": None,
        "votes": [],
        "mode_reason": None,
        "giver_session_id": str(giver_session_id),
        "taker_session_id": str(taker_session_id),
        "round_mode": None,
        "options": [],
        "prompt": None,
        "history": [],
        "completed_rounds": 0,
        "passes": 0,
        "seen_prompt_ids": [],
    }


def _lock_format(state: dict[str, Any], fmt: Format, reason: ModeReason) -> None:
    state.update(
        {
            "format": fmt,
            "mode_reason": reason,
            "phase": "choosing",
            "round_mode": None,
            "options": [],
            "prompt": None,
        }
    )


def cast_vote(
    state: dict[str, Any],
    session_id: uuid.UUID | str,
    fmt: Format,
) -> dict[str, Any]:
    """Record one format vote and resolve as soon as both are in.

    A vote is final: changing it would make "first vote decides" ambiguous.
    Repeating the same vote is idempotent, so a retry after a dropped ack is
    harmless.
    """
    if state.get("phase") != "mode_vote":
        raise ValueError("The format vote has closed.")
    sid = str(session_id)
    if sid not in {
        str(state.get("giver_session_id")),
        str(state.get("taker_session_id")),
    }:
        raise ValueError("You are not part of this game.")
    if fmt not in FORMATS:
        raise ValueError("Pick the deck or your own prompts.")
    votes = list(state.get("votes") or [])
    for vote in votes:
        if vote.get("session_id") == sid:
            if vote.get("format") == fmt:
                return state
            raise ValueError("Your vote is already in.")
    votes.append({"session_id": sid, "format": fmt})
    state["votes"] = votes
    if len(votes) == 2:
        first = votes[0]
        if votes[0]["format"] == votes[1]["format"]:
            _lock_format(state, votes[0]["format"], "agreed")
        else:
            _lock_format(state, first["format"], "first_vote")
    return state


def resolve_vote_timeout(state: dict[str, Any]) -> dict[str, Any]:
    """Lock the format when the five-second window ends without two votes."""
    if state.get("phase") != "mode_vote":
        return state
    votes = list(state.get("votes") or [])
    if len(votes) >= 2:
        first = votes[0]
        if votes[0]["format"] == votes[1]["format"]:
            _lock_format(state, votes[0]["format"], "agreed")
        else:
            _lock_format(state, first["format"], "first_vote")
    elif len(votes) == 1:
        _lock_format(state, votes[0]["format"], "only_vote")
    else:
        _lock_format(state, "curated", "default")
    return state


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


def draw(
    state: dict[str, Any],
    mode: Mode,
    *,
    rng: random.Random | None = None,
) -> list[dict[str, str]]:
    """Let the taker pick the round kind and move to the giving phase.

    A curated game deals the cards for the giver now. A custom game leaves the
    table empty so the giver's writing box opens. The choice is final.
    """
    if state.get("phase") != "choosing":
        raise ValueError("Pick truth or dare during your choosing turn.")
    fmt = normalize_format(state.get("format"))
    if fmt is None:
        raise ValueError("The format is not locked yet.")
    normalized_mode = normalize_mode(mode)
    if normalized_mode is None:
        raise ValueError("Pick truth or dare.")
    state["round_mode"] = normalized_mode
    state["prompt"] = None
    state["phase"] = "giving"
    if fmt == "custom":
        state["options"] = []
        return []
    options = deal(state, normalized_mode, rng=rng)
    remember_options(state, options)
    state["options"] = options
    return options


def choose_prompt(
    state: dict[str, Any],
    prompt_id: object,
    *,
    custom_text: object = None,
    max_chars: int = MAX_PROMPT_CHARS,
) -> dict[str, str]:
    """Return the chosen prompt payload or raise ValueError.

    Exactly one of a dealt prompt id or a custom prompt is accepted, and the
    accepted shape must match the locked format. A client cannot store arbitrary
    text under a deck prompt id.
    """
    if state.get("phase") != "giving":
        raise ValueError("Choose a prompt during the giving turn.")
    fmt = normalize_format(state.get("format"))
    if fmt is None:
        raise ValueError("The format is not locked yet.")
    mode = normalize_mode(state.get("round_mode"))
    if mode is None:
        raise ValueError("Wait for the taker to choose truth or dare.")
    if fmt == "custom":
        if prompt_id is not None:
            raise ValueError("This round uses your own prompt.")
        text = validate_custom_prompt(custom_text, max_chars=max_chars)
        return {"id": "custom", "mode": mode, "text": text, "source": "custom"}
    if custom_text is not None:
        raise ValueError("This round uses the deck.")
    if prompt_id is None:
        raise ValueError("Pick a card first.")
    option = find_option(state, prompt_id)
    if option is None:
        raise ValueError("That card is not on the table any more.")
    option_mode = normalize_mode(option.get("mode"))
    text = option.get("text")
    if option_mode is None or not isinstance(text, str) or not text:
        raise ValueError("That card is not available.")
    return {"id": option["id"], "mode": option_mode, "text": text, "source": "deck"}


def answer_round(
    state: dict[str, Any],
    session_id: uuid.UUID | str,
    text: object,
    *,
    max_chars: int = MAX_ANSWER_CHARS,
) -> dict[str, Any]:
    """Close the round with a validated in-panel answer."""
    if state.get("phase") != "answering":
        raise ValueError("That round is not waiting on an answer.")
    if state.get("taker_session_id") != str(session_id):
        raise ValueError("The other person is answering this one.")
    answer = validate_answer_text(text, max_chars=max_chars)
    return advance(state, status="answered", answer_text=answer)


def pass_round(
    state: dict[str, Any],
    session_id: uuid.UUID | str,
) -> dict[str, Any]:
    """Let the taker close a round privately."""
    if state.get("phase") != "answering":
        raise ValueError("That round is not waiting on an answer.")
    if state.get("taker_session_id") != str(session_id):
        raise ValueError("The other person is answering this one.")
    return advance(state, status="passed")


def timeout_turn(state: dict[str, Any]) -> dict[str, Any]:
    """Close an expired choosing, giving or answering turn as a private pass."""
    if state.get("phase") not in ("choosing", "giving", "answering"):
        raise ValueError("That turn is already over.")
    return advance(state, status="timeout")


def advance(
    state: dict[str, Any],
    *,
    status: HistoryStatus,
    answer_text: str | None = None,
) -> dict[str, Any]:
    """Close the current round and return a new state.

    `answered` counts a completed round; `passed` and `timeout` count as passes.
    The last round becomes `complete` and clears both seats. The caller persists
    and publishes; for a finished game it scrubs before publishing.
    """
    if status not in HISTORY_STATUSES:
        raise ValueError("unknown round status")
    if state.get("phase") not in ("choosing", "giving", "answering"):
        raise ValueError("That turn is already over.")
    prompt = state.get("prompt")
    prompt_text = (
        prompt.get("text") if isinstance(prompt, dict) else None
    )
    prompt_source = (
        prompt.get("source") if isinstance(prompt, dict) else None
    )
    if not isinstance(prompt_text, str) or not prompt_text:
        prompt_text = None
    if prompt_source not in ("deck", "custom"):
        prompt_source = None
    history = list(state.get("history") or [])
    history.append(
        {
            "round": int(state.get("round", 1)),
            "mode": normalize_mode(state.get("round_mode")),
            "prompt_text": prompt_text,
            "prompt_source": prompt_source,
            "answer_text": answer_text if status == "answered" else None,
            "status": status,
            "giver_session_id": state.get("giver_session_id"),
            "taker_session_id": state.get("taker_session_id"),
        }
    )
    completed = int(state.get("completed_rounds", 0)) + (1 if status == "answered" else 0)
    passes = int(state.get("passes", 0)) + (0 if status == "answered" else 1)
    next_round = int(state.get("round", 1)) + 1
    next_state = {
        **state,
        "round": next_round,
        "history": history[-MAX_HISTORY:],
        "completed_rounds": completed,
        "passes": passes,
        "round_mode": None,
        "options": [],
        "prompt": None,
    }
    if next_round > int(state.get("max_rounds", DEFAULT_ROUNDS)):
        next_state.update(
            {
                "phase": "complete",
                "giver_session_id": None,
                "taker_session_id": None,
            }
        )
    else:
        next_state.update(
            {
                "phase": "choosing",
                "giver_session_id": state.get("taker_session_id"),
                "taker_session_id": state.get("giver_session_id"),
            }
        )
    return next_state


def is_complete(state: dict[str, Any]) -> bool:
    return state.get("phase") == "complete"


def scrub_state(state: dict[str, Any]) -> dict[str, Any]:
    """Remove every prompt and answer before a closed game is stored or shown.

    Counts and the tone/format survive so the recap can say what happened. No
    free text, no transcript, no custom prompt, no answer.
    """
    try:
        rounds = int(state.get("max_rounds", DEFAULT_ROUNDS))
    except (TypeError, ValueError):
        rounds = DEFAULT_ROUNDS
    rounds = max(1, min(rounds, MAX_ROUNDS))
    try:
        round_number = int(state.get("round", 1))
    except (TypeError, ValueError):
        round_number = 1
    round_number = max(1, min(round_number, rounds + 1))
    try:
        completed = int(state.get("completed_rounds", 0))
        passes = int(state.get("passes", 0))
    except (TypeError, ValueError):
        completed = passes = 0
    completed = max(0, min(completed, rounds))
    passes = max(0, min(passes, rounds - completed))
    fmt = normalize_format(state.get("format"))
    reason = state.get("mode_reason")
    return {
        "version": STATE_VERSION,
        "tone": normalize_tone(state.get("tone")) or "playful",
        "round": round_number,
        "max_rounds": rounds,
        "phase": "complete",
        "format": fmt,
        "votes": [],
        "mode_reason": reason if reason in MODE_REASONS else None,
        "giver_session_id": None,
        "taker_session_id": None,
        "round_mode": None,
        "options": [],
        "prompt": None,
        "history": [],
        "completed_rounds": completed,
        "passes": passes,
        "seen_prompt_ids": [],
    }


def state_from_payload(
    raw: object,
    *,
    max_rounds: int = DEFAULT_ROUNDS,
    max_answer_chars: int = MAX_ANSWER_CHARS,
) -> dict[str, Any] | None:
    """Validate JSON read back from the database before any action uses it."""
    if not isinstance(raw, dict) or raw.get("version") != STATE_VERSION:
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
    fmt = raw.get("format")
    if fmt is not None and fmt not in FORMATS:
        return None
    if phase == "mode_vote" and fmt is not None:
        return None
    if phase in ("choosing", "giving", "answering") and fmt is None:
        return None
    reason = raw.get("mode_reason")
    if reason is not None and reason not in MODE_REASONS:
        return None
    giver = raw.get("giver_session_id")
    taker = raw.get("taker_session_id")
    if phase == "complete":
        giver = None
        taker = None
    else:
        try:
            uuid.UUID(str(giver))
            uuid.UUID(str(taker))
        except (TypeError, ValueError):
            return None
        if giver == taker:
            return None
    round_mode = raw.get("round_mode")
    if round_mode is not None and round_mode not in MODES:
        return None
    if phase in ("mode_vote", "choosing", "complete") and round_mode is not None:
        return None
    if phase in ("giving", "answering") and round_mode is None:
        return None
    votes_raw = raw.get("votes") or []
    if not isinstance(votes_raw, list) or len(votes_raw) > 2:
        return None
    votes: list[dict[str, str]] = []
    seen_voters: set[str] = set()
    for vote in votes_raw:
        if not isinstance(vote, dict):
            return None
        voter = vote.get("session_id")
        vote_format = normalize_format(vote.get("format"))
        try:
            uuid.UUID(str(voter))
        except (TypeError, ValueError):
            return None
        if vote_format is None or str(voter) in seen_voters:
            return None
        seen_voters.add(str(voter))
        if phase != "mode_vote" and str(voter) not in {str(giver), str(taker)}:
            return None
        votes.append({"session_id": str(voter), "format": vote_format})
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
    if phase in ("mode_vote", "choosing", "answering", "complete") and options:
        return None
    if phase == "giving":
        if fmt == "custom" and options:
            return None
        if fmt == "curated" and (
            not options
            or any(option["mode"] != round_mode for option in options)
        ):
            return None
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
            or len(prompt_text) > 300
            or prompt_source not in ("deck", "custom")
        ):
            return None
        prompt = {
            "id": str(prompt_raw.get("id") or "custom"),
            "mode": prompt_mode,
            "text": prompt_text,
            "source": prompt_source,
        }
    if phase != "answering" and prompt is not None:
        return None
    if phase == "answering" and (
        prompt is None or prompt["mode"] != round_mode
    ):
        return None
    history_raw = raw.get("history") or []
    if not isinstance(history_raw, list) or len(history_raw) > MAX_HISTORY:
        return None
    history: list[dict[str, Any]] = []
    for entry in history_raw:
        if not isinstance(entry, dict):
            return None
        entry_status = entry.get("status")
        entry_text = entry.get("prompt_text")
        entry_answer = entry.get("answer_text")
        entry_mode = entry.get("mode")
        entry_source = entry.get("prompt_source")
        if (
            entry_status not in HISTORY_STATUSES
            or (entry_text is not None and (not isinstance(entry_text, str) or not entry_text or len(entry_text) > 300))
            or (
                entry_answer is not None
                and (
                    not isinstance(entry_answer, str)
                    or not entry_answer
                    or len(entry_answer) > max_answer_chars
                )
            )
            or (entry_mode is not None and entry_mode not in MODES)
            or (entry_source is not None and entry_source not in ("deck", "custom"))
            or (entry_source is None) != (entry_text is None)
            or (entry_status != "answered" and entry_answer is not None)
            or (
                entry_status == "answered"
                and (entry_text is None or entry_answer is None)
            )
        ):
            return None
        try:
            entry_round = int(entry.get("round", 0))
        except (TypeError, ValueError):
            return None
        if not 1 <= entry_round <= rounds:
            return None
        history.append(
            {
                "round": entry_round,
                "mode": entry_mode,
                "prompt_text": entry_text,
                "prompt_source": entry_source,
                "answer_text": entry_answer,
                "status": entry_status,
                "giver_session_id": entry.get("giver_session_id"),
                "taker_session_id": entry.get("taker_session_id"),
            }
        )
    seen = raw.get("seen_prompt_ids") or []
    if not isinstance(seen, list) or len(seen) > len(PROMPTS):
        return None
    return {
        "version": STATE_VERSION,
        "tone": tone,
        "round": round_number,
        "max_rounds": rounds,
        "phase": phase,
        "format": fmt,
        "votes": votes,
        "mode_reason": reason,
        "giver_session_id": giver,
        "taker_session_id": taker,
        "round_mode": round_mode,
        "options": options,
        "prompt": prompt,
        "history": history,
        "completed_rounds": completed,
        "passes": passes,
        "seen_prompt_ids": [str(item) for item in seen if isinstance(item, str)],
    }
