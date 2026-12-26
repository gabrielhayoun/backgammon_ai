"""Scratch databases on a PostgreSQL server that already runs, with no Docker (BG-85).

The server's PostgreSQL tests (``server_postgres``, ``BG_TEST_DATABASE_URL``) and the
native browser suite (``make e2e-native``, ``E2E_DATABASE_URL``) both need databases of
their own on a server they do not own: the developer's, started by ``make db-local-up``
or by Homebrew. This module is what they share, and its one rule is that it touches only
the databases it made:

- a scratch database is named ``bg_test_<process id>_<what>`` or
  ``bg_e2e_<process id>_<what>`` (:func:`scratch_name`), so two runs never meet and a
  database of the developer's never looks like one;
- :func:`create_database` and :func:`drop_database` refuse any other name, before they
  connect;
- a database URL is a secret: nothing here prints one, and an error names the server's
  host and port only (:func:`redacted`).

As a command it makes and removes the browser suite's database::

    E2E_DATABASE_URL=... python scratch_database.py create  # prints the new URL
    E2E_DATABASE_URL=... python scratch_database.py drop NAME

``E2E_DATABASE_URL`` is the URL of the server's maintenance database (``.../postgres``),
on which the databases are created and dropped. It comes from the environment and not
from an argument, which any user of the machine could read in the process list.
"""

import os
import secrets
import sys
from collections.abc import Mapping, Sequence
from typing import Final

import psycopg
from alembic import command
from psycopg import sql
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from backgammon_server.infrastructure.postgres.database import postgres_url
from backgammon_server.infrastructure.postgres.migrate import alembic_config

__all__ = [
    "PREFIXES",
    "create_database",
    "create_migrated_database",
    "drop_database",
    "is_scratch_name",
    "main",
    "redacted",
    "scratch_name",
    "with_database",
]

TEST_PREFIX: Final = "bg_test_"
"""Begins the name of a database of the server's tests."""

E2E_PREFIX: Final = "bg_e2e_"
"""Begins the name of a database of the native browser suite."""

ADMIN_URL: Final = "E2E_DATABASE_URL"
"""The variable that holds the server's maintenance database URL, for the command."""

PREFIXES: Final = (TEST_PREFIX, E2E_PREFIX)
"""The only name beginnings a scratch database has."""


def scratch_name(prefix: str, process_id: int, what: str | int) -> str:
    """Name a scratch database after the process that makes it.

    >>> scratch_name("bg_test_", 4242, "template")
    'bg_test_4242_template'

    :param prefix: One of :data:`PREFIXES`.
    :param process_id: The process that owns the database, so that two runs on one
        server never share a name.
    :param what: Tells the databases of one process apart: a number, or a word.
    :raises ValueError: If ``prefix`` is not one of :data:`PREFIXES`.
    """
    if prefix not in PREFIXES:
        msg = f"a scratch database's name begins with one of {', '.join(PREFIXES)}"
        raise ValueError(msg)
    return f"{prefix}{process_id}_{what}"


def is_scratch_name(name: str) -> bool:
    """Tell whether a database name is one that :func:`scratch_name` makes.

    >>> is_scratch_name("bg_e2e_17_a1b2")
    True
    >>> is_scratch_name("backgammon")
    False
    """
    return any(
        len(name) > len(prefix) and name.startswith(prefix) for prefix in PREFIXES
    )


def with_database(url: str, name: str) -> str:
    """Return ``url`` with another database, as the plain ``postgresql://`` form.

    The user, the password, the host and the port stay; psycopg reads the result as it
    is. A ``postgresql+psycopg://`` or ``postgres://`` URL is accepted.

    :param url: A PostgreSQL URL, with or without its database.
    :param name: The database to name.
    :raises ValueError: If ``url`` cannot be read. The message never holds it.
    """
    try:
        parsed = make_url(url)
    except (ArgumentError, ValueError):
        msg = "the database URL cannot be read"
        raise ValueError(msg) from None
    plain = parsed.set(drivername="postgresql", database=name)
    return plain.render_as_string(hide_password=False)


