"""The ``backgammon-guests`` command: the operator's clean-up of the guests (BG-52).

The operator is whoever runs the server (ADR-010): being able to run this command where
the server runs, against its database, is the credential, and no HTTP request reaches
it. The only command::

    backgammon-guests clean-up   # remove the guests that never played, long gone

It removes the guests that never started a match and whose sessions all expired more
than ``BG_GUEST_RETENTION_DAYS`` ago (30 by default), with their sessions, and prints
how many it removed and the cutoff it used. A guest with any match is never removed,
however old its sessions: its matches, their logs and its history stay (PRD OQ-06).
Running it again removes nothing more until more guests grow old.

It works on the database ``BG_DATABASE_URL`` names, and refuses without it: the
in-memory store lives inside the server's process, which no command can reach. Status 0
means done, 1 a refusal (the message is on standard error), 2 a mistake in the
arguments. Schedule it with cron, or in Compose with ``docker compose run --rm app
backgammon-guests clean-up``.

The composition root wires the use case
(:func:`~backgammon_server.main.build_operator`); this module owns the arguments, the
output and the status.
"""

import argparse
import asyncio
import os
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC
from typing import Final

from backgammon_server.application import ApplicationError
from backgammon_server.main import (
    Operator,
    Settings,
    SettingsError,
    StorageError,
    build_operator,
    close_operator,
    database_for,
)

__all__ = ["PROGRAM", "build_parser", "execute", "main"]

PROGRAM: Final = "backgammon-guests"
"""The command's name, which prefixes its messages."""

_NO_DATABASE: Final = (
    "BG_DATABASE_URL is not set. This command removes rows of the server's database, "
    "and a server without one keeps everything in memory, inside its own process, "
    "where no command can reach it. Locally, run `make db-up`, export the URL it "
    "prints, and run `make db-migrate`; in the Compose stack, run the command in the "
    f"app container: `docker compose run --rm app {PROGRAM} clean-up`."
)
_STORAGE_HINT: Final = (
    "check BG_DATABASE_URL, and that `backgammon-db upgrade head` has run"
)


def build_parser() -> argparse.ArgumentParser:
    """Return the command line's parser: one sub-command, ``clean-up``."""
    parser = argparse.ArgumentParser(
        prog=PROGRAM,
        description=(
            "Clean up the guests of the database BG_DATABASE_URL names: the settings "
            "BG_GUEST_RETENTION_DAYS says how long their sessions must have expired."
        ),
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")
    commands.add_parser(
        "clean-up",
        help=(
            "remove the guests that never started a match and whose sessions expired "
            "long ago; guests with a match are kept"
        ),
    )
    return parser


def main(
    argv: Sequence[str] | None = None, *, environ: Mapping[str, str] | None = None
) -> int:
    """Run the command against the database of ``BG_DATABASE_URL``.

    :param argv: The arguments; the command line's by default.
    :param environ: The environment to read the ``BG_`` settings from; the process's by
        default.
    :return: The exit status: 0 when done, 1 when the command was refused.
    :raises SystemExit: With status 2 when the arguments make no command, and with 0
        after ``--help``.
    """
    build_parser().parse_args(argv)
    try:
        settings = Settings.from_environ(os.environ if environ is None else environ)
    except SettingsError as error:
        return _refuse(str(error))
    if settings.database_url is None:
        return _refuse(_NO_DATABASE)
    return asyncio.run(_on_database(settings))


async def execute(operator: Operator) -> int:
    """Carry out the clean-up with the operator's use case, and report it.

    :param operator: The operator's use cases.
    :return: The exit status: 0 when done, 1 when the command was refused.
    """
    try:
        report = await operator.clean_up_guests.execute()
    except ApplicationError as error:
        return _refuse(str(error))
    when = report.cutoff.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")
    print(
        f"Removed {report.guests} guests and {report.sessions} sessions: guests that "
        f"never started a match and whose last session expired before {when}."
    )
    print("Guests with a match are kept, with their matches and their history.")
    return 0


async def _on_database(settings: Settings) -> int:
    """Open the settings' database, run the command, and close it."""
    try:
        operator = build_operator(database=database_for(settings), settings=settings)
    except SettingsError as error:
        return _refuse(str(error))
    try:
        return await execute(operator)
    except StorageError as error:
        return _refuse(f"{error}; {_STORAGE_HINT}")
    finally:
        await close_operator(operator)


def _refuse(message: str) -> int:
    """Print a refusal on standard error and return the status 1."""
    print(f"{PROGRAM}: {message}", file=sys.stderr)
    return 1
