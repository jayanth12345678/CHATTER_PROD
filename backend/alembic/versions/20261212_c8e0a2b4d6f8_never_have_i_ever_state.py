"""widen the non-native game type column for Never Have I Ever

`never_have_i_ever` is 17 characters, but the `gametype` column was created as
a non-native VARCHAR(16) when only Connect 4 existed. The column is widened to
32 so the stored string keeps fitting. No enum type has to be rebuilt because
the values are plain strings, and existing rows stay valid.

Revision ID: c8e0a2b4d6f8
Revises: b7d9f1c3e5a2
Create Date: 2026-12-12 18:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c8e0a2b4d6f8"
down_revision: str | None = "b7d9f1c3e5a2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "games",
        "game_type",
        existing_type=sa.String(length=16),
        type_=sa.String(length=32),
        existing_nullable=False,
    )


def downgrade() -> None:
    # The shorter column cannot hold the new value, so remove those rows before
    # narrowing. Games are ephemeral by design.
    op.execute("delete from games where game_type = 'never_have_i_ever'")
    op.alter_column(
        "games",
        "game_type",
        existing_type=sa.String(length=32),
        type_=sa.String(length=16),
        existing_nullable=False,
    )
