"""Pure UNO rules for two people in one chat.

The server owns the deck, both hands, the turn, colour choice, stacking and the
winner. A client sends one card id and, for a wild, one colour; it can never
send a hand, invent a card, stack an illegal draw, or decide that the game is
over. Nothing in this module touches the database or the network.

Two variants share one state machine:

    mode_vote -> playing -> complete

`basic` resolves a Draw Two or Wild Draw Four immediately: the opponent takes
the cards and loses the turn, so the player who played it goes again.
`stacking` leaves a `pending_draw`; the opponent may answer with a legal draw
card or take the whole stack, after which the last person who stacked plays
again.

A finished or abandoned state is scrubbed before it is stored: both hands, the
draw pile and the play history are removed. Only public counts, the final top
card, the mode and the winner survive for the recap.
"""

from __future__ import annotations

import random
import uuid
from typing import Any, Literal

Color = Literal["red", "yellow", "green", "blue"]
Kind = Literal[
    "number",
    "skip",
    "reverse",
    "draw_two",
    "wild",
    "wild_draw_four",
]
Mode = Literal["basic", "stacking"]
Phase = Literal["mode_vote", "playing", "complete"]
ModeReason = Literal["agreed", "first_vote", "only_vote", "default"]
EndReason = Literal["won", "timeout"]
HistoryKind = Literal["play", "draw", "draw_pass", "take_draw", "pass", "timeout"]

COLORS: tuple[Color, ...] = ("red", "yellow", "green", "blue")
COLOR_ORDER = {color: index for index, color in enumerate(COLORS)}
KINDS: tuple[Kind, ...] = (
    "number",
    "skip",
    "reverse",
    "draw_two",
    "wild",
    "wild_draw_four",
)
KIND_ORDER = {kind: index for index, kind in enumerate(KINDS)}
MODES: tuple[Mode, ...] = ("basic", "stacking")
PHASES = frozenset({"mode_vote", "playing", "complete"})
MODE_REASONS = frozenset({"agreed", "first_vote", "only_vote", "default"})
END_REASONS = frozenset({"won", "timeout"})
HISTORY_KINDS = frozenset(
    {"play", "draw", "draw_pass", "take_draw", "pass", "timeout"}
)
WILD_KINDS = frozenset({"wild", "wild_draw_four"})
DRAW_KINDS = frozenset({"draw_two", "wild_draw_four"})
STATE_VERSION = 1
STARTING_HAND = 7
MAX_CARDS = 108
MAX_HISTORY = 24
MAX_TURN_ACTIONS = 100_000


def _card(
    card_id: str,
    color: Color | None,
    kind: Kind,
    value: int | None = None,
) -> dict[str, Any]:
    return {"id": card_id, "color": color, "kind": kind, "value": value}


def build_deck() -> list[dict[str, Any]]:
    """The standard 108-card deck with stable ids for duplicate cards."""
    deck: list[dict[str, Any]] = []
    for color in COLORS:
        code = color[0]
        deck.append(_card(f"{code}0", color, "number", 0))
        for value in range(1, 10):
            for copy in ("a", "b"):
                deck.append(_card(f"{code}{value}{copy}", color, "number", value))
        for kind, glyph in (
            ("skip", "s"),
            ("reverse", "v"),
            ("draw_two", "d"),
        ):
            for copy in ("a", "b"):
                deck.append(_card(f"{code}{glyph}{copy}", color, kind))
    for index in range(4):
        deck.append(_card(f"w{index}", None, "wild"))
    for copy in ("a", "b", "c", "d"):
        deck.append(_card(f"w4{copy}", None, "wild_draw_four"))
    return deck


def normalize_color(value: object) -> Color | None:
    if isinstance(value, str) and value in COLORS:
        return value  # type: ignore[return-value]
    return None


def normalize_mode(value: object) -> Mode | None:
    if isinstance(value, str) and value in MODES:
        return value  # type: ignore[return-value]
    return None


def normalize_kind(value: object) -> Kind | None:
    if isinstance(value, str) and value in KINDS:
        return value  # type: ignore[return-value]
    return None


def new_state(
    host_session_id: uuid.UUID | str,
    guest_session_id: uuid.UUID | str,
) -> dict[str, Any]:
    """Open a mode vote. No card is dealt until the guest accepts and votes."""
    host = str(host_session_id)
    guest = str(guest_session_id)
    return {
        "version": STATE_VERSION,
        "mode": None,
        "phase": "mode_vote",
        "votes": [],
        "mode_reason": None,
        "hands": {host: [], guest: []},
        "draw_pile": [],
        "discard": [],
        "active_color": None,
        "turn_session_id": None,
        "pending_draw": 0,
        "pending_kind": None,
        "last_draw_by": None,
        "drawn_card_id": None,
        "drawn_by": None,
        "turn_count": 0,
        "timeouts": 0,
        "history": [],
        "winner_session_id": None,
        "end_reason": None,
        "cards_left": {host: 0, guest: 0},
    }


