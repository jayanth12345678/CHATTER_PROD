"""Pure Red Flag / Green Flag rules, deck and state transitions.

Both people see the same short relationship-behaviour statement and have ten
seconds to lock one private choice: red flag or green flag. The server owns the
deck, the clock, the private choices and the final score. Nothing in this module
touches the database or the network, so every transition can be tested without a
running app.

A game looks like this:

    voting -> (next statement | complete)

When both choices are in, the server closes the statement immediately and deals
the next one. If the clock runs out first, the statement is recorded as missed
and does not count. The final percentage is the share of both-answered
statements where the two choices matched. Choices never leave the server while
the game is open, so neither person can react to the other's answer.

`scrub_state` removes statement text, the private choices and the seats before a
closed game is stored or published. Only the counts, percentage and result
pattern survive.
"""

from __future__ import annotations

import random
import re
import uuid
from dataclasses import dataclass
from typing import Any, Literal

Choice = Literal["red", "green"]
Phase = Literal["voting", "complete"]
ResultStatus = Literal["matched", "different", "missed"]

CHOICES: tuple[Choice, ...] = ("red", "green")
PHASES = frozenset({"voting", "complete"})
RESULT_STATUSES = frozenset({"matched", "different", "missed"})
STATE_VERSION = 1
DEFAULT_ROUNDS = 6
MIN_ROUNDS = 5
MAX_ROUNDS = 7
MAX_STATEMENT_CHARS = 120
MAX_HISTORY = MAX_ROUNDS

_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True)
class Statement:
    id: str
    text: str

    def as_payload(self) -> dict[str, str]:
        return {"id": self.id, "text": self.text}


def _s(number: int, text: str) -> Statement:
    return Statement(id=f"rgf-{number:02d}", text=text)


# Curated, text-first behaviour statements. Every line is short enough to read
# in a few seconds on a phone and can honestly go either way. Nothing asks for
# a photo, a link, a location or contact details, and nothing is explicit.
STATEMENTS: tuple[Statement, ...] = (
    _s(1, "They remember the tiny thing you mentioned once."),
    _s(2, "They flirt with someone else while you're watching."),
    _s(3, "They text back within minutes, every single time."),
    _s(4, "They call you dramatic when you're upset."),
    _s(5, "They keep their phone face-down when you're together."),
    _s(6, "They make plans and then cancel at the last minute."),
    _s(7, "They apologize without adding a 'but'."),
    _s(8, "They keep score of who paid for what."),
    _s(9, "They ask how your day was and actually listen."),
    _s(10, "They go through your phone 'just to check'."),
    _s(11, "They introduce you to their friends early."),
    _s(12, "They joke about your ex at dinner."),
    _s(13, "They show up with your favourite snack."),
    _s(14, "They sulk when you want a night to yourself."),
    _s(15, "They celebrate your wins louder than you do."),
    _s(16, "They make you feel like a secret."),
    _s(17, "They tell you where they are without being asked."),
    _s(18, "They bring up your insecurities during an argument."),
    _s(19, "They make time for your friends."),
    _s(20, "They say 'we' on the second date."),
    _s(21, "They ignore you when they're angry."),
    _s(22, "They ask before they kiss you."),
    _s(23, "They keep a list of your boundaries."),
    _s(24, "They still keep their ex in close friends."),
    _s(25, "They send good morning texts just because."),
    _s(26, "They make you compete for their attention."),
    _s(27, "They plan a future but avoid the label."),
    _s(28, "They let you pick the playlist on a long drive."),
    _s(29, "They tell their friends everything about you."),
    _s(30, "They show up early and stay late."),
)

_STATEMENTS_BY_ID = {statement.id: statement for statement in STATEMENTS}


def normalize_choice(value: object) -> Choice | None:
    if isinstance(value, str) and value in CHOICES:
        return value  # type: ignore[return-value]
    return None


def statement_by_id(statement_id: object) -> Statement | None:
    if not isinstance(statement_id, str):
        return None
    return _STATEMENTS_BY_ID.get(statement_id)


