"""A training run: its folder, its rounds of games, its checkpoints and its curve.

A run lives in a folder (spec BG-54, Q005 to Q008):

- ``weights.npz`` and ``manifest.json``: the checkpoint, a model of the AI package's
  format in float64, so a run resumed from it continues exactly; the manifest's
  provenance holds the run's id, the games played, the seed and every setting
  (:class:`~backgammon_training.settings.TrainingSettings`);
- ``curve.csv``: one row for each evaluation against PubEval, appended as the run goes.

**A round** is the unit of the loop. The weights are frozen as they stand; the games of
the round are played on that snapshot, each from its own seeded dice, whether in this
process or in worker processes; then the learner replays them in order, changing the
weights after each move. A game depends only on the snapshot and its index, so the
weights a run ends on depend on the seed, the games and the round size, never on the
number of workers: ``--workers`` only makes the same run faster. With a round of one
game, each game is played on the weights the last one left.

**Resuming** is exact: a checkpoint holds every weight in float64 and the number of
games played, the dice of each game come from the seed and the game's index, and the
learner's traces restart with every game. A run of 40 games and a run of 20 resumed to
40 end on the same weights, to the bit.
"""

import csv
import multiprocessing
import signal
import tempfile
import time
from collections.abc import Callable, Mapping
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final, NamedTuple

from backgammon_ai.arena import Summary
from backgammon_ai.td import (
    ENCODING_ID,
    MANIFEST_FILE,
    WEIGHTS_FILE,
    Model,
    Provenance,
    TDNetwork,
    load_model,
    save_model,
)
from backgammon_training.errors import (
    RunFolderError,
    TrainingSettingsError,
    UnfinishedGameError,
)
from backgammon_training.evaluation import evaluate_against_pubeval
from backgammon_training.learner import TDLearner
from backgammon_training.selfplay import MOST_PLIES, Trajectory, game_dice, play_game
from backgammon_training.settings import TrainingSettings
from backgammon_training.weights import Weights

__all__ = [
    "CURVE_FILE",
    "CURVE_HEADER",
    "GameJob",
    "RunOptions",
    "RunReport",
    "TrainingRun",
    "check_options",
    "has_checkpoint",
    "ignore_interrupt",
    "play_job",
]

CURVE_FILE: Final = "curve.csv"
"""The name of a run's learning curve."""

CURVE_HEADER: Final = (
    "games",
    "points_per_game",
    "low",
    "high",
    "win_rate",
    "evaluation_games",
)
"""The columns of the curve: the training games played when the network was measured,
its points per game against PubEval with the 95% interval, its win rate and the games of
the measure."""

_FIXED: Final = ("seed", "hidden_units", "initial_scale", "second_units", "encoding")
"""The settings a resumed run keeps: they define its weights and its dice."""

_MIN_EVALUATION_GAMES: Final = 4
"""A curve point needs two pairs of games, for an interval."""

type TimeSource = Callable[[], float]
type Log = Callable[[str], None]


