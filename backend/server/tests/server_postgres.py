"""PostgreSQL for the server's tests: a container per session, a database per test.

The tests import this module as ``server_postgres``. :data:`POSTGRES` starts
:data:`POSTGRES_IMAGE` the first time a test asks for a database, with testcontainers,
and migrates a template database to the latest revision once; each test then gets a
fresh database copied from the template (about ten milliseconds), which is dropped after
it. The session fixture of ``conftest.py`` stops the container (spec BG-35, Q016).

Docker only ever runs the pinned PostgreSQL image here: no host path, no Docker socket
and no privilege. The testcontainers reaper (Ryuk) would mount the socket, so it is off,
here and in the Makefile; the container is labelled ``backgammon-ai.tests=postgres`` and
removed when it stops, so a run that was killed leaves a container that
``docker stop`` removes.

When the container cannot start, a test that needs PostgreSQL is skipped with the
reason, unless the ``CI`` variable is set, as GitHub Actions sets it: then it fails
(:func:`unavailable`, spec BG-35, Q017).
"""

import gc
import os
import warnings
from collections.abc import Callable, Mapping
from itertools import count
from typing import Final, NoReturn

import psycopg
import pytest
from alembic import command
from psycopg import sql
from testcontainers.community.postgres import PostgresContainer
from testcontainers.core.config import testcontainers_config

from backgammon_server.infrastructure.postgres.database import postgres_url
from backgammon_server.infrastructure.postgres.migrate import alembic_config

POSTGRES_IMAGE: Final = "postgres:17.11"
"""PostgreSQL 17.11, pinned to its exact tag; the image was built on 2026-11-05
(ADR-009, spec BG-35 Q002)."""

CREDENTIALS: Final = "backgammon"
"""The user, the password and the maintenance database of the test server."""

LABEL: Final = "backgammon-ai.tests"
"""The label of the container, whose value is ``postgres``."""

UNSAFE_AND_FAST: Final = (
    "postgres -c fsync=off -c synchronous_commit=off -c full_page_writes=off"
)
"""The server's command: no durability, since the data dies with the container."""

TEMPLATE: Final = "migrated_template"
"""The database migrated once, which every test's database copies."""

_NOT_CI: Final = frozenset({"", "0", "false", "no", "off"})
"""Values of ``CI`` that do not mean a CI run."""


def in_ci(environ: Mapping[str, str]) -> bool:
    """Tell whether the tests run in CI: ``CI`` is set, to anything but false."""
    return environ.get("CI", "").strip().lower() not in _NOT_CI


def unavailable(reason: str, environ: Mapping[str, str] | None = None) -> NoReturn:
    """Skip the running test because PostgreSQL cannot start, or fail it in CI.

    :param reason: Why the container did not start.
    :param environ: The environment that tells CI apart; the process's by default.
    """
    message = f"PostgreSQL is not available for this test ({reason})"
    if in_ci(os.environ if environ is None else environ):
        pytest.fail(f"{message}; CI is set, so the test fails instead of skipping")
    pytest.skip(f"{message}. Start Docker to run it; CI fails here instead of skipping")


def start_container() -> PostgresContainer:
    """Start the pinned PostgreSQL in a labelled container, with the reaper off."""
    testcontainers_config.ryuk_disabled = True
    container = (
        PostgresContainer(
            POSTGRES_IMAGE,
            username=CREDENTIALS,
            password=CREDENTIALS,
            dbname=CREDENTIALS,
            driver=None,
        )
        .with_command(UNSAFE_AND_FAST)
        .with_kwargs(labels={LABEL: "postgres"}, auto_remove=True)
    )
    return container.start()


class PostgresServer:
    """The session's PostgreSQL: started on first use, a database per test.

    :param start: Starts the container; :func:`start_container` by default.
    :param environ: The environment that tells CI apart; the process's by default.
    """

    def __init__(
        self,
        start: Callable[[], PostgresContainer] = start_container,
        environ: Mapping[str, str] | None = None,
    ) -> None:
        """Remember how to start the container; start nothing yet."""
        self._start = start
        self._environ = environ
        self._container: PostgresContainer | None = None
        self._address = ""
        self._failure: str | None = None
        self._names = count(1)

    def database(self, *, migrated: bool = True) -> str:
        """Create a fresh database and return its URL.

        :param migrated: Whether it holds the latest revision's tables (a copy of the
            template), or nothing at all.
        """
        self._started()
        name = f"test_{next(self._names)}"
        create = sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name))
        if migrated:
            create += sql.SQL(" TEMPLATE {}").format(sql.Identifier(TEMPLATE))
        self._admin(create)
        return self._url(name)

    def drop(self, url: str) -> None:
        """Drop the database of ``url``, closing any connection left to it."""
        name = postgres_url(url).database or ""
        self._admin(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                sql.Identifier(name)
            )
        )

    def stop(self) -> None:
        """Stop the container, which removes it, if it was started."""
        if self._container is not None:
            self._container.stop()
            self._container = None

    def _started(self) -> None:
        """Start the container and migrate the template, once; skip or fail if not."""
        if self._container is not None:
            return
        if self._failure is None:
            started = self._first_start()
            if isinstance(started, str):
                self._failure = started
            else:
                self._container = started
                host = started.get_container_host_ip()
                self._address = f"{host}:{started.get_exposed_port(5432)}"
                self._admin(
                    sql.SQL("CREATE DATABASE {}").format(sql.Identifier(TEMPLATE))
                )
                command.upgrade(
                    alembic_config(postgres_url(self._url(TEMPLATE))), "head"
                )
                return
        unavailable(self._failure, self._environ)

    def _first_start(self) -> PostgresContainer | str:
        """Start the container; return it, or why it did not start.

        Whatever stops the container (no Docker, no image, a timeout) means no
        PostgreSQL here. When it finds no Docker daemon, Docker's client leaves its
        socket to the garbage collector, whose warning would fail some later test: the
        leak is the library's, so it is collected here, with that warning ignored.
        """
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ResourceWarning)
            try:
                return self._start()
            except Exception as error:
                return f"{type(error).__name__}: {error}"
            finally:
                gc.collect()

    def _url(self, database: str) -> str:
        """Return the URL of one of the server's databases."""
        return f"postgresql://{CREDENTIALS}:{CREDENTIALS}@{self._address}/{database}"

    def _admin(self, statement: sql.Composed) -> None:
        """Run a statement outside any transaction, on the maintenance database."""
        with psycopg.connect(self._url(CREDENTIALS), autocommit=True) as connection:
            connection.execute(statement)


POSTGRES: Final = PostgresServer()
"""The test session's PostgreSQL, which ``conftest.py`` stops at the end."""
