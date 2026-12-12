"""Pure Never Have I Ever rules, deck and state transitions.

Both people see the same curated prompt and privately answer whether they have
done it. The answers stay hidden until both are locked in, then reveal together
as the shared moment of the round. There is no winner: the recap counts how many
experiences were shared, split or new to both people.

A game looks like this:

    answering -> reveal -> (next prompt | complete)

When the answering clock expires before both answers are in, the round is
recorded as missed and the partial answer is never revealed. A reveal either
advances when either person asks, or when its own clock expires. The maintenance
sweep is the fallback, so an idle partner can never freeze the chat.

This module contains no database or network code, so every transition can be
tested on its own. `scrub_state` removes the prompt sequence, both answers and
the seats before a closed game is stored or published; only the tone, counts and
per-round result kinds survive.
"""

from __future__ import annotations

import random
import uuid
from dataclasses import dataclass
from typing import Any, Literal

Tone = Literal["cozy", "playful", "bold"]
Answer = Literal["have", "never"]
Phase = Literal["answering", "reveal", "complete"]
RoundResult = Literal["both_have", "one_has", "both_never", "missed"]

TONES: tuple[Tone, ...] = ("cozy", "playful", "bold")
ANSWERS: tuple[Answer, ...] = ("have", "never")
PHASES = frozenset({"answering", "reveal", "complete"})
ROUND_RESULTS = frozenset({"both_have", "one_has", "both_never", "missed"})
RESULT_KEYS = ("both_have", "one_has", "both_never", "missed")
STATE_VERSION = 1
DEFAULT_ROUNDS = 8
MIN_ROUNDS = 3
MAX_ROUNDS = 10
MAX_PROMPT_CHARS = 120


@dataclass(frozen=True)
class Prompt:
    id: str
    tone: Tone
    text: str

    def as_payload(self) -> dict[str, str]:
        return {"id": self.id, "tone": self.tone, "text": self.text}


def _p(number: int, tone: Tone, text: str) -> Prompt:
    return Prompt(id=f"nhie-{tone}-{number:02d}", tone=tone, text=text)


# Curated, text-only prompt completions. Every line reads naturally after
# "Never have I ever ..." and is safe for an anonymous 1:1 chat: no sexual,
# illegal, medical, appearance, family-conflict, money or location content.
PROMPTS: tuple[Prompt, ...] = (
    # Cozy: warm, nostalgic and low-stakes.
    _p(1, "cozy", "laughed until I couldn't breathe"),
    _p(2, "cozy", "stayed up all night to watch the sunrise"),
    _p(3, "cozy", "made a playlist for someone"),
    _p(4, "cozy", "written a message and deleted it"),
    _p(5, "cozy", "kept a ticket just for the memory"),
    _p(6, "cozy", "danced in the rain"),
    _p(7, "cozy", "sung loudly in the car at a red light"),
    _p(8, "cozy", "re-read a favourite book until it fell apart"),
    _p(9, "cozy", "made a wish at 11:11"),
    _p(10, "cozy", "taken a photo of the sky because it looked unreal"),
    _p(11, "cozy", "fallen asleep on a long journey"),
    _p(12, "cozy", "made someone a gift by hand"),
    _p(13, "cozy", "cried at a happy ending"),
    _p(14, "cozy", "planned an entire day around food"),
    _p(15, "cozy", "walked somewhere just to clear my head"),
    _p(16, "cozy", "called a friend just to hear their voice"),
    _p(17, "cozy", "remembered a dream hours after waking up"),
    _p(18, "cozy", "felt quietly proud of a tiny thing"),
    # Playful: silly, mildly embarrassing and easy to laugh about.
    _p(1, "playful", "laughed at the wrong moment"),
    _p(2, "playful", "waved back at someone who wasn't waving at me"),
    _p(3, "playful", "walked into a glass door"),
    _p(4, "playful", "tripped in public and acted like it was intentional"),
    _p(5, "playful", "sent a text to the wrong person"),
    _p(6, "playful", "googled my own name"),
    _p(7, "playful", "practiced an acceptance speech in the mirror"),
    _p(8, "playful", "pretended to be busy to avoid plans"),
    _p(9, "playful", "eaten dessert before dinner"),
    _p(10, "playful", "talked to a pet in a baby voice"),
    _p(11, "playful", "sung karaoke in front of strangers"),
    _p(12, "playful", "fallen asleep in a cinema"),
    _p(13, "playful", "typed \"haha\" without laughing"),
    _p(14, "playful", "spent way too long choosing a profile photo"),
    _p(15, "playful", "ordered the same dish as someone on purpose"),
    _p(16, "playful", "started a hobby and quit within a week"),
    _p(17, "playful", "fake-laughed at a joke I didn't understand"),
    _p(18, "playful", "forgotten someone's name mid-sentence"),
    # Bold: brave, flirty and honest without being explicit.
    _p(1, "bold", "sent a risky text and put my phone down"),
    _p(2, "bold", "asked someone out first"),
    _p(3, "bold", "replayed a compliment in my head all day"),
    _p(4, "bold", "caught feelings faster than I expected"),
    _p(5, "bold", "made the first move"),
    _p(6, "bold", "gone on a date I was nervous about"),
    _p(7, "bold", "told someone I liked them without knowing the answer"),
    _p(8, "bold", "had a crush on someone I probably shouldn't have"),
    _p(9, "bold", "kissed someone in the rain"),
    _p(10, "bold", "stayed up talking until the sun came up"),
    _p(11, "bold", "missed someone I never told"),
    _p(12, "bold", "planned a surprise for someone"),
    _p(13, "bold", "danced with someone to a song I didn't know"),
    _p(14, "bold", "held someone's hand first"),
    _p(15, "bold", "fallen for someone's laugh before their face"),
    _p(16, "bold", "said \"I miss you\" first"),
    _p(17, "bold", "kept a hoodie that wasn't mine"),
    _p(18, "bold", "watched a rom-com and pretended I wasn't crying"),
)