def _participants(state: dict[str, Any]) -> tuple[str, str]:
    hands = state.get("hands")
    if not isinstance(hands, dict) or len(hands) != 2:
        raise ValueError("This game has no seats.")
    seats = [str(item) for item in hands]
    return seats[0], seats[1]


def _opponent(state: dict[str, Any], session_id: uuid.UUID | str) -> str:
    host, guest = _participants(state)
    sid = str(session_id)
    if sid == host:
        return guest
    if sid == guest:
        return host
    raise ValueError("You are not part of this game.")


def _sorted_hand(hand: list[dict[str, Any]]) -> None:
    hand.sort(
        key=lambda card: (
            COLOR_ORDER.get(card.get("color"), len(COLORS)),  # type: ignore[arg-type]
            KIND_ORDER.get(card.get("kind"), len(KINDS)),  # type: ignore[arg-type]
            card.get("value") if isinstance(card.get("value"), int) else 0,
            str(card.get("id")),
        )
    )


def _counts(state: dict[str, Any]) -> dict[str, int]:
    hands = state.get("hands") or {}
    return {
        str(session_id): len(cards) if isinstance(cards, list) else 0
        for session_id, cards in hands.items()
    }


def _visible_counts(state: dict[str, Any]) -> dict[str, int]:
    """A scrubbed state keeps the final counts after both hands are gone."""
    counts = _counts(state)
    if state.get("phase") != "complete":
        return counts
    saved = state.get("cards_left")
    if not isinstance(saved, dict):
        return counts
    for seat in counts:
        value = saved.get(seat)
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= MAX_CARDS:
            return counts
        counts[seat] = value
    return counts


def cast_mode_vote(
    state: dict[str, Any],
    session_id: uuid.UUID | str,
    mode: Mode | str,
    *,
    rng: random.Random | None = None,
) -> dict[str, Any]:
    """Record one final mode vote and start as soon as both are in."""
    if state.get("phase") != "mode_vote":
        raise ValueError("The mode vote has closed.")
    sid = str(session_id)
    if sid not in _participants(state):
        raise ValueError("You are not part of this game.")
    normalized = normalize_mode(mode)
    if normalized is None:
        raise ValueError("Pick classic or stacking.")
    votes = list(state.get("votes") or [])
    for vote in votes:
        if vote.get("session_id") == sid:
            if vote.get("mode") == normalized:
                return state
            raise ValueError("Your vote is already in.")
    votes.append({"session_id": sid, "mode": normalized})
    state["votes"] = votes
    if len(votes) == 2:
        _lock_mode(state, _winning_mode(votes), _vote_reason(votes))
        start_game(state, rng=rng)
    return state


def _winning_mode(votes: list[dict[str, Any]]) -> Mode:
    first = normalize_mode(votes[0].get("mode")) or "basic"
    second = normalize_mode(votes[1].get("mode")) or "basic"
    return first if first == second else first


def _vote_reason(votes: list[dict[str, Any]]) -> ModeReason:
    first = normalize_mode(votes[0].get("mode")) or "basic"
    second = normalize_mode(votes[1].get("mode")) or "basic"
    return "agreed" if first == second else "first_vote"


def _lock_mode(state: dict[str, Any], mode: Mode, reason: ModeReason) -> None:
    state["mode"] = mode
    state["mode_reason"] = reason


def resolve_mode_vote(
    state: dict[str, Any],
    *,
    rng: random.Random | None = None,
) -> dict[str, Any]:
    """Lock the mode at the deadline and deal the opening hands."""
    if state.get("phase") != "mode_vote":
        return state
    votes = list(state.get("votes") or [])
    if len(votes) >= 2:
        _lock_mode(state, _winning_mode(votes), _vote_reason(votes))
    elif len(votes) == 1:
        _lock_mode(state, normalize_mode(votes[0].get("mode")) or "basic", "only_vote")
    else:
        _lock_mode(state, "basic", "default")
    start_game(state, rng=rng)
    return state