def redacted(url: str) -> str:
    """Name a server for a message: the URL without its password.

    >>> redacted("postgresql://me:hunter2@127.0.0.1:5432/postgres")
    'postgresql://me:***@127.0.0.1:5432/postgres'
    """
    try:
        return make_url(url).render_as_string(hide_password=True)
    except (ArgumentError, ValueError):
        return "an unreadable database URL"


def _connect(admin_url: str) -> psycopg.Connection[tuple[object, ...]]:
    """Open an autocommit connection on the maintenance database of ``admin_url``."""
    plain = make_url(admin_url).set(drivername="postgresql")
    return psycopg.connect(plain.render_as_string(hide_password=False), autocommit=True)


def create_database(admin_url: str, name: str, *, template: str | None = None) -> None:
    """Create a scratch database, empty or copied from a scratch template.

    :param admin_url: The URL of the server's maintenance database.
    :param name: The new database's name, from :func:`scratch_name`.
    :param template: A scratch database to copy, such as a migrated one.
    :raises ValueError: If a name is not a scratch name: nothing is created.
    """
    for given in (name, template):
        if given is not None and not is_scratch_name(given):
            msg = "only a scratch database is created or copied here"
            raise ValueError(msg)
    statement = sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name))
    if template is not None:
        statement += sql.SQL(" TEMPLATE {}").format(sql.Identifier(template))
    with _connect(admin_url) as connection:
        connection.execute(statement)


def drop_database(admin_url: str, name: str) -> None:
    """Drop a scratch database, closing any connection left to it; absent is fine.

    :param admin_url: The URL of the server's maintenance database.
    :param name: The database's name, from :func:`scratch_name`.
    :raises ValueError: If the name is not a scratch name: nothing is dropped.
    """
    if not is_scratch_name(name):
        msg = "only a scratch database is dropped here"
        raise ValueError(msg)
    statement = sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
        sql.Identifier(name)
    )
    with _connect(admin_url) as connection:
        connection.execute(statement)


def migrate(url: str) -> None:
    """Bring the database of ``url`` to the latest revision."""
    command.upgrade(alembic_config(postgres_url(url)), "head")


def create_migrated_database(admin_url: str, name: str) -> str:
    """Create a scratch database at the latest revision and return its URL.

    :param admin_url: The URL of the server's maintenance database.
    :param name: The new database's name, from :func:`scratch_name`.
    :return: The URL of the new database, on the same server and user.
    """
    create_database(admin_url, name)
    url = with_database(admin_url, name)
    migrate(url)
    return url


def main(
    argv: Sequence[str] | None = None, environ: Mapping[str, str] | None = None
) -> int:
    """Run ``create`` or ``drop``; see the module's docstring.

    :param argv: The arguments after the program's name; the process's by default.
    :param environ: The environment, for ``E2E_DATABASE_URL``; the process's by default.
    :return: The exit status: 0 done, 1 refused or failed, 2 a usage error.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    admin = (os.environ if environ is None else environ).get(ADMIN_URL, "")
    try:
        match args:
            case ["create"] if admin:
                name = scratch_name(E2E_PREFIX, os.getpid(), secrets.token_hex(3))
                print(create_migrated_database(admin, name))
            case ["drop", name] if admin:
                drop_database(admin, name)
            case _:
                print(
                    f"usage: {ADMIN_URL}=URL scratch_database.py create | drop NAME",
                    file=sys.stderr,
                )
                return 2
    except (ValueError, psycopg.Error) as error:
        print(
            f"scratch_database: {type(error).__name__} on {redacted(admin)}: "
            f"{_without_secret(str(error), admin)}",
            file=sys.stderr,
        )
        return 1
    return 0


def _without_secret(message: str, url: str) -> str:
    """Remove the URL's password from an error's message, if it appears there."""
    try:
        password = make_url(url).password
    except (ArgumentError, ValueError):
        password = None
    return message.replace(password, "***") if password else message


if __name__ == "__main__":
    sys.exit(main())
