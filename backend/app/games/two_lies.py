"""Pure One Truth, Two Lies rules, deck and state transitions.

Each round deals one curated topic. Both people write three short statements:
the first is their truth and the other two are lies. The server shuffles the
three before showing them to the partner, so the position never gives the answer
away. Both then get one guess at which of the partner's statements is true.
There are five rounds by default and one point per correct guess.

The whole game is server-owned. This module contains no database or network
code, so every transition can be tested on its own. `scrub_state` removes the
topic, the statement text, the guesses and the seats before a closed game is
stored or published; only scores and per-round correctness survive.
"""

from __future__ import annotations

import random
import re
import uuid
from dataclasses import dataclass
from typing import Any, Literal

Phase = Literal["writing", "guessing", "reveal", "complete"]
RoundStatus = Literal["scored", "missed"]

PHASES = frozenset({"writing", "guessing", "reveal", "complete"})
ROUND_STATUSES = frozenset({"scored", "missed"})
STATE_VERSION = 1
DEFAULT_ROUNDS = 5
MIN_ROUNDS = 3
MAX_ROUNDS = 7
STATEMENTS_PER_SET = 3
MIN_STATEMENT_CHARS = 2
MAX_STATEMENT_CHARS = 90

_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_URL_RE = re.compile(r"(?:https?://|www\.)", re.IGNORECASE)
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_HANDLE_RE = re.compile(r"(?<![\w])@[A-Za-z0-9_]{2,}")
_PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{6,}\d)")
# The game must never become a way to move the chat to another app. Keep the
# list explicit and short so ordinary words such as "signal" stay usable.
_CONTACT_RE = re.compile(
    r"\b(?:whatsapp|telegram|snapchat|instagram|discord|wechat|viber|messenger)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Topic:
    id: str
    text: str

    def as_payload(self) -> dict[str, str]:
        return {"id": self.id, "text": self.text}


def _t(number: int, text: str) -> Topic:
    return Topic(id=f"tl-{number:02d}", text=text)


# Curated, non-sensitive topics. Every line reads naturally after "about ..."
# and avoids location, money, family conflict, appearance and sexual content.
TOPICS: tuple[Topic, ...] = (
    _t(1, "your favourite food"),
    _t(2, "your worst small habit"),
    _t(3, "a hidden talent"),
    _t(4, "your first job"),
    _t(5, "a memorable trip"),
    _t(6, "your dream job"),
    _t(7, "a childhood fear"),
    _t(8, "your go-to comfort meal"),
    _t(9, "a skill you wish you had"),
    _t(10, "your most-used app"),
    _t(11, "a song you keep replaying"),
    _t(12, "your ideal Sunday"),
    _t(13, "a famous person you would meet"),
    _t(14, "your weirdest food combination"),
    _t(15, "a hobby you have dropped"),
    _t(16, "a small thing that cheers you up"),
    _t(17, "your first concert"),
    _t(18, "a pet you have had"),
    _t(19, "a rule you always break"),
    _t(20, "the last thing that made you laugh"),
)

_TOPICS_BY_ID = {topic.id: topic for topic in TOPICS}


def _clamp_rounds(value: object) -> int:
    try:
        rounds = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return DEFAULT_ROUNDS
    return max(MIN_ROUNDS, min(rounds, MAX_ROUNDS))


def normalize_statement(raw: object) -> str:
    """Trim, collapse whitespace and reject the highest-risk text.

    This is not a content filter. It keeps a statement short, single-line and
    free of links, handles and contact details so the game cannot become a way
    to exchange an address or a phone number.
    """
    if not isinstance(raw, str):
        raise ValueError("Write all three statements first.")
    # The three boxes are single-line. Reject line breaks before collapsing
    # whitespace, otherwise "line\nbreak" would silently become one sentence.
    if "\n" in raw or "\r" in raw:
        raise ValueError("Keep each statement on one line.")
    cleaned = " ".join(raw.split()).strip()
    if not cleaned:
        raise ValueError("Write all three statements first.")
    if len(cleaned) < MIN_STATEMENT_CHARS:
        raise ValueError(
            f"Each statement needs at least {MIN_STATEMENT_CHARS} characters."
        )
    if len(cleaned) > MAX_STATEMENT_CHARS:
        raise ValueError(
            f"Keep each statement under {MAX_STATEMENT_CHARS} characters."
        )
    if _CONTROL_RE.search(cleaned):
        raise ValueError("That statement has characters we cannot use.")
    if (
        _URL_RE.search(cleaned)
        or _EMAIL_RE.search(cleaned)
        or _HANDLE_RE.search(cleaned)
        or _PHONE_RE.search(cleaned)
        or _CONTACT_RE.search(cleaned)
    ):
        raise ValueError("No links, handles, or contact details in the game.")
    return cleaned


def new_state(
    host_session_id: uuid.UUID | str,
    guest_session_id: uuid.UUID | str,
    *,
    max_rounds: int = DEFAULT_ROUNDS,
) -> dict[str, Any]:
    """Create the invite-time state. `begin` deals the topics on accept.

    Keeping the topic deck empty until the guest accepts means the invite payload
    cannot reveal the first topic to someone who has not agreed to play.
    """
    return {
        "version": STATE_VERSION,
        "round": 1,
        "max_rounds": _clamp_rounds(max_rounds),
        "phase": "writing",
        "topics": [],
        "sets": {},
        "guesses": [],
        "history": [],
        "host_session_id": str(host_session_id),
        "guest_session_id": str(guest_session_id),
        "host_score": 0,
        "guest_score": 0,
    }


def begin(
    state: dict[str, Any],
    *,
    rng: random.Random | None = None,
) -> dict[str, Any]:
    """Deal the ordered topic sequence when the guest accepts.

    The whole sequence is chosen once so a retry cannot reshuffle the game, and
    no topic repeats inside one game. Idempotent: a duplicate accept cannot
    redeal the deck.
    """
    if state.get("phase") != "writing":
        raise ValueError("That game has already started.")
    if state.get("topics"):
        return state
    rounds = _clamp_rounds(state.get("max_rounds"))
    generator = rng or random.SystemRandom()
    chosen = generator.sample(list(TOPICS), rounds)
    state["max_rounds"] = rounds
    state["round"] = 1
    state["topics"] = [topic.as_payload() for topic in chosen]
    state["sets"] = {}
    state["guesses"] = []
    state["history"] = []
    state["host_score"] = 0
    state["guest_score"] = 0
    return state


def current_topic(state: dict[str, Any]) -> dict[str, str] | None:
    """The only topic text a client may see for the current round."""
    if state.get("phase") == "complete":
        return None
    topics = state.get("topics")
    if not isinstance(topics, list) or not topics:
        return None
    try:
        index = int(state.get("round", 1)) - 1
    except (TypeError, ValueError):
        return None
    if index < 0 or index >= len(topics):
        return None
    topic = topics[index]
    if not isinstance(topic, dict):
        return None
    topic_id = topic.get("id")
    text = topic.get("text")
    if not isinstance(topic_id, str) or not isinstance(text, str) or not text:
        return None
    return {"id": topic_id, "text": text}


def _participants(state: dict[str, Any]) -> set[str]:
    host = state.get("host_session_id")
    guest = state.get("guest_session_id")
    return {str(item) for item in (host, guest) if item is not None}


def _partner_id(state: dict[str, Any], session_id: str) -> str | None:
    host = state.get("host_session_id")
    guest = state.get("guest_session_id")
    if host is None or guest is None:
        return None
    if str(host) == session_id:
        return str(guest)
    if str(guest) == session_id:
        return str(host)
    return None


def _sets(state: dict[str, Any]) -> dict[str, Any]:
    sets = state.get("sets")
    return sets if isinstance(sets, dict) else {}


def submitted_session_ids(state: dict[str, Any]) -> list[str]:
    return [str(item) for item in _sets(state)]


def guessed_session_ids(state: dict[str, Any]) -> list[str]:
    guesses = state.get("guesses")
    if not isinstance(guesses, list):
        return []
    return [
        str(item["session_id"])
        for item in guesses
        if isinstance(item, dict) and item.get("session_id")
    ]


def _find_guess(state: dict[str, Any], session_id: str) -> dict[str, Any] | None:
    guesses = state.get("guesses")
    if not isinstance(guesses, list):
        return None
    for item in guesses:
        if isinstance(item, dict) and str(item.get("session_id")) == session_id:
            return item
    return None


def _statement_ids(statement_set: dict[str, Any]) -> set[str]:
    statements = statement_set.get("statements")
    if not isinstance(statements, list):
        return set()
    return {
        str(item["id"])
        for item in statements
        if isinstance(item, dict) and item.get("id")
    }


def submit(
    state: dict[str, Any],
    session_id: uuid.UUID | str,
    statements: object,
    *,
    rng: random.Random | None = None,
) -> dict[str, Any]:
    """Lock one person's three statements: truth first, then two lies.

    The three entries are re-ordered randomly before storage. `truth_id` is
    server-only until the reveal, and the partner never sees the writing state.
    """
    if state.get("phase") != "writing":
        raise ValueError("That round is not open for writing.")
    if not current_topic(state):
        raise ValueError("The first topic has not started yet.")
    sid = str(session_id)
    if sid not in _participants(state):
        raise ValueError("You are not part of this game.")
    if sid in _sets(state):
        raise ValueError("Your three statements are already locked.")
    if not isinstance(statements, (list, tuple)) or len(statements) != STATEMENTS_PER_SET:
        raise ValueError("Write all three statements first.")

    cleaned = [normalize_statement(item) for item in statements]
    folded = [item.casefold() for item in cleaned]
    if len(set(folded)) != STATEMENTS_PER_SET:
        raise ValueError("Make all three statements different.")

    entries = [
        {"text": cleaned[0], "truth": True},
        {"text": cleaned[1], "truth": False},
        {"text": cleaned[2], "truth": False},
    ]
    generator = rng or random.SystemRandom()
    generator.shuffle(entries)

    stored: list[dict[str, str]] = []
    truth_id: str | None = None
    for index, entry in enumerate(entries, start=1):
        statement_id = f"s{index}"
        stored.append({"id": statement_id, "text": entry["text"]})
        if entry["truth"]:
            truth_id = statement_id

    sets = dict(_sets(state))
    sets[sid] = {"statements": stored, "truth_id": truth_id}
    state["sets"] = sets
    state["guesses"] = []

    participants = _participants(state)
    if participants and participants <= set(sets):
        state["phase"] = "guessing"
    return state


def _score_round(state: dict[str, Any]) -> None:
    """Resolve the open guessing round from the guesses already stored."""
    host = str(state.get("host_session_id"))
    guest = str(state.get("guest_session_id"))
    sets = _sets(state)
    host_correct = False
    guest_correct = False

    guest_set = sets.get(guest)
    host_guess = _find_guess(state, host)
    if isinstance(guest_set, dict) and host_guess is not None:
        host_correct = str(host_guess.get("statement_id")) == str(
            guest_set.get("truth_id")
        )

    host_set = sets.get(host)
    guest_guess = _find_guess(state, guest)
    if isinstance(host_set, dict) and guest_guess is not None:
        guest_correct = str(guest_guess.get("statement_id")) == str(
            host_set.get("truth_id")
        )

    if host_correct:
        state["host_score"] = int(state.get("host_score", 0)) + 1
    if guest_correct:
        state["guest_score"] = int(state.get("guest_score", 0)) + 1

    history = list(state.get("history") or [])
    history.append(
        {
            "round": int(state.get("round", 1)),
            "host_correct": host_correct,
            "guest_correct": guest_correct,
            "status": "scored",
        }
    )
    state["history"] = history
    state["phase"] = "reveal"


def guess(
    state: dict[str, Any],
    session_id: uuid.UUID | str,
    statement_id: object,
) -> dict[str, Any]:
    """Lock one guess at which of the partner's statements is true.

    Repeating the same guess is an idempotent retry; changing it is rejected.
    When both guesses are in, the round is scored immediately.
    """
    if state.get("phase") != "guessing":
        raise ValueError("That round is not open for guessing.")
    sid = str(session_id)
    partner = _partner_id(state, sid)
    if partner is None:
        raise ValueError("You are not part of this game.")
    target = _sets(state).get(partner)
    if not isinstance(target, dict):
        raise ValueError("Your partner's statements are not ready.")
    if not isinstance(statement_id, str) or statement_id not in _statement_ids(target):
        raise ValueError("Pick one of your partner's three statements.")

    existing = _find_guess(state, sid)
    if existing is not None:
        if str(existing.get("statement_id")) == statement_id:
            return state
        raise ValueError("Your guess is locked for this round.")

    guesses = list(state.get("guesses") or [])
    guesses.append({"session_id": sid, "statement_id": statement_id})
    state["guesses"] = guesses
    if len(guesses) >= 2:
        _score_round(state)
    return state


def _record_missed(state: dict[str, Any]) -> None:
    history = list(state.get("history") or [])
    history.append(
        {
            "round": int(state.get("round", 1)),
            "host_correct": False,
            "guest_correct": False,
            "status": "missed",
        }
    )
    state["history"] = history


def _advance(state: dict[str, Any]) -> None:
    rounds = _clamp_rounds(state.get("max_rounds"))
    state["sets"] = {}
    state["guesses"] = []
    if int(state.get("round", 1)) >= rounds:
        state["phase"] = "complete"
        state["topics"] = []
        state["host_session_id"] = None
        state["guest_session_id"] = None
        return
    state["round"] = int(state.get("round", 1)) + 1
    state["phase"] = "writing"


def timeout_round(state: dict[str, Any]) -> dict[str, Any]:
    """Close an expired phase without freezing the game."""
    phase = state.get("phase")
    if phase == "writing":
        _record_missed(state)
        state["sets"] = {}
        state["guesses"] = []
        _advance(state)
    elif phase == "guessing":
        _score_round(state)
    elif phase == "reveal":
        _advance(state)
    else:
        raise ValueError("That round is already over.")
    return state


def is_complete(state: dict[str, Any]) -> bool:
    return state.get("phase") == "complete"


def history(state: dict[str, Any]) -> list[dict[str, Any]]:
    raw = state.get("history")
    return [dict(item) for item in raw if isinstance(item, dict)] if isinstance(raw, list) else []


def scrub_state(state: dict[str, Any]) -> dict[str, Any]:
    """Remove topics, statements, guesses and seats before a closed game.

    Scores and one correctness row per closed round survive so the recap can
    still show how each person read the other. No statement text or topic is
    kept.
    """
    rounds = _clamp_rounds(state.get("max_rounds"))
    cleaned: list[dict[str, Any]] = []
    seen: set[int] = set()
    for entry in state.get("history") or []:
        if not isinstance(entry, dict):
            continue
        status = entry.get("status")
        if status not in ROUND_STATUSES:
            continue
        try:
            entry_round = int(entry.get("round", 0))
        except (TypeError, ValueError):
            continue
        if not 1 <= entry_round <= rounds or entry_round in seen:
            continue
        seen.add(entry_round)
        cleaned.append(
            {
                "round": entry_round,
                "host_correct": entry.get("host_correct") is True,
                "guest_correct": entry.get("guest_correct") is True,
                "status": status,
            }
        )
    cleaned.sort(key=lambda item: item["round"])
    host_score = sum(1 for item in cleaned if item["host_correct"])
    guest_score = sum(1 for item in cleaned if item["guest_correct"])
    return {
        "version": STATE_VERSION,
        "round": max(1, min(len(cleaned), rounds)),
        "max_rounds": rounds,
        "phase": "complete",
        "topics": [],
        "sets": {},
        "guesses": [],
        "history": cleaned,
        "host_session_id": None,
        "guest_session_id": None,
        "host_score": host_score,
        "guest_score": guest_score,
    }


def _valid_uuid(value: object) -> bool:
    try:
        uuid.UUID(str(value))
        return True
    except (TypeError, ValueError):
        return False


def _normalize_topic(raw: object) -> dict[str, str] | None:
    if not isinstance(raw, dict):
        return None
    topic_id = raw.get("id")
    text = raw.get("text")
    known = _TOPICS_BY_ID.get(topic_id) if isinstance(topic_id, str) else None
    if known is None or text != known.text:
        return None
    return known.as_payload()


def _normalize_set(raw: object) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    statements_raw = raw.get("statements")
    if not isinstance(statements_raw, list) or len(statements_raw) != STATEMENTS_PER_SET:
        return None
    statements: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    seen_text: set[str] = set()
    for item in statements_raw:
        if not isinstance(item, dict):
            return None
        statement_id = item.get("id")
        text = item.get("text")
        if (
            not isinstance(statement_id, str)
            or not re.fullmatch(r"s[1-3]", statement_id)
            or statement_id in seen_ids
            or not isinstance(text, str)
        ):
            return None
        try:
            cleaned = normalize_statement(text)
        except ValueError:
            return None
        if cleaned.casefold() in seen_text:
            return None
        seen_ids.add(statement_id)
        seen_text.add(cleaned.casefold())
        statements.append({"id": statement_id, "text": cleaned})
    truth_id = raw.get("truth_id")
    if truth_id not in seen_ids:
        return None
    return {"statements": statements, "truth_id": truth_id}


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
    rounds = _clamp_rounds(raw.get("max_rounds", max_rounds))
    try:
        round_number = int(raw.get("round"))
        host_score = int(raw.get("host_score"))
        guest_score = int(raw.get("guest_score"))
    except (TypeError, ValueError):
        return None
    if not 1 <= round_number <= rounds:
        return None
    if not 0 <= host_score <= rounds or not 0 <= guest_score <= rounds:
        return None

    history_raw = raw.get("history") or []
    if not isinstance(history_raw, list) or len(history_raw) > rounds:
        return None
    history: list[dict[str, Any]] = []
    for entry in history_raw:
        if not isinstance(entry, dict):
            return None
        status = entry.get("status")
        host_correct = entry.get("host_correct")
        guest_correct = entry.get("guest_correct")
        if (
            status not in ROUND_STATUSES
            or not isinstance(host_correct, bool)
            or not isinstance(guest_correct, bool)
        ):
            return None
        try:
            entry_round = int(entry.get("round"))
        except (TypeError, ValueError):
            return None
        if not 1 <= entry_round <= rounds:
            return None
        if status == "missed" and (host_correct or guest_correct):
            return None
        history.append(
            {
                "round": entry_round,
                "host_correct": host_correct,
                "guest_correct": guest_correct,
                "status": status,
            }
        )
    history.sort(key=lambda item: item["round"])
    if [item["round"] for item in history] != list(range(1, len(history) + 1)):
        return None
    if sum(1 for item in history if item["host_correct"]) != host_score:
        return None
    if sum(1 for item in history if item["guest_correct"]) != guest_score:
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
        if str(host) == str(guest):
            return None
        if guest is None:
            return None

    topics_raw = raw.get("topics") or []
    if not isinstance(topics_raw, list):
        return None
    topics: list[dict[str, str]] = []
    seen_topics: set[str] = set()
    for item in topics_raw:
        topic = _normalize_topic(item)
        if topic is None or topic["id"] in seen_topics:
            return None
        seen_topics.add(topic["id"])
        topics.append(topic)
    if topics and len(topics) != rounds:
        return None

    sets_raw = raw.get("sets") or {}
    if not isinstance(sets_raw, dict):
        return None
    sets: dict[str, dict[str, Any]] = {}
    allowed = {str(host), str(guest)} if host is not None and guest is not None else set()
    for key, value in sets_raw.items():
        if str(key) not in allowed:
            return None
        normalized = _normalize_set(value)
        if normalized is None:
            return None
        sets[str(key)] = normalized

    guesses_raw = raw.get("guesses") or []
    if not isinstance(guesses_raw, list) or len(guesses_raw) > 2:
        return None
    guesses: list[dict[str, str]] = []
    seen_guessers: set[str] = set()
    for item in guesses_raw:
        if not isinstance(item, dict):
            return None
        voter = item.get("session_id")
        statement_id = item.get("statement_id")
        if not _valid_uuid(voter) or not isinstance(statement_id, str):
            return None
        voter_key = str(voter)
        if voter_key not in allowed or voter_key in seen_guessers:
            return None
        partner = str(guest) if voter_key == str(host) else str(host)
        target = sets.get(partner)
        if target is None or statement_id not in _statement_ids(target):
            return None
        seen_guessers.add(voter_key)
        guesses.append({"session_id": voter_key, "statement_id": statement_id})

    if phase == "writing":
        if len(sets) > 1 or guesses:
            return None
        if not topics:
            if round_number != 1 or history or sets:
                return None
        elif len(history) != round_number - 1 or current_topic(
            {"phase": "writing", "round": round_number, "topics": topics}
        ) is None:
            return None
    elif phase == "guessing":
        if set(sets) != allowed or len(guesses) > 1:
            return None
        if len(topics) != rounds or len(history) != round_number - 1:
            return None
        if current_topic(
            {"phase": "guessing", "round": round_number, "topics": topics}
        ) is None:
            return None
    elif phase == "reveal":
        if set(sets) != allowed:
            return None
        if len(topics) != rounds or len(history) != round_number:
            return None
        last = history[-1]
        if last["round"] != round_number or last["status"] != "scored":
            return None
        host_guess = next(
            (item for item in guesses if item["session_id"] == str(host)), None
        )
        guest_guess = next(
            (item for item in guesses if item["session_id"] == str(guest)), None
        )
        expected_host = (
            host_guess is not None
            and host_guess["statement_id"] == sets[str(guest)]["truth_id"]
        )
        expected_guest = (
            guest_guess is not None
            and guest_guess["statement_id"] == sets[str(host)]["truth_id"]
        )
        if expected_host != last["host_correct"]:
            return None
        if expected_guest != last["guest_correct"]:
            return None
    elif phase == "complete":
        if sets or guesses or topics:
            return None
        if round_number != max(1, len(history)):
            return None

    return {
        "version": STATE_VERSION,
        "round": round_number,
        "max_rounds": rounds,
        "phase": phase,
        "topics": topics,
        "sets": sets,
        "guesses": guesses,
        "history": history,
        "host_session_id": str(host) if host is not None else None,
        "guest_session_id": str(guest) if guest is not None else None,
        "host_score": host_score,
        "guest_score": guest_score,
    }
