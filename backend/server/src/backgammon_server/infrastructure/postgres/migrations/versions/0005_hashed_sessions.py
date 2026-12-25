"""Hash the session ids, and index the sessions for the clean-up.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-25

BG-52 stores the SHA-256 hash of a session's id instead of the id (ADR-010): the cookie
still carries the id, the table holds its digest, and a leaked table opens no session.

The upgrade renames ``sessions.id`` to ``token_hash`` and rewrites each value as the
lower-case hexadecimal SHA-256 of its own text, which is what the server computes from a
cookie before it looks a session up. A guest's cookie holds the raw id, which now hashes
to its row, so no guest loses its session; no other table changes. It also creates
``ix_sessions_user_expires``, which tells the clean-up whether a guest has a recent
session.

The downgrade cannot turn a digest back into an id, and a digest left in the ``id``
column of the older code would be a session id that a leaked table had already opened.
It therefore deletes every session. Users, matches and history stay: a guest keeps its
past, and its next visit makes a new guest.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Rename the key, hash its values in place, and index the sessions by user."""
    op.alter_column("sessions", "id", new_column_name="token_hash")
    op.execute(
        "UPDATE sessions "
        "SET token_hash = encode(sha256(convert_to(token_hash, 'UTF8')), 'hex')"
    )
    op.create_index(
        "ix_sessions_user_expires", "sessions", ["user_id", "expires_at"], unique=False
    )


def downgrade() -> None:
    """Drop the index, delete the sessions, whose ids are lost, and rename the key."""
    op.drop_index("ix_sessions_user_expires", table_name="sessions")
    op.execute("DELETE FROM sessions")
    op.alter_column("sessions", "token_hash", new_column_name="id")
