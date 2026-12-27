"""The ``backgammon-train`` command: starts or resumes a training run.

.. code-block:: text

    backgammon-train RUN_FOLDER --games N [--seed S] [--workers W --round-size R] ...

``RUN_FOLDER`` is the run's folder (:mod:`~backgammon_training.campaign`). If it holds a
checkpoint, the run is resumed from it, exactly, and plays on until it has ``--games``
games in all; otherwise a new run starts there. Settings that a flag does not give are
the defaults of :class:`~backgammon_training.settings.TrainingSettings` for a new run,
and the run's own for a resumed one; the trace decay, the rates, the planned games and
the round size may be changed on resume (tuning), the seed, the network's shape (its
encoding and hidden layers) and the initial scale may not.

**The network's shape** (BG-87): ``--encoding tesauro-196-v1|expert-v1`` chooses the
inputs (Tesauro's 196 by default, or the expert encoding's 229), and ``--hidden-layers
160`` or ``--hidden-layers 128,64`` the units of one or two hidden layers (80 by
default). ``--hidden-units N`` is the old spelling of ``--hidden-layers N``, so a run
folder started with it resumes as before; giving both is an error.

The command logs to standard output: the run's start, a progress line every
``--log-every`` games with the speed in games per second, every evaluation against
PubEval (the learning curve, also appended to ``curve.csv``), and a closing line. Errors
go to standard error.

The first Ctrl-C asks the run to stop after the round in progress, saving a checkpoint
that resumes it; a second one interrupts at once. The exit status is 0 when the run
ends, 2 for a usage error or a run folder that cannot be used, and 130 after Ctrl-C.
"""

import argparse
import signal
import sys
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from pathlib import Path
from types import FrameType
from typing import Final, TextIO

from backgammon_ai.td import ENCODING_ID, ENCODING_IDS, ModelFileError
from backgammon_training.campaign import (
    RunOptions,
    TrainingRun,
    check_options,
    has_checkpoint,
)
from backgammon_training.errors import (
    RunFolderError,
    TrainingError,
    TrainingSettingsError,
)
from backgammon_training.settings import TrainingSettings

__all__ = ["main"]

INTERRUPTED: Final = 130
"""The exit status after Ctrl-C, as shells report a process stopped by SIGINT."""

_MOST_LAYERS: Final = 2
"""The most hidden layers a network has."""

_USAGE_ERROR: Final = 2
"""The exit status of a usage error, as argparse's, and of a run that cannot go on."""

_SETTINGS: Final = (
    "seed",
    "encoding",
    "initial_scale",
    "trace_decay",
    "rate_start",
    "rate_end",
    "planned_games",
    "round_size",
)
"""The flags that are settings of the learner, by name: ``--hidden-units`` and so on."""


class _Arguments(argparse.Namespace):
    """The command's arguments, typed; a setting not given is ``None``."""

    folder: Path
    games: int
    run_id: str | None
    seed: int | None
    hidden_units: int | None
    hidden_layers: str | None
    encoding: str | None
    initial_scale: float | None
    trace_decay: float | None
    rate_start: float | None
    rate_end: float | None
    planned_games: int | None
    round_size: int | None
    workers: int
    checkpoint_every: int
    evaluate_every: int
    evaluation_games: int
    log_every: int


