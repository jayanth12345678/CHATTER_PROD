"""saved connections, mutual Spark keeps, and shared streaks

A Spark is an offer. `saved_connections` stores each person's private keep
answer; only a second keep activates the row. Sessions are stored in UUID order
so the unique pair constraint protects both directions. Matches gain a nullable
`connection_id`: connection rooms use the normal chat and retention rules, while
the streak stays with the connection row across rooms.

Revision ID: e7b2c4d6f8a1
Revises: d4f6a8b0c2e5
Create Date: 2026-12-11 15:10:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e7b2c4d6f8a1"
down_revision: str | None = "d4f6a8b0c2e5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "saved_connections",
        sa.Column("session_a_id", sa.Uuid(), nullable=False),
        sa.Column("session_b_id", sa.Uuid(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "active",
                "frozen",
                "removed",
                name="connectionstatus",
                native_enum=False,
                length=8,
            ),
            nullable=False,
        ),
        sa.Column("a_kept_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("b_kept_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("frozen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("streak_days", sa.Integer(), nullable=False),
        sa.Column("streak_last_date", sa.Date(), nullable=True),
        sa.Column("a_spoke_on", sa.Date(), nullable=True),
        sa.Column("b_spoke_on", sa.Date(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "session_a_id < session_b_id",
            name=op.f("ck_saved_connections_ordered_sessions"),
        ),
        sa.ForeignKeyConstraint(
            ["session_a_id"],
            ["sessions.id"],
            name=op.f("fk_saved_connections_session_a_id_sessions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["session_b_id"],
            ["sessions.id"],
            name=op.f("fk_saved_connections_session_b_id_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_saved_connections")),
        sa.UniqueConstraint(
            "session_a_id", "session_b_id", name="uq_saved_connections_pair"
        ),
    )
    op.create_index(
        "ix_saved_connections_session_a_status",
        "saved_connections",
        ["session_a_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_saved_connections_session_b_status",
        "saved_connections",
        ["session_b_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_saved_connections_status_expires_at",
        "saved_connections",
        ["status", "expires_at"],
        unique=False,
    )

    op.add_column(
        "matches",
        sa.Column("connection_id", sa.Uuid(), nullable=True),
    )
    op.create_index(
        "ix_matches_connection_id",
        "matches",
        ["connection_id"],
        unique=False,
    )
    op.create_foreign_key(
        op.f("fk_matches_connection_id_saved_connections"),
        "matches",
        "saved_connections",
        ["connection_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_matches_connection_id_saved_connections"),
        "matches",
        type_="foreignkey",
    )
    op.drop_index("ix_matches_connection_id", table_name="matches")
    op.drop_column("matches", "connection_id")

    op.drop_index(
        "ix_saved_connections_status_expires_at",
        table_name="saved_connections",
    )
    op.drop_index(
        "ix_saved_connections_session_b_status",
        table_name="saved_connections",
    )
    op.drop_index(
        "ix_saved_connections_session_a_status",
        table_name="saved_connections",
    )
    op.drop_table("saved_connections")
