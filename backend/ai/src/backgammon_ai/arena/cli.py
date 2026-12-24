"""The ``backgammon-arena`` command: the arena's composition root.

.. code-block:: text

    backgammon-arena FIRST SECOND [--games N] [--seed S] [--duplicate]

Each contender is a registered bot, or ``human`` for a person at the terminal. The
command plays the games, then writes the report to standard output, where the same
arguments and seed always print the same text, and the timing to standard error.
When a person plays, it tells the games as they go and reads the person's plays,
and leaves the timing out.

A person who quits, the end of their input, or Ctrl-C stop the run early: the games
completed so far are reported, without a game whose duplicate pair was not finished.
The exit status is 0 when the run ends, even early by a person's choice; 2 for a
usage error, or a bot that cannot play here, such as ``claude`` without its API key;
130 after Ctrl-C.
"""

import argparse
import asyncio
import random
import secrets
import sys
import time
from collections.abc import Sequence
from contextlib import redirect_stderr, redirect_stdout
from typing import Final, TextIO

from backgammon_ai.arena.errors import PlayerQuitError
from backgammon_ai.arena.games import GameRecord, Series, bot_source, play_series
from backgammon_ai.arena.registry import HUMAN, REGISTRY, Registry, bot_seat
from backgammon_ai.arena.report import format_report, summarize
from backgammon_ai.arena.seats import Seat
from backgammon_ai.arena.terminal import Console, Narrator, TerminalSeat
from backgammon_ai.errors import InvalidConfigurationError

__all__ = ["main"]

BOT_GAMES: Final = 100
"""How many games two bots play unless told."""

PERSON_GAMES: Final = 1
"""How many games a person plays unless told."""

INTERRUPTED: Final = 130
"""The exit status after Ctrl-C, as shells report a process stopped by SIGINT."""

_USAGE_ERROR: Final = 2
"""The exit status of a usage error, as argparse's, and of a bot that cannot play."""

_SEEDS: Final = 1_000_000
"""Seeds drawn when none is given are below this: short enough to type again."""

_HUMAN_SUMMARY: Final = "You, at this terminal: you type each play."


class _Arguments(argparse.Namespace):
    """The command's arguments, typed."""

    first: str
    second: str
    games: int | None
    seed: int | None
    duplicate: bool


