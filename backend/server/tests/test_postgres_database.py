"""The PostgreSQL store's URL and engine (spec BG-35, U002 and U011), and its ping,
which the health check asks (spec BG-36, F010)."""

import socket

import pytest
from server_builders import run_async

from backgammon_server.application.ids import UserId
from backgammon_server.infrastructure.postgres import StorageError
from backgammon_server.infrastructure.postgres.database import (
    InvalidDatabaseUrlError,
    PostgresDatabase,
    postgres_url,
)

HIDDEN = "s3cret-pw"
"""A password that no message may show."""


@pytest.mark.parametrize("scheme", ["postgresql", "postgres", "postgresql+psycopg"])
def test_a_postgresql_url_takes_the_psycopg_driver(scheme: str) -> None:
    url = postgres_url(f"{scheme}://backgammon:{HIDDEN}@db.example:6543/games")

    assert url.drivername == "postgresql+psycopg"
    assert (url.username, url.password, url.host, url.port, url.database) == (
        "backgammon",
        HIDDEN,
        "db.example",
        6543,
        "games",
    )


def test_a_url_keeps_its_query_and_may_leave_out_the_port_and_password() -> None:
    url = postgres_url("postgresql://backgammon@localhost/games?sslmode=require")

    assert (url.username, url.password, url.host, url.port) == (
        "backgammon",
        None,
        "localhost",
        None,
    )
    assert dict(url.query) == {"sslmode": "require"}


@pytest.mark.parametrize(
    ("text", "scheme"),
    [
        (f"mysql://backgammon:{HIDDEN}@db.example/games", "mysql"),
        (f"postgresql+asyncpg://backgammon:{HIDDEN}@db.example/games", "asyncpg"),
        (f"sqlite:///{HIDDEN}.db", "sqlite"),
    ],
)
def test_another_database_or_driver_is_refused_naming_only_its_scheme(
    text: str, scheme: str
) -> None:
    with pytest.raises(InvalidDatabaseUrlError) as raised:
        postgres_url(text)

    message = str(raised.value)
    assert scheme in message
    assert "postgresql://" in message
    assert HIDDEN not in message


@pytest.mark.parametrize(
    "text", [f"{HIDDEN} is not a URL", f"postgresql://u:{HIDDEN}@host:port/games"]
)
def test_text_that_is_no_url_is_refused_without_being_echoed(text: str) -> None:
    with pytest.raises(InvalidDatabaseUrlError) as raised:
        postgres_url(text)

    assert HIDDEN not in str(raised.value)
    assert raised.value.__cause__ is None
    assert raised.value.__suppress_context__


def test_an_invalid_url_is_a_value_error() -> None:
    assert issubclass(InvalidDatabaseUrlError, ValueError)


def test_a_database_is_refused_an_invalid_url_before_any_engine_exists() -> None:
    with pytest.raises(InvalidDatabaseUrlError):
        PostgresDatabase(f"mysql://backgammon:{HIDDEN}@db.example/games")


def released_port() -> int:
    """Return a port of this machine that nothing listens on: just released."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
    return port


@run_async
async def test_an_unreachable_database_fails_without_showing_its_password() -> None:
    database = PostgresDatabase(
        f"postgresql://backgammon:{HIDDEN}@127.0.0.1:{released_port()}/games"
    )
    try:
        async with database.unit_of_work() as uow:
            with pytest.raises(StorageError) as raised:
                await uow.users.get(UserId("alice"))
    finally:
        await database.dispose()

    message = str(raised.value)
    assert message.startswith("the database failed: OperationalError:")
    assert HIDDEN not in message
    assert HIDDEN not in str(raised.value.__cause__)


# --------------------------------------------------------------------- the ping


@run_async
async def test_a_database_that_answers_passes_the_ping(database_url: str) -> None:
    database = PostgresDatabase(database_url)
    try:
        await database.ping()
        await database.ping()
    finally:
        await database.dispose()


@run_async
async def test_an_unreachable_database_fails_the_ping_without_its_password() -> None:
    database = PostgresDatabase(
        f"postgresql://backgammon:{HIDDEN}@127.0.0.1:{released_port()}/games"
    )
    try:
        with pytest.raises(StorageError) as raised:
            await database.ping()
    finally:
        await database.dispose()

    assert str(raised.value).startswith("the database failed: OperationalError:")
    assert HIDDEN not in str(raised.value)
