"""The ``backgammon-arena ratings`` command: rate the matches of a round-robin's log.

.. code-block:: text

    backgammon-arena ratings LOG [--out PATH] [--date YYYY-MM-DD]
        [--pubeval-games N] [--pubeval-seed S] [--workers K]

``LOG`` is the JSON that ``backgammon-arena roundrobin ... --json LOG`` wrote: a run of
matches to n points. The command rates its matches one after the other, in the order
they were played, by the FIBS formula (:mod:`backgammon_ai.ratings`), then measures each
bot's points per game against PubEval in N duplicate-dice money games (2,000 by
default; 0 skips it) over K worker processes (one per processor by default), and writes
the table to standard output. The same log, date and seed always print the same text
and write the same file, whatever the number of workers. The timing goes to standard
error.

With ``--out PATH`` the command continues from the ratings the file at ``PATH`` holds,
if there is one, appends the run to its history and writes it back: a log is rated once.
Without it nothing is written, and the ratings start from 1500.

The exit status is 0 when the run ends, 2 for a usage error, a log or a ratings file
that cannot be read, a bot the arena does not know, or a log already rated, and 130
after Ctrl-C, which writes nothing.
"""

import argparse
import datetime
import hashlib
import time
from collections.abc import Sequence
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Final, TextIO

from backgammon_ai.arena.match_log import (
    rated_results,
    read_match_log,
)
from backgammon_ai.arena.options import positive, save_json
from backgammon_ai.arena.pubeval import DEFAULT_GAMES, PUBEVAL, measure_pubeval
from backgammon_ai.arena.registry import RATINGS, REGISTRY, Registry
from backgammon_ai.arena.report import format_table
from backgammon_ai.errors import AiError
from backgammon_ai.ratings import (
    RAMP_POINTS,
    RAMP_START,
    START_RATING,
    PubEvalResult,
    RatingsReport,
    RunInfo,
    add_run,
    rate_matches,
    read_report,
    report_json,
)

__all__ = ["main"]

_INTERRUPTED: Final = 130
"""The exit status after Ctrl-C, as shells report a process stopped by SIGINT."""

_USAGE_ERROR: Final = 2
"""The exit status of a usage error, as argparse's."""

_PROGRAM: Final = f"backgammon-arena {RATINGS}"
"""How the command names itself in its errors."""


class _Arguments(argparse.Namespace):
    """The command's arguments, typed."""

    log: str
    out: str | None
    date: str | None
    pubeval_games: int
    pubeval_seed: int | None
    workers: int | None


def main(
    argv: Sequence[str],
    *,
    registry: Registry,
    stdout: TextIO,
    stderr: TextIO,
) -> int:
    """Run the command, and return its exit status.

    :param argv: The arguments after ``ratings``.
    :param registry: The bots PubEval is measured with. Worker processes know only the
        built-in ones, so any other registry plays with one worker.
    :param stdout: Where the table is written.
    :param stderr: Where usage errors and the timing are written.
    :return: 0 when the run ends, 2 for a usage error or an input that cannot be
        rated, 130 after Ctrl-C.
    """
    parser = _parser()
    try:
        with redirect_stdout(stdout), redirect_stderr(stderr):
            arguments = parser.parse_args(argv, namespace=_Arguments())
    except SystemExit as stop:
        return int(stop.code or 0)
    try:
        return _run(arguments, registry, stdout, stderr)
    except KeyboardInterrupt:
        stderr.write(f"{_PROGRAM}: interrupted: nothing was written\n")
        return _INTERRUPTED
    except (AiError, OSError, UnicodeDecodeError) as error:
        stderr.write(f"{_PROGRAM}: error: {error}\n")
        return _USAGE_ERROR


def _run(
    arguments: _Arguments, registry: Registry, stdout: TextIO, stderr: TextIO
) -> int:
    """Rate the log, measure the bots, and write what was asked for."""
    data = Path(arguments.log).read_bytes()
    log = read_match_log(data.decode("utf-8"))
    previous = _previous(arguments.out)
    started = time.perf_counter()
    outcome = rate_matches(
        rated_results(log), None if previous is None else previous.ratings
    )
    rated = time.perf_counter() - started
    pubeval: dict[str, PubEvalResult] = {}
    workers = arguments.workers
    if workers is None and registry is not REGISTRY:
        workers = 1
    started = time.perf_counter()
    if arguments.pubeval_games:
        measured = tuple(bot for bot in log.players if bot != PUBEVAL)
        seed = log.seed if arguments.pubeval_seed is None else arguments.pubeval_seed
        pubeval = measure_pubeval(
            measured,
            arguments.pubeval_games,
            seed,
            registry=registry,
            workers=workers,
        )
    measuring = time.perf_counter() - started
    today = datetime.datetime.now(datetime.UTC).date().isoformat()
    run = RunInfo(
        date=arguments.date or today,
        seed=log.seed,
        length=log.length,
        crawford=log.crawford,
        max_cube=log.max_cube,
        duplicate=log.duplicate,
        matches_per_pair=log.matches_per_pair,
        matches=len(log.matches),
        games=log.games,
        log_sha256=hashlib.sha256(data).hexdigest(),
        bots=log.players,
    )
    report = add_run(previous, run, outcome, pubeval)
    stdout.write(f"{format_ratings(report, run)}\n")
    status = 0
    if arguments.out is not None:
        status = save_json(arguments.out, report_json(report), stderr, _PROGRAM)
    stderr.write(f"Rated {run.matches:,} matches in {rated:.2f} s.\n")
    if pubeval:
        stderr.write(
            f"Measured {len(pubeval)} bots against {PUBEVAL}, "
            f"{arguments.pubeval_games:,} games each, in {measuring:.1f} s.\n"
        )
    return status