_PROMPTS_BY_ID = {prompt.id: prompt for prompt in PROMPTS}
_PROMPTS_BY_TONE: dict[str, tuple[Prompt, ...]] = {
    tone: tuple(prompt for prompt in PROMPTS if prompt.tone == tone) for tone in TONES
}


def normalize_tone(value: object) -> Tone | None:
    if isinstance(value, str) and value in TONES:
        return value  # type: ignore[return-value]
    return None


def normalize_answer(value: object) -> Answer | None:
    if isinstance(value, str) and value in ANSWERS:
        return value  # type: ignore[return-value]
    return None


def prompt_for_tone(prompt_id: object, tone: object) -> Prompt | None:
    """Return the curated prompt only when the id and tone both match.

    Clients never send prompt text. This lookup is the only way prompt text can
    enter a stored state, so a tampered payload cannot inject a line.
    """
    normalized_tone = normalize_tone(tone)
    if not isinstance(prompt_id, str) or normalized_tone is None:
        return None
    prompt = _PROMPTS_BY_ID.get(prompt_id)
    if prompt is None or prompt.tone != normalized_tone:
        return None
    return prompt


def _clamp_rounds(value: object) -> int:
    try:
        rounds = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return DEFAULT_ROUNDS
    return max(MIN_ROUNDS, min(rounds, MAX_ROUNDS))


def new_state(
    host_session_id: uuid.UUID | str,
    guest_session_id: uuid.UUID | str,
    tone: Tone | str,
    *,
    max_rounds: int = DEFAULT_ROUNDS,
) -> dict[str, Any]:
    """Create the invite-time state. `begin` deals the deck on accept.

    Keeping the prompt list empty until the guest accepts means the invite
    payload cannot leak the opening prompt to someone who has not agreed to
    play.
    """
    normalized_tone = normalize_tone(tone)
    if normalized_tone is None:
        raise ValueError("Pick a tone for Never Have I Ever.")
    return {
        "version": STATE_VERSION,
        "round": 1,
        "max_rounds": _clamp_rounds(max_rounds),
        "tone": normalized_tone,
        "phase": "answering",
        "prompts": [],
        "answers": [],
        "history": [],
        "host_session_id": str(host_session_id),
        "guest_session_id": str(guest_session_id),
    }