@dataclass(frozen=True, slots=True, kw_only=True)
class RunOptions:
    """How a call of :meth:`TrainingRun.train` goes: its length and its cadences.

    These options never change the weights a run ends on, apart from ``games``.

    :param games: The games the run has played when it stops, in all: a resumed run
        plays the rest. A multiple of the round size.
    :param checkpoint_every: Save a checkpoint every this many games: a multiple of the
        round size.
    :param evaluate_every: Play the network against PubEval every this many games, and
        once at the start of a new run: a multiple of the round size, or 0 for never.
    :param evaluation_games: The games of each evaluation, in duplicate pairs: even, 4
        or more.
    :param log_every: Log a progress line every this many games: 1 or more.
    :param workers: The processes that play the games of a round: 1 plays them here;
        more spawn workers, and need a round of at least that many games.
    :raises TrainingSettingsError: If an option is out of range.
    """

    games: int
    checkpoint_every: int = 1_000
    evaluate_every: int = 1_000
    evaluation_games: int = 200
    log_every: int = 500
    workers: int = 1

    def __post_init__(self) -> None:
        """Check every option that does not depend on the run."""
        for name, value, minimum in (
            ("games", self.games, 1),
            ("checkpoint_every", self.checkpoint_every, 1),
            ("evaluate_every", self.evaluate_every, 0),
            ("log_every", self.log_every, 1),
            ("workers", self.workers, 1),
        ):
            if type(value) is not int or value < minimum:
                msg = f"{name}: a whole number, {minimum} or more, not {value!r}"
                raise TrainingSettingsError(msg)
        games = self.evaluation_games
        if type(games) is not int or games < _MIN_EVALUATION_GAMES or games % 2:
            msg = (
                f"evaluation_games: an even number of games, {_MIN_EVALUATION_GAMES} "
                f"or more, not {games!r}"
            )
            raise TrainingSettingsError(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class RunReport:
    """What one call of :meth:`TrainingRun.train` did.

    :param games: The games played by this call.
    :param moves: The moves of those games that ended.
    :param unfinished: The games among them that did not end within their limit of
        moves, and were given up without learning from them.
    :param seconds: How long it took, evaluations and checkpoints included.
    :param evaluation_seconds: The seconds among them that evaluations took.
    :param stopped: Whether it was asked to stop before the games were played.
    """

    games: int
    moves: int
    unfinished: int
    seconds: float
    evaluation_seconds: float
    stopped: bool

    @property
    def games_per_second(self) -> float:
        """The games played in a second of training: evaluations do not count."""
        return _rate(self.games, self.seconds - self.evaluation_seconds)

    @property
    def moves_per_game(self) -> float:
        """The mean moves of a game that ended, ``0`` if none did."""
        return _rate(self.moves, self.games - self.unfinished)


def has_checkpoint(folder: Path) -> bool:
    """Return whether ``folder`` holds a checkpoint: a manifest, to be read."""
    return (folder / MANIFEST_FILE).is_file()


def ignore_interrupt() -> None:
    """Make a worker process ignore Ctrl-C: the run's own process decides."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)


class GameJob(NamedTuple):
    """One game of a round, as a worker is asked to play it.

    :param network: The round's frozen network.
    :param seed: The run's seed.
    :param game: The game's index in the run.
    :param most_plies: How many moves the game may take.
    :param encoding: The name of the encoding the network reads.
    """

    network: TDNetwork
    seed: int
    game: int
    most_plies: int
    encoding: str = ENCODING_ID


def play_job(job: GameJob) -> Trajectory | None:
    """Play one game of a round: the function the worker processes run.

    :param job: The game to play.
    :return: The game, or ``None`` if it did not end within its limit of moves: a
        network that has just started may play a game that lasts for ever, and the
        run goes on without it.
    """
    try:
        return play_game(
            job.network,
            game_dice(job.seed, job.game),
            most_plies=job.most_plies,
            encoding=job.encoding,
        )
    except UnfinishedGameError:
        return None


def check_options(
    options: RunOptions, settings: TrainingSettings, games_done: int
) -> None:
    """Check that ``options`` fit a run with ``settings`` and ``games_done`` games.

    :param options: How the run is to go.
    :param settings: What the run learns with.
    :param games_done: The games the run has already played.
    :raises TrainingSettingsError: If a number of games, or a cadence, is not a multiple
        of the round size, if the run stands in the middle of a round, or if there are
        more workers than games in a round.
    """
    round_size = settings.round_size
    for name, value in (
        ("games", options.games),
        ("checkpoint_every", options.checkpoint_every),
        ("evaluate_every", options.evaluate_every),
        ("games already played", games_done),
    ):
        if value % round_size:
            msg = (
                f"{name} is {value}, not a multiple of the round size "
                f"{round_size}: a round is played and learned as a whole"
            )
            raise TrainingSettingsError(msg)
    if options.workers > round_size:
        msg = (
            f"{options.workers} workers play the {round_size} games of a round: "
            "raise the round size to at least the workers"
        )
        raise TrainingSettingsError(msg)


class TrainingRun:
    """A run in its folder: the weights, the games played and what they learned with.

    Build it with :meth:`create` or :meth:`resume`.

    :param folder: The run's folder.
    :param settings: What the run learns with.
    :param run_id: The run's name, written in every checkpoint.
    :param weights: The weights, changed in place by :meth:`train`.
    :param games_done: The games already played.
    """

    __slots__ = ("folder", "games_done", "run_id", "settings", "weights")

    def __init__(
        self,
        folder: Path,
        settings: TrainingSettings,
        run_id: str,
        weights: Weights,
        games_done: int,
    ) -> None:
        """Keep the run's state."""
        self.folder = folder
        self.settings = settings
        self.run_id = run_id
        self.weights = weights
        self.games_done = games_done

    @classmethod
    def create(
        cls, folder: Path, settings: TrainingSettings, *, run_id: str | None = None
    ) -> "TrainingRun":
        """Start a run: draw its first weights and write its first checkpoint.

        :param folder: The run's folder, made if it does not exist.
        :param settings: What the run learns with.
        :param run_id: The run's name; the folder's name if omitted.
        :raises RunFolderError: If the folder already holds a checkpoint.
        """
        if has_checkpoint(folder):
            msg = f"{folder} already holds a run: resume it, or choose another folder"
            raise RunFolderError(msg)
        weights = Weights.random(
            settings.seed,
            hidden_layers=settings.hidden_layers,
            inputs=settings.inputs,
            scale=settings.initial_scale,
        )
        run = cls(folder, settings, run_id or folder.resolve().name, weights, 0)
        run.save()
        return run

    @classmethod
    def resume(
        cls, folder: Path, *, changes: Mapping[str, float | str] | None = None
    ) -> "TrainingRun":
        """Continue the run in ``folder`` from its checkpoint, exactly where it left.

        :param folder: A run's folder.
        :param changes: Settings to give the run, by name, over those its checkpoint
            records: the trace decay, the rates, the planned games and the round size
            may be tuned. The seed, the network's shape (hidden units, second layer and
            encoding) and the initial scale may be given too, but must be the run's own.
        :raises RunFolderError: If the folder holds no checkpoint, the checkpoint is
            not one this package wrote, or a setting that cannot change does.
        :raises ~backgammon_ai.td.ModelFileError: If the model's files are corrupt.
        """
        if not has_checkpoint(folder):
            msg = f"{folder} holds no checkpoint: there is no run to resume"
            raise RunFolderError(msg)
        model = load_model(folder)
        if model.dtype != "float64":
            msg = f"{folder} holds a {model.dtype} model, not a float64 checkpoint"
            raise RunFolderError(msg)
        recorded = TrainingSettings.from_provenance(model.provenance, model.encoding)
        tuned = dict(changes or {})
        for name in _FIXED:
            if name in tuned and tuned.pop(name) != getattr(recorded, name):
                msg = (
                    f"{folder} has {name} {getattr(recorded, name)!r}: a resumed run "
                    "keeps its seed, its network's shape and its initial scale"
                )
                raise RunFolderError(msg)
        return cls(
            folder,
            replace(recorded, **tuned),  # type: ignore[arg-type]
            model.provenance.run_id,
            Weights.from_network(model.network),
            model.provenance.games,
        )

    def save(self) -> None:
        """Write the checkpoint: the weights in float64 and the manifest.

        The files are written in a scratch folder inside the run's, then moved into
        place, so that an interrupted write leaves the earlier checkpoint.
        """
        provenance = Provenance(
            run_id=self.run_id,
            games=self.games_done,
            seed=self.settings.seed,
            hyperparameters=self.settings.hyperparameters(),
        )
        model = Model(
            self.weights.network(),
            provenance,
            dtype="float64",
            encoding=self.settings.encoding,
        )
        self.folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=self.folder) as scratch:
            save_model(model, Path(scratch))
            for name in (WEIGHTS_FILE, MANIFEST_FILE):
                (Path(scratch) / name).replace(self.folder / name)

    def train(
        self,
        options: RunOptions,
        *,
        log: Log = print,
        clock: TimeSource = time.perf_counter,
        stop: Callable[[], bool] = lambda: False,
    ) -> RunReport:
        """Play and learn, round by round, until the run has ``options.games`` games.

        A checkpoint is saved every ``checkpoint_every`` games, and at the end; the
        network is measured against PubEval every ``evaluate_every`` games, and at the
        start of a new run, and the measure is appended to the curve.

        :param options: How long, and how often to save, measure and log.
        :param log: Receives each line of progress.
        :param clock: Reads the time, in seconds.
        :param stop: Asked after each round: ``True`` ends the run there, with a
            checkpoint, so that it can be resumed.
        :return: What this call did.
        :raises TrainingSettingsError: If the options do not fit the run: a number of
            games, or a cadence, that is not a multiple of the round size, a round
            smaller than the workers, or a checkpoint that stands in the middle of a
            round.
        """
        check_options(options, self.settings, self.games_done)
        round_size = self.settings.round_size
        learner = TDLearner(self.weights, trace_decay=self.settings.trace_decay)
        meter = _Meter(clock)
        stopped = False
        if self.games_done == 0 and options.evaluate_every:
            self._evaluate(options, log, meter)
        with _Players(options.workers) as players:
            while self.games_done < options.games and not stopped:
                games = range(self.games_done, self.games_done + round_size)
                trajectories = players.play(
                    self.weights.network(),
                    self.settings.seed,
                    games,
                    self.settings.encoding,
                )
                moves = unfinished = 0
                for game, trajectory in zip(games, trajectories, strict=True):
                    if trajectory is None:
                        unfinished += 1
                        continue
                    learner.learn_game(trajectory, self.settings.learning_rate(game))
                    moves += trajectory.moves
                self.games_done += round_size
                meter.played(round_size, moves, unfinished)
                if self.games_done % options.checkpoint_every == 0:
                    self.save()
                if (
                    options.evaluate_every
                    and self.games_done % options.evaluate_every == 0
                ):
                    self._evaluate(options, log, meter)
                if meter.interval_games >= options.log_every:
                    log(self._progress(options, meter))
                stopped = stop()
        self.save()
        report = meter.report(stopped=stopped)
        log(_summary(self.games_done, report))
        return report

    def _evaluate(self, options: RunOptions, log: Log, meter: "_Meter") -> None:
        """Measure the network against PubEval, append the curve's row, and log it."""
        began = meter.clock()
        summary = evaluate_against_pubeval(
            self.weights.network(),
            games=options.evaluation_games,
            seed=self.settings.seed,
            encoding=self.settings.encoding,
        )
        self.folder.mkdir(parents=True, exist_ok=True)
        path = self.folder / CURVE_FILE
        fresh = not path.is_file()
        with path.open("a", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            if fresh:
                writer.writerow(CURVE_HEADER)
            writer.writerow(_curve_row(self.games_done, summary))
        log(_curve_line(self.games_done, summary))
        meter.evaluated(meter.clock() - began)

    def _progress(self, options: RunOptions, meter: "_Meter") -> str:
        """Return the progress line: games, moves per game, rate, speed, time left.

        The speed counts the time spent training; the time left, the time the run
        takes as a whole, evaluations included.
        """
        elapsed = meter.elapsed
        left = (options.games - self.games_done) * elapsed / meter.games
        moves_per_game, unfinished = meter.take_interval()
        given_up = f", {unfinished} given up" if unfinished else ""
        return (
            f"games {self.games_done:,}/{options.games:,}  "
            f"{moves_per_game:.1f} moves/game{given_up}  "
            f"rate {self.settings.learning_rate(self.games_done):.4f}  "
            f"{meter.games_per_second:.1f} games/s  "
            f"{_duration(elapsed)} elapsed, {_duration(left)} to go"
        )


class _Meter:
    """Counts what a call of :meth:`TrainingRun.train` did, and how long it took."""

    __slots__ = (
        "clock",
        "evaluating",
        "games",
        "interval_games",
        "interval_moves",
        "interval_unfinished",
        "moves",
        "started",
        "unfinished",
    )

    def __init__(self, clock: TimeSource) -> None:
        """Start the count and the stopwatch."""
        self.clock = clock
        self.started = clock()
        self.games = self.moves = self.unfinished = 0
        self.interval_games = self.interval_moves = self.interval_unfinished = 0
        self.evaluating = 0.0

    def played(self, games: int, moves: int, unfinished: int) -> None:
        """Count a round of ``games`` games, ``unfinished`` of which were given up."""
        self.games += games
        self.moves += moves
        self.unfinished += unfinished
        self.interval_games += games
        self.interval_moves += moves
        self.interval_unfinished += unfinished

    def evaluated(self, seconds: float) -> None:
        """Count the ``seconds`` an evaluation took, which are not training's."""
        self.evaluating += seconds

    @property
    def elapsed(self) -> float:
        """The seconds since the count started."""
        return self.clock() - self.started

    @property
    def games_per_second(self) -> float:
        """The games played in a second of training: evaluations do not count."""
        return _rate(self.games, self.elapsed - self.evaluating)

    def take_interval(self) -> tuple[float, int]:
        """Return the mean moves of a finished game and the games given up.

        Both are since the last call, which starts a new interval.
        """
        finished = self.interval_games - self.interval_unfinished
        taken = (_rate(self.interval_moves, finished), self.interval_unfinished)
        self.interval_games = self.interval_moves = self.interval_unfinished = 0
        return taken

    def report(self, *, stopped: bool) -> "RunReport":
        """Return what the call did."""
        return RunReport(
            games=self.games,
            moves=self.moves,
            unfinished=self.unfinished,
            seconds=self.elapsed,
            evaluation_seconds=self.evaluating,
            stopped=stopped,
        )


class _Players:
    """Plays the games of a round: here, or in spawned worker processes.

    :param workers: 1 plays here; more spawn that many processes, which live as long as
        the object does (use it as a context manager).
    """

    __slots__ = ("_pool",)

    def __init__(self, workers: int) -> None:
        """Remember how to play; processes start when the object is entered."""
        self._pool: ProcessPoolExecutor | None = (
            ProcessPoolExecutor(
                workers,
                mp_context=multiprocessing.get_context("spawn"),
                initializer=ignore_interrupt,
            )
            if workers > 1
            else None
        )

    def __enter__(self) -> "_Players":
        """Return the players."""
        return self

    def __exit__(self, *_exception: object) -> None:
        """Stop the worker processes, if any."""
        if self._pool is not None:
            self._pool.shutdown()

    def play(
        self, network: TDNetwork, seed: int, games: range, encoding: str = ENCODING_ID
    ) -> list[Trajectory | None]:
        """Play the games with the frozen network, and return them in order."""
        jobs = [GameJob(network, seed, game, MOST_PLIES, encoding) for game in games]
        if self._pool is None:
            return [play_job(job) for job in jobs]
        return list(self._pool.map(play_job, jobs))


def _curve_row(games: int, summary: Summary) -> list[str]:
    """Return the curve's row for a measure after ``games`` training games."""
    interval = summary.points_interval
    return [
        str(games),
        f"{summary.points_per_game:.4f}",
        "" if interval is None else f"{interval.low:.4f}",
        "" if interval is None else f"{interval.high:.4f}",
        f"{summary.win_rate:.4f}",
        str(summary.games),
    ]


def _curve_line(games: int, summary: Summary) -> str:
    """Return the log line of a measure."""
    interval = summary.points_interval
    spread = "" if interval is None else f" [{interval.low:+.3f}, {interval.high:+.3f}]"
    return (
        f"curve: after {games:,} games, {summary.points_per_game:+.3f} points/game"
        f"{spread} against PubEval, win rate {summary.win_rate:.1%} "
        f"({summary.games} games)"
    )


def _summary(games: int, report: RunReport) -> str:
    """Return the closing line: what the call did and how fast."""
    state = "stopped" if report.stopped else "done"
    return (
        f"{state}: {games:,} games in the run; this call played {report.games:,} in "
        f"{_duration(report.seconds)}, {_duration(report.evaluation_seconds)} of it "
        f"evaluating: {report.games_per_second:.1f} games/s training, "
        f"{report.moves_per_game:.1f} moves/game, {report.unfinished} given up"
    )


def _rate(count: int, seconds: float) -> float:
    """Return ``count`` per second, ``0`` if no time passed."""
    return count / seconds if seconds > 0 else 0.0


def _duration(seconds: float) -> str:
    """Write a duration as hours, minutes and seconds."""
    whole = int(seconds)
    return f"{whole // 3600}:{whole % 3600 // 60:02d}:{whole % 60:02d}"
