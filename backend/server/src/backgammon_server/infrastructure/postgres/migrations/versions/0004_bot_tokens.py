"""The bot tokens that the operator issues to outside bots.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-24

BG-49 lets the operator register outside bots and issue them Bearer tokens from the
server's command line. ``bot_tokens`` holds what the server keeps of a token: the
SHA-256 hash of the secret (never the secret), a short non-secret prefix for the
operator's listings, and when the token was issued, last used and revoked. The hash and
the prefix are each unique: the hash is the key a request's token is looked up by.

``bot_id`` names a user without a foreign key, like the seats and the sessions do: the
use cases check the bot, and the store enforces only what its ports promise.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the table of the bot tokens."""
    op.create_table(
        "bot_tokens",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("bot_id", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=True),
        sa.Column("prefix", sa.Text(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bot_tokens")),
        sa.UniqueConstraint("prefix", name=op.f("uq_bot_tokens_prefix")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_bot_tokens_token_hash")),
    )


def downgrade() -> None:
    """Drop the table: the operator's tokens are gone, and the bots stay users."""
    op.drop_table("bot_tokens")
