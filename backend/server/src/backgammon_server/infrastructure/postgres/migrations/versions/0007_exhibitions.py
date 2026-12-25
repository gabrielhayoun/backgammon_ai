"""Mark the exhibitions between built-in bots: the guest who started each one.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-25

BG-67 lets a guest start a match between two built-in bots, an exhibition that anyone
may watch and read. ``matches.exhibition_by`` holds the id of the guest who started it,
null for every other match, so the one column is both the flag and what the per-guest
limit counts. It has no foreign key: a record outlives a guest that the clean-up
removed. The partial index ``ix_matches_exhibitions`` lists the exhibitions newest first
and serves the limits.

The upgrade changes no existing row: no stored match is an exhibition. The downgrade
drops the index and the column, with what the column holds: the exhibitions then read as
matches between two bots that nobody holds a seat in.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the starter's column and the exhibitions' index."""
    op.add_column("matches", sa.Column("exhibition_by", sa.Text(), nullable=True))
    op.create_index(
        "ix_matches_exhibitions",
        "matches",
        ["created_at", "id"],
        unique=False,
        postgresql_where=sa.text("exhibition_by IS NOT NULL"),
    )


def downgrade() -> None:
    """Drop the index and the column."""
    op.drop_index(
        "ix_matches_exhibitions",
        table_name="matches",
        postgresql_where=sa.text("exhibition_by IS NOT NULL"),
    )
    op.drop_column("matches", "exhibition_by")
