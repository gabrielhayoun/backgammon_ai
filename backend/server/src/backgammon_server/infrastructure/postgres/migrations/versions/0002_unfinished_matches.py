"""Unfinished matches: a flag on each match, and an index of those not over.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-24

BG-36's sweeper resumes, at startup, the matches that wait on a bot, and the store lists
the unfinished matches for it (``MatchRepository.unfinished``). ``matches.finished`` is
true once a match is over; the store writes it from the snapshot with every row, and
this revision sets it for the rows already stored, from their snapshot's phase. A row
whose snapshot has no phase it can read counts as unfinished until its next write. The
partial index ``ix_matches_unfinished`` lists the unfinished matches oldest first.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the flag, set it from each stored snapshot, and index the unfinished."""
    op.add_column("matches", sa.Column("finished", sa.Boolean(), nullable=True))
    op.execute(
        "UPDATE matches SET finished = "
        "COALESCE(snapshot ->> 'phase' = 'match_over', false)"
    )
    op.alter_column("matches", "finished", nullable=False)
    op.create_index(
        op.f("ix_matches_unfinished"),
        "matches",
        ["created_at", "id"],
        postgresql_where=sa.text("NOT finished"),
    )


def downgrade() -> None:
    """Drop the index, then the flag."""
    op.drop_index(op.f("ix_matches_unfinished"), table_name="matches")
    op.drop_column("matches", "finished")