def start_game(
    state: dict[str, Any],
    *,
    rng: random.Random | None = None,
) -> dict[str, Any]:
    """Shuffle, deal seven each and flip a number card as the first discard."""
    if state.get("phase") != "mode_vote":
        return state
    mode = normalize_mode(state.get("mode"))
    if mode is None:
        raise ValueError("The mode is not locked yet.")
    host, guest = _participants(state)
    generator = rng or random.SystemRandom()
    deck = build_deck()
    generator.shuffle(deck)
    hands: dict[str, list[dict[str, Any]]] = {host: [], guest: []}
    for _ in range(STARTING_HAND):
        for seat in (host, guest):
            if deck:
                hands[seat].append(deck.pop())
    number_index = next(
        (
            index
            for index in range(len(deck) - 1, -1, -1)
            if deck[index].get("kind") == "number"
        ),
        None,
    )
    if number_index is None:
        raise ValueError("The deck cannot open without a number card.")
    top = deck.pop(number_index)
    for seat in (host, guest):
        _sorted_hand(hands[seat])
    state.update(
        {
            "phase": "playing",
            "hands": hands,
            "draw_pile": deck,
            "discard": [top],
            "active_color": top["color"],
            "turn_session_id": host,
            "pending_draw": 0,
            "pending_kind": None,
            "last_draw_by": None,
            "drawn_card_id": None,
            "drawn_by": None,
            "turn_count": 0,
            "timeouts": 0,
            "history": [],
            "winner_session_id": None,
            "end_reason": None,
            "cards_left": {host: len(hands[host]), guest: len(hands[guest])},
        }
    )
    return state


def _ensure_draw_pile(
    state: dict[str, Any], *, rng: random.Random | None = None
) -> None:
    if state.get("draw_pile"):
        return
    discard = list(state.get("discard") or [])
    if len(discard) <= 1:
        return
    top = discard[-1]
    recycled = discard[:-1]
    generator = rng or random.SystemRandom()
    generator.shuffle(recycled)
    state["discard"] = [top]
    state["draw_pile"] = recycled


def _draw_many(
    state: dict[str, Any],
    session_id: str,
    count: int,
    *,
    rng: random.Random | None = None,
) -> list[dict[str, Any]]:
    _ensure_draw_pile(state, rng=rng)
    pile = state.get("draw_pile") or []
    drawn: list[dict[str, Any]] = []
    for _ in range(max(0, count)):
        if not pile:
            _ensure_draw_pile(state, rng=rng)
            pile = state.get("draw_pile") or []
            if not pile:
                break
        drawn.append(pile.pop())
    hands = state.get("hands") or {}
    hand = hands.get(session_id)
    if isinstance(hand, list):
        hand.extend(drawn)
        _sorted_hand(hand)
    state["draw_pile"] = pile
    state["cards_left"] = _counts(state)
    return drawn


def _draw_one(
    state: dict[str, Any], *, rng: random.Random | None = None
) -> dict[str, Any] | None:
    _ensure_draw_pile(state, rng=rng)
    pile = state.get("draw_pile") or []
    if not pile:
        return None
    return pile.pop()


def _top_card(state: dict[str, Any]) -> dict[str, Any] | None:
    discard = state.get("discard") or []
    if not discard:
        return None
    top = discard[-1]
    return top if isinstance(top, dict) else None


def _matches(state: dict[str, Any], card: dict[str, Any]) -> bool:
    kind = normalize_kind(card.get("kind"))
    if kind is None:
        return False
    if kind in WILD_KINDS:
        return True
    if card.get("color") == state.get("active_color"):
        return True
    top = _top_card(state)
    if top is None:
        return False
    top_kind = normalize_kind(top.get("kind"))
    if kind == "number":
        return top_kind == "number" and card.get("value") == top.get("value")
    return kind == top_kind


def _stackable(
    state: dict[str, Any], card: dict[str, Any]
) -> bool:
    pending_kind = state.get("pending_kind")
    kind = normalize_kind(card.get("kind"))
    if kind == "draw_two":
        return pending_kind == "draw_two"
    if kind == "wild_draw_four":
        return pending_kind in ("draw_two", "wild_draw_four")
    return False


def playable_card_ids(
    state: dict[str, Any], session_id: uuid.UUID | str
) -> list[str]:
    """The cards this session may play right now, for the private hand view."""
    if state.get("phase") != "playing":
        return []
    sid = str(session_id)
    if state.get("turn_session_id") != sid:
        return []
    hands = state.get("hands") or {}
    hand = hands.get(sid)
    if not isinstance(hand, list):
        return []
    drawn = state.get("drawn_card_id")
    pending = int(state.get("pending_draw") or 0)
    playable: list[str] = []
    for card in hand:
        if not isinstance(card, dict):
            continue
        card_id = card.get("id")
        if not isinstance(card_id, str):
            continue
        if isinstance(drawn, str) and card_id != drawn:
            continue
        if pending > 0:
            if state.get("mode") == "stacking" and _stackable(state, card):
                playable.append(card_id)
        elif _matches(state, card):
            playable.append(card_id)
    return playable