def begin(
    state: dict[str, Any],
    *,
    rng: random.Random | None = None,
) -> dict[str, Any]:
    """Deal the ordered prompt sequence when the guest accepts.

    The whole sequence is chosen once so a retry cannot reshuffle the game and
    no prompt repeats inside one game. Idempotent: a duplicate accept cannot
    redeal the deck.
    """
    if state.get("phase") != "answering":
        raise ValueError("That game has already started.")
    if state.get("prompts"):
        return state
    tone = normalize_tone(state.get("tone"))
    if tone is None:
        raise ValueError("That game has no valid tone.")
    rounds = _clamp_rounds(state.get("max_rounds"))
    deck = _PROMPTS_BY_TONE[tone]
    if len(deck) < rounds:
        raise ValueError("That tone does not have enough prompts.")
    generator = rng or random.SystemRandom()
    chosen = generator.sample(list(deck), rounds)
    state["max_rounds"] = rounds
    state["round"] = 1
    state["tone"] = tone
    state["prompts"] = [prompt.as_payload() for prompt in chosen]
    state["answers"] = []
    state["history"] = []
    return state


def current_prompt(state: dict[str, Any]) -> dict[str, str] | None:
    """The only prompt a client may see for the current round."""
    if state.get("phase") == "complete":
        return None
    tone = normalize_tone(state.get("tone"))
    prompts = state.get("prompts")
    if tone is None or not isinstance(prompts, list) or not prompts:
        return None
    try:
        index = int(state.get("round", 1)) - 1
    except (TypeError, ValueError):
        return None
    if index < 0 or index >= len(prompts):
        return None
    raw = prompts[index]
    if not isinstance(raw, dict):
        return None
    known = prompt_for_tone(raw.get("id"), tone)
    if known is None or raw.get("text") != known.text:
        return None
    return known.as_payload()


def has_prompt(state: dict[str, Any]) -> bool:
    return current_prompt(state) is not None


def closed_rounds(state: dict[str, Any]) -> int:
    history = state.get("history")
    return len(history) if isinstance(history, list) else 0


def _participants(state: dict[str, Any]) -> set[str]:
    host = state.get("host_session_id")
    guest = state.get("guest_session_id")
    return {str(item) for item in (host, guest) if item is not None}


def _answers(state: dict[str, Any]) -> list[dict[str, Any]]:
    answers = state.get("answers")
    return [item for item in answers if isinstance(item, dict)] if isinstance(answers, list) else []


def answered_session_ids(state: dict[str, Any]) -> list[str]:
    return [
        str(item["session_id"])
        for item in _answers(state)
        if item.get("session_id") is not None
    ]


def _find_answer(state: dict[str, Any], session_id: str) -> dict[str, Any] | None:
    for item in _answers(state):
        if str(item.get("session_id")) == session_id:
            return item
    return None


def history(state: dict[str, Any]) -> list[dict[str, Any]]:
    raw = state.get("history")
    if not isinstance(raw, list):
        return []
    return [
        {"round": int(item["round"]), "result": item["result"]}
        for item in raw
        if isinstance(item, dict)
        and isinstance(item.get("round"), int)
        and item.get("result") in ROUND_RESULTS
    ]


def counts(state: dict[str, Any]) -> dict[str, int]:
    """Count closed results. Derived, so stored JSON has one source of truth."""
    tally = {key: 0 for key in RESULT_KEYS}
    for entry in history(state):
        tally[entry["result"]] += 1
    return tally


def current_result(state: dict[str, Any]) -> RoundResult | None:
    """The result of the open reveal, never of an earlier closed round."""
    if state.get("phase") != "reveal":
        return None
    entries = history(state)
    if not entries:
        return None
    try:
        round_number = int(state.get("round", 0))
    except (TypeError, ValueError):
        return None
    last = entries[-1]
    if last["round"] != round_number:
        return None
    result = last["result"]
    return result if result in ROUND_RESULTS and result != "missed" else None


def _result_for(answers: list[dict[str, Any]]) -> RoundResult:
    choices = [normalize_answer(item.get("answer")) for item in answers]
    if len(choices) != 2 or any(choice is None for choice in choices):
        raise ValueError("Both answers are required to close the round.")
    if choices == ["have", "have"]:
        return "both_have"
    if choices == ["never", "never"]:
        return "both_never"
    return "one_has"


