"""Database errors become the ports' errors or ``StorageError`` (spec BG-35, U011).

The errors are built here as psycopg and SQLAlchemy raise them, with the diagnostics
PostgreSQL sends; the tests on PostgreSQL provoke the same errors for real.
"""

import pytest
from psycopg import errors as pg
from psycopg.pq import DiagnosticField
from sqlalchemy.exc import IntegrityError, OperationalError, ResourceClosedError

from backgammon_server.application.errors import (
    ApplicationError,
    ConflictError,
    DuplicateCommandError,
    DuplicateIdError,
    VersionConflictError,
)
from backgammon_server.infrastructure.postgres.errors import (
    StorageError,
    storage_errors,
)

HIDDEN = "s3cret-session"
"""A value that a message may never show, as PostgreSQL's details would."""


def unique_violation(constraint: str | None) -> IntegrityError:
    """Return the error SQLAlchemy raises when PostgreSQL refuses a duplicate key."""
    info: dict[int, bytes | None] = {}
    if constraint is not None:
        info[DiagnosticField.CONSTRAINT_NAME] = constraint.encode()
    orig = pg.UniqueViolation(
        f'duplicate key value violates unique constraint "{constraint}"\n'
        f"DETAIL:  Key (id)=({HIDDEN}) already exists.",
        info=info,
    )
    return IntegrityError("INSERT INTO sessions (id) VALUES (%(id)s)", None, orig)


@pytest.mark.parametrize(
    ("constraint", "expected"),
    [
        ("pk_users", DuplicateIdError),
        ("pk_sessions", DuplicateIdError),
        ("pk_matches", DuplicateIdError),
        ("pk_bot_tokens", DuplicateIdError),
        ("uq_bot_tokens_prefix", DuplicateIdError),
        ("uq_bot_tokens_token_hash", DuplicateIdError),
        ("pk_match_events", VersionConflictError),
        ("pk_match_commands", DuplicateCommandError),
    ],
)
def test_a_unique_violation_becomes_the_conflict_its_key_means(
    constraint: str, expected: type[ConflictError]
) -> None:
    error = unique_violation(constraint)

    with pytest.raises(expected) as raised, storage_errors():
        raise error

    assert raised.value.__cause__ is error
    assert HIDDEN not in str(raised.value)


@pytest.mark.parametrize(
    "error",
    [
        unique_violation("uq_another_key"),
        unique_violation(None),
        IntegrityError("INSERT", None, pg.CheckViolation("violates check constraint")),
        IntegrityError("INSERT", None, pg.ForeignKeyViolation("violates foreign key")),
        OperationalError("SELECT 1", None, pg.OperationalError("connection failed")),
        ResourceClosedError("This result object is closed."),
    ],
    ids=[
        "another unique key",
        "an unnamed key",
        "a check",
        "a foreign key",
        "a lost connection",
        "a closed result",
    ],
)
def test_any_other_database_error_becomes_a_storage_error(error: Exception) -> None:
    with pytest.raises(StorageError) as raised, storage_errors():
        raise error

    assert raised.value.__cause__ is error
    assert not isinstance(raised.value, ConflictError)
    assert HIDDEN not in str(raised.value)


def test_a_storage_error_names_the_drivers_error_in_one_line() -> None:
    error = OperationalError(
        "SELECT 1", None, pg.OperationalError("connection failed\nmore detail")
    )

    with pytest.raises(StorageError) as raised, storage_errors():
        raise error

    assert (
        str(raised.value) == "the database failed: OperationalError: connection failed"
    )


def test_an_error_of_sqlalchemy_itself_is_named_too() -> None:
    with pytest.raises(StorageError) as raised, storage_errors():
        raise ResourceClosedError("This result object is closed.")

    assert str(raised.value) == (
        "the database failed: ResourceClosedError: This result object is closed."
    )


def test_errors_that_are_not_the_databases_pass_through() -> None:
    with pytest.raises(KeyError), storage_errors():
        raise KeyError("x")


def test_a_storage_error_is_not_an_application_error() -> None:
    assert not issubclass(StorageError, ApplicationError)