def _push_history(
    state: dict[str, Any],
    *,
    by: str,
    kind: HistoryKind,
    card: dict[str, Any] | None = None,
    color: Color | None = None,
    pending_draw: int = 0,
) -> None:
    history = list(state.get("history") or [])
    entry: dict[str, Any] = {
        "by": by,
        "kind": kind,
        "color": color,
        "pending_draw": max(0, pending_draw),
    }
    if card is not None:
        entry["card"] = {
            "id": card.get("id"),
            "color": card.get("color"),
            "kind": card.get("kind"),
            "value": card.get("value"),
        }
    history.append(entry)
    state["history"] = history[-MAX_HISTORY:]


def _finish(state: dict[str, Any], winner: str | None, end_reason: EndReason) -> None:
    state["phase"] = "complete"
    state["turn_session_id"] = None
    state["pending_draw"] = 0
    state["pending_kind"] = None
    state["last_draw_by"] = None
    state["drawn_card_id"] = None
    state["drawn_by"] = None
    state["winner_session_id"] = winner
    state["end_reason"] = end_reason
    state["cards_left"] = _counts(state)


def _pass_turn(state: dict[str, Any], session_id: str) -> None:
    state["turn_session_id"] = _opponent(state, session_id)
    state["drawn_card_id"] = None
    state["drawn_by"] = None


def play_card(
    state: dict[str, Any],
    session_id: uuid.UUID | str,
    card_id: object,
    *,
    color: object = None,
    rng: random.Random | None = None,
) -> dict[str, Any]:
    """Play one card from the caller's hand or raise ValueError.

    The caller has already been authenticated by the service; this function
    still verifies that the card is in *this* hand, that it is legal against the
    top card or pending stack, and that a wild carries a real colour.
    """
    if state.get("phase") != "playing":
        raise ValueError("That game is already over.")
    sid = str(session_id)
    if state.get("turn_session_id") != sid:
        raise ValueError("It is the other person's turn.")
    if not isinstance(card_id, str):
        raise ValueError("Pick a card first.")
    hands = state.get("hands") or {}
    hand = hands.get(sid)
    if not isinstance(hand, list):
        raise ValueError("You are not part of this game.")
    card = next(
        (
            item
            for item in hand
            if isinstance(item, dict) and item.get("id") == card_id
        ),
        None,
    )
    if card is None:
        raise ValueError("That card is not in your hand.")
    drawn = state.get("drawn_card_id")
    if isinstance(drawn, str) and card_id != drawn:
        raise ValueError("Play the card you just drew, or keep it.")
    pending = int(state.get("pending_draw") or 0)
    kind = normalize_kind(card.get("kind"))
    if kind is None:
        raise ValueError("That card cannot be played.")
    if pending > 0:
        if state.get("mode") != "stacking":
            raise ValueError("Take the draw before playing another card.")
        if not _stackable(state, card):
            raise ValueError("That card cannot answer the draw on the table.")
    elif not _matches(state, card):
        raise ValueError("That card does not match the colour or number.")
    chosen = normalize_color(color)
    if kind in WILD_KINDS:
        if chosen is None:
            raise ValueError("Choose a colour for the wild.")
    else:
        chosen = None
    hand.remove(card)
    discard = list(state.get("discard") or [])
    discard.append(card)
    state["discard"] = discard
    state["active_color"] = chosen or card.get("color")
    state["drawn_card_id"] = None
    state["drawn_by"] = None
    state["turn_count"] = int(state.get("turn_count") or 0) + 1
    state["cards_left"] = _counts(state)
    _push_history(
        state,
        by=sid,
        kind="play",
        card=card,
        color=normalize_color(state.get("active_color")),
        pending_draw=pending,
    )
    if not hand:
        _finish(state, sid, "won")
        return state

    if pending > 0:
        amount = 2 if kind == "draw_two" else 4
        state["pending_draw"] = pending + amount
        state["pending_kind"] = kind
        state["last_draw_by"] = sid
        state["turn_session_id"] = _opponent(state, sid)
        state["cards_left"] = _counts(state)
        return state

    if kind in ("skip", "reverse"):
        # With two players both actions skip the opponent, so the same person
        # moves again. The turn owner does not change.
        state["cards_left"] = _counts(state)
        return state
    if kind == "draw_two":
        if state.get("mode") == "stacking":
            state["pending_draw"] = 2
            state["pending_kind"] = "draw_two"
            state["last_draw_by"] = sid
            state["turn_session_id"] = _opponent(state, sid)
        else:
            _draw_many(state, _opponent(state, sid), 2, rng=rng)
        state["cards_left"] = _counts(state)
        return state
    if kind == "wild_draw_four":
        if state.get("mode") == "stacking":
            state["pending_draw"] = 4
            state["pending_kind"] = "wild_draw_four"
            state["last_draw_by"] = sid
            state["turn_session_id"] = _opponent(state, sid)
        else:
            _draw_many(state, _opponent(state, sid), 4, rng=rng)
        state["cards_left"] = _counts(state)
        return state
    _pass_turn(state, sid)
    state["cards_left"] = _counts(state)
    return state


