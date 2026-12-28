"""The ``backgammon-arena`` command: the arena's composition root.

.. code-block:: text

    backgammon-arena FIRST SECOND [--games N] [--seed S] [--duplicate]
        [--length L] [--cube] [--max-cube M] [--jacoby] [--json PATH]
        [--env-file PATH] [--record DIR] [--max-spend-usd N] [--spend-ledger PATH]
        [--strategy none|rag|primer] [--strategy-corpus PATH]
    backgammon-arena roundrobin BOT BOT... (see roundrobin_cli)
    backgammon-arena ratings LOG (see ratings_cli)
    backgammon-arena llm-report PATH... (see llm_report_cli)

Each contender is a registered bot, or ``human`` for a person at the terminal. The
command plays the games, then writes the report to standard output, where the same
arguments and seed always print the same text, and the timing to standard error.
When a person plays, it tells the games as they go and reads the person's plays,
and leaves the timing out.

What is played depends on the rules asked for. By default every game is a single
money game without the cube. ``--cube`` lets the bots double, up to ``--max-cube``,
and ``--jacoby`` adds the Jacoby rule to those money games. ``--length L`` plays
matches to L points with the Crawford rule instead, and then ``--games`` counts
matches and ``--json`` can write every match to a file. A person plays single money
games without the cube only.

A person who quits, the end of their input, or Ctrl-C stop the run early: the games
or matches completed so far are reported, without a game whose duplicate pair was
not finished. The exit status is 0 when the run ends, even early by a person's
choice; 2 for a usage error, or a bot that cannot play here, such as ``claude``
without its API key; 3 when the spend cap stopped the run; 130 after Ctrl-C.

The LLM bots (BG-34, BG-82) cost money. ``--env-file`` loads their API keys from a
dotenv file, ``--record`` writes every game to a folder
(:mod:`~backgammon_ai.arena.recording`), and ``--max-spend-usd`` and
``--spend-ledger`` guard the spend (:mod:`~backgammon_ai.arena.spend`): the cap, 100
dollars by default for the owner's 100 euros a day, counts the other runs of the same
UTC day, no game starts once the largest so far would pass it, and a game in progress
stops before the call that would. The spend is written to standard error.
``--strategy rag`` or ``primer`` gives the LLM bots strategy notes to read (BG-86,
:mod:`backgammon_ai.llm.strategy`); ``none``, the default, is the prompt as it was, and
the records name the strategy. ``--strategy-corpus PATH`` (BG-90) makes ``rag`` look in
a folder of ``NN-topic.md`` sections outside the package, such as a book the owner keeps
in the git-ignored ``documents/`` folder; a record names it by its folder's name and a
hash, never by its text.
"""

import argparse
import asyncio
import random
import sys
import time
from collections.abc import Sequence
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Final, TextIO

from backgammon_ai.arena import llm_report_cli, ratings_cli, roundrobin_cli
from backgammon_ai.arena.errors import PlayerQuitError, SpendLimitReachedError
from backgammon_ai.arena.games import GameRecord, Series, bot_source, play_series
from backgammon_ai.arena.instruments import Instruments
from backgammon_ai.arena.kit import SeriesKit, make_ledger, spend_line, uses_llm
from backgammon_ai.arena.llm_bots import strategy_corpus_ref
from backgammon_ai.arena.match_report import (
    MatchLog,
    Pairing,
    PlayedMatch,
    format_match_report,
    matches_json,
    summarize_matches,
)
from backgammon_ai.arena.matches import (
    MatchRecord,
    MatchSeries,
    play_matches,
    unit_bot_source,
)
from backgammon_ai.arena.options import (
    MATCHES,
    Arguments,
    add_llm_options,
    add_options,
    draw_seed,
    load_env,
    rules_from,
    save_json,
)
from backgammon_ai.arena.registry import (
    HUMAN,
    LLM_REPORT,
    RATINGS,
    REGISTRY,
    ROUND_ROBIN,
    Registry,
    bot_seat,
)
from backgammon_ai.arena.report import format_report, labels, summarize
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

SPEND_LIMIT: Final = 3
"""The exit status of a run that the spend cap stopped."""

_USAGE_ERROR: Final = 2
"""The exit status of a usage error, as argparse's, and of a bot that cannot play."""

_PROGRAM: Final = "backgammon-arena"
"""How the command names itself in its errors."""

_HUMAN_SUMMARY: Final = "You, at this terminal: you type each play."


