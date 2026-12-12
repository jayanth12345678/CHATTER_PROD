"""Stable string enums shared by models, services and the wire contract."""

from enum import StrEnum


class SessionStatus(StrEnum):
    ACTIVE = "active"
    ENDED = "ended"
    BANNED = "banned"


class MatchStatus(StrEnum):
    ACTIVE = "active"
    ENDED = "ended"


class ConnectionStatus(StrEnum):
    """A Spark becomes a connection only after both people keep it.

    Pending rows are one-sided consent and are never shown to the other person.
    Frozen rows are kept for moderation context after a report. Removed rows are
    private tombstones: the pair cannot re-open the same Spark, and the other
    person is never told why.
    """

    PENDING = "pending"
    ACTIVE = "active"
    FROZEN = "frozen"
    REMOVED = "removed"


class GameType(StrEnum):
    CONNECT4 = "connect4"
    TIC_TAC_TOE = "tic_tac_toe"
    UNO = "uno"
    TRUTH_OR_DARE = "truth_or_dare"
    RED_GREEN_FLAG = "red_green_flag"
    TWO_LIES = "two_lies"
    NEVER_HAVE_I_EVER = "never_have_i_ever"
    GUESS_THE_DRAWING = "guess_the_drawing"


class GameStatus(StrEnum):
    """A game invitation never interrupts the chat on its own.

    `invited` is one-sided until the partner accepts. `declined` and `abandoned`
    end a game without touching the conversation or the rating. `won` and `draw`
    close a scored game (Connect 4, Tic Tac Toe or Guess the Drawing).
    `completed` closes a cooperative game (Truth or Dare, Red Flag / Green Flag,
    One Truth, Two Lies and Never Have I Ever) that reached its last round.
    """

    INVITED = "invited"
    ACTIVE = "active"
    WON = "won"
    DRAW = "draw"
    COMPLETED = "completed"
    DECLINED = "declined"
    ABANDONED = "abandoned"


class EndReason(StrEnum):
    LEFT = "left"
    PARTNER_LOST = "partner_lost"
    REPORTED = "reported"
    BLOCKED = "blocked"
    TIMEOUT = "timeout"
    SHUTDOWN = "shutdown"


class ReportCategory(StrEnum):
    HARASSMENT = "harassment"
    HATE = "hate"
    SEXUAL = "sexual"
    SPAM = "spam"
    SCAM = "scam"
    SELF_HARM = "self_harm"
    OTHER = "other"


class ReportStatus(StrEnum):
    OPEN = "open"
    REVIEWED = "reviewed"
    DISMISSED = "dismissed"


class MatchGender(StrEnum):
    """Self-reported, private, and used only to enforce mutual preferences.

    Never included in a partner payload. None means the user skipped the step.
    """

    WOMAN = "woman"
    MAN = "man"
    NONBINARY = "nonbinary"


# Safe Lane exists because women and non-binary people face different risks in
# anonymous 1:1 chat. One constant keeps the schema and the matcher in sync.
SAFE_LANE_GENDERS = frozenset({MatchGender.WOMAN, MatchGender.NONBINARY})


class InterestSlug(StrEnum):
    """Curated interests only. No free-text tags means no moderation surface."""

    MUSIC = "music"
    FILMS = "films"
    GAMES = "games"
    BOOKS = "books"
    ART = "art"
    FOOD = "food"
    TRAVEL = "travel"
    FITNESS = "fitness"
    NATURE = "nature"
    TECH = "tech"
    COMEDY = "comedy"
    ANIMALS = "animals"
    ASTROLOGY = "astrology"
    LANGUAGES = "languages"
    NIGHTLIFE = "nightlife"
    DEEP_TALK = "deep-talk"


class VibeIntent(StrEnum):
    CHAT = "chat"
    FRIENDS = "friends"
    DEEP = "deep"
    FLIRTING = "flirting"
    COMPANY = "company"


class VibeMood(StrEnum):
    COZY = "cozy"
    CURIOUS = "curious"
    PLAYFUL = "playful"
    LOWKEY = "lowkey"
    BOLD = "bold"


class VibeVerdict(StrEnum):
    """The one question after a chat. Only `would` can create a Spark."""

    WOULD = "would"
    UNSURE = "unsure"
    NO = "no"


class VibeStamp(StrEnum):
    """Positive-only stamps. Curated means there is no free-text moderation surface."""

    FUNNY = "funny"
    GREAT_LISTENER = "great-listener"
    WHOLESOME = "wholesome"
    CHAOTIC_GOOD = "chaotic-good"
    DEEP = "deep"
    CALM = "calm"
    BOLD = "bold"
    GAME_MASTER = "game-master"
    KIND = "kind"
    INTERESTING = "interesting"
