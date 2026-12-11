"""truth or dare round state

`games.state` stores the authoritative Truth or Dare round: tone, phase,
chooser/responder, dealt cards, chosen prompt and round history. Connect 4 keeps
using `games.board`; existing rows stay valid because `state` is nullable.

The new `truth_or_dare` game type and `completed` status are stored in the same
non-native `gametype` / `gamestatus` VARCHAR columns, so no type change is needed.
Fresh databases get the values from `app.models.enums.Enum` at insert time.

Revision ID: b7d9f1c3e5a2
Revises: f3c5d7e9a1b2
Create Date: 2026-12-12 09:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7d9f1c3e5a2"
down_revision: str | None = "f3c5d7e9a1b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("games", sa.Column("state", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("games", "state")
