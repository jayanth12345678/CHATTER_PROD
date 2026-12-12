"""Pure Guess the Drawing rules, word deck and state transitions.

Two people alternate as artist and guesser. The artist gets a secret word and
draws on a shared canvas; the guesser types answers. A correct guess closes the
round and scores the guesser; a timed-out or skipped round closes as missed.
Roles swap every round and the higher total wins.

The whole game is server-owned. This module contains no database or network
code, so every transition can be tested on its own. The secret word is kept in
state but is only put on the wire for the artist (targeted event or reconnect
snapshot) or for both people once the reveal opens. Drawings, guesses and words
are erased by `scrub_state` before a closed game is stored or published.

Coordinates are normalised to 0..1000 on both axes so a drawing replays the
same on a phone and a desktop. A stroke is one complete polyline; live chunks
are relayed by the socket layer and never stored, which keeps a long drawing
session cheap without losing the final picture.
"""

from __future__ import annotations

import random
import re
import uuid
from dataclasses import dataclass
from typing import Any, Literal

Phase = Literal["drawing", "reveal", "complete"]
RevealReason = Literal["guessed", "missed", "skipped"]
Tool = Literal["pen", "eraser"]

PHASES = frozenset({"drawing", "reveal", "complete"})
REVEAL_REASONS = frozenset({"guessed", "missed", "skipped"})
TOOLS = frozenset({"pen", "eraser"})
STATE_VERSION = 1

DEFAULT_ROUNDS = 4
MIN_ROUNDS = 2
MAX_ROUNDS = 6

DEFAULT_DRAWING_SECONDS = 60
MIN_GUESS_CHARS = 2
MAX_GUESS_CHARS = 40
MAX_GUESSES = 40
MAX_STROKES = 160
MAX_POINTS_TOTAL = 8000
MAX_POINTS_PER_STROKE = 600
MAX_STROKE_ID = 5000

# A small fixed palette keeps the wire contract, the server and the canvas
# toolbar in lockstep. The paper is always light, so these inks read in every
# theme.
COLORS: tuple[str, ...] = (
    "#17160f",
    "#e0533d",
    "#e8a200",
    "#1f8a5b",
    "#2d63ff",
    "#7c4dff",
    "#d63384",
)
WIDTHS: tuple[int, ...] = (4, 10, 20)

