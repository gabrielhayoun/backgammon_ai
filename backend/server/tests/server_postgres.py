"""PostgreSQL for the server's tests: a server per session, a database per test.

The tests import this module as ``server_postgres``. :data:`POSTGRES` finds a server the
first time a test asks for a database, and migrates a template database to the latest
revision once; each test then gets a fresh database copied from the template (about ten
milliseconds), which is dropped after it. The session fixture of ``conftest.py`` stops
the server (spec BG-35, Q016). The server is one of two:

- **An existing server, with no Docker** (BG-85): when ``BG_TEST_DATABASE_URL`` names
  the maintenance database of one (``postgresql://user@127.0.0.1:55440/postgres`` for
  ``make db-local-up``; Homebrew's or any other will do), the tests create their
  databases on it. Every name is ``bg_test_<process id>_<what>``
  (``scratch_database``), so two runs never meet, nothing else on the server is ever
  touched, and the template and any database left over are dropped when the session
  ends. The URL is a secret: no message here holds its password.
- **A container** otherwise: :data:`POSTGRES_IMAGE`, started with testcontainers, which
  the session fixture stops. Docker only ever runs the pinned PostgreSQL image here: no
  host path, no Docker socket and no privilege. The testcontainers reaper (Ryuk) would
  mount the socket, so it is off, here and in the Makefile; the container is labelled
  ``backgammon-ai.tests=postgres`` and removed when it stops, so a run that was killed
  leaves a container that ``docker stop`` removes.

When neither is there, a test that needs PostgreSQL is skipped with the reason, unless
the ``CI`` variable is set, as GitHub Actions sets it: then it fails
(:func:`unavailable`, spec BG-35, Q017). A ``BG_TEST_DATABASE_URL`` that cannot be used
fails the test whatever ``CI`` says: the developer asked for that server, and a skip
would hide the mistake.
"""

import gc
import os
import warnings
from collections.abc import Callable, Mapping
from itertools import count
from typing import Final, NoReturn

import pytest
from scratch_database import (
    TEST_PREFIX,
    create_database,
    drop_database,
    migrate,
    redacted,
    scratch_name,
    with_database,
)
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from testcontainers.community.postgres import PostgresContainer
from testcontainers.core.config import testcontainers_config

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

NATIVE_URL: Final = "BG_TEST_DATABASE_URL"
"""The variable that names an existing server's maintenance database (BG-85)."""

TEMPLATE: Final = "template"
"""What the database migrated once is called: every test's database copies it."""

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
    pytest.skip(
        f"{message}. Set {NATIVE_URL} to a PostgreSQL server (make db-local-up starts "
        "one) or start Docker to run it; CI fails here instead of skipping"
    )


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
    """The session's PostgreSQL: found on first use, a database per test.

    :param start: Starts the container; :func:`start_container` by default. It is not
        called when ``BG_TEST_DATABASE_URL`` names a server.
    :param environ: The environment that holds ``CI`` and ``BG_TEST_DATABASE_URL``; the
        process's by default.
    :param process_id: What names this run's databases; this process's by default.
    """

    def __init__(
        self,
        start: Callable[[], PostgresContainer] = start_container,
        environ: Mapping[str, str] | None = None,
        process_id: int | None = None,
    ) -> None:
        """Remember how to find the server; find nothing yet."""
        self._start = start
        self._environ = environ
        self._process_id = os.getpid() if process_id is None else process_id
        self._container: PostgresContainer | None = None
        self._admin_url = ""
        self._ready = False
        self._failure: str | None = None
        self._native = False
        self._names = count(1)
        self._created: set[str] = set()

    def database(self, *, migrated: bool = True) -> str:
        """Create a fresh database and return its URL.

        :param migrated: Whether it holds the latest revision's tables (a copy of the
            template), or nothing at all.
        """
        self._started()
        name = scratch_name(TEST_PREFIX, self._process_id, next(self._names))
        create_database(
            self._admin_url, name, template=self._template if migrated else None
        )
        self._created.add(name)
        return with_database(self._admin_url, name)

    def drop(self, url: str) -> None:
        """Drop the database of ``url``, closing any connection left to it."""
        name = make_url(url).database or ""
        drop_database(self._admin_url, name)
        self._created.discard(name)

    def maintenance_url(self) -> str:
        """Return the URL of the server's maintenance database, finding it first.

        It is what ``BG_TEST_DATABASE_URL`` holds, for a test of that variable's own.
        """
        self._started()
        return self._admin_url

    def stop(self) -> None:
        """Drop what this run made on an existing server, or stop the container."""
        if self._ready and self._native:
            for name in sorted(self._created):
                drop_database(self._admin_url, name)
            self._created.clear()
            drop_database(self._admin_url, self._template)
        if self._container is not None:
            self._container.stop()
            self._container = None
        self._ready = False

    @property
    def _template(self) -> str:
        """The name of the migrated database that every test's database copies."""
        return scratch_name(TEST_PREFIX, self._process_id, TEMPLATE)

    def _started(self) -> None:
        """Find the server and migrate the template, once; skip or fail if not."""
        if self._ready:
            return
        if self._failure is None:
            self._failure = self._first_start()
            self._ready = self._failure is None
        if self._failure is not None:
            if self._native:
                pytest.fail(
                    f"{NATIVE_URL} is set but its server cannot be used "
                    f"({self._failure}); unset it to use Docker instead"
                )
            unavailable(self._failure, self._environ)

    def _first_start(self) -> str | None:
        """Find the server and make the template; return why that failed, if it did.

        Whatever stops the container (no Docker, no image, a timeout) or the server (it
        is not there, it refuses the user) means no PostgreSQL here. When it finds no
        Docker daemon, Docker's client leaves its socket to the garbage collector,
        whose warning would fail some later test: the leak is the library's, so it is
        collected here, with that warning ignored.
        """
        environ = os.environ if self._environ is None else self._environ
        url = environ.get(NATIVE_URL, "").strip()
        self._native = url != ""
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ResourceWarning)
            try:
                self._admin_url = url if self._native else self._start_container()
                create_database(self._admin_url, self._template)
                migrate(with_database(self._admin_url, self._template))
            except Exception as error:
                return self._describe(error)
            finally:
                gc.collect()
        return None

    def _start_container(self) -> str:
        """Start the container and return the URL of its maintenance database."""
        self._container = self._start()
        host = self._container.get_container_host_ip()
        port = self._container.get_exposed_port(5432)
        return f"postgresql://{CREDENTIALS}:{CREDENTIALS}@{host}:{port}/{CREDENTIALS}"

    def _describe(self, error: Exception) -> str:
        """Say what failed without the server's password, which is a secret."""
        message = f"{type(error).__name__}: {error}"
        if self._native:
            try:
                password = make_url(self._admin_url).password
            except (ArgumentError, ValueError):
                password = None
            if password:
                message = message.replace(password, "***")
            message += f" (server: {redacted(self._admin_url)})"
        return message


POSTGRES: Final = PostgresServer()
"""The test session's PostgreSQL, which ``conftest.py`` stops at the end."""
