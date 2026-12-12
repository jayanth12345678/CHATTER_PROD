"""Small in-chat games. The server owns the state; clients only send intentions.

A game belongs to one match and dies with it. Invitations are one-sided until
accepted, Connect 4 stores a flat list of 42 cells and Tic Tac Toe a flat list
of 9 cells (0 empty, 1 host, 2 guest), and the conversation games store an
authoritative round in `state`. No game screen ever becomes a second chat
surface: declining or leaving leaves the conversation exactly where it was.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    JSON,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin
from app.models.enums import GameStatus, GameType


def _game_type_enum() -> Enum:
    # Wide enough for `never_have_i_ever` (17 chars) and room to grow; the
    # column is a plain VARCHAR because the enum is non-native.
    return Enum(
        GameType,
        native_enum=False,
        length=32,
        values_callable=lambda members: [member.value for member in members],
        validate_strings=True,
    )


def _game_status_enum() -> Enum:
    return Enum(
        GameStatus,
        native_enum=False,
        length=16,
        values_callable=lambda members: [member.value for member in members],
        validate_strings=True,
        name="gamestatus",
    )


class Game(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "games"
    __table_args__ = (
        CheckConstraint("moves >= 0", name="non_negative_moves"),
        Index("ix_games_match_status", "match_id", "status"),
        Index("ix_games_status_turn_deadline", "status", "turn_deadline_at"),
        Index("ix_games_status_expires_at", "status", "expires_at"),
    )

    match_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), nullable=False
    )
    game_type: Mapped[GameType] = mapped_column(
        _game_type_enum(), default=GameType.CONNECT4, nullable=False
    )
    status: Mapped[GameStatus] = mapped_column(
        _game_status_enum(), default=GameStatus.INVITED, nullable=False
    )
    host_session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
    guest_session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
    board: Mapped[list[int]] = mapped_column(JSON, default=list, nullable=False)
    state: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    turn_session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sessions.id", ondelete="SET NULL")
    )
    winner_session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sessions.id", ondelete="SET NULL")
    )
    moves: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    turn_deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
