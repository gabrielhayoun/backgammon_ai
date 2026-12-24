"""The ``backgammon-db`` command: Alembic's commands on the server's migrations.

The migrations ship inside the package, in Alembic's script directory ``migrations/``,
and :func:`alembic_config` builds the configuration in code: there is no
``alembic.ini``. ``backgammon-db`` is Alembic's own command line with that configuration
and the database of ``BG_DATABASE_URL``::

    backgammon-db upgrade head        # what make db-migrate runs
    backgammon-db current             # the database's revision
    backgammon-db history             # the revisions
    backgammon-db upgrade head --sql  # the SQL, written instead of run: no database
    backgammon-db revision -m "add the history" --rev-id 0002

A command that needs the database refuses with a clear message when
``BG_DATABASE_URL`` is unset; a URL that names another database is refused without
being echoed.
"""

import logging
import os
import sys
from collections.abc import Mapping, Sequence
from typing import Final

from alembic.config import CommandLine, Config
from sqlalchemy import URL

from backgammon_server.infrastructure.postgres.database import (
    InvalidDatabaseUrlError,
    postgres_url,
)
from backgammon_server.infrastructure.settings import Settings, SettingsError

__all__ = ["DATABASE_URL", "SCRIPT_LOCATION", "alembic_config", "main"]

SCRIPT_LOCATION: Final = "backgammon_server.infrastructure.postgres:migrations"
"""Alembic's script directory, as a package resource: it ships with the package."""

DATABASE_URL: Final = "database_url"
"""The key of the database's URL in the configuration's attributes, for ``env.py``."""


def alembic_config(database_url: URL | None = None) -> Config:
    """Return Alembic's configuration of the server's migrations.

    :param database_url: The database to migrate; ``None`` when the command needs none,
        such as writing the SQL with ``--sql``. It travels in the configuration's
        attributes, never through its text, where a ``%`` would need escaping.
    """
    # Alembic's own default is the standard output of the moment Alembic was imported.
    config = Config(stdout=sys.stdout)
    config.set_main_option("script_location", SCRIPT_LOCATION)
    if database_url is not None:
        config.attributes[DATABASE_URL] = database_url
    return config


def main(
    argv: Sequence[str] | None = None, *, environ: Mapping[str, str] | None = None
) -> None:
    """Run one of Alembic's commands on the server's migrations.

    :param argv: The arguments, such as ``["upgrade", "head"]``; the command line's
        by default.
    :param environ: The environment to read ``BG_DATABASE_URL`` from; the process's by
        default.
    :raises SystemExit: When the arguments or the settings cannot be used, or the
        command fails.
    """
    command_line = CommandLine(prog="backgammon-db")
    options = command_line.parser.parse_args(argv)
    if not hasattr(options, "cmd"):
        command_line.parser.error("a command is needed, such as: upgrade head")
    try:
        settings = Settings.from_environ(os.environ if environ is None else environ)
        url = (
            None
            if settings.database_url is None
            else postgres_url(settings.database_url.get_secret_value())
        )
    except (SettingsError, InvalidDatabaseUrlError) as error:
        msg = f"backgammon-db: {error}"
        raise SystemExit(msg) from None
    config = alembic_config(url)
    config.cmd_opts = options
    # Alembic reports each migration it runs at INFO, as its own command line does.
    logging.basicConfig(format="%(levelname)-5.5s [%(name)s] %(message)s")
    logging.getLogger("alembic").setLevel(logging.INFO)
    command_line.run_cmd(config, options)