def draw_card(
    state: dict[str, Any],
    session_id: uuid.UUID | str,
    *,
    rng: random.Random | None = None,
) -> dict[str, Any]:
    """Draw one card, or take a pending stack, on the caller's turn."""
    if state.get("phase") != "playing":
        raise ValueError("That game is already over.")
    sid = str(session_id)
    if state.get("turn_session_id") != sid:
        raise ValueError("It is the other person's turn.")
    pending = int(state.get("pending_draw") or 0)
    if pending > 0:
        if state.get("mode") != "stacking":
            raise ValueError("Take the draw that is already waiting.")
        _draw_many(state, sid, pending, rng=rng)
        last = state.get("last_draw_by")
        state["pending_draw"] = 0
        state["pending_kind"] = None
        state["last_draw_by"] = None
        state["drawn_card_id"] = None
        state["drawn_by"] = None
        state["turn_session_id"] = (
            str(last) if isinstance(last, str) else _opponent(state, sid)
        )
        state["turn_count"] = int(state.get("turn_count") or 0) + 1
        state["cards_left"] = _counts(state)
        _push_history(state, by=sid, kind="take_draw")
        return state
    if isinstance(state.get("drawn_card_id"), str):
        raise ValueError("Play the card you drew, or keep it.")
    card = _draw_one(state, rng=rng)
    if card is None:
        raise ValueError("There are no cards left to draw.")
    hands = state.get("hands") or {}
    hand = hands.get(sid)
    if not isinstance(hand, list):
        raise ValueError("You are not part of this game.")
    hand.append(card)
    _sorted_hand(hand)
    state["cards_left"] = _counts(state)
    state["turn_count"] = int(state.get("turn_count") or 0) + 1
    if _matches(state, card):
        state["drawn_card_id"] = card["id"]
        state["drawn_by"] = sid
        _push_history(state, by=sid, kind="draw")
        return state
    state["drawn_card_id"] = None
    state["drawn_by"] = None
    state["turn_session_id"] = _opponent(state, sid)
    _push_history(state, by=sid, kind="draw_pass")
    return state


def pass_after_draw(
    state: dict[str, Any],
    session_id: uuid.UUID | str,
) -> dict[str, Any]:
    """Keep the playable card just drawn and end the turn."""
    if state.get("phase") != "playing":
        raise ValueError("That game is already over.")
    sid = str(session_id)
    if state.get("turn_session_id") != sid:
        raise ValueError("It is the other person's turn.")
    if not isinstance(state.get("drawn_card_id"), str) or state.get("drawn_by") != sid:
        raise ValueError("Draw a playable card before keeping it.")
    state["drawn_card_id"] = None
    state["drawn_by"] = None
    state["turn_session_id"] = _opponent(state, sid)
    state["turn_count"] = int(state.get("turn_count") or 0) + 1
    _push_history(state, by=sid, kind="pass")
    return state


def apply_timeout(
    state: dict[str, Any],
    *,
    abandon_after: int = 4,
    rng: random.Random | None = None,
) -> bool:
    """Auto-draw/pass an expired turn. Returns True when the table gave up.

    A single timeout is a nudge, not a loss: the idle player draws and the turn
    moves. Repeated timeouts would otherwise keep an abandoned table sweeping
    forever, so the configured count closes it as `abandoned`.
    """
    if state.get("phase") != "playing":
        return False
    sid = state.get("turn_session_id")
    if not isinstance(sid, str):
        return False
    state["timeouts"] = int(state.get("timeouts") or 0) + 1
    if int(state["timeouts"]) >= max(2, abandon_after):
        _push_history(state, by=sid, kind="timeout")
        _finish(state, None, "timeout")
        return True
    pending = int(state.get("pending_draw") or 0)
    if pending > 0:
        _draw_many(state, sid, pending, rng=rng)
        last = state.get("last_draw_by")
        state["pending_draw"] = 0
        state["pending_kind"] = None
        state["last_draw_by"] = None
        state["turn_session_id"] = (
            str(last) if isinstance(last, str) else _opponent(state, sid)
        )
    elif isinstance(state.get("drawn_card_id"), str):
        state["turn_session_id"] = _opponent(state, sid)
    else:
        card = _draw_one(state, rng=rng)
        if card is not None:
            hands = state.get("hands") or {}
            hand = hands.get(sid)
            if isinstance(hand, list):
                hand.append(card)
                _sorted_hand(hand)
        state["turn_session_id"] = _opponent(state, sid)
    state["drawn_card_id"] = None
    state["drawn_by"] = None
    state["turn_count"] = int(state.get("turn_count") or 0) + 1
    state["cards_left"] = _counts(state)
    _push_history(state, by=sid, kind="timeout")
    return False


