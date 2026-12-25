"""Add the guards of the paid models: the operator's settings, the usage, difficulties.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-25

BG-65 seats Claude, whose every play is a paid call, and guards what the calls cost:

- ``operator_settings`` holds the operator's live settings by key, such as the
  kill switch that ``backgammon-bots llm off`` sets and the server reads within seconds;
- ``llm_usage`` holds one row per call: when it ended, the match, the provider, the
  model, the effort, the tokens, the cost in US dollars, the outcome and the latency;
  its index on ``recorded_at`` serves the daily budget's sum and the clean-up;
- ``matches`` gains a difficulty per seat, null for every seat but a bot with levels,
  so that a match keeps the difficulty it was started with.

The upgrade changes no existing row: the stored matches have no difficulty. The
downgrade drops the two tables and the two columns, with what they hold.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DIFFICULTIES = "('easy', 'medium', 'hard')"


def upgrade() -> None:
    """Create the operator's settings and the usage, and the seats' difficulties."""
    op.create_table(
        "operator_settings",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_operator_settings")),
    )
    op.create_table(
        "llm_usage",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("match_id", sa.Text(), nullable=True),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("effort", sa.Text(), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("cache_write_tokens", sa.Integer(), nullable=True),
        sa.Column("cache_read_tokens", sa.Integer(), nullable=True),
        sa.Column("cost_usd", sa.Numeric(12, 6), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.CheckConstraint("cost_usd >= 0", name=op.f("ck_llm_usage_cost_usd")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_llm_usage")),
    )
    op.create_index(
        "ix_llm_usage_recorded_at", "llm_usage", ["recorded_at"], unique=False
    )
    for side in ("white", "black"):
        column = f"{side}_difficulty"
        op.add_column("matches", sa.Column(column, sa.Text(), nullable=True))
        op.create_check_constraint(
            op.f(f"ck_matches_{column}"), "matches", f"{column} IN {_DIFFICULTIES}"
        )


def downgrade() -> None:
    """Drop the seats' difficulties, the usage and the operator's settings."""
    for side in ("black", "white"):
        column = f"{side}_difficulty"
        op.drop_constraint(op.f(f"ck_matches_{column}"), "matches", type_="check")
        op.drop_column("matches", column)
    op.drop_index("ix_llm_usage_recorded_at", table_name="llm_usage")
    op.drop_table("llm_usage")
    op.drop_table("operator_settings")