_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_URL_RE = re.compile(r"(?:https?://|www\.)", re.IGNORECASE)
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_HANDLE_RE = re.compile(r"(?<![\w])@[A-Za-z0-9_]{2,}")
_PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{6,}\d)")
_CONTACT_RE = re.compile(
    r"\b(?:whatsapp|telegram|snapchat|instagram|discord|wechat|viber|messenger)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Word:
    id: str
    text: str
    category: str
    aliases: tuple[str, ...] = ()

    def as_payload(self) -> dict[str, str]:
        return {"id": self.id, "text": self.text, "category": self.category}


def _w(
    number: int,
    text: str,
    category: str,
    *aliases: str,
) -> Word:
    return Word(
        id=f"gd-{number:02d}",
        text=text,
        category=category,
        aliases=tuple(alias.lower() for alias in aliases),
    )


# Curated, drawable and safe for an anonymous 18+ chat. No people, brands,
# locations or anything that invites a real identity into the game.
WORDS: tuple[Word, ...] = (
    _w(1, "pizza", "Food", "slice", "pizza slice"),
    _w(2, "cat", "Animal", "kitten", "kitty"),
    _w(3, "umbrella", "Object", "parasol"),
    _w(4, "rocket", "Object", "spaceship", "space rocket"),
    _w(5, "bicycle", "Object", "bike"),
    _w(6, "ice cream", "Food", "icecream", "ice cream cone", "cone"),
    _w(7, "cactus", "Nature", "cacti"),
    _w(8, "ghost", "Character", "spirit"),
    _w(9, "guitar", "Object", "electric guitar"),
    _w(10, "coffee", "Food", "coffee cup", "cup of coffee", "mug"),
    _w(11, "snowman", "Nature", "snow man"),
    _w(12, "balloon", "Object", "balloons"),
    _w(13, "pancake", "Food", "pancakes", "hotcake"),
    _w(14, "robot", "Character", "android"),
    _w(15, "fish", "Animal", "goldfish"),
    _w(16, "flower", "Nature", "bloom", "blossom"),
    _w(17, "mushroom", "Nature", "toadstool"),
    _w(18, "skateboard", "Object", "skate board"),
    _w(19, "camera", "Object", "photo camera"),
    _w(20, "moon", "Nature", "crescent moon"),
    _w(21, "crab", "Animal"),
    _w(22, "donut", "Food", "doughnut"),
    _w(23, "teapot", "Object", "tea pot", "kettle"),
    _w(24, "dragon", "Character"),
    _w(25, "rainbow", "Nature"),
    _w(26, "volcano", "Nature"),
    _w(27, "cupcake", "Food", "cup cake"),
    _w(28, "octopus", "Animal"),
    _w(29, "lantern", "Object", "paper lantern"),
    _w(30, "kite", "Object"),
    _w(31, "turtle", "Animal", "tortoise"),
    _w(32, "hamburger", "Food", "burger", "hamburger"),
    _w(33, "banana", "Food", "bananas"),
    _w(34, "snail", "Animal"),
    _w(35, "anchor", "Object", "ship anchor"),
    _w(36, "alarm clock", "Object", "alarmclock", "clock"),
    _w(37, "book", "Object", "open book"),
    _w(38, "candle", "Object", "candles"),
    _w(39, "cloud", "Nature", "clouds"),
    _w(40, "diamond", "Object", "gem", "jewel"),
    _w(41, "drum", "Object", "drum kit"),
    _w(42, "envelope", "Object", "letter", "mail"),
    _w(43, "firetruck", "Object", "fire truck", "fire engine"),
    _w(44, "headphones", "Object", "head phones", "earphones"),
    _w(45, "helicopter", "Object", "chopper"),
    _w(46, "hot air balloon", "Object", "hotairballoon", "balloon"),
    _w(47, "jellyfish", "Animal", "jelly fish"),
    _w(48, "key", "Object", "keys"),
    _w(49, "ladybug", "Animal", "ladybird", "lady bug"),
    _w(50, "lighthouse", "Place", "light house"),
    _w(51, "magnet", "Object", "horseshoe magnet"),
    _w(52, "microphone", "Object", "mic", "mike"),
    _w(53, "mountain", "Nature", "mountains"),
    _w(54, "pencil", "Object", "pencil crayon"),
    _w(55, "penguin", "Animal", "penguins"),
    _w(56, "potion", "Object", "magic potion", "bottle"),
    _w(57, "pretzel", "Food", "pretzels"),
    _w(58, "pyramid", "Place", "pyramids"),
    _w(59, "sandwich", "Food", "sandwhich"),
    _w(60, "saxophone", "Object", "sax"),
    _w(61, "scissors", "Object", "scissor"),
    _w(62, "shark", "Animal", "sharks"),
    _w(63, "ship", "Object", "boat", "sailboat", "sailing ship"),
    _w(64, "sloth", "Animal", "sloths"),
    _w(65, "smile", "Action", "smiley", "smile face", "happy face"),
    _w(66, "snake", "Animal", "serpent"),
    _w(67, "spider", "Animal", "spiders"),
    _w(68, "star", "Nature", "stars", "star shape"),
    _w(69, "strawberry", "Food", "strawberries"),
    _w(70, "sun", "Nature", "sunny", "sunshine"),
    _w(71, "sword", "Object", "swords"),
    _w(72, "tent", "Place", "camping tent"),
    _w(73, "toothbrush", "Object", "tooth brush"),
    _w(74, "traffic light", "Object", "trafficlight", "stoplight"),
    _w(75, "train", "Object", "locomotive", "steam train"),
    _w(76, "tree", "Nature", "trees"),
    _w(77, "trophy", "Object", "award"),
    _w(78, "tv", "Object", "television", "telly"),
    _w(79, "unicorn", "Character"),
    _w(80, "watermelon", "Food", "melon"),
    _w(81, "whale", "Animal", "whales"),
    _w(82, "windmill", "Place", "wind mill"),
    _w(83, "wizard hat", "Object", "wizardhat", "magic hat"),
    _w(84, "yarn", "Object", "wool", "yarn ball"),
)

_WORDS_BY_ID = {word.id: word for word in WORDS}


def normalize_rounds(value: object) -> int:
    try:
        rounds = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return DEFAULT_ROUNDS
    return max(MIN_ROUNDS, min(rounds, MAX_ROUNDS))


def normalize_guess(raw: object) -> str:
    """Trim, collapse and reject text that turns a guess into a contact card.

    This is not a content filter. It keeps one short line free of links,
    handles and phone numbers so the game cannot become a way to move the chat
    somewhere else.
    """
    if not isinstance(raw, str):
        raise ValueError("Type a guess first.")
    if "\n" in raw or "\r" in raw:
        raise ValueError("Keep your guess on one line.")
    cleaned = " ".join(raw.split()).strip()
    if not cleaned:
        raise ValueError("Type a guess first.")
    if len(cleaned) < MIN_GUESS_CHARS:
        raise ValueError("That guess is too short.")
    if len(cleaned) > MAX_GUESS_CHARS:
        raise ValueError(f"Keep guesses under {MAX_GUESS_CHARS} characters.")
    if (
        _URL_RE.search(cleaned)
        or _EMAIL_RE.search(cleaned)
        or _HANDLE_RE.search(cleaned)
        or _PHONE_RE.search(cleaned)
        or _CONTACT_RE.search(cleaned)
    ):
        raise ValueError("Keep guesses to the drawing, without links or contacts.")
    if _CONTROL_RE.search(cleaned):
        raise ValueError("That guess has an unsupported character.")
    return cleaned


def _normalize_answer(raw: str) -> str:
    lowered = raw.lower().strip()
    lowered = re.sub(r"[^a-z0-9]+", " ", lowered)
    cleaned = " ".join(lowered.split())
    for article in ("a ", "an ", "the "):
        if cleaned.startswith(article):
            cleaned = cleaned[len(article) :]
            break
    return cleaned


def _matches(word: Word, guess: str) -> bool:
    candidate = _normalize_answer(guess)
    options = {_normalize_answer(word.text)}
    options.update(_normalize_answer(alias) for alias in word.aliases)
    if candidate in options:
        return True
    # "icecream" and "ice cream" should both land.
    compact = candidate.replace(" ", "")
    return any(compact == option.replace(" ", "") for option in options)


def _as_int(value: object, fallback: int = 0) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return fallback


def _as_uuid(value: object) -> str | None:
    try:
        return str(uuid.UUID(str(value)))
    except (TypeError, ValueError, AttributeError):
        return None


def _as_float(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def pick_word(
    used_word_ids: list[str] | tuple[str, ...] | set[str],
    rng: random.Random | None = None,
) -> Word:
    """Deal an unused word, resetting the pool only if the deck is exhausted."""
    used = set(used_word_ids)
    pool = [word for word in WORDS if word.id not in used]
    if not pool:
        pool = list(WORDS)
    return (rng or random).choice(pool)


def new_state(
    host_session_id: uuid.UUID | str,
    guest_session_id: uuid.UUID | str,
    *,
    max_rounds: int = DEFAULT_ROUNDS,
) -> dict[str, Any]:
    """An invite state. No word is dealt until the guest accepts."""
    host = str(host_session_id)
    guest = str(guest_session_id)
    return {
        "version": STATE_VERSION,
        "phase": "drawing",
        "round": 1,
        "max_rounds": normalize_rounds(max_rounds),
        "host_session_id": host,
        "guest_session_id": guest,
        "artist_session_id": host,
        "guesser_session_id": guest,
        "round_started_at": None,
        "word_id": None,
        "word": None,
        "category": None,
        "strokes": [],
        "guesses": [],
        "host_score": 0,
        "guest_score": 0,
        "reveal_reason": None,
        "guessed_by_session_id": None,
        "round_points": 0,
        "used_word_ids": [],
        "history": [],
    }


def begin(
    state: dict[str, Any],
    *,
    now_epoch: float,
    word: Word | None = None,
) -> dict[str, Any]:
    """Deal the opening word and start the round clock."""
    return _start_round(state, now_epoch=now_epoch, word=word)


def _start_round(
    state: dict[str, Any],
    *,
    now_epoch: float,
    word: Word | None,
) -> dict[str, Any]:
    chosen = word or pick_word(state.get("used_word_ids") or [])
    if chosen.id not in _WORDS_BY_ID:
        raise ValueError("That word is not in the deck.")
    state["phase"] = "drawing"
    state["round_started_at"] = float(now_epoch)
    state["word_id"] = chosen.id
    state["word"] = chosen.text
    state["category"] = chosen.category
    state["strokes"] = []
    state["guesses"] = []
    state["reveal_reason"] = None
    state["guessed_by_session_id"] = None
    state["round_points"] = 0
    used = list(state.get("used_word_ids") or [])
    if chosen.id not in used:
        used.append(chosen.id)
    state["used_word_ids"] = used[-len(WORDS) :]
    return state


def current_word(state: dict[str, Any]) -> Word | None:
    return _WORDS_BY_ID.get(str(state.get("word_id") or ""))


def is_complete(state: dict[str, Any]) -> bool:
    return state.get("phase") == "complete"


def closed_rounds(state: dict[str, Any]) -> int:
    return len(state.get("history") or [])


def word_length(state: dict[str, Any]) -> int:
    word = state.get("word")
    if not isinstance(word, str):
        return 0
    return sum(1 for char in word if char.isalnum())


def hint_for(
    state: dict[str, Any],
    *,
    now_epoch: float,
    drawing_seconds: int = DEFAULT_DRAWING_SECONDS,
) -> str:
    """A masked hint. The first letter appears halfway through the round."""
    word = state.get("word")
    if not isinstance(word, str) or not word:
        return ""
    if state.get("phase") == "reveal":
        return word.upper()
    started = _as_float(state.get("round_started_at"))
    reveal_first = bool(
        started is not None
        and drawing_seconds > 0
        and (now_epoch - started) >= drawing_seconds / 2
    )
    parts: list[str] = []
    for part in word.split(" "):
        letters: list[str] = []
        for index, char in enumerate(part):
            if not char.isalnum():
                letters.append(char)
            elif index == 0 and reveal_first:
                letters.append(char.upper())
            else:
                letters.append("_")
        parts.append(" ".join(letters))
    return "   ".join(parts)


def _points(value: object) -> list[list[int]]:
    if not isinstance(value, (list, tuple)):
        raise ValueError("A stroke needs points.")
    cleaned: list[list[int]] = []
    for point in value:
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise ValueError("A point needs two coordinates.")
        x, y = point
        if isinstance(x, bool) or isinstance(y, bool):
            raise ValueError("Coordinates must be numbers.")
        try:
            px = max(0, min(1000, int(round(float(x)))))
            py = max(0, min(1000, int(round(float(y)))))
        except (TypeError, ValueError, OverflowError):
            raise ValueError("Coordinates must be numbers.") from None
        if cleaned and cleaned[-1] == [px, py]:
            continue
        cleaned.append([px, py])
    if not cleaned:
        raise ValueError("A stroke needs at least one point.")
    return cleaned


def _assert_artist_drawing(state: dict[str, Any], session_id: uuid.UUID | str) -> None:
    if state.get("phase") != "drawing":
        raise ValueError("The drawing is closed.")
    if str(session_id) != state.get("artist_session_id"):
        raise ValueError("Only the artist can draw this round.")


def _assert_guesser_drawing(state: dict[str, Any], session_id: uuid.UUID | str) -> None:
    if state.get("phase") != "drawing":
        raise ValueError("That round is already over.")
    if str(session_id) != state.get("guesser_session_id"):
        raise ValueError("Only the guesser can guess.")


def _validate_style(color: str, width: int, tool: str) -> None:
    if color not in COLORS:
        raise ValueError("Use one of the drawing colours.")
    if width not in WIDTHS:
        raise ValueError("Use one of the brush sizes.")
    if tool not in TOOLS:
        raise ValueError("Use the pen or the eraser.")


def add_stroke(
    state: dict[str, Any],
    session_id: uuid.UUID | str,
    *,
    stroke_id: int,
    color: str,
    width: int,
    tool: str,
    points: object,
) -> tuple[dict[str, Any], bool]:
    """Commit one finished stroke. A repeated id is a harmless no-op."""
    _assert_artist_drawing(state, session_id)
    _validate_style(color, width, tool)
    if stroke_id < 0 or stroke_id > MAX_STROKE_ID:
        raise ValueError("That stroke id is out of range.")
    strokes = state.get("strokes") or []
    if any(item.get("id") == stroke_id for item in strokes):
        return state, False
    last_id = _as_int(strokes[-1].get("id"), -1) if strokes else -1
    if stroke_id <= last_id:
        raise ValueError("That stroke arrived out of order.")
    if len(strokes) >= MAX_STROKES:
        raise ValueError("The canvas is full. Undo or clear a little.")
    clean = _points(points)
    if len(clean) > MAX_POINTS_PER_STROKE:
        clean = clean[:MAX_POINTS_PER_STROKE]
    total = sum(len(item.get("points") or []) for item in strokes)
    if total + len(clean) > MAX_POINTS_TOTAL:
        raise ValueError("That drawing is too detailed. Undo or clear a little.")
    strokes.append(
        {
            "id": stroke_id,
            "color": color,
            "width": width,
            "tool": tool,
            "points": clean,
        }
    )
    state["strokes"] = strokes
    return state, True


def undo_stroke(state: dict[str, Any], session_id: uuid.UUID | str) -> int:
    """Remove the last committed stroke and return its id."""
    _assert_artist_drawing(state, session_id)
    strokes = state.get("strokes") or []
    if not strokes:
        raise ValueError("There is nothing to undo.")
    removed = strokes.pop()
    state["strokes"] = strokes
    return _as_int(removed.get("id"), -1)


def clear_strokes(state: dict[str, Any], session_id: uuid.UUID | str) -> bool:
    _assert_artist_drawing(state, session_id)
    if not state.get("strokes"):
        return False
    state["strokes"] = []
    return True


def guess(
    state: dict[str, Any],
    session_id: uuid.UUID | str,
    raw_text: object,
    *,
    now_epoch: float,
    drawing_seconds: int = DEFAULT_DRAWING_SECONDS,
) -> tuple[dict[str, Any], bool]:
    """Check one guess and close the round on a match."""
    _assert_guesser_drawing(state, session_id)
    text = normalize_guess(raw_text)
    guesses = state.get("guesses") or []
    if len(guesses) >= MAX_GUESSES:
        raise ValueError("That is quite enough guesses. Let the clock finish.")
    word = current_word(state)
    if word is None:
        raise ValueError("That round has no word.")
    correct = _matches(word, text)
    guesses.append(
        {"session_id": str(session_id), "text": text, "correct": correct}
    )
    state["guesses"] = guesses
    if not correct:
        return state, False

    started = _as_float(state.get("round_started_at"))
    elapsed = max(0.0, now_epoch - started) if started is not None else 0.0
    remaining = max(0.0, float(drawing_seconds) - elapsed)
    points = 100
    if drawing_seconds > 0:
        points += int(round(remaining / float(drawing_seconds) * 50))
    _close_round(
        state,
        reason="guessed",
        guessed_by=str(session_id),
        points=points,
        elapsed=elapsed,
        drawing_seconds=drawing_seconds,
    )
    return state, True


def skip_round(
    state: dict[str, Any],
    session_id: uuid.UUID | str,
    *,
    now_epoch: float,
    drawing_seconds: int = DEFAULT_DRAWING_SECONDS,
) -> dict[str, Any]:
    """The artist gives up. The round reveals as missed, with no points."""
    _assert_artist_drawing(state, session_id)
    started = _as_float(state.get("round_started_at"))
    elapsed = max(0.0, now_epoch - started) if started is not None else 0.0
    _close_round(
        state,
        reason="skipped",
        guessed_by=None,
        points=0,
        elapsed=elapsed,
        drawing_seconds=drawing_seconds,
    )
    return state


def timeout_round(
    state: dict[str, Any],
    *,
    now_epoch: float,
    drawing_seconds: int = DEFAULT_DRAWING_SECONDS,
) -> dict[str, Any]:
    """Advance an expired drawing into its reveal, or an expired reveal on."""
    phase = state.get("phase")
    if phase == "drawing":
        started = _as_float(state.get("round_started_at"))
        elapsed = max(0.0, now_epoch - started) if started is not None else 0.0
        _close_round(
            state,
            reason="missed",
            guessed_by=None,
            points=0,
            elapsed=elapsed,
            drawing_seconds=drawing_seconds,
        )
        return state
    if phase == "reveal":
        return next_round(state, now_epoch=now_epoch)
    return state


def _close_round(
    state: dict[str, Any],
    *,
    reason: RevealReason,
    guessed_by: str | None,
    points: int,
    elapsed: float,
    drawing_seconds: int,
) -> None:
    state["phase"] = "reveal"
    state["reveal_reason"] = reason
    state["guessed_by_session_id"] = guessed_by
    state["round_points"] = points
    if points and guessed_by is not None:
        if guessed_by == state.get("host_session_id"):
            state["host_score"] = _as_int(state.get("host_score")) + points
        elif guessed_by == state.get("guest_session_id"):
            state["guest_score"] = _as_int(state.get("guest_score")) + points
    seconds = int(round(max(0.0, min(elapsed, float(drawing_seconds)))))
    history = list(state.get("history") or [])
    history.append(
        {
            "round": _as_int(state.get("round"), 1),
            "result": "guessed" if reason == "guessed" else "missed",
            "artist_session_id": str(state.get("artist_session_id") or ""),
            "guessed_by_session_id": guessed_by,
            "points": points,
            "guesses": len(state.get("guesses") or []),
            "seconds": seconds,
        }
    )
    state["history"] = history


def next_round(
    state: dict[str, Any],
    *,
    now_epoch: float,
    word: Word | None = None,
) -> dict[str, Any]:
    """Swap the roles and deal the next word, or complete after the last round."""
    if state.get("phase") != "reveal":
        raise ValueError("That round is not ready to advance.")
    if _as_int(state.get("round"), 1) >= _as_int(state.get("max_rounds"), 1):
        state["phase"] = "complete"
        state["round_started_at"] = None
        state["word_id"] = None
        state["word"] = None
        state["category"] = None
        state["strokes"] = []
        state["guesses"] = []
        state["reveal_reason"] = None
        state["guessed_by_session_id"] = None
        state["round_points"] = 0
        state["used_word_ids"] = []
        return state
    previous_artist = str(state.get("artist_session_id") or "")
    state["artist_session_id"] = str(state.get("guesser_session_id") or "")
    state["guesser_session_id"] = previous_artist
    state["round"] = _as_int(state.get("round"), 1) + 1
    return _start_round(state, now_epoch=now_epoch, word=word)


def view_state(
    state: dict[str, Any],
    *,
    viewer_session_id: uuid.UUID | str | None,
    now_epoch: float,
    drawing_seconds: int = DEFAULT_DRAWING_SECONDS,
) -> dict[str, Any]:
    """The wire shape. The secret word is only for the artist or the reveal."""
    phase = str(state.get("phase") or "drawing")
    word = state.get("word") if isinstance(state.get("word"), str) else None
    viewer = str(viewer_session_id) if viewer_session_id is not None else None
    visible_word = None
    if phase == "reveal":
        visible_word = word
    elif phase == "drawing" and viewer is not None and viewer == state.get(
        "artist_session_id"
    ):
        visible_word = word
    strokes: list[dict[str, Any]] = []
    if phase in ("drawing", "reveal"):
        strokes = [
            {
                "id": _as_int(item.get("id"), 0),
                "color": str(item.get("color") or COLORS[0]),
                "width": _as_int(item.get("width"), WIDTHS[0]),
                "tool": str(item.get("tool") or "pen"),
                "points": [list(point) for point in item.get("points") or []],
            }
            for item in state.get("strokes") or []
        ]
    guesses: list[dict[str, Any]] = []
    if phase in ("drawing", "reveal"):
        guesses = [
            {
                "session_id": str(item.get("session_id") or ""),
                "text": str(item.get("text") or ""),
                "correct": bool(item.get("correct")),
            }
            for item in state.get("guesses") or []
        ]
    reason = state.get("reveal_reason")
    return {
        "round": _as_int(state.get("round"), 1),
        "max_rounds": _as_int(state.get("max_rounds"), DEFAULT_ROUNDS),
        "phase": phase,
        "artist_session_id": str(state.get("artist_session_id") or ""),
        "guesser_session_id": str(state.get("guesser_session_id") or ""),
        "category": state.get("category") if isinstance(state.get("category"), str) else None,
        "word": visible_word,
        "word_length": word_length(state),
        "hint": hint_for(
            state, now_epoch=now_epoch, drawing_seconds=drawing_seconds
        ),
        "strokes": strokes,
        "guesses": guesses,
        "host_score": _as_int(state.get("host_score")),
        "guest_score": _as_int(state.get("guest_score")),
        "reveal_reason": reason if reason in REVEAL_REASONS else None,
        "guessed_by_session_id": (
            str(state.get("guessed_by_session_id"))
            if state.get("guessed_by_session_id")
            else None
        ),
        "round_points": _as_int(state.get("round_points")),
        "history": [
            {
                "round": _as_int(item.get("round"), 1),
                "result": (
                    "guessed" if item.get("result") == "guessed" else "missed"
                ),
                "artist_session_id": str(item.get("artist_session_id") or ""),
                "guessed_by_session_id": (
                    str(item.get("guessed_by_session_id"))
                    if item.get("guessed_by_session_id")
                    else None
                ),
                "points": _as_int(item.get("points")),
                "guesses": _as_int(item.get("guesses")),
                "seconds": _as_int(item.get("seconds")),
            }
            for item in state.get("history") or []
            if isinstance(item, dict)
        ],
    }


def scrub_state(state: dict[str, Any]) -> dict[str, Any]:
    """Drop the drawing, guesses and words, keeping only the scoreline."""
    history = [
        {
            "round": _as_int(item.get("round"), 1),
            "result": "guessed" if item.get("result") == "guessed" else "missed",
            "artist_session_id": str(item.get("artist_session_id") or ""),
            "guessed_by_session_id": (
                str(item.get("guessed_by_session_id"))
                if item.get("guessed_by_session_id")
                else None
            ),
            "points": _as_int(item.get("points")),
            "guesses": _as_int(item.get("guesses")),
            "seconds": _as_int(item.get("seconds")),
        }
        for item in state.get("history") or []
        if isinstance(item, dict)
    ]
    return {
        "version": STATE_VERSION,
        "phase": "complete",
        "round": _as_int(state.get("round"), 1),
        "max_rounds": _as_int(state.get("max_rounds"), DEFAULT_ROUNDS),
        "host_session_id": str(state.get("host_session_id") or ""),
        "guest_session_id": str(state.get("guest_session_id") or ""),
        "artist_session_id": str(state.get("artist_session_id") or ""),
        "guesser_session_id": str(state.get("guesser_session_id") or ""),
        "round_started_at": None,
        "word_id": None,
        "word": None,
        "category": None,
        "strokes": [],
        "guesses": [],
        "host_score": _as_int(state.get("host_score")),
        "guest_score": _as_int(state.get("guest_score")),
        "reveal_reason": None,
        "guessed_by_session_id": None,
        "round_points": 0,
        "used_word_ids": [],
        "history": history,
    }


def _parse_stroke(raw: object) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    stroke_id = _as_int(raw.get("id"), -1)
    if stroke_id < 0 or stroke_id > MAX_STROKE_ID:
        return None
    color = raw.get("color")
    width = _as_int(raw.get("width"), -1)
    tool = raw.get("tool")
    if color not in COLORS or width not in WIDTHS or tool not in TOOLS:
        return None
    try:
        points = _points(raw.get("points"))
    except ValueError:
        return None
    if len(points) > MAX_POINTS_PER_STROKE:
        points = points[:MAX_POINTS_PER_STROKE]
    return {
        "id": stroke_id,
        "color": color,
        "width": width,
        "tool": tool,
        "points": points,
    }


def state_from_payload(
    raw: object,
    *,
    max_rounds: int = DEFAULT_ROUNDS,
) -> dict[str, Any] | None:
    """Parse untrusted stored JSON without trusting a word or a completed stroke."""
    if not isinstance(raw, dict) or _as_int(raw.get("version"), 0) != STATE_VERSION:
        return None
    phase = raw.get("phase")
    if phase not in PHASES:
        return None
    host = _as_uuid(raw.get("host_session_id"))
    guest = _as_uuid(raw.get("guest_session_id"))
    artist = _as_uuid(raw.get("artist_session_id"))
    guesser = _as_uuid(raw.get("guesser_session_id"))
    if (
        host is None
        or guest is None
        or artist is None
        or guesser is None
        or host == guest
        or artist == guesser
        or {host, guest} != {artist, guesser}
    ):
        return None
    rounds = normalize_rounds(raw.get("max_rounds") or max_rounds)
    round_number = max(1, min(_as_int(raw.get("round"), 1), rounds))
    host_score = max(0, _as_int(raw.get("host_score")))
    guest_score = max(0, _as_int(raw.get("guest_score")))

    word_id = raw.get("word_id")
    word = _WORDS_BY_ID.get(str(word_id)) if word_id is not None else None
    if phase == "drawing" and word is None:
        # An invite before acceptance has no word yet, which is valid. A live
        # drawing round without a word is malformed.
        if raw.get("round_started_at") is not None:
            return None
    if word is not None and str(word.id) != str(word_id):
        word = None

    used: list[str] = []
    for item in raw.get("used_word_ids") or []:
        if isinstance(item, str) and item in _WORDS_BY_ID and item not in used:
            used.append(item)
    if word is not None and word.id not in used:
        used.append(word.id)

    strokes: list[dict[str, Any]] = []
    total_points = 0
    for item in raw.get("strokes") or []:
        parsed = _parse_stroke(item)
        if parsed is None:
            continue
        if len(strokes) >= MAX_STROKES:
            break
        if total_points + len(parsed["points"]) > MAX_POINTS_TOTAL:
            break
        strokes.append(parsed)
        total_points += len(parsed["points"])

    guesses: list[dict[str, Any]] = []
    for item in raw.get("guesses") or []:
        if len(guesses) >= MAX_GUESSES or not isinstance(item, dict):
            break
        session = _as_uuid(item.get("session_id"))
        text = item.get("text")
        if session is None or not isinstance(text, str):
            continue
        clean = " ".join(text.split()).strip()[:MAX_GUESS_CHARS]
        if not clean:
            continue
        guesses.append(
            {"session_id": session, "text": clean, "correct": bool(item.get("correct"))}
        )

    history: list[dict[str, Any]] = []
    for item in raw.get("history") or []:
        if not isinstance(item, dict) or len(history) >= MAX_ROUNDS:
            break
        item_artist = _as_uuid(item.get("artist_session_id"))
        if item_artist is None:
            continue
        history.append(
            {
                "round": max(1, min(_as_int(item.get("round"), 1), rounds)),
                "result": "guessed" if item.get("result") == "guessed" else "missed",
                "artist_session_id": item_artist,
                "guessed_by_session_id": _as_uuid(item.get("guessed_by_session_id")),
                "points": max(0, _as_int(item.get("points"))),
                "guesses": max(0, _as_int(item.get("guesses"))),
                "seconds": max(0, _as_int(item.get("seconds"))),
            }
        )

    reason = raw.get("reveal_reason")
    if reason not in REVEAL_REASONS:
        reason = None
    started = _as_float(raw.get("round_started_at"))
    if phase == "complete":
        return scrub_state(
            {
                **raw,
                "host_session_id": host,
                "guest_session_id": guest,
                "artist_session_id": artist,
                "guesser_session_id": guesser,
                "max_rounds": rounds,
                "round": round_number,
                "host_score": host_score,
                "guest_score": guest_score,
                "history": history,
            }
        )
    return {
        "version": STATE_VERSION,
        "phase": phase,
        "round": round_number,
        "max_rounds": rounds,
        "host_session_id": host,
        "guest_session_id": guest,
        "artist_session_id": artist,
        "guesser_session_id": guesser,
        "round_started_at": started,
        "word_id": word.id if word is not None else None,
        "word": word.text if word is not None else None,
        "category": word.category if word is not None else None,
        "strokes": strokes,
        "guesses": guesses,
        "host_score": host_score,
        "guest_score": guest_score,
        "reveal_reason": reason,
        "guessed_by_session_id": _as_uuid(raw.get("guessed_by_session_id")),
        "round_points": max(0, _as_int(raw.get("round_points"))),
        "used_word_ids": used,
        "history": history,
    }