def is_complete(state: dict[str, Any]) -> bool:
    return state.get("phase") == "complete"


def is_timeout_end(state: dict[str, Any]) -> bool:
    return state.get("phase") == "complete" and state.get("end_reason") == "timeout"


def scrub_state(state: dict[str, Any]) -> dict[str, Any]:
    """Remove both hands, the draw pile and the play history."""
    host, guest = _participants(state)
    cards_left = _counts(state)
    top = _top_card(state)
    mode = normalize_mode(state.get("mode"))
    reason = state.get("mode_reason")
    winner = state.get("winner_session_id")
    if not isinstance(winner, str) or winner not in (host, guest):
        winner = None
    end_reason = state.get("end_reason")
    if end_reason not in END_REASONS:
        end_reason = "won" if winner is not None else None
    try:
        turn_count = int(state.get("turn_count") or 0)
        timeouts = int(state.get("timeouts") or 0)
    except (TypeError, ValueError):
        turn_count = timeouts = 0
    return {
        "version": STATE_VERSION,
        "mode": mode,
        "phase": "complete",
        "votes": [],
        "mode_reason": reason if reason in MODE_REASONS else None,
        "hands": {host: [], guest: []},
        "draw_pile": [],
        "discard": [top] if top is not None else [],
        "active_color": normalize_color(state.get("active_color")),
        "turn_session_id": None,
        "pending_draw": 0,
        "pending_kind": None,
        "last_draw_by": None,
        "drawn_card_id": None,
        "drawn_by": None,
        "turn_count": max(0, min(turn_count, MAX_TURN_ACTIONS)),
        "timeouts": max(0, min(timeouts, 100)),
        "history": [],
        "winner_session_id": winner,
        "end_reason": end_reason,
        "cards_left": cards_left,
    }


def view_state(
    state: dict[str, Any],
    *,
    viewer_session_id: uuid.UUID | str | None = None,
) -> dict[str, Any]:
    """Build the per-viewer wire shape. The partner's hand never enters it."""
    host, guest = _participants(state)
    viewer = str(viewer_session_id) if viewer_session_id is not None else None
    if viewer not in (host, guest):
        viewer = None
    hands = state.get("hands") or {}
    counts = _visible_counts(state)
    hand = list(hands.get(viewer) or []) if viewer else []
    opponent = None
    if viewer == host:
        opponent = guest
    elif viewer == guest:
        opponent = host
    opponent_hand = list(hands.get(opponent) or []) if opponent else []
    top = _top_card(state)
    pending = int(state.get("pending_draw") or 0)
    drawn_by = state.get("drawn_by")
    drawn_id = state.get("drawn_card_id")
    can_draw = bool(
        viewer
        and state.get("phase") == "playing"
        and state.get("turn_session_id") == viewer
        and not isinstance(drawn_id, str)
    )
    can_pass = bool(
        viewer
        and state.get("phase") == "playing"
        and state.get("turn_session_id") == viewer
        and drawn_by == viewer
        and isinstance(drawn_id, str)
    )
    playable = playable_card_ids(state, viewer) if viewer else []
    votes = [
        {
            "session_id": str(vote.get("session_id")),
            "mode": normalize_mode(vote.get("mode")),
        }
        for vote in state.get("votes") or []
        if isinstance(vote, dict)
        and normalize_mode(vote.get("mode")) is not None
        and str(vote.get("session_id")) in (host, guest)
    ]
    return {
        "mode": normalize_mode(state.get("mode")),
        "phase": state.get("phase"),
        "votes": votes,
        "mode_reason": (
            state.get("mode_reason")
            if state.get("mode_reason") in MODE_REASONS
            else None
        ),
        "hand": [
            {
                "id": card.get("id"),
                "color": card.get("color"),
                "kind": card.get("kind"),
                "value": card.get("value"),
            }
            for card in hand
            if isinstance(card, dict)
        ],
        "hand_count": len(hand),
        "opponent_hand_count": len(opponent_hand),
        "top_card": (
            {
                "id": top.get("id"),
                "color": top.get("color"),
                "kind": top.get("kind"),
                "value": top.get("value"),
            }
            if top is not None
            else None
        ),
        "active_color": normalize_color(state.get("active_color")),
        "draw_pile_count": len(state.get("draw_pile") or []),
        "discard_count": len(state.get("discard") or []),
        "turn_session_id": state.get("turn_session_id"),
        "pending_draw": pending,
        "pending_kind": (
            state.get("pending_kind")
            if state.get("pending_kind") in DRAW_KINDS
            else None
        ),
        "drawn_card_id": (
            str(drawn_id) if drawn_by == viewer and isinstance(drawn_id, str) else None
        ),
        "can_draw": can_draw,
        "can_pass": can_pass,
        "playable_card_ids": playable,
        "winner_session_id": state.get("winner_session_id"),
        "end_reason": (
            state.get("end_reason") if state.get("end_reason") in END_REASONS else None
        ),
        "cards_left": counts,
        "history": [
            _history_view(entry)
            for entry in state.get("history") or []
            if isinstance(entry, dict)
        ][-MAX_HISTORY:],
    }