def _clamp_rounds(value: object) -> int:
    try:
        rounds = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return DEFAULT_ROUNDS
    return max(1, min(rounds, MAX_ROUNDS))


def _percentage(matched: int, counted: int) -> int | None:
    if counted <= 0:
        return None
    return (matched * 100 + counted // 2) // counted


def new_state(
    host_session_id: uuid.UUID | str,
    guest_session_id: uuid.UUID | str,
    *,
    max_rounds: int = DEFAULT_ROUNDS,
) -> dict[str, Any]:
    """Create the invite-time state. `begin` deals the first statement.

    Keeping the deck empty until the guest accepts means the invite payload
    cannot leak the opening statement to someone who has not agreed to play.
    """
    rounds = _clamp_rounds(max_rounds)
    return {
        "version": STATE_VERSION,
        "round": 1,
        "max_rounds": rounds,
        "phase": "voting",
        "statements": [],
        "choices": [],
        "history": [],
        "host_session_id": str(host_session_id),
        "guest_session_id": str(guest_session_id),
        "counted_rounds": 0,
        "matched_rounds": 0,
        "match_percentage": None,
    }


def begin(
    state: dict[str, Any],
    *,
    rng: random.Random | None = None,
) -> dict[str, Any]:
    """Deal the ordered statement sequence when the guest accepts.

    The whole sequence is selected once so the round order cannot change under a
    client retry and no statement repeats inside the same game. Idempotent: a
    duplicate accept cannot redeal the deck.
    """
    if state.get("phase") != "voting":
        raise ValueError("That game has already started.")
    if state.get("statements"):
        return state
    rounds = _clamp_rounds(state.get("max_rounds"))
    generator = rng or random.SystemRandom()
    chosen = generator.sample(list(STATEMENTS), rounds)
    state["max_rounds"] = rounds
    state["round"] = 1
    state["statements"] = [statement.as_payload() for statement in chosen]
    state["choices"] = []
    state["history"] = []
    state["counted_rounds"] = 0
    state["matched_rounds"] = 0
    state["match_percentage"] = None
    return state


def current_statement(state: dict[str, Any]) -> dict[str, str] | None:
    """The only statement a client may see: the one currently on the table."""
    if state.get("phase") != "voting":
        return None
    statements = state.get("statements")
    if not isinstance(statements, list) or not statements:
        return None
    try:
        index = int(state.get("round", 1)) - 1
    except (TypeError, ValueError):
        return None
    if index < 0 or index >= len(statements):
        return None
    statement = statements[index]
    if not isinstance(statement, dict):
        return None
    statement_id = statement.get("id")
    text = statement.get("text")
    if not isinstance(statement_id, str) or not isinstance(text, str) or not text:
        return None
    return {"id": statement_id, "text": text}


def has_round(state: dict[str, Any]) -> bool:
    return current_statement(state) is not None


def closed_rounds(state: dict[str, Any]) -> int:
    history = state.get("history")
    return len(history) if isinstance(history, list) else 0


def _participants(state: dict[str, Any]) -> set[str]:
    return {
        str(state.get("host_session_id")),
        str(state.get("guest_session_id")),
    }


def _record_result(
    state: dict[str, Any],
    status: ResultStatus,
    *,
    matched: bool | None = None,
) -> None:
    history = list(state.get("history") or [])
    history.append({"round": int(state.get("round", 1)), "status": status})
    state["history"] = history
    if matched is not None:
        state["counted_rounds"] = int(state.get("counted_rounds", 0)) + 1
        if matched:
            state["matched_rounds"] = int(state.get("matched_rounds", 0)) + 1
        state["match_percentage"] = _percentage(
            int(state["matched_rounds"]), int(state["counted_rounds"])
        )


def _finish_round(state: dict[str, Any]) -> None:
    """Clear the private choices and deal the next statement or complete."""
    state["choices"] = []
    if int(state.get("round", 1)) >= _clamp_rounds(state.get("max_rounds")):
        state["phase"] = "complete"
        state["statements"] = []
        state["host_session_id"] = None
        state["guest_session_id"] = None
        return
    state["round"] = int(state.get("round", 1)) + 1


def choose(
    state: dict[str, Any],
    session_id: uuid.UUID | str,
    choice: object,
) -> dict[str, Any]:
    """Lock one person's private red/green choice.

    A choice is final for the statement. Repeating the same choice is an
    idempotent retry; changing it is rejected. The state never exposes the
    choices to the view layer; the service redacts them before publishing.
    """
    if state.get("phase") != "voting":
        raise ValueError("That game is already finished.")
    if not current_statement(state):
        raise ValueError("The first statement has not started yet.")
    sid = str(session_id)
    if sid not in _participants(state):
        raise ValueError("You are not part of this game.")
    normalized = normalize_choice(choice)
    if normalized is None:
        raise ValueError("Pick red flag or green flag.")

    choices = list(state.get("choices") or [])
    for item in choices:
        if isinstance(item, dict) and str(item.get("session_id")) == sid:
            if item.get("choice") == normalized:
                return state
            raise ValueError("Your answer is locked for this statement.")
    choices.append({"session_id": sid, "choice": normalized})
    state["choices"] = choices
    if len(choices) < 2:
        return state

    first = normalize_choice(choices[0].get("choice"))
    second = normalize_choice(choices[1].get("choice"))
    matched = first is not None and first == second
    _record_result(state, "matched" if matched else "different", matched=matched)
    _finish_round(state)
    return state


def timeout_round(state: dict[str, Any]) -> dict[str, Any]:
    """Close an expired statement as missed. A lone choice does not count."""
    if state.get("phase") != "voting" or not current_statement(state):
        raise ValueError("That statement is already over.")
    _record_result(state, "missed")
    _finish_round(state)
    return state


def is_complete(state: dict[str, Any]) -> bool:
    return state.get("phase") == "complete"


def results(state: dict[str, Any]) -> list[str]:
    history = state.get("history") or []
    return [
        entry["status"]
        for entry in history
        if isinstance(entry, dict) and entry.get("status") in RESULT_STATUSES
    ]


def scrub_state(state: dict[str, Any]) -> dict[str, Any]:
    """Remove statements, choices and seats before a closed game is stored.

    The recap keeps counts, the percentage and one result per closed statement.
    No statement text and no private choice survives.
    """
    rounds = _clamp_rounds(state.get("max_rounds"))
    try:
        round_number = int(state.get("round", 1))
    except (TypeError, ValueError):
        round_number = 1
    round_number = max(1, min(round_number, rounds))
    history: list[dict[str, Any]] = []
    for entry in state.get("history") or []:
        if not isinstance(entry, dict):
            continue
        status = entry.get("status")
        if status not in RESULT_STATUSES:
            continue
        try:
            entry_round = int(entry.get("round", 0))
        except (TypeError, ValueError):
            continue
        if 1 <= entry_round <= rounds:
            history.append({"round": entry_round, "status": status})
    counted = sum(1 for entry in history if entry["status"] in ("matched", "different"))
    matched = sum(1 for entry in history if entry["status"] == "matched")
    return {
        "version": STATE_VERSION,
        "round": round_number,
        "max_rounds": rounds,
        "phase": "complete",
        "statements": [],
        "choices": [],
        "history": history,
        "host_session_id": None,
        "guest_session_id": None,
        "counted_rounds": counted,
        "matched_rounds": matched,
        "match_percentage": _percentage(matched, counted),
    }


def _valid_uuid(value: object) -> bool:
    try:
        uuid.UUID(str(value))
        return True
    except (TypeError, ValueError):
        return False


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
        counted = int(raw.get("counted_rounds"))
        matched = int(raw.get("matched_rounds"))
    except (TypeError, ValueError):
        return None
    if not (1 <= round_number <= rounds):
        return None
    if counted < 0 or matched < 0 or matched > counted or counted > rounds:
        return None

    history_raw = raw.get("history") or []
    if not isinstance(history_raw, list) or len(history_raw) > rounds:
        return None
    history: list[dict[str, Any]] = []
    seen_rounds: set[int] = set()
    for entry in history_raw:
        if not isinstance(entry, dict):
            return None
        status = entry.get("status")
        try:
            entry_round = int(entry.get("round"))
        except (TypeError, ValueError):
            return None
        if (
            status not in RESULT_STATUSES
            or not 1 <= entry_round <= rounds
            or entry_round in seen_rounds
        ):
            return None
        seen_rounds.add(entry_round)
        history.append({"round": entry_round, "status": status})
    history.sort(key=lambda item: item["round"])
    expected_counted = sum(
        1 for entry in history if entry["status"] in ("matched", "different")
    )
    expected_matched = sum(1 for entry in history if entry["status"] == "matched")
    if expected_counted != counted or expected_matched != matched:
        return None
    if _percentage(matched, counted) != raw.get("match_percentage"):
        return None

    statements_raw = raw.get("statements") or []
    if not isinstance(statements_raw, list) or len(statements_raw) > rounds:
        return None
    statements: list[dict[str, str]] = []
    seen_statements: set[str] = set()
    for statement in statements_raw:
        if not isinstance(statement, dict):
            return None
        statement_id = statement.get("id")
        text = statement.get("text")
        if (
            not isinstance(statement_id, str)
            or not statement_id
            or len(statement_id) > 40
            or statement_id in seen_statements
            or not isinstance(text, str)
            or not text
            or len(text) > MAX_STATEMENT_CHARS
            or _CONTROL_RE.search(text)
        ):
            return None
        seen_statements.add(statement_id)
        statements.append({"id": statement_id, "text": text})

    host = raw.get("host_session_id")
    guest = raw.get("guest_session_id")
    choices_raw = raw.get("choices") or []
    if not isinstance(choices_raw, list) or len(choices_raw) > 2:
        return None
    choices: list[dict[str, str]] = []
    seen_voters: set[str] = set()
    for item in choices_raw:
        if not isinstance(item, dict):
            return None
        voter = item.get("session_id")
        choice = normalize_choice(item.get("choice"))
        if not _valid_uuid(voter) or choice is None or str(voter) in seen_voters:
            return None
        seen_voters.add(str(voter))
        choices.append({"session_id": str(voter), "choice": choice})

    if phase == "complete":
        # A closed game is either fully scrubbed or was just completed. It never
        # carries an open statement or a private choice.
        if statements or choices:
            return None
        if not (0 <= round_number <= rounds):
            return None
        if len(history) == rounds:
            if round_number != rounds:
                return None
        elif round_number != len(history) + 1:
            return None
        if host is not None or guest is not None:
            if not (_valid_uuid(host) and _valid_uuid(guest)) or host == guest:
                return None
        return {
            "version": STATE_VERSION,
            "round": round_number,
            "max_rounds": rounds,
            "phase": "complete",
            "statements": [],
            "choices": [],
            "history": history,
            "host_session_id": str(host) if host is not None else None,
            "guest_session_id": str(guest) if guest is not None else None,
            "counted_rounds": counted,
            "matched_rounds": matched,
            "match_percentage": _percentage(matched, counted),
        }

    if not (_valid_uuid(host) and _valid_uuid(guest)) or host == guest:
        return None
    if statements:
        if len(statements) != rounds:
            return None
        if len(history) != round_number - 1:
            return None
        if len(choices) > 1:
            return None
    else:
        # The invite state: no deck has been dealt and no round is open.
        if round_number != 1 or history or choices:
            return None
    for item in choices:
        if item["session_id"] not in {str(host), str(guest)}:
            return None
    return {
        "version": STATE_VERSION,
        "round": round_number,
        "max_rounds": rounds,
        "phase": "voting",
        "statements": statements,
        "choices": choices,
        "history": history,
        "host_session_id": str(host),
        "guest_session_id": str(guest),
        "counted_rounds": counted,
        "matched_rounds": matched,
        "match_percentage": _percentage(matched, counted),
    }
