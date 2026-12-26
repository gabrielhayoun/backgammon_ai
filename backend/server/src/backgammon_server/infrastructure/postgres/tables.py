"""The PostgreSQL schema, as SQLAlchemy Core tables (ADR-009).

The tables are what the repositories read and write, and what Alembic compares with a
migrated database; the migrations in ``migrations/versions/`` create them, and a test
checks that both agree.

- ``users``: guests and bots, with their kind, name, roles and creation time. Kinds and
  roles are the application's enum values, which the reads check; the schema does not
  list them.
- ``sessions``: the guests' browser sessions, keyed by the SHA-256 hash of the session
  id that the cookie carries, never the id (BG-52, ADR-010); the index
  ``ix_sessions_user_expires`` tells the clean-up whether a guest has a recent one.
- ``bot_tokens``: the Bearer tokens the operator issued to outside bots (BG-49): the
  SHA-256 hash of each secret, never the secret, with a unique display prefix and when
  the token was issued, last used and revoked.
- ``matches``: each match's seats, version and snapshot (JSON), with GNU Backgammon's
  Position ID and Match ID beside it, and whether the match is over (``finished``); the
  partial index ``ix_matches_unfinished`` lists the others (BG-36).
- ``match_history``: the history read model (BG-44): one row for each user who holds a
  seat in a match, with what a list line says (the seats, the length, the score, the
  winner and the times), so that a user's matches are one range of the index
  ``ix_match_history_user_started``. Its rows are written with the match's.
- ``match_events``: each match's log, keyed by ``(match_id, seq)``.
- ``match_commentary``: what a bot said with an event (BG-66), keyed by ``(match_id,
  seq, author, kind)``, with the side the author played and the line (1 to 200
  characters), joined to ``match_events`` by ``(match_id, seq)``: a side record, never
  part of the events, written in the transaction that writes them.
- ``match_commands``: one row per command that recorded events, keyed by
  ``(match_id, cmd_id)``, so that a command id is recorded once per match even when its
  command appends several events.
- ``operator_settings``: the operator's live settings by key, such as the kill switch
  of the paid models (BG-65).
- ``llm_usage``: one row per paid model call (BG-65): when it ended, the match, the
  provider, the model, the effort, the tokens, the cost in US dollars, the outcome and
  the latency;
  the index ``ix_llm_usage_recorded_at`` serves the day's sum and the clean-up. A row
  has no foreign key: it outlives a deleted match.

A ``matches`` row also holds the difficulty of each seat of a bot with levels, Claude's,
null for every other seat (BG-65), and ``exhibition_by``, the id of the guest who
started the match as an exhibition between two built-in bots, null for every other
match (BG-67); the partial index ``ix_matches_exhibitions`` lists the exhibitions
newest first. The column has no foreign key: it outlives a guest that the clean-up
removed.

Constraints are named by :data:`NAMING_CONVENTION`, so that the store can tell which
key refused a write.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    MetaData,
    Numeric,
    Table,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

__all__ = [
    "NAMING_CONVENTION",
    "bot_tokens",
    "llm_usage",
    "match_commands",
    "match_commentary",
    "match_events",
    "match_history",
    "matches",
    "metadata",
    "operator_settings",
    "sessions",
    "users",
]

NAMING_CONVENTION: Final[Mapping[str, str]] = MappingProxyType(
    {
        "pk": "pk_%(table_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    }
)
"""How constraints and indexes are named: ``pk_users``, ``ck_matches_version``…"""

metadata: Final = MetaData(naming_convention=dict(NAMING_CONVENTION))
"""Every table of the store."""

users: Final = Table(
    "users",
    metadata,
    Column("id", Text, primary_key=True),
    Column("kind", Text, nullable=False),
    Column("display_name", Text, nullable=False),
    Column("roles", ARRAY(Text), nullable=False),
    Column("owner_id", Text, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
)
"""Guests and bots."""

sessions: Final = Table(
    "sessions",
    metadata,
    Column("token_hash", Text, primary_key=True),
    Column("user_id", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    CheckConstraint("expires_at > created_at", name="window"),
    Index("ix_sessions_user_expires", "user_id", "expires_at"),
)
"""The guests' browser sessions, keyed by the hash of their ids."""

