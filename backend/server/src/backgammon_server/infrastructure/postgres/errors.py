"""What the database's errors mean to the application (ADR-009).

Every statement of the store runs inside :func:`storage_errors`, so no SQLAlchemy error
reaches the application:

- a unique violation becomes the port's conflict by the key that refused the write:
  ``pk_users``, ``pk_sessions``, ``pk_matches`` and ``pk_bot_tokens`` mean an id is
  taken, and ``uq_bot_tokens_prefix`` and ``uq_bot_tokens_token_hash`` that a token's
  prefix or hash is (``DuplicateIdError``), ``pk_match_events`` that the match's log
  moved on (``VersionConflictError``), and ``pk_match_commands`` that the command was
  recorded (``DuplicateCommandError``);
- any other error becomes a :class:`StorageError`: the database cannot be reached, or it
  refused a statement for a reason the ports do not name.

Each new error is chained to SQLAlchemy's. Its message holds the first line of the
driver's message only: PostgreSQL's details may quote the values of a row, and the
engine hides statement parameters from its own messages too.
"""

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from types import MappingProxyType
from typing import Final

from psycopg.errors import UniqueViolation
from sqlalchemy.exc import DBAPIError, IntegrityError, SQLAlchemyError

from backgammon_server.application.errors import (
    ConflictError,
    DuplicateCommandError,
    DuplicateIdError,
    VersionConflictError,
)

__all__ = ["StorageError", "storage_errors"]


class StorageError(Exception):
    """The database failed in a way the ports do not name.

    It cannot be reached, or it refused a statement for another reason than a conflict.
    The delivery layer answers it as any unexpected failure.
    """


_CONFLICTS: Final[Mapping[str, Callable[[], ConflictError]]] = MappingProxyType(
    {
        "pk_users": lambda: DuplicateIdError(
            "a user with this id is already stored: another unit of work committed it"
        ),
        "pk_sessions": lambda: DuplicateIdError(
            "a session with this id is already stored: another unit of work "
            "committed it"
        ),
        "pk_bot_tokens": lambda: DuplicateIdError(
            "a bot token with this id is already stored: another unit of work "
            "committed it"
        ),
        "uq_bot_tokens_prefix": lambda: DuplicateIdError(
            "a bot token with this prefix is already stored: another unit of work "
            "committed it"
        ),
        "uq_bot_tokens_token_hash": lambda: DuplicateIdError(
            "a bot token with this hash is already stored: another unit of work "
            "committed it"
        ),
        "pk_matches": lambda: DuplicateIdError(
            "a match with this id is already stored: another unit of work committed it"
        ),
        "pk_match_events": lambda: VersionConflictError(
            "the match's log moved on: another unit of work appended after the same "
            "version, and committed first"
        ),
        "pk_match_commands": lambda: DuplicateCommandError(
            "the match has recorded this command: another unit of work committed it "
            "first"
        ),
    }
)
"""The conflict each key means when it refuses a write."""


@contextmanager
def storage_errors() -> Iterator[None]:
    """Turn the database's errors raised in the block into the ports' errors.

    :raises ConflictError: For a unique violation of one of the store's keys.
    :raises StorageError: For any other error of SQLAlchemy or the driver.
    """
    try:
        yield
    except IntegrityError as error:
        conflict = _conflict(error)
        if conflict is None:
            raise _failure(error) from error
        raise conflict from error
    except SQLAlchemyError as error:
        raise _failure(error) from error


def _conflict(error: IntegrityError) -> ConflictError | None:
    """Return the conflict a unique violation means, if one of the store's keys."""
    cause = error.orig
    if not isinstance(cause, UniqueViolation):
        return None
    make = _CONFLICTS.get(cause.diag.constraint_name or "")
    return None if make is None else make()


def _failure(error: SQLAlchemyError) -> StorageError:
    """Return the storage error for ``error``, named by its driver's error if any."""
    cause: BaseException = error
    if isinstance(error, DBAPIError) and error.orig is not None:
        cause = error.orig
    first_line = str(cause).partition("\n")[0]
    return StorageError(f"the database failed: {type(cause).__name__}: {first_line}")