class _Arguments(Arguments):
    """The command's arguments, typed."""

    first: str
    second: str
    jacoby: bool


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
        default. ``roundrobin`` as the first one runs the round-robin command,
        ``ratings`` the command that rates a round-robin's log and ``llm-report`` the
        one that reports a recorded tournament.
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
    given = sys.argv[1:] if argv is None else list(argv)
    command = _command(given, registry, writer, errors)
    if command is not None:
        return command
    parser = _parser(registry)
    try:
        with redirect_stdout(writer), redirect_stderr(errors):
            arguments = parser.parse_args(given, namespace=_Arguments())
            series = _series(arguments, parser)
    except SystemExit as stop:
        return int(stop.code or 0)
    failed = load_env(arguments, errors, _PROGRAM)
    if failed is not None:
        return failed
    names = (arguments.first, arguments.second)
    console = Console(reader, writer)
    try:
        kit = _kit(arguments, series, names, registry)
    except InvalidConfigurationError as error:
        errors.write(f"{_PROGRAM}: error: {error}\n")
        return _USAGE_ERROR
    try:
        return _run_series(
            names, series, arguments.json, registry, console, errors, kit
        )
    finally:
        if kit is not None:
            kit.close()


def _command(
    given: Sequence[str], registry: Registry, stdout: TextIO, stderr: TextIO
) -> int | None:
    """Run the command a first word names, and return its status; ``None`` if none."""
    rest = given[1:]
    match given[:1]:
        case [word] if word == ROUND_ROBIN:
            return roundrobin_cli.main(
                rest, registry=registry, stdout=stdout, stderr=stderr
            )
        case [word] if word == RATINGS:
            return ratings_cli.main(
                rest, registry=registry, stdout=stdout, stderr=stderr
            )
        case [word] if word == LLM_REPORT:
            return llm_report_cli.main(rest, stdout=stdout, stderr=stderr)
    return None


def _run_series(  # noqa: PLR0913, PLR0917 (a run's parts, all needed to play it)
    names: tuple[str, str],
    series: Series | MatchSeries,
    json_path: str | None,
    registry: Registry,
    console: Console,
    errors: TextIO,
    kit: SeriesKit | None,
) -> int:
    """Play the series the arguments ask for: money games, or matches."""
    if isinstance(series, MatchSeries):
        return _run_matches(
            names,
            series,
            json_path,
            registry=registry,
            console=console,
            errors=errors,
            kit=kit,
        )
    return _run_games(
        names, series, registry=registry, console=console, errors=errors, kit=kit
    )


def _kit(
    arguments: _Arguments,
    series: Series | MatchSeries,
    names: tuple[str, str],
    registry: Registry,
) -> SeriesKit | None:
    """Return the ledger and the record of a run that makes billed calls or records.

    :raises InvalidConfigurationError: If the daily ledger cannot be read.
    """
    billed = uses_llm(registry, names)
    if not billed and arguments.record is None:
        return None
    return SeriesKit(
        names=names,
        seed=series.seed,
        settings=series.settings,
        duplicate=series.duplicate,
        ledger=make_ledger(arguments) if billed else None,
        record=None if arguments.record is None else Path(arguments.record),
        strategy=arguments.strategy if billed else "none",
        strategy_corpus=(
            strategy_corpus_ref(
                arguments.strategy_corpus,
                arguments.strategy,
                advisor=arguments.advisor,
                bank=arguments.examples_bank,
            )
            if billed
            else None
        ),
    )


def _run_games(  # noqa: PLR0913 (a run's streams and registry, all keyword-only)
    names: tuple[str, str],
    series: Series,
    *,
    registry: Registry,
    console: Console,
    errors: TextIO,
    kit: SeriesKit | None,
) -> int:
    """Play a series of money games, and report it with its timing and its spend."""
    person = HUMAN in names
    started = time.perf_counter()
    try:
        records, status = _play(names, series, registry, console, kit)
    except InvalidConfigurationError as error:
        errors.write(f"{_PROGRAM}: error: {error}\n")
        return _USAGE_ERROR
    elapsed = time.perf_counter() - started
    if person:
        console.say()
    _report(console, records, series, names)
    status = _spend_status(kit, status, errors)
    if records and not person:
        console.writer.flush()
        errors.write(_timing(len(records), elapsed))
    _write_spend(kit, errors)
    return status


def _spend_status(kit: SeriesKit | None, status: int, errors: TextIO) -> int:
    """Say on ``errors`` why the spend cap stopped the run, if it did."""
    if kit is None or kit.stop_reason is None:
        return status
    errors.write(f"{_PROGRAM}: stopped by the spend cap: {kit.stop_reason}\n")
    return SPEND_LIMIT


def _write_spend(kit: SeriesKit | None, errors: TextIO) -> None:
    """Write what the run spent, if it spent anything."""
    if kit is not None and kit.ledger is not None:
        errors.write(spend_line(kit.ledger, kit.collector.count))