def _parser() -> argparse.ArgumentParser:
    """Build the command's argument parser."""
    parser = argparse.ArgumentParser(
        prog="backgammon-train",
        description=(
            "Train the TD-Gammon network by TD(lambda) self-play, in a run folder: "
            "start a run there, or resume the one it holds."
        ),
    )
    parser.add_argument("folder", type=Path, help="the run's folder")
    parser.add_argument(
        "--games",
        type=int,
        required=True,
        help="the games the run has played when it stops, in all (a resumed run "
        "plays the rest)",
    )
    parser.add_argument("--run-id", help="the run's name; its folder's by default")
    learner = parser.add_argument_group("the learner (the defaults of a new run)")
    learner.add_argument(
        "--seed", type=int, help="the seed of the weights and dice (0)"
    )
    learner.add_argument(
        "--hidden-units",
        type=int,
        help="the hidden units of one hidden layer (80): --hidden-layers N",
    )
    learner.add_argument(
        "--hidden-layers",
        help="the units of each hidden layer: 160, or 128,64 for two (80)",
    )
    learner.add_argument(
        "--encoding",
        choices=ENCODING_IDS,
        help="the inputs: tesauro-196-v1 (196) or expert-v1 (229) (tesauro-196-v1)",
    )
    learner.add_argument(
        "--initial-scale", type=float, help="the first weights' range (0.1)"
    )
    learner.add_argument("--trace-decay", type=float, help="lambda (0.7)")
    learner.add_argument("--rate-start", type=float, help="the first game's rate (0.1)")
    learner.add_argument("--rate-end", type=float, help="the final rate (0.01)")
    learner.add_argument(
        "--planned-games",
        type=int,
        help="the games over which the rate falls (--games for a new run)",
    )
    learner.add_argument(
        "--round-size",
        type=int,
        help="the games played on one snapshot of the weights (1)",
    )
    cadence = parser.add_argument_group("how the run goes")
    cadence.add_argument(
        "--workers",
        type=int,
        default=1,
        help="processes that play the games of a round; needs --round-size of at "
        "least as many (1)",
    )
    cadence.add_argument(
        "--checkpoint-every", type=int, default=1_000, help="games between checkpoints"
    )
    cadence.add_argument(
        "--evaluate-every",
        type=int,
        default=1_000,
        help="games between evaluations against PubEval; 0 for never",
    )
    cadence.add_argument(
        "--evaluation-games",
        type=int,
        default=200,
        help="games of an evaluation, in duplicate pairs",
    )
    cadence.add_argument(
        "--log-every", type=int, default=500, help="games between progress lines"
    )
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Run the command, and return its exit status.

    :param argv: The arguments, without the program's name; ``sys.argv[1:]`` by
        default.
    :param stdout: Where the progress is logged; ``sys.stdout`` by default.
    :param stderr: Where errors are written; ``sys.stderr`` by default.
    :return: 0 when the run ends, 2 for a usage error or a run folder that cannot be
        used, 130 after Ctrl-C.
    """
    writer = sys.stdout if stdout is None else stdout
    errors = sys.stderr if stderr is None else stderr
    try:
        with redirect_stdout(writer), redirect_stderr(errors):
            arguments = _parser().parse_args(argv, namespace=_Arguments())
    except SystemExit as exit_request:
        return int(exit_request.code or 0)

    def log(line: str) -> None:
        writer.write(line + "\n")
        writer.flush()

    try:
        options = RunOptions(
            games=arguments.games,
            checkpoint_every=arguments.checkpoint_every,
            evaluate_every=arguments.evaluate_every,
            evaluation_games=arguments.evaluation_games,
            log_every=arguments.log_every,
            workers=arguments.workers,
        )
        run = _open(arguments, options, log)
        with _graceful_stop() as asked:
            report = run.train(options, log=log, stop=asked)
    except (TrainingError, ModelFileError) as error:
        errors.write(f"backgammon-train: error: {error}\n")
        return _USAGE_ERROR
    return INTERRUPTED if report.stopped else 0


def _layers(arguments: _Arguments) -> tuple[int, ...] | None:
    """Return the hidden layers the arguments ask for, or ``None`` if they ask for none.

    :raises TrainingSettingsError: If both spellings are given, or the text is not one
        or two whole numbers of 1 or more.
    """
    if arguments.hidden_units is not None and arguments.hidden_layers is not None:
        msg = "--hidden-units is --hidden-layers with one number: give one of them"
        raise TrainingSettingsError(msg)
    if arguments.hidden_units is not None:
        return (arguments.hidden_units,)
    if arguments.hidden_layers is None:
        return None
    try:
        layers = tuple(int(part) for part in arguments.hidden_layers.split(","))
    except ValueError:
        layers = ()
    if not 1 <= len(layers) <= _MOST_LAYERS or min(layers) < 1:
        msg = (
            "--hidden-layers: one or two whole numbers of 1 or more, such as 160 or "
            f"128,64, not {arguments.hidden_layers!r}"
        )
        raise TrainingSettingsError(msg)
    return layers


def _open(
    arguments: _Arguments, options: RunOptions, log: Callable[[str], None]
) -> TrainingRun:
    """Resume the run in the folder, or start one there, as the arguments ask.

    A new run is checked against the options before its folder is written, so a
    command that cannot go leaves nothing behind.
    """
    given: dict[str, float | str] = {
        name: value
        for name in _SETTINGS
        if (value := getattr(arguments, name)) is not None
    }
    layers = _layers(arguments)
    if has_checkpoint(arguments.folder):
        run = TrainingRun.resume(arguments.folder, changes=given)
        if layers is not None and layers != run.settings.hidden_layers:
            msg = (
                f"{arguments.folder} has hidden layers {run.settings.hidden_layers}: "
                "a resumed run keeps its network's shape"
            )
            raise RunFolderError(msg)
        log(f"resuming run {run.run_id!r} from {run.games_done:,} games")
    else:
        given.setdefault("seed", 0)
        given.setdefault("planned_games", arguments.games)
        if layers is not None:
            given["hidden_units"] = layers[0]
            if len(layers) == _MOST_LAYERS:
                given["second_units"] = layers[1]
        settings = TrainingSettings(**given)  # type: ignore[arg-type]
        check_options(options, settings, 0)
        run = TrainingRun.create(arguments.folder, settings, run_id=arguments.run_id)
        log(f"starting run {run.run_id!r}")
    settings = run.settings
    shape = "-".join(str(units) for units in settings.hidden_layers)
    inputs = (
        ""
        if settings.encoding == ENCODING_ID
        else f" on the {settings.encoding} inputs"
    )
    log(
        f"seed {settings.seed}, {shape} hidden units{inputs}, lambda "
        f"{settings.trace_decay}, rate {settings.rate_start} to {settings.rate_end} "
        f"over {settings.planned_games:,} games, rounds of {settings.round_size}"
    )
    return run


@contextmanager
def _graceful_stop() -> Iterator[Callable[[], bool]]:
    """Make the first Ctrl-C ask a run to stop, and give the run its question.

    A second Ctrl-C interrupts as usual. The previous handler comes back on exit.
    """
    asked = False
    previous = signal.getsignal(signal.SIGINT)

    def handler(_signal: int, _frame: FrameType | None) -> None:
        nonlocal asked
        asked = True
        signal.signal(signal.SIGINT, previous)  # the next one is not graceful

    signal.signal(signal.SIGINT, handler)
    try:
        yield lambda: asked
    finally:
        signal.signal(signal.SIGINT, previous)