bot_tokens: Final = Table(
    "bot_tokens",
    metadata,
    Column("id", Text, primary_key=True),
    Column("bot_id", Text, nullable=False),
    Column("label", Text, nullable=True),
    Column("prefix", Text, nullable=False),
    Column("token_hash", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("last_used_at", DateTime(timezone=True), nullable=True),
    Column("revoked_at", DateTime(timezone=True), nullable=True),
    UniqueConstraint("prefix"),
    UniqueConstraint("token_hash"),
)
"""The bot tokens: their hashes, and when they were used and revoked."""

matches: Final = Table(
    "matches",
    metadata,
    Column("id", Text, primary_key=True),
    Column("white_user_id", Text, nullable=False),
    Column("black_user_id", Text, nullable=False),
    Column("version", Integer, nullable=False),
    Column("snapshot", JSONB, nullable=False),
    Column("snapshot_schema_version", Integer, nullable=False),
    Column("gnubg_position_id", Text, nullable=True),
    Column("gnubg_match_id", Text, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("finished", Boolean, nullable=False),
    Column("white_difficulty", Text, nullable=True),
    Column("black_difficulty", Text, nullable=True),
    Column("exhibition_by", Text, nullable=True),
    CheckConstraint("version >= 1", name="version"),
    CheckConstraint(
        "white_difficulty IN ('easy', 'medium', 'hard')", name="white_difficulty"
    ),
    CheckConstraint(
        "black_difficulty IN ('easy', 'medium', 'hard')", name="black_difficulty"
    ),
    Index(
        "ix_matches_unfinished",
        "created_at",
        "id",
        postgresql_where=text("NOT finished"),
    ),
    Index(
        "ix_matches_exhibitions",
        "created_at",
        "id",
        postgresql_where=text("exhibition_by IS NOT NULL"),
    ),
)
"""Each match's row: its seats and their difficulties, its latest snapshot, whether the
match is over, and, for an exhibition between two built-in bots, the guest who started
it."""

match_history: Final = Table(
    "match_history",
    metadata,
    Column("match_id", Text, ForeignKey("matches.id"), primary_key=True),
    Column("user_id", Text, primary_key=True),
    Column("white_user_id", Text, nullable=False),
    Column("black_user_id", Text, nullable=False),
    Column("length", Integer, nullable=True),
    Column("jacoby", Boolean, nullable=False),
    Column("white_score", Integer, nullable=False),
    Column("black_score", Integer, nullable=False),
    Column("winner", Text, nullable=True),
    Column("started_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Index("ix_match_history_user_started", "user_id", "started_at", "match_id"),
)
"""The history read model: a match's line for each user who holds a seat in it."""

match_events: Final = Table(
    "match_events",
    metadata,
    Column("match_id", Text, ForeignKey("matches.id"), primary_key=True),
    Column("seq", Integer, primary_key=True, autoincrement=False),
    Column("event_type", Text, nullable=False),
    Column("schema_version", Integer, nullable=False),
    Column("payload", JSONB, nullable=False),
    Column("cmd_id", Text, nullable=True),
    Column("recorded_at", DateTime(timezone=True), nullable=False),
    CheckConstraint("seq >= 1", name="seq"),
    CheckConstraint("schema_version >= 1", name="schema_version"),
)
"""Each match's log of events, numbered from 1 without gaps."""

match_commentary: Final = Table(
    "match_commentary",
    metadata,
    Column("match_id", Text, primary_key=True),
    Column("seq", Integer, primary_key=True, autoincrement=False),
    Column("author", Text, primary_key=True),
    Column("kind", Text, primary_key=True),
    Column("side", Text, nullable=False),
    Column("text", Text, nullable=False),
    ForeignKeyConstraint(
        ["match_id", "seq"], ["match_events.match_id", "match_events.seq"]
    ),
    CheckConstraint("kind IN ('comment', 'analysis', 'notice')", name="kind"),
    CheckConstraint("side IN ('white', 'black')", name="side"),
    CheckConstraint("char_length(text) BETWEEN 1 AND 200", name="text"),
)
"""What a bot said with an event: a side record, joined to the log by match and seq."""

match_commands: Final = Table(
    "match_commands",
    metadata,
    Column("match_id", Text, ForeignKey("matches.id"), primary_key=True),
    Column("cmd_id", Text, primary_key=True),
    Column("first_seq", Integer, nullable=False),
    Column("last_seq", Integer, nullable=False),
    CheckConstraint("first_seq >= 1 AND last_seq >= first_seq", name="seqs"),
)
"""The commands each match recorded, with the range of the log they wrote."""

operator_settings: Final = Table(
    "operator_settings",
    metadata,
    Column("key", Text, primary_key=True),
    Column("value", Text, nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
"""The operator's live settings, by key."""

llm_usage: Final = Table(
    "llm_usage",
    metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    Column("recorded_at", DateTime(timezone=True), nullable=False),
    Column("match_id", Text, nullable=True),
    Column("provider", Text, nullable=False),
    Column("model", Text, nullable=False),
    Column("effort", Text, nullable=True),
    Column("input_tokens", Integer, nullable=True),
    Column("output_tokens", Integer, nullable=True),
    Column("cache_write_tokens", Integer, nullable=True),
    Column("cache_read_tokens", Integer, nullable=True),
    Column("cost_usd", Numeric(12, 6, asdecimal=False), nullable=False),
    Column("outcome", Text, nullable=False),
    Column("latency_ms", Integer, nullable=True),
    CheckConstraint("cost_usd >= 0", name="cost_usd"),
    Index("ix_llm_usage_recorded_at", "recorded_at"),
)
"""One row per paid model call, with what it cost."""
