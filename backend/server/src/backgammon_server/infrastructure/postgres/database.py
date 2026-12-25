"""The PostgreSQL store's entry point: the database, its URL and its units of work.

The URL comes from ``BG_DATABASE_URL``, in the form hosts and Docker Compose hand out
(``postgresql://user:password@host:5432/database``). :func:`postgres_url` reads it and
names psycopg 3 as its driver, the one driver the store uses, for its async engine and
for the synchronous migrations alike (ADR-009). A URL holds a password, so no message
here ever shows one.

:class:`PostgresDatabase` holds the engine and its session factory; its
:meth:`~PostgresDatabase.unit_of_work` is the application's ``UnitOfWorkFactory``, its
:attr:`~PostgresDatabase.llm_usage` and :attr:`~PostgresDatabase.operator_settings` are
the stores of the paid models' guards (BG-65), and its :meth:`~PostgresDatabase.ping`
tells the health check whether the database answers.

>>> postgres_url("postgresql://backgammon@localhost/games").drivername
'postgresql+psycopg'
"""

from typing import Final

from sqlalchemy import URL, make_url, select
from sqlalchemy.exc import ArgumentError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from backgammon_server.infrastructure.postgres.errors import storage_errors
from backgammon_server.infrastructure.postgres.operator_stores import (
    PostgresLlmUsageStore,
    PostgresOperatorSettingsStore,
)
from backgammon_server.infrastructure.postgres.unit_of_work import PostgresUnitOfWork

__all__ = ["DRIVER", "InvalidDatabaseUrlError", "PostgresDatabase", "postgres_url"]

DRIVER: Final = "postgresql+psycopg"
"""SQLAlchemy's name of PostgreSQL through psycopg 3, sync and async alike."""

_SCHEMES: Final = frozenset({"postgresql", "postgres", DRIVER})
"""The schemes a PostgreSQL URL may start with."""

_EXPECTED: Final = "a PostgreSQL URL, postgresql://user:password@host:port/database"
"""What a URL should look like, for the messages."""


class InvalidDatabaseUrlError(ValueError):
    """A database URL that does not name a PostgreSQL database."""


def postgres_url(text: str) -> URL:
    """Read a PostgreSQL URL, and name psycopg 3 as its driver.

    :param text: The URL, starting with ``postgresql://``, ``postgres://`` or
        ``postgresql+psycopg://``.
    :return: The same URL, with the driver ``postgresql+psycopg``.
    :raises InvalidDatabaseUrlError: If the text is not a URL, or names another
        database or driver. The message names the scheme it found, never the URL.
    """
    try:
        url = make_url(text)
    except (ArgumentError, ValueError):
        msg = f"the database URL cannot be read; expected {_EXPECTED}"
        raise InvalidDatabaseUrlError(msg) from None
    if url.drivername not in _SCHEMES:
        msg = f"the database URL names {url.drivername!r}; expected {_EXPECTED}"
        raise InvalidDatabaseUrlError(msg)
    return url.set(drivername=DRIVER)


class PostgresDatabase:
    """A PostgreSQL database: its engine, and units of work over it.

    The engine takes connections lazily, from a pool that pings each one before use,
    so a database that restarted or dropped idle connections is reached again. It hides
    statement parameters from its messages and logs, since they hold session ids.
    Create it, and dispose of it, inside the event loop that uses it.

    :param url: The database's URL, as :func:`postgres_url` reads it.
    :raises InvalidDatabaseUrlError: If the URL does not name a PostgreSQL database.
    """

    __slots__ = ("_engine", "_llm_usage", "_operator_settings", "_sessions")

    def __init__(self, url: str) -> None:
        """Build the engine and its session factory; connect to nothing yet."""
        self._engine = create_async_engine(
            postgres_url(url), hide_parameters=True, pool_pre_ping=True
        )
        self._sessions = async_sessionmaker(
            self._engine, expire_on_commit=False, autoflush=False
        )
        self._llm_usage = PostgresLlmUsageStore(self._sessions)
        self._operator_settings = PostgresOperatorSettingsStore(self._sessions)

    def unit_of_work(self) -> PostgresUnitOfWork:
        """Open a new unit of work over the database."""
        return PostgresUnitOfWork(self._sessions)

    @property
    def llm_usage(self) -> PostgresLlmUsageStore:
        """The record of the paid model calls."""
        return self._llm_usage

    @property
    def operator_settings(self) -> PostgresOperatorSettingsStore:
        """The operator's live settings."""
        return self._operator_settings

    async def ping(self) -> None:
        """Ask the database the simplest question, to check that it answers.

        The health check asks it (BG-36).

        :raises StorageError: If the database cannot be reached or does not answer.
        """
        with storage_errors():
            async with self._engine.connect() as connection:
                await connection.execute(select(1))

    async def dispose(self) -> None:
        """Close every pooled connection; the units of work must be over."""
        await self._engine.dispose()
