"""The ``backgammon-arena llm-report`` command: report a recorded tournament.

.. code-block:: text

    backgammon-arena llm-report PATH... [--results PATH] [--judgments PATH]
        [--plies N] [--top-k K] [--sample N] [--no-judge] [--examples N]
        [--ratings-log PATH]

Each ``PATH`` is a record file that ``--record`` wrote, or a folder of them at any
depth. The command reads every game (money games only), sums up the results, the
points per game with their 95% intervals, the head-to-head records, what each model's
calls cost and how long they took, and then replays each decision with the engine and
asks the judge, the TD champion, how much equity each play gave away
(:mod:`~backgammon_ai.arena.llm_judge`). The report is Markdown, on standard output,
ready for a page; nothing is played and no model is asked, so it can be made again,
with more records, whenever it is wanted (BG-83).

- ``--results PATH`` also writes the figures as JSON;
- ``--judgments PATH`` keeps the judge's valuations between runs, since the search is
  the long part: a later run reads what it can and adds what is new;
- ``--plies N`` and ``--top-k K`` set the judge's search (1 ply by default; 2 plies
  take seconds a decision, so use ``--sample`` with them);
- ``--sample N`` judges one decision in N, the same ones every run;
- ``--no-judge`` leaves the move quality out;
- ``--examples N`` keeps each model's N largest mistakes, with its comments;
- ``--ratings-log PATH`` writes the games as a log of 1-point matches that
  ``backgammon-arena ratings`` rates.

The exit status is 0, or 2 for a usage error, a record that cannot be read or a file
that cannot be written.
"""

import argparse
import sys
from collections.abc import Callable, Sequence
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Final, TextIO

from backgammon_ai.arena.errors import ArenaError
from backgammon_ai.arena.llm_judge import Judge, JudgementCache
from backgammon_ai.arena.llm_report import (
    Game,
    build_report,
    format_markdown,
    judge_games,
    load_games,
    rating_log,
    report_json,
)
from backgammon_ai.arena.options import positive
from backgammon_ai.arena.registry import LLM_REPORT
from backgammon_ai.errors import AiError
from backgammon_ai.search import DEFAULT_TOP_K, Evaluator

__all__ = ["JUDGE_NAME", "PROGRESS_EVERY", "main"]

JUDGE_NAME: Final = "td-champion"
"""What the champion is called in the judgements' cache and the report."""

PROGRESS_EVERY: Final = 25
"""How many games the judge goes through between two lines of progress."""

_USAGE_ERROR: Final = 2
"""The exit status of a usage error, as argparse's."""

_PROGRAM: Final = f"backgammon-arena {LLM_REPORT}"
"""How the command names itself in its errors."""

_DEEP: Final = 2
"""From this many plies, the search filters its inner nodes, so the filter is named."""

type Judges = Callable[[], Evaluator]
"""Gives the evaluator the judge searches over, once the report needs it."""


class _Arguments(argparse.Namespace):
    """The command's arguments, typed."""

    paths: list[str]
    results: str | None
    judgments: str | None
    plies: int
    top_k: int
    sample: int
    no_judge: bool
    examples: int
    ratings_log: str | None


def champion() -> Evaluator:
    """Return the TD champion's evaluator, loaded when the judge first needs it."""
    from backgammon_ai.td.bots import champion_evaluator  # noqa: PLC0415 (PY614)

    return champion_evaluator()


def main(
    argv: Sequence[str],
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    evaluator: Judges = champion,
    judge_name: str = JUDGE_NAME,
) -> int:
    """Run the command, and return its exit status.

    :param argv: The arguments after ``llm-report``.
    :param stdout: Where the report is written; standard output by default.
    :param stderr: Where errors and progress are written; standard error by default.
    :param evaluator: Gives the judge's evaluator: the TD champion unless told.
    :param judge_name: What the judge is called in the cache and the report.
    :return: 0 when the report was made, 2 for a usage error, a record that cannot be
        read or a file that cannot be written.
    """
    out = sys.stdout if stdout is None else stdout
    errors = sys.stderr if stderr is None else stderr
    parser = _parser()
    try:
        with redirect_stdout(out), redirect_stderr(errors):
            arguments = parser.parse_args(argv, namespace=_Arguments())
    except SystemExit as stop:
        return int(stop.code or 0)
    try:
        _run(arguments, out, errors, evaluator, judge_name)
    except (AiError, OSError) as error:
        errors.write(f"{_PROGRAM}: error: {error}\n")
        return _USAGE_ERROR
    return 0


