"""The ``backgammon-gate`` and ``backgammon-promote`` commands: the champion's rule.

.. code-block:: text

    backgammon-gate CANDIDATE [--opponent auto|pubeval|champion] [--games N] [--seed S]
    backgammon-promote CANDIDATE [--report FILE]

``backgammon-gate`` plays the candidate, a model's folder (usually a training run's),
against the reigning champion, or PubEval when none reigns, over ``--games`` games in
duplicate-dice pairs from ``--seed`` (10,000 and 0 by default), and writes a gating
report into the candidate's ``gating`` folder (:mod:`~backgammon_training.gating`). Its
exit status is 0 when the gate is passed, 1 when it is not (the report is written all
the same, and the message says so), and 2 for a usage error, files that cannot be
used, or a game that does not end (an untrained network may play one: the gate stops
and writes no report).

``backgammon-promote`` copies the candidate into the champion's folder, if its newest
gating report, or the report given, allows it (:mod:`~backgammon_training.promotion`).
Its exit status is 0 when the candidate was promoted, 1 when the report refuses it (a
foreign, failed, short or stale report, each with its own message; nothing is written),
and 2 for a usage error or files that cannot be used.

Both take ``--champion FOLDER``, the champion's folder: the one committed in the AI
package by default.
"""

import argparse
import sys
from collections.abc import Sequence
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Final, TextIO

from backgammon_ai.arena import ArenaError
from backgammon_ai.td import CHAMPION_FOLDER, ModelFileError
from backgammon_training.errors import PromotionError, TrainingError
from backgammon_training.gating import (
    CHOICES,
    GATE_GAMES,
    Choice,
    format_gate,
    run_gate,
)
from backgammon_training.promotion import promote

__all__ = ["FAILED", "gate_main", "promote_main"]

FAILED: Final = 1
"""The exit status of a gate that was not passed, or of a promotion that was refused."""

_USAGE_ERROR: Final = 2
"""The exit status of a usage error, as argparse's, and of files that cannot be used."""


class _GateArguments(argparse.Namespace):
    """The gate's arguments, typed."""

    candidate: Path
    opponent: Choice
    games: int
    seed: int
    champion: Path


class _PromoteArguments(argparse.Namespace):
    """The promotion's arguments, typed."""

    candidate: Path
    report: Path | None
    champion: Path


def _parser(program: str, description: str) -> argparse.ArgumentParser:
    """Build a command's argument parser: the candidate and the champion's folder."""
    parser = argparse.ArgumentParser(prog=program, description=description)
    parser.add_argument(
        "candidate", type=Path, help="the candidate's folder, usually a training run's"
    )
    parser.add_argument(
        "--champion",
        type=Path,
        default=CHAMPION_FOLDER,
        help="the champion's folder (the one committed in the AI package)",
    )
    return parser


def gate_main(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Run ``backgammon-gate``, and return its exit status.

    :param argv: The arguments, without the program's name; ``sys.argv[1:]`` by
        default.
    :param stdout: Where the gate is logged and its report written; ``sys.stdout`` by
        default.
    :param stderr: Where errors are written; ``sys.stderr`` by default.
    :return: 0 when the gate is passed, 1 when it is not, 2 for a usage error, files
        that cannot be used, or a game that never ends.
    """
    parser = _parser(
        "backgammon-gate",
        "Play a candidate network against the champion (or PubEval) in duplicate-dice "
        "games and write a gating report: the gate is passed when the lower end of "
        "the points-per-game interval is above zero.",
    )
    parser.add_argument(
        "--opponent",
        choices=CHOICES,
        default="auto",
        help="auto: the champion if there is one, else PubEval (the default)",
    )
    parser.add_argument(
        "--games",
        type=int,
        default=GATE_GAMES,
        help=f"games, in duplicate-dice pairs: even, 4 or more ({GATE_GAMES:,})",
    )
    parser.add_argument("--seed", type=int, default=0, help="the series' seed (0)")
    writer = sys.stdout if stdout is None else stdout
    errors = sys.stderr if stderr is None else stderr
    try:
        with redirect_stdout(writer), redirect_stderr(errors):
            arguments = parser.parse_args(argv, namespace=_GateArguments())
    except SystemExit as exit_request:
        return int(exit_request.code or 0)

    def log(line: str) -> None:
        writer.write(line + "\n")
        writer.flush()

    try:
        report = run_gate(
            arguments.candidate,
            champion_folder=arguments.champion,
            opponent=arguments.opponent,
            games=arguments.games,
            seed=arguments.seed,
            log=log,
        )
    except (TrainingError, ModelFileError, ArenaError) as error:
        errors.write(f"backgammon-gate: error: {error}\n")
        return _USAGE_ERROR
    log(format_gate(report))
    if report.passed:
        return 0
    errors.write(
        f"backgammon-gate: the gate failed: the lower end of the points-per-game "
        f"interval, {report.points_low:+.3f}, is not above zero\n"
    )
    return FAILED


def promote_main(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Run ``backgammon-promote``, and return its exit status.

    :param argv: The arguments, without the program's name; ``sys.argv[1:]`` by
        default.
    :param stdout: Where the promotion is reported; ``sys.stdout`` by default.
    :param stderr: Where errors and refusals are written; ``sys.stderr`` by default.
    :return: 0 when the candidate was promoted, 1 when its report refuses it, 2 for a
        usage error or files that cannot be used.
    """
    parser = _parser(
        "backgammon-promote",
        "Copy a candidate network into the champion's folder, as float32, if its "
        "newest gating report (or the one given) passed, belongs to it and is not "
        "stale.",
    )
    parser.add_argument(
        "--report", type=Path, help="the report to promote on (the newest by default)"
    )
    writer = sys.stdout if stdout is None else stdout
    errors = sys.stderr if stderr is None else stderr
    try:
        with redirect_stdout(writer), redirect_stderr(errors):
            arguments = parser.parse_args(argv, namespace=_PromoteArguments())
    except SystemExit as exit_request:
        return int(exit_request.code or 0)
    try:
        champion = promote(
            arguments.candidate,
            champion_folder=arguments.champion,
            report=arguments.report,
        )
    except PromotionError as error:
        errors.write(f"backgammon-promote: refused: {error}\n")
        return FAILED
    except (TrainingError, ModelFileError) as error:
        errors.write(f"backgammon-promote: error: {error}\n")
        return _USAGE_ERROR
    gating = champion.gating
    assert gating is not None  # noqa: S101 (promote gives the champion its gate)
    writer.write(
        f"promoted {champion.provenance.run_id!r} to the champion in "
        f"{arguments.champion}: {gating.points_per_game:+.3f} points a game, 95% "
        f"interval {gating.points_low:+.3f} to {gating.points_high:+.3f}, over "
        f"{gating.games:,} games from seed {gating.seed}\n"
    )
    return 0
