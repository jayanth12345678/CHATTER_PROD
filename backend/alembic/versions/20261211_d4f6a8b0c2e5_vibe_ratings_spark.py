"""private post-chat notes, positive stamps, and mutual Sparks

A rating is one row per match per rater. Tags are a separate child table so the
curated taxonomy stays queryable and a tag can be removed without touching the
verdict. Sparks only exist for a mutual "would talk again"; a one-sided yes is
never stored as a spark. All rows disappear with their match or session.

Revision ID: d4f6a8b0c2e5
Revises: c2d4e6f8a9b1
Create Date: 2026-12-11 12:30:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d4f6a8b0c2e5"
down_revision: str | None = "c2d4e6f8a9b1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "vibe_ratings",
        sa.Column("match_id", sa.Uuid(), nullable=False),
        sa.Column("rater_session_id", sa.Uuid(), nullable=False),
        sa.Column("ratee_session_id", sa.Uuid(), nullable=False),
        sa.Column(
            "verdict",
            sa.Enum(
                "would",
                "unsure",
                "no",
                name="vibeverdict",
                native_enum=False,
                length=8,
            ),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "rater_session_id <> ratee_session_id",
            name=op.f("ck_vibe_ratings_different_sessions"),
        ),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["matches.id"],
            name=op.f("fk_vibe_ratings_match_id_matches"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ratee_session_id"],
            ["sessions.id"],
            name=op.f("fk_vibe_ratings_ratee_session_id_sessions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["rater_session_id"],
            ["sessions.id"],
            name=op.f("fk_vibe_ratings_rater_session_id_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vibe_ratings")),
        sa.UniqueConstraint(
            "match_id", "rater_session_id", name="uq_vibe_ratings_match_rater"
        ),
    )
    op.create_index(
        "ix_vibe_ratings_ratee_created",
        "vibe_ratings",
        ["ratee_session_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_vibe_ratings_rater_created",
        "vibe_ratings",
        ["rater_session_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "vibe_rating_tags",
        sa.Column("rating_id", sa.Uuid(), nullable=False),
        sa.Column("tag", sa.String(length=24), nullable=False),
        sa.ForeignKeyConstraint(
            ["rating_id"],
            ["vibe_ratings.id"],
            name=op.f("fk_vibe_rating_tags_rating_id_vibe_ratings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("rating_id", "tag", name=op.f("pk_vibe_rating_tags")),
    )
    op.create_index(
        "ix_vibe_rating_tags_tag",
        "vibe_rating_tags",
        ["tag"],
        unique=False,
    )

    op.create_table(
        "sparks",
        sa.Column("match_id", sa.Uuid(), nullable=False),
        sa.Column("session_a_id", sa.Uuid(), nullable=False),
        sa.Column("session_b_id", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "session_a_id <> session_b_id",
            name=op.f("ck_sparks_different_sessions"),
        ),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["matches.id"],
            name=op.f("fk_sparks_match_id_matches"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["session_a_id"],
            ["sessions.id"],
            name=op.f("fk_sparks_session_a_id_sessions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["session_b_id"],
            ["sessions.id"],
            name=op.f("fk_sparks_session_b_id_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sparks")),
        sa.UniqueConstraint("match_id", name="uq_sparks_match"),
    )
    op.create_index(
        "ix_sparks_session_a_expires_at",
        "sparks",
        ["session_a_id", "expires_at"],
        unique=False,
    )
    op.create_index(
        "ix_sparks_session_b_expires_at",
        "sparks",
        ["session_b_id", "expires_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_sparks_session_b_expires_at", table_name="sparks")
    op.drop_index("ix_sparks_session_a_expires_at", table_name="sparks")
    op.drop_table("sparks")
    op.drop_index("ix_vibe_rating_tags_tag", table_name="vibe_rating_tags")
    op.drop_table("vibe_rating_tags")
    op.drop_index("ix_vibe_ratings_rater_created", table_name="vibe_ratings")
    op.drop_index("ix_vibe_ratings_ratee_created", table_name="vibe_ratings")
    op.drop_table("vibe_ratings")