def main(
    argv: Sequence[str] | None = None,
    *,
    registry: Registry = REGISTRY,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Run the command, and return its exit status.

    :param argv: The arguments, without the program's name; ``sys.argv[1:]`` by
        default.
    :param registry: The bots the contenders are chosen from.
    :param stdin: Where a person's plays are read; ``sys.stdin`` by default.
    :param stdout: Where the report, and a person's game, are written;
        ``sys.stdout`` by default.
    :param stderr: Where usage errors and the timing are written; ``sys.stderr``
        by default.
    :return: 0 when the run ends, 2 for a usage error or a bot that cannot play,
        130 after Ctrl-C.
    """
    reader = sys.stdin if stdin is None else stdin
    writer = sys.stdout if stdout is None else stdout
    errors = sys.stderr if stderr is None else stderr
    parser = _parser(registry)
    try:
        with redirect_stdout(writer), redirect_stderr(errors):
            arguments = parser.parse_args(argv, namespace=_Arguments())
            series = _series(arguments, parser)
    except SystemExit as stop:
        return int(stop.code or 0)
    names = (arguments.first, arguments.second)
    person = HUMAN in names
    console = Console(reader, writer)
    started = time.perf_counter()
    try:
        records, status = _play(names, series, registry, console)
    except InvalidConfigurationError as error:
        errors.write(f"backgammon-arena: error: {error}\n")
        return _USAGE_ERROR
    elapsed = time.perf_counter() - started
    if person:
        console.say()
    _report(console, records, series, names)
    if records and not person:
        writer.flush()
        errors.write(_timing(len(records), elapsed))
    return status


def _play(
    names: tuple[str, str], series: Series, registry: Registry, console: Console
) -> tuple[list[GameRecord], int]:
    """Play the series between the named contenders, until it ends or is stopped.

    :return: The records of the games completed, and the exit status: 130 if Ctrl-C
        stopped the run, else 0, also when a person quit.
    """
    records: list[GameRecord] = []
    with asyncio.Runner() as runner:
        first = _seat(names[0], bot_source(series.seed, 1), runner, console, registry)
        second = _seat(names[1], bot_source(series.seed, 2), runner, console, registry)
        narrator = Narrator(console, names, series.games) if HUMAN in names else None
        try:
            for record in play_series(first, second, series, observer=narrator):
                records.append(record)
        except PlayerQuitError:
            pass
        except KeyboardInterrupt:
            return records, INTERRUPTED
    return records, 0


def _parser(registry: Registry) -> argparse.ArgumentParser:
    """Return the command's argument parser, whose help lists ``registry``'s bots."""
    contenders = [*registry.names, HUMAN]
    parser = argparse.ArgumentParser(
        prog="backgammon-arena",
        description=(
            "Play two bots against each other, or play a bot yourself, in single\n"
            "money games without the cube, and report wins and points per game\n"
            "with their 95% intervals."
        ),
        epilog=_epilog(registry),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "first",
        choices=contenders,
        metavar="FIRST",
        help="the first contender: a bot, or human to play it yourself",
    )
    parser.add_argument(
        "second", choices=contenders, metavar="SECOND", help="the second contender"
    )
    parser.add_argument(
        "--games",
        type=_positive,
        metavar="N",
        help=(
            f"how many games to play (default: {BOT_GAMES}, or {PERSON_GAMES} when "
            "a person plays, in whole pairs with --duplicate)"
        ),
    )
    parser.add_argument(
        "--seed",
        type=int,
        metavar="S",
        help="the seed of the dice and the bots (default: drawn at random, and "
        "printed in the report)",
    )
    parser.add_argument(
        "--duplicate",
        action="store_true",
        help="play the games in pairs, with the same dice and the sides swapped",
    )
    return parser


def _epilog(registry: Registry) -> str:
    """List the contenders to choose from, each with its summary."""
    entries = [(bot.name, bot.summary) for bot in registry.bots]
    entries.append((HUMAN, _HUMAN_SUMMARY))
    width = max(len(name) for name, _ in entries)
    lines = [f"  {name.ljust(width)}  {summary}" for name, summary in entries]
    return "\n".join(["contenders:", *lines])


def _positive(text: str) -> int:
    """Read a positive whole number, for ``--games``.

    :raises argparse.ArgumentTypeError: If ``text`` is not one.
    """
    if not text.isdecimal() or int(text) < 1:
        msg = f"expected a positive whole number, not {text!r}"
        raise argparse.ArgumentTypeError(msg)
    return int(text)


def _series(arguments: _Arguments, parser: argparse.ArgumentParser) -> Series:
    """Return the series the arguments ask for, with their defaults filled in.

    It exits through ``parser.error`` when a duplicate run asks for an odd number of
    games.
    """
    duplicate = arguments.duplicate
    games = arguments.games
    if games is None:
        person = HUMAN in (arguments.first, arguments.second)
        games = PERSON_GAMES if person else BOT_GAMES
        games += games % 2 if duplicate else 0
    elif duplicate and games % 2:
        parser.error(
            f"--duplicate plays the games in pairs, so --games must be even, not "
            f"{games}"
        )
    seed = secrets.randbelow(_SEEDS) if arguments.seed is None else arguments.seed
    return Series(games=games, seed=seed, duplicate=duplicate)


def _seat(
    name: str,
    source: random.Random,
    runner: asyncio.Runner,
    console: Console,
    registry: Registry,
) -> Seat:
    """Seat a person at the terminal, or the bot registered as ``name``."""
    if name == HUMAN:
        return TerminalSeat(console)
    return bot_seat(registry.get(name), source=source, runner=runner)


def _report(
    console: Console,
    records: Sequence[GameRecord],
    series: Series,
    names: tuple[str, str],
) -> None:
    """Write the report of the games completed, saying when the run stopped early."""
    if len(records) < series.games:
        console.say(
            f"Stopped after {_games(len(records), 'complete game')} of "
            f"{series.games:,}."
        )
    kept = records[: len(records) - len(records) % 2] if series.duplicate else records
    if len(kept) < len(records):
        console.say("The game whose pair was not finished is left out.")
    if not kept:
        console.say("No game was completed.")
        return
    console.say(format_report(summarize(kept, series), series, names))


def _timing(games: int, seconds: float) -> str:
    """Return the timing line: the games, the seconds and the games per second."""
    return (
        f"{_games(games, 'game')} in {seconds:.1f} s: {games / seconds:,.1f} games "
        "per second.\n"
    )


def _games(count: int, noun: str) -> str:
    """Write a count with its noun: ``1 game``, ``1,000 games``."""
    return f"{count:,} {noun}" if count == 1 else f"{count:,} {noun}s"