def _previous(out: str | None) -> RatingsReport | None:
    """Return the report at ``out``, or ``None`` if there is none to continue from."""
    if out is None or not Path(out).exists():
        return None
    return read_report(Path(out).read_text(encoding="utf-8"))


def _parser() -> argparse.ArgumentParser:
    """Return the command's argument parser."""
    parser = argparse.ArgumentParser(
        prog=_PROGRAM,
        description=(
            "Rate the matches of a round-robin's JSON log, in the order they were\n"
            "played, by the FIBS formula, and measure each bot against PubEval.\n"
            "The same log, date and seed give the same ratings."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "log",
        metavar="LOG",
        help="the file `roundrobin --json` wrote: matches to n points",
    )
    parser.add_argument(
        "--out",
        metavar="PATH",
        help="continue from the ratings at PATH if it exists, append this run to its "
        "history and write it back (default: write nothing)",
    )
    parser.add_argument(
        "--date",
        type=_date,
        metavar="YYYY-MM-DD",
        help="the run's date, for the history (default: today, UTC)",
    )
    parser.add_argument(
        "--pubeval-games",
        type=_games,
        default=DEFAULT_GAMES,
        metavar="N",
        help=f"duplicate-dice money games each bot plays against {PUBEVAL}: an even "
        f"number of 4 or more, or 0 for none (default: {DEFAULT_GAMES:,})",
    )
    parser.add_argument(
        "--pubeval-seed",
        type=int,
        metavar="S",
        help=f"the seed of the games against {PUBEVAL} (default: the log's seed)",
    )
    parser.add_argument(
        "--workers",
        type=positive,
        metavar="K",
        help="how many processes play the games against PubEval (default: one per "
        "processor); never changes the report",
    )
    return parser


def _games(text: str) -> int:
    """Read a whole number of games, none included, for ``--pubeval-games``.

    :raises argparse.ArgumentTypeError: If ``text`` is not one.
    """
    if not text.isdecimal():
        msg = f"expected a whole number of games, not {text!r}"
        raise argparse.ArgumentTypeError(msg)
    return int(text)


def _date(text: str) -> str:
    """Read a date written ``YYYY-MM-DD``, for ``--date``.

    :raises argparse.ArgumentTypeError: If ``text`` is not one.
    """
    try:
        parsed = datetime.date.fromisoformat(text)
    except ValueError:
        parsed = None
    if parsed is None or parsed.isoformat() != text:
        msg = f"expected a date written YYYY-MM-DD, not {text!r}"
        raise argparse.ArgumentTypeError(msg)
    return text


def format_ratings(report: RatingsReport, run: RunInfo) -> str:
    """Write the report's table, and how it was made, as plain text for people.

    :param report: The report after the run.
    :param run: The run just added.
    :return: The text, without a final newline.
    """
    cube = (
        f"with the cube up to {run.max_cube}"
        if run.max_cube > 1
        else "without the cube"
    )
    crawford = "the Crawford rule" if run.crawford else "no Crawford rule"
    dice = "duplicate dice" if run.duplicate else "independent dice"
    head = [
        f"Ratings of {_listed(run.bots)} from {run.matches:,} matches "
        f"({run.games:,} games) to {run.length} "
        f"{'point' if run.length == 1 else 'points'}, {cube}, with {crawford} and "
        f"{dice}, from seed {run.seed}, rated in the order they were played.",
        f"FIBS formula; bots start at {START_RATING:.0f}; run {len(report.runs)} of "
        f"the report, dated {run.date}.",
        "",
    ]
    rows: list[tuple[str, ...]] = [
        (
            "#",
            "Bot",
            "Rating",
            "Change",
            "Matches won",
            "Win rate",
            "Points per game against PubEval",
            "95% interval",
        )
    ]
    for rank, bot in enumerate(report.bots, start=1):
        change = f"{bot.history[-1].change:+.2f}" if bot.name in run.bots else "n/a"
        won = f"{bot.wins:,} of {bot.matches:,}"
        if bot.name == PUBEVAL:
            points, interval = "0, by definition", ""
        elif bot.pubeval is None:
            points, interval = "n/a", ""
        else:
            span = bot.pubeval.interval
            points = f"{bot.pubeval.points_per_game:+.3f}"
            interval = f"{span.low:+.3f} to {span.high:+.3f}"
        rows.append(
            (
                str(rank),
                bot.name,
                f"{bot.rating:.2f}",
                change,
                won,
                f"{bot.wins / bot.matches:.1%}",
                points,
                interval,
            )
        )
    games = next(
        (bot.pubeval.games for bot in report.bots if bot.pubeval is not None), None
    )
    notes = [
        "",
        "A match to N points stakes 4 * sqrt(N) points. The winner gains the stake "
        "times the chance it had of losing, 1 / (1 + 10 ** (D * sqrt(N) / 2000)) for "
        "a rating lead of D, and the loser loses as much, each scaled by its factor: "
        f"{RAMP_START:.0f} when a bot has no experience, falling in a straight line to "
        f"1 at {RAMP_POINTS} match points.",
        "Ratings are relative: only the differences mean something, and the order of "
        "the matches is part of the result.",
    ]
    if games is not None:
        notes.append(
            f"Points per game against {PUBEVAL}: single money games without the "
            f"cube, {games:,} games with duplicate dice, the interval the normal "
            "approximation over the pairs of games."
        )
    return "\n".join([*head, *format_table(rows, left={1}), *notes])


def _listed(names: tuple[str, ...]) -> str:
    """Join names for a sentence: ``a and b``, ``a, b and c``."""
    return f"{', '.join(names[:-1])} and {names[-1]}"