def _play(
    names: tuple[str, str],
    series: Series,
    registry: Registry,
    console: Console,
    kit: SeriesKit | None = None,
) -> tuple[list[GameRecord], int]:
    """Play the series between the named contenders, until it ends or is stopped.

    :return: The records of the games completed, and the exit status: 130 if Ctrl-C
        stopped the run, else 0, also when a person quit.
    """
    records: list[GameRecord] = []
    instruments = None if kit is None else kit.instruments()
    with asyncio.Runner() as runner:
        first = _seat(
            names[0], bot_source(series.seed, 1), runner, console, registry, instruments
        )
        second = _seat(
            names[1], bot_source(series.seed, 2), runner, console, registry, instruments
        )
        narrator = Narrator(console, names, series.games) if HUMAN in names else None
        try:
            for record in play_series(
                first,
                second,
                series,
                observer=narrator,
                tapes=None if kit is None else kit.tapes(),
                more=None if kit is None else kit.more,
            ):
                records.append(record)
                if kit is not None:
                    kit.unit_done()
        except PlayerQuitError:
            pass
        except SpendLimitReachedError as error:
            assert kit is not None  # noqa: S101 - only a ledger raises it
            kit.stop_reason = str(error)
        except KeyboardInterrupt:
            return records, INTERRUPTED
    return records, 0