def _advance(state: dict[str, Any]) -> None:
    """Clear the answer locks and deal the next prompt or complete."""
    state["answers"] = []
    rounds = _clamp_rounds(state.get("max_rounds"))
    if int(state.get("round", 1)) >= rounds:
        state["phase"] = "complete"
        state["prompts"] = []
        state["host_session_id"] = None
        state["guest_session_id"] = None
        return
    state["round"] = int(state.get("round", 1)) + 1
    state["phase"] = "answering"


def _record_result(state: dict[str, Any], result: RoundResult) -> None:
    entries = history(state)
    entries.append({"round": int(state.get("round", 1)), "result": result})
    state["history"] = entries


def answer(
    state: dict[str, Any],
    session_id: uuid.UUID | str,
    choice: object,
) -> dict[str, Any]:
    """Lock one person's private answer for the open prompt.

    Repeating the same answer is an idempotent retry; changing it is rejected.
    The first answer never reaches the partner: only when both are in does the
    state enter `reveal` and expose both answers together.
    """
    if state.get("phase") != "answering":
        raise ValueError("That prompt is not open for answers.")
    if not current_prompt(state):
        raise ValueError("The first prompt has not started yet.")
    sid = str(session_id)
    if sid not in _participants(state):
        raise ValueError("You are not part of this game.")
    normalized = normalize_answer(choice)
    if normalized is None:
        raise ValueError("Answer with 'I have' or 'Never have I'.")

    existing = _find_answer(state, sid)
    if existing is not None:
        if existing.get("answer") == normalized:
            return state
        raise ValueError("Your answer is locked for this prompt.")

    answers = list(state.get("answers") or [])
    answers.append({"session_id": sid, "answer": normalized})
    state["answers"] = answers
    participants = _participants(state)
    if participants and participants <= {
        str(item["session_id"]) for item in answers
    }:
        result = _result_for(answers)
        _record_result(state, result)
        state["phase"] = "reveal"
    return state


def next_round(state: dict[str, Any]) -> dict[str, Any]:
    """Advance an open reveal without waiting for its timer."""
    if state.get("phase") != "reveal":
        raise ValueError("That reveal is already over.")
    _advance(state)
    return state


def timeout_round(state: dict[str, Any]) -> dict[str, Any]:
    """Close an expired phase without freezing the game.

    An answering timeout records a missed round and drops any partial answer
    without exposing it. A reveal timeout simply advances.
    """
    phase = state.get("phase")
    if phase == "answering":
        if not current_prompt(state):
            raise ValueError("That prompt is already over.")
        _record_result(state, "missed")
        _advance(state)
    elif phase == "reveal":
        _advance(state)
    else:
        raise ValueError("That round is already over.")
    return state


def is_complete(state: dict[str, Any]) -> bool:
    return state.get("phase") == "complete"


def scrub_state(state: dict[str, Any]) -> dict[str, Any]:
    """Remove prompts, answers and seats before a closed game is stored.

    The recap keeps the tone, the round count, the counts and one result per
    closed round. No prompt text and no individual answer survives.
    """
    rounds = _clamp_rounds(state.get("max_rounds"))
    tone = normalize_tone(state.get("tone")) or "playful"
    try:
        round_number = int(state.get("round", 1))
    except (TypeError, ValueError):
        round_number = 1
    round_number = max(1, min(round_number, rounds))

    cleaned: list[dict[str, Any]] = []
    seen: set[int] = set()
    for entry in history(state):
        entry_round = int(entry["round"])
        if not 1 <= entry_round <= rounds or entry_round in seen:
            continue
        seen.add(entry_round)
        cleaned.append({"round": entry_round, "result": entry["result"]})
    cleaned.sort(key=lambda item: item["round"])
    return {
        "version": STATE_VERSION,
        "round": round_number,
        "max_rounds": rounds,
        "tone": tone,
        "phase": "complete",
        "prompts": [],
        "answers": [],
        "history": cleaned,
        "host_session_id": None,
        "guest_session_id": None,
    }


def _valid_uuid(value: object) -> bool:
    try:
        uuid.UUID(str(value))
        return True
    except (TypeError, ValueError):
        return False


def _normalize_prompt(raw: object, tone: Tone) -> dict[str, str] | None:
    if not isinstance(raw, dict):
        return None
    known = prompt_for_tone(raw.get("id"), tone)
    if known is None or raw.get("text") != known.text:
        return None
    return known.as_payload()


