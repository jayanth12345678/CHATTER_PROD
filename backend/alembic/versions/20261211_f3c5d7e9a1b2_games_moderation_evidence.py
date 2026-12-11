"""game boards, report evidence snapshots, and moderation audit

`games` stores an authoritative Connect 4 board per match. `reports.evidence`
copies the last messages at report time so human review still works after the
30-day conversation retention window. `moderation_actions` is the append-only
trail of every human decision, and `saved_connections.source_match_id` lets the
realtime payload identify the exact Spark that produced a connection.

Revision ID: f3c5d7e9a1b2
Revises: e7b2c4d6f8a1
Create Date: 2026-12-11 17:40:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f3c5d7e9a1b2"
down_revision: str | None = "e7b2c4d6f8a1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "saved_connections",
        sa.Column("source_match_id", sa.Uuid(), nullable=True),
    )
    op.create_index(
        "ix_saved_connections_source_match_id",
        "saved_connections",
        ["source_match_id"],
        unique=False,
    )
    op.create_foreign_key(
        op.f("fk_saved_connections_source_match_id_matches"),
        "saved_connections",
        "matches",
        ["source_match_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.add_column("reports", sa.Column("evidence", sa.JSON(), nullable=True))
    op.add_column(
        "reports", sa.Column("reviewed_by", sa.String(length=80), nullable=True)
    )
    op.add_column("reports", sa.Column("resolution_note", sa.Text(), nullable=True))

    op.create_table(
        "games",
        sa.Column(
            "match_id", sa.Uuid(), nullable=False
        ),
        sa.Column(
            "game_type",
            sa.Enum(
                "connect4",
                name="gametype",
                native_enum=False,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "invited",
                "active",
                "won",
                "draw",
                "declined",
                "abandoned",
                name="gamestatus",
                native_enum=False,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("host_session_id", sa.Uuid(), nullable=False),
        sa.Column("guest_session_id", sa.Uuid(), nullable=False),
        sa.Column("board", sa.JSON(), nullable=False),
        sa.Column("turn_session_id", sa.Uuid(), nullable=True),
        sa.Column("winner_session_id", sa.Uuid(), nullable=True),
        sa.Column("moves", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("turn_deadline_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("moves >= 0", name=op.f("ck_games_non_negative_moves")),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["matches.id"],
            name=op.f("fk_games_match_id_matches"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["host_session_id"],
            ["sessions.id"],
            name=op.f("fk_games_host_session_id_sessions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["guest_session_id"],
            ["sessions.id"],
            name=op.f("fk_games_guest_session_id_sessions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["turn_session_id"],
            ["sessions.id"],
            name=op.f("fk_games_turn_session_id_sessions"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["winner_session_id"],
            ["sessions.id"],
            name=op.f("fk_games_winner_session_id_sessions"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_games")),
    )
    op.create_index(
        "ix_games_match_status", "games", ["match_id", "status"], unique=False
    )
    op.create_index(
        "ix_games_status_turn_deadline",
        "games",
        ["status", "turn_deadline_at"],
        unique=False,
    )
    op.create_index(
        "ix_games_status_expires_at",
        "games",
        ["status", "expires_at"],
        unique=False,
    )

    op.create_table(
        "moderation_actions",
        sa.Column("report_id", sa.Uuid(), nullable=True),
        sa.Column("actor", sa.String(length=80), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("subject_session_id", sa.Uuid(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["report_id"],
            ["reports.id"],
            name=op.f("fk_moderation_actions_report_id_reports"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["subject_session_id"],
            ["sessions.id"],
            name=op.f("fk_moderation_actions_subject_session_id_sessions"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_moderation_actions")),
    )
    op.create_index(
        "ix_moderation_actions_report_id",
        "moderation_actions",
        ["report_id"],
        unique=False,
    )
    op.create_index(
        "ix_moderation_actions_created_at",
        "moderation_actions",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_moderation_actions_created_at", table_name="moderation_actions"
    )
    op.drop_index("ix_moderation_actions_report_id", table_name="moderation_actions")
    op.drop_table("moderation_actions")

    op.drop_index("ix_games_status_expires_at", table_name="games")
    op.drop_index("ix_games_status_turn_deadline", table_name="games")
    op.drop_index("ix_games_match_status", table_name="games")
    op.drop_table("games")

    op.drop_column("reports", "resolution_note")
    op.drop_column("reports", "reviewed_by")
    op.drop_column("reports", "evidence")

    op.drop_constraint(
        op.f("fk_saved_connections_source_match_id_matches"),
        "saved_connections",
        type_="foreignkey",
    )
    op.drop_index(
        "ix_saved_connections_source_match_id",
        table_name="saved_connections",
    )
    op.drop_column("saved_connections", "source_match_id")
