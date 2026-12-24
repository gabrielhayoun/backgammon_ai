"""The history read model: a match's line for each user who holds a seat in it.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-24

BG-44 lists a guest's own matches, newest first, and replays them. ``match_history``
holds one row for each user who holds a seat in a match (one for a hot-seat match), with
what a list line says: the seats, the length, the score, the winner and the times. The
store writes the rows in the unit of work that writes the match, so they never disagree
with it; the index ``ix_match_history_user_started`` serves a user's matches newest
first, page by page.

The rows of the matches already stored are filled in from ``matches``: the times from
the row, the length, the Jacoby flag, the scores and the winner from the snapshot's
JSON. A value the snapshot does not hold as it should (a damaged row) becomes a zero
score, no length and no winner, which the match's next write corrects.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _number(path: str, otherwise: str) -> str:
    """Return the SQL that reads a whole number of the snapshot, or ``otherwise``."""
    return (
        f"CASE WHEN jsonb_typeof(m.snapshot #> '{path}') = 'number' "
        f"THEN (m.snapshot #>> '{path}')::numeric::integer ELSE {otherwise} END"
    )


# The f-string joins constants of this module only: no value comes from outside.
_BACKFILL = f"""
INSERT INTO match_history (
    match_id, user_id, white_user_id, black_user_id, length, jacoby,
    white_score, black_score, winner, started_at, updated_at
)
SELECT
    m.id, seat.user_id, m.white_user_id, m.black_user_id,
    {_number("{settings,length}", "NULL")},
    COALESCE(m.snapshot #>> '{{settings,jacoby}}' = 'true', false),
    {_number("{score,white}", "0")},
    {_number("{score,black}", "0")},
    CASE WHEN m.snapshot ->> 'winner' IN ('white', 'black')
         THEN m.snapshot ->> 'winner' END,
    m.created_at, m.updated_at
FROM matches AS m
CROSS JOIN LATERAL (
    SELECT m.white_user_id AS user_id UNION SELECT m.black_user_id
) AS seat
"""  # noqa: S608


def upgrade() -> None:
    """Create the read model and its index, and fill it from the stored matches."""
    op.create_table(
        "match_history",
        sa.Column("match_id", sa.Text(), nullable=False),
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("white_user_id", sa.Text(), nullable=False),
        sa.Column("black_user_id", sa.Text(), nullable=False),
        sa.Column("length", sa.Integer(), nullable=True),
        sa.Column("jacoby", sa.Boolean(), nullable=False),
        sa.Column("white_score", sa.Integer(), nullable=False),
        sa.Column("black_score", sa.Integer(), nullable=False),
        sa.Column("winner", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["match_id"], ["matches.id"], name=op.f("fk_match_history_match_id_matches")
        ),
        sa.PrimaryKeyConstraint("match_id", "user_id", name=op.f("pk_match_history")),
    )
    op.create_index(
        op.f("ix_match_history_user_started"),
        "match_history",
        ["user_id", "started_at", "match_id"],
    )
    op.execute(_BACKFILL)


def downgrade() -> None:
    """Drop the index, then the read model: the matches keep everything it held."""
    op.drop_index(op.f("ix_match_history_user_started"), table_name="match_history")
    op.drop_table("match_history")