def state_from_payload(
    raw: object,
    *,
    max_rounds: int = MAX_ROUNDS,
) -> dict[str, Any] | None:
    """Validate JSON read back from the database before any action uses it."""
    if not isinstance(raw, dict) or raw.get("version") != STATE_VERSION:
        return None
    phase = raw.get("phase")
    if phase not in PHASES:
        return None
    tone = normalize_tone(raw.get("tone"))
    if tone is None:
        return None
    rounds = _clamp_rounds(raw.get("max_rounds", max_rounds))
    try:
        round_number = int(raw.get("round"))
    except (TypeError, ValueError):
        return None
    if not 1 <= round_number <= rounds:
        return None

    host = raw.get("host_session_id")
    guest = raw.get("guest_session_id")
    if phase == "complete":
        if host is not None or guest is not None:
            if not (_valid_uuid(host) and _valid_uuid(guest)) or host == guest:
                return None
    else:
        if not (_valid_uuid(host) and _valid_uuid(guest)) or host == guest:
            return None
    allowed = {str(host), str(guest)} if host is not None and guest is not None else set()

    prompts_raw = raw.get("prompts") or []
    if not isinstance(prompts_raw, list):
        return None
    prompts: list[dict[str, str]] = []
    seen_prompts: set[str] = set()
    for item in prompts_raw:
        prompt = _normalize_prompt(item, tone)
        if prompt is None or prompt["id"] in seen_prompts:
            return None
        seen_prompts.add(prompt["id"])
        prompts.append(prompt)
    if prompts and len(prompts) != rounds:
        return None

    answers_raw = raw.get("answers") or []
    if not isinstance(answers_raw, list) or len(answers_raw) > 2:
        return None
    answers: list[dict[str, str]] = []
    seen_answers: set[str] = set()
    for item in answers_raw:
        if not isinstance(item, dict):
            return None
        voter = item.get("session_id")
        choice = normalize_answer(item.get("answer"))
        if (
            not _valid_uuid(voter)
            or choice is None
            or str(voter) not in allowed
            or str(voter) in seen_answers
        ):
            return None
        seen_answers.add(str(voter))
        answers.append({"session_id": str(voter), "answer": choice})

    history_raw = raw.get("history") or []
    if not isinstance(history_raw, list) or len(history_raw) > rounds:
        return None
    cleaned_history: list[dict[str, Any]] = []
    seen_rounds: set[int] = set()
    for entry in history_raw:
        if not isinstance(entry, dict):
            return None
        result = entry.get("result")
        try:
            entry_round = int(entry.get("round"))
        except (TypeError, ValueError):
            return None
        if (
            result not in ROUND_RESULTS
            or not 1 <= entry_round <= rounds
            or entry_round in seen_rounds
        ):
            return None
        seen_rounds.add(entry_round)
        cleaned_history.append({"round": entry_round, "result": result})
    cleaned_history.sort(key=lambda item: item["round"])
    if [item["round"] for item in cleaned_history] != list(
        range(1, len(cleaned_history) + 1)
    ):
        return None

    if phase == "complete":
        if prompts or answers:
            return None
        if host is not None or guest is not None:
            if not (_valid_uuid(host) and _valid_uuid(guest)) or host == guest:
                return None
    elif not prompts:
        # The invite state: no deck has been dealt and no round is open.
        if phase != "answering" or round_number != 1 or cleaned_history or answers:
            return None
    elif phase == "answering":
        if len(cleaned_history) != round_number - 1:
            return None
        if len(answers) > 1:
            return None
    elif phase == "reveal":
        if len(cleaned_history) != round_number:
            return None
        last = cleaned_history[-1]
        if last["round"] != round_number or last["result"] == "missed":
            return None
        if len(answers) != 2 or {item["session_id"] for item in answers} != allowed:
            return None
    return {
        "version": STATE_VERSION,
        "round": round_number,
        "max_rounds": rounds,
        "tone": tone,
        "phase": phase,
        "prompts": prompts,
        "answers": answers,
        "history": cleaned_history,
        "host_session_id": str(host) if host is not None else None,
        "guest_session_id": str(guest) if guest is not None else None,
    }
