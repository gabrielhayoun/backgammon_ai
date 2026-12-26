"""Add the commentary of the bots: what a seat says with each event.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-26

BG-66 carries what a bot says about its play (Claude's comment, a network's analysis,
the seat's notice) from the bot to the screen. ``match_commentary`` stores each line
beside the event it belongs to, joined by ``(match_id, seq)``, in the transaction that
writes the event: a side record, never part of the log, so a match replays the same
without it (ADR-004). A row names its author (the bot's user), the side the author
played, its kind and its line, which the checks bound to 1 to 200 characters. The key
is ``(match_id, seq, author, kind)``; the foreign key to ``match_events`` keeps a line
from outliving, or getting ahead of, its event.

The upgrade changes no existing row: no stored match has commentary. The downgrade drops
the table, with every line it holds.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the commentary table."""
    op.create_table(
        "match_commentary",
        sa.Column("match_id", sa.Text(), nullable=False),
        sa.Column("seq", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("author", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("side", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('comment', 'analysis', 'notice')",
            name=op.f("ck_match_commentary_kind"),
        ),
        sa.CheckConstraint(
            "side IN ('white', 'black')", name=op.f("ck_match_commentary_side")
        ),
        sa.CheckConstraint(
            "char_length(text) BETWEEN 1 AND 200", name=op.f("ck_match_commentary_text")
        ),
        sa.ForeignKeyConstraint(
            ["match_id", "seq"],
            ["match_events.match_id", "match_events.seq"],
            name=op.f("fk_match_commentary_match_id_match_events"),
        ),
        sa.PrimaryKeyConstraint(
            "match_id", "seq", "author", "kind", name=op.f("pk_match_commentary")
        ),
    )


def downgrade() -> None:
    """Drop the commentary table."""
    op.drop_table("match_commentary")
