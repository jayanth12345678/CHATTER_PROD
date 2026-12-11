"""private match preferences and Safe Lane

Gender is self-reported and private; looking_for is a small canonical CSV so the
matching filter stays a cheap string parse on the launch tier. Fallback and Safe
Lane default to the least surprising safe behaviour for existing sessions.

Revision ID: c2d4e6f8a9b1
Revises: 8b1f0c2d4e6a
Create Date: 2026-12-11 11:05:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c2d4e6f8a9b1"
down_revision: str | None = "8b1f0c2d4e6a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("sessions", sa.Column("gender", sa.String(length=16), nullable=True))
    op.add_column(
        "sessions", sa.Column("looking_for", sa.String(length=48), nullable=True)
    )
    op.add_column(
        "sessions",
        sa.Column(
            "open_to_fallback",
            sa.Boolean(),
            server_default=sa.true(),
            nullable=False,
        ),
    )
    op.add_column(
        "sessions",
        sa.Column(
            "safe_lane",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("sessions", "safe_lane")
    op.drop_column("sessions", "open_to_fallback")
    op.drop_column("sessions", "looking_for")
    op.drop_column("sessions", "gender")
