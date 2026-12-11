"""match compatibility score and human summary

The score is for debugging and ordering only; the summary is the one sentence
shown in the match intro. Both are nullable so historic matches stay readable.

Revision ID: 8b1f0c2d4e6a
Revises: 47e882aa35e9
Create Date: 2026-12-11 10:20:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "8b1f0c2d4e6a"
down_revision: str | None = "47e882aa35e9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "matches",
        sa.Column("compatibility_score", sa.Float(), nullable=True),
    )
    op.add_column(
        "matches",
        sa.Column("match_summary", sa.String(length=200), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("matches", "match_summary")
    op.drop_column("matches", "compatibility_score")