def _run(
    arguments: _Arguments,
    stdout: TextIO,
    stderr: TextIO,
    evaluator: Judges,
    judge_name: str,
) -> None:
    """Read the records, judge them, and write what was asked for."""
    games = load_games([Path(path) for path in arguments.paths])
    if not games:
        msg = "no record file found in the paths given"
        raise ArenaError(msg)
    judgements = []
    label = ""
    if not arguments.no_judge:
        name = (
            f"{judge_name}-top{arguments.top_k}"
            if arguments.plies >= _DEEP
            else judge_name
        )
        judge = Judge(
            evaluator(), name=name, plies=arguments.plies, top_k=arguments.top_k
        )
        path = None if arguments.judgments is None else Path(arguments.judgments)
        cache = (
            JudgementCache(name, arguments.plies)
            if path is None
            else JudgementCache.load(path, name, arguments.plies)
        )
        judgements = judge_games(
            games,
            judge,
            cache=cache,
            sample=arguments.sample,
            after_game=_progress(stderr, len(games)),
        )
        if path is not None:
            cache.save(path)
        label = _label(judge_name, arguments)
    report = build_report(games, judgements, judge=label, examples=arguments.examples)
    stdout.write(f"{format_markdown(report)}\n")
    if arguments.results is not None:
        Path(arguments.results).write_text(report_json(report), encoding="utf-8")
    if arguments.ratings_log is not None:
        _write_ratings_log(Path(arguments.ratings_log), games)


def _write_ratings_log(path: Path, games: Sequence[Game]) -> None:
    """Write the games as a log of 1-point matches."""
    path.write_text(rating_log(games), encoding="utf-8")


def _progress(stderr: TextIO, total: int) -> Callable[[int], None]:
    """Return the function that says how far the judge has got."""

    def say(number: int) -> None:
        if number % PROGRESS_EVERY == 0 or number == total:
            stderr.write(f"judged {number:,} of {total:,} games\n")

    return say


def _label(name: str, arguments: _Arguments) -> str:
    """Say who judged, how deep, and how much."""
    plies = (
        f"{arguments.plies} ply" if arguments.plies == 1 else f"{arguments.plies} plies"
    )
    label = (
        f"{name} at {plies}: every legal play of each decision with a choice is "
        "valued as the cubeless equity in points per game, and the play made is "
        "charged with the equity it gave away against the best (mp is a "
        "thousandth of a point)"
    )
    if arguments.sample > 1:
        label += f"; one decision in {arguments.sample}, the same ones every run"
    return label


def _non_negative(text: str) -> int:
    """Read a whole number, zero or more, for ``--plies``.

    :raises argparse.ArgumentTypeError: If ``text`` is not one.
    """
    if not text.isdecimal():
        msg = f"expected a whole number, zero or more, not {text!r}"
        raise argparse.ArgumentTypeError(msg)
    return int(text)


def _parser() -> argparse.ArgumentParser:
    """Return the command's argument parser."""
    parser = argparse.ArgumentParser(
        prog=_PROGRAM,
        description=(
            "Report a recorded tournament: points per game with their intervals,\n"
            "head-to-head records, the cost and latency of each model's calls, and\n"
            "the equity each play gave away against the TD champion's judgement.\n"
            "Nothing is played and no model is asked: it reads --record's files."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "paths",
        nargs="+",
        metavar="PATH",
        help="a record file, or a folder of them, at any depth",
    )
    parser.add_argument(
        "--results", metavar="PATH", help="also write the figures to PATH as JSON"
    )
    parser.add_argument(
        "--judgments",
        metavar="PATH",
        help="keep the judge's valuations in PATH between runs (gzipped JSON Lines)",
    )
    parser.add_argument(
        "--plies",
        type=_non_negative,
        default=1,
        metavar="N",
        help="the judge's search depth (default: 1)",
    )
    parser.add_argument(
        "--top-k",
        dest="top_k",
        type=positive,
        default=DEFAULT_TOP_K,
        metavar="K",
        help=f"plays searched at each node below the root (default: {DEFAULT_TOP_K}); "
        "matters from 2 plies",
    )
    parser.add_argument(
        "--sample",
        type=positive,
        default=1,
        metavar="N",
        help="judge one decision in N, the same ones every run (default: all)",
    )
    parser.add_argument(
        "--no-judge",
        dest="no_judge",
        action="store_true",
        help="leave the move quality out: no replay, no search",
    )
    parser.add_argument(
        "--examples",
        type=_non_negative,
        default=3,
        metavar="N",
        help="the largest mistakes to keep for each model (default: 3)",
    )
    parser.add_argument(
        "--ratings-log",
        dest="ratings_log",
        metavar="PATH",
        help="write the games to PATH as a log of 1-point matches for `ratings`",
    )
    return parser