def _history_view(entry: dict[str, Any]) -> dict[str, Any]:
    card = entry.get("card")
    return {
        "by": entry.get("by"),
        "kind": (
            entry.get("kind") if entry.get("kind") in HISTORY_KINDS else "play"
        ),
        "card": (
            {
                "id": card.get("id"),
                "color": card.get("color"),
                "kind": card.get("kind"),
                "value": card.get("value"),
            }
            if isinstance(card, dict)
            else None
        ),
        "color": normalize_color(entry.get("color")),
        "pending_draw": int(entry.get("pending_draw") or 0),
    }


def _card_from_payload(raw: object) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    card_id = raw.get("id")
    kind = normalize_kind(raw.get("kind"))
    color = raw.get("color")
    value = raw.get("value")
    if not isinstance(card_id, str) or not 1 <= len(card_id) <= 24 or kind is None:
        return None
    if kind == "number":
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 9:
            return None
        if normalize_color(color) is None:
            return None
        return {"id": card_id, "color": color, "kind": kind, "value": value}
    if kind in WILD_KINDS:
        if color is not None or value is not None:
            return None
        return {"id": card_id, "color": None, "kind": kind, "value": None}
    if normalize_color(color) is None or value is not None:
        return None
    return {"id": card_id, "color": color, "kind": kind, "value": None}


