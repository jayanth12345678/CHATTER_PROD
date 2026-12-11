"""session vibes

Curated interests live in their own table so matching can later index by slug.
Intent and mood are short, validated strings on the session itself.

Revision ID: 47e882aa35e9
Revises: a1e93a9aa89b
Create Date: 2026-12-11 08:55:47.202340
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "47e882aa35e9"
down_revision: str | None = "a1e93a9aa89b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "session_interests",
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=24), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["sessions.id"],
            name=op.f("fk_session_interests_session_id_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_session_interests")),
        sa.UniqueConstraint(
            "session_id", "slug", name="uq_session_interests_session_slug"
        ),
    )
    op.create_index(
        "ix_session_interests_session_id",
        "session_interests",
        ["session_id"],
        unique=False,
    )
    op.create_index(
        "ix_session_interests_slug", "session_interests", ["slug"], unique=False
    )
    op.add_column("sessions", sa.Column("intent", sa.String(length=16), nullable=True))
    op.add_column("sessions", sa.Column("mood", sa.String(length=16), nullable=True))


def downgrade() -> None:
    op.drop_column("sessions", "mood")
    op.drop_column("sessions", "intent")
    op.drop_index("ix_session_interests_slug", table_name="session_interests")
    op.drop_index("ix_session_interests_session_id", table_name="session_interests")
    op.drop_table("session_interests")