def _parser(registry: Registry) -> argparse.ArgumentParser:
    """Return the command's argument parser, whose help lists ``registry``'s bots."""
    contenders = [*registry.names, HUMAN]
    parser = argparse.ArgumentParser(
        prog=_PROGRAM,
        description=(
            "Play two bots against each other, or play a bot yourself, in single\n"
            "money games without the cube, and report wins and points per game\n"
            "with their 95% intervals. With --length, play matches to N points;\n"
            "with --cube, let the bots double. To play every pair of several bots,\n"
            f"start with {ROUND_ROBIN}: {_PROGRAM} {ROUND_ROBIN} --help. To rate the\n"
            f"matches of its log, start with {RATINGS}: {_PROGRAM} {RATINGS} --help.\n"
            f"To report recorded LLM games, start with {LLM_REPORT}: {_PROGRAM} "
            f"{LLM_REPORT} --help."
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
    add_options(
        parser,
        games_help=(
            f"how many games to play (default: {BOT_GAMES}, or {PERSON_GAMES} when "
            "a person plays, in whole pairs with --duplicate); with --length, how "
            f"many matches (default: {MATCHES})"
        ),
    )
    add_llm_options(parser)
    parser.add_argument(
        "--jacoby",
        action="store_true",
        help="play money games with the Jacoby rule; needs --cube, and no --length",
    )
    return parser


def _epilog(registry: Registry) -> str:
    """List the contenders to choose from, each with its summary."""
    entries = [(bot.name, bot.summary) for bot in registry.bots]
    entries.append((HUMAN, _HUMAN_SUMMARY))
    width = max(len(name) for name, _ in entries)
    lines = [f"  {name.ljust(width)}  {summary}" for name, summary in entries]
    return "\n".join(["contenders:", *lines])


def _series(
    arguments: _Arguments, parser: argparse.ArgumentParser
) -> Series | MatchSeries:
    """Return the series the arguments ask for, with their defaults filled in.

    It exits through ``parser.error`` when the options do not go together: a person
    at the terminal plays single money games without the cube, ``--json`` logs
    matches, and a duplicate run asks for an odd number of games or matches.
    """
    duplicate = arguments.duplicate
    person = HUMAN in (arguments.first, arguments.second)
    matches = arguments.length is not None
    if person and (matches or arguments.cube or arguments.jacoby):
        parser.error(
            "a person plays single money games without the cube: --length, --cube "
            "and --jacoby are for bots"
        )
    if arguments.json is not None and not matches:
        parser.error("--json needs --length: only matches are written to a log")
    settings = rules_from(
        arguments, parser, length=arguments.length, jacoby=arguments.jacoby
    )
    units = arguments.games
    if units is None:
        units = MATCHES if matches else (PERSON_GAMES if person else BOT_GAMES)
        units += units % 2 if duplicate else 0
    elif duplicate and units % 2:
        noun = "matches" if matches else "games"
        parser.error(
            f"--duplicate plays the {noun} in pairs, so --games must be even, not "
            f"{units}"
        )
    seed = draw_seed(arguments.seed)
    if matches:
        return MatchSeries(
            matches=units, seed=seed, duplicate=duplicate, settings=settings
        )
    return Series(games=units, seed=seed, duplicate=duplicate, settings=settings)


def _seat(  # noqa: PLR0913, PLR0917 (a seat's parts, all needed to build it)
    name: str,
    source: random.Random,
    runner: asyncio.Runner,
    console: Console,
    registry: Registry,
    instruments: Instruments | None = None,
) -> Seat:
    """Seat a person at the terminal, or the bot registered as ``name``."""
    if name == HUMAN:
        return TerminalSeat(console)
    return bot_seat(
        registry.get(name), source=source, runner=runner, instruments=instruments
    )


def _report(
    console: Console,
    records: Sequence[GameRecord],
    series: Series,
    names: tuple[str, str],
) -> None:
    """Write the report of the games completed, saying when the run stopped early."""
    if len(records) < series.games:
        console.say(
            f"Stopped after {_count(len(records), 'complete game')} of "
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
        f"{_count(games, 'game')} in {seconds:.1f} s: {games / seconds:,.1f} games "
        "per second.\n"
    )


def _count(number: int, noun: str, plural: str = "s") -> str:
    """Write a count with its noun: ``1 game``, ``1,000 games``."""
    return f"{number:,} {noun}" if number == 1 else f"{number:,} {noun}{plural}"


def _run_matches(  # noqa: PLR0913 (a run's streams and registry, all keyword-only)
    names: tuple[str, str],
    series: MatchSeries,
    json_path: str | None,
    *,
    registry: Registry,
    console: Console,
    errors: TextIO,
    kit: SeriesKit | None = None,
) -> int:
    """Play a series of matches, report it, and write the log if one is asked for.

    :return: 0 when the run ends, 2 for a bot that cannot play or a log that cannot
        be written, 3 when the spend cap stopped it, 130 after Ctrl-C.
    """
    started = time.perf_counter()
    try:
        records, status = _play_matches(names, series, registry, kit)
    except InvalidConfigurationError as error:
        errors.write(f"{_PROGRAM}: error: {error}\n")
        return _USAGE_ERROR
    elapsed = time.perf_counter() - started
    _report_matches(console, records, series, names)
    status = _spend_status(kit, status, errors)
    if json_path is not None:
        text = matches_json(_log(records, series, names))
        status = save_json(json_path, text, errors, _PROGRAM) or status
    if records:
        console.writer.flush()
        errors.write(_match_timing(records, elapsed))
    _write_spend(kit, errors)
    return status


def _play_matches(
    names: tuple[str, str],
    series: MatchSeries,
    registry: Registry,
    kit: SeriesKit | None = None,
) -> tuple[list[MatchRecord], int]:
    """Play the matches of ``series``, until it ends or is stopped.

    Each unit's bots are built from the unit's own sources, as a round-robin's are.

    :return: The records of the matches completed, and the exit status: 130 if Ctrl-C
        stopped the run, else 0.
    """
    records: list[MatchRecord] = []
    instruments = None if kit is None else kit.instruments()
    with asyncio.Runner() as runner:

        def make(unit: int) -> tuple[Seat, Seat]:
            """Seat the two bots, built from this unit's sources."""
            first, second = (
                bot_seat(
                    registry.get(name),
                    source=unit_bot_source(series.seed, unit, position),
                    runner=runner,
                    instruments=instruments,
                )
                for position, name in enumerate(names, start=1)
            )
            return first, second

        try:
            for record in play_matches(
                make,
                series,
                tapes=None if kit is None else kit.tapes(),
                more=None if kit is None else kit.more,
            ):
                records.append(record)
                if kit is not None:
                    kit.unit_done()
        except SpendLimitReachedError as error:
            assert kit is not None  # noqa: S101 - only a ledger raises it
            kit.stop_reason = str(error)
        except KeyboardInterrupt:
            return records, INTERRUPTED
    return records, 0


def _report_matches(
    console: Console,
    records: Sequence[MatchRecord],
    series: MatchSeries,
    names: tuple[str, str],
) -> None:
    """Write the report of the matches completed, saying when the run stopped early."""
    if len(records) < series.matches:
        console.say(
            f"Stopped after {_count(len(records), 'complete match', 'es')} of "
            f"{series.matches:,}."
        )
    if not records:
        console.say("No match was completed.")
        return
    summary = summarize_matches(records, duplicate=series.duplicate)
    console.say(format_match_report(summary, series, names))


def _log(
    records: Sequence[MatchRecord], series: MatchSeries, names: tuple[str, str]
) -> MatchLog:
    """Return the log of a series: one pair, whose seed is the run's."""
    first, second = labels(*names)
    return MatchLog(
        seed=series.seed,
        settings=series.settings,
        duplicate=series.duplicate,
        matches=series.matches,
        pairings=(Pairing(first=first, second=second, seed=series.seed),),
        played=tuple(
            PlayedMatch(order=order, first=first, second=second, record=record)
            for order, record in enumerate(records)
        ),
    )


def _match_timing(records: Sequence[MatchRecord], seconds: float) -> str:
    """Return the timing line: the matches, their games, the seconds and the rate."""
    games = sum(len(record.games) for record in records)
    return (
        f"{_count(len(records), 'match', 'es')} ({_count(games, 'game')}) in "
        f"{seconds:.1f} s: {len(records) / seconds:,.1f} matches per second.\n"
    )