def state_from_payload(raw: object) -> dict[str, Any] | None:
    """Validate untrusted JSON read back from the database."""
    if not isinstance(raw, dict) or raw.get("version") != STATE_VERSION:
        return None
    phase = raw.get("phase")
    if phase not in PHASES:
        return None
    mode = raw.get("mode")
    if mode is not None and mode not in MODES:
        return None
    if phase == "mode_vote" and mode is not None:
        return None
    hands_raw = raw.get("hands")
    if not isinstance(hands_raw, dict) or len(hands_raw) != 2:
        return None
    seats: list[str] = []
    for seat in hands_raw:
        try:
            uuid.UUID(str(seat))
        except (TypeError, ValueError):
            return None
        seats.append(str(seat))
    if len(set(seats)) != 2:
        return None
    host, guest = seats
    hands: dict[str, list[dict[str, Any]]] = {host: [], guest: []}
    seen_ids: set[str] = set()
    total = 0
    for seat in (host, guest):
        raw_hand = hands_raw.get(seat)
        if not isinstance(raw_hand, list) or len(raw_hand) > MAX_CARDS:
            return None
        for item in raw_hand:
            card = _card_from_payload(item)
            if card is None or card["id"] in seen_ids:
                return None
            seen_ids.add(card["id"])
            hands[seat].append(card)
            total += 1
    draw_pile: list[dict[str, Any]] = []
    raw_pile = raw.get("draw_pile") or []
    if not isinstance(raw_pile, list) or len(raw_pile) > MAX_CARDS:
        return None
    for item in raw_pile:
        card = _card_from_payload(item)
        if card is None or card["id"] in seen_ids:
            return None
        seen_ids.add(card["id"])
        draw_pile.append(card)
        total += 1
    discard: list[dict[str, Any]] = []
    raw_discard = raw.get("discard") or []
    if not isinstance(raw_discard, list) or len(raw_discard) > MAX_CARDS:
        return None
    for item in raw_discard:
        card = _card_from_payload(item)
        if card is None or card["id"] in seen_ids:
            return None
        seen_ids.add(card["id"])
        discard.append(card)
        total += 1
    if total > MAX_CARDS:
        return None
    active_color = raw.get("active_color")
    if active_color is not None and active_color not in COLORS:
        return None
    turn = raw.get("turn_session_id")
    if turn is not None and str(turn) not in (host, guest):
        return None
    try:
        pending_draw = int(raw.get("pending_draw") or 0)
        turn_count = int(raw.get("turn_count") or 0)
        timeouts = int(raw.get("timeouts") or 0)
    except (TypeError, ValueError):
        return None
    if not 0 <= pending_draw <= MAX_CARDS:
        return None
    if not 0 <= turn_count <= MAX_TURN_ACTIONS or not 0 <= timeouts <= 100:
        return None
    pending_kind = raw.get("pending_kind")
    if pending_kind is not None and pending_kind not in DRAW_KINDS:
        return None
    last_draw_by = raw.get("last_draw_by")
    if last_draw_by is not None and str(last_draw_by) not in (host, guest):
        return None
    drawn_id = raw.get("drawn_card_id")
    drawn_by = raw.get("drawn_by")
    if drawn_id is not None and not isinstance(drawn_id, str):
        return None
    if drawn_by is not None and str(drawn_by) not in (host, guest):
        return None
    if (drawn_id is None) != (drawn_by is None):
        return None
    if drawn_id is not None and not any(
        card["id"] == drawn_id for card in hands[str(drawn_by)]
    ):
        return None
    winner = raw.get("winner_session_id")
    if winner is not None:
        if str(winner) not in (host, guest):
            return None
        winner = str(winner)
    end_reason = raw.get("end_reason")
    if end_reason is not None and end_reason not in END_REASONS:
        return None
    if phase == "mode_vote":
        if hands[host] or hands[guest] or draw_pile or discard:
            return None
        if active_color is not None or turn is not None or pending_draw:
            return None
        if pending_kind is not None or last_draw_by is not None:
            return None
        if drawn_id is not None or winner is not None or end_reason is not None:
            return None
    elif phase == "playing":
        if mode is None or not discard or active_color is None or turn is None:
            return None
        if winner is not None or end_reason is not None:
            return None
        if pending_draw > 0:
            if mode != "stacking" or pending_kind is None or last_draw_by is None:
                return None
        elif pending_kind is not None or last_draw_by is not None:
            return None
    else:
        if turn is not None or pending_draw:
            return None
        if pending_kind is not None or last_draw_by is not None:
            return None
        if drawn_id is not None:
            return None
        if hands[host] or hands[guest] or draw_pile or raw.get("history"):
            return None
        if not discard or active_color is None or mode is None:
            return None
        if end_reason == "won" and winner is None:
            return None
        if end_reason == "timeout" and winner is not None:
            return None
        if winner is not None and end_reason is None:
            end_reason = "won"
    votes_raw = raw.get("votes") or []
    if not isinstance(votes_raw, list) or len(votes_raw) > 2:
        return None
    votes: list[dict[str, str]] = []
    seen_voters: set[str] = set()
    for vote in votes_raw:
        if not isinstance(vote, dict):
            return None
        voter = str(vote.get("session_id"))
        vote_mode = normalize_mode(vote.get("mode"))
        if voter not in (host, guest) or voter in seen_voters or vote_mode is None:
            return None
        seen_voters.add(voter)
        votes.append({"session_id": voter, "mode": vote_mode})
    if phase == "complete" and votes:
        return None
    reason = raw.get("mode_reason")
    if reason is not None and reason not in MODE_REASONS:
        return None
    history_raw = raw.get("history") or []
    if not isinstance(history_raw, list) or len(history_raw) > MAX_HISTORY:
        return None
    history: list[dict[str, Any]] = []
    for entry in history_raw:
        if not isinstance(entry, dict):
            return None
        by = str(entry.get("by"))
        kind = entry.get("kind")
        if by not in (host, guest) or kind not in HISTORY_KINDS:
            return None
        card = None
        raw_card = entry.get("card")
        if raw_card is not None:
            card = _card_from_payload(raw_card)
            if card is None:
                return None
        color = entry.get("color")
        if color is not None and color not in COLORS:
            return None
        try:
            entry_pending = int(entry.get("pending_draw") or 0)
        except (TypeError, ValueError):
            return None
        if not 0 <= entry_pending <= MAX_CARDS:
            return None
        history.append(
            {
                "by": by,
                "kind": kind,
                "card": card,
                "color": color,
                "pending_draw": entry_pending,
            }
        )
    counts = _counts({"hands": hands})
    if phase == "complete":
        stored_counts = raw.get("cards_left")
        if not isinstance(stored_counts, dict):
            return None
        for seat in (host, guest):
            value = stored_counts.get(seat)
            if (
                not isinstance(value, int)
                or isinstance(value, bool)
                or not 0 <= value <= MAX_CARDS
            ):
                return None
            counts[seat] = value
    return {
        "version": STATE_VERSION,
        "mode": mode,
        "phase": phase,
        "votes": votes,
        "mode_reason": reason,
        "hands": hands,
        "draw_pile": draw_pile,
        "discard": discard,
        "active_color": active_color,
        "turn_session_id": str(turn) if turn is not None else None,
        "pending_draw": pending_draw,
        "pending_kind": pending_kind,
        "last_draw_by": str(last_draw_by) if last_draw_by is not None else None,
        "drawn_card_id": drawn_id,
        "drawn_by": str(drawn_by) if drawn_by is not None else None,
        "turn_count": turn_count,
        "timeouts": timeouts,
        "history": history,
        "winner_session_id": winner,
        "end_reason": end_reason,
        "cards_left": counts,
    }
