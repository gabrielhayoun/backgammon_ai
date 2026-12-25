"""Offline training of the TD-Gammon network: TD(lambda) self-play, in numpy.

This package teaches the network of :mod:`backgammon_ai.td` by playing it against itself
(spec BG-54; ADR-013). It is a tool of its own: nothing imports it, and the server's
image never installs it. Its pieces, from the bottom up:

- :mod:`~backgammon_training.targets`: the perspective flip, and the targets of a
  finished game, the part of a TD-Gammon learner where the sign errors hide;
- :mod:`~backgammon_training.weights`: the network's four arrays, writable;
- :mod:`~backgammon_training.learner`: the hand-written backward pass and TD(lambda)
  with eligibility traces, checked by a finite-difference test;
- :mod:`~backgammon_training.selfplay`: greedy self-play at 0 plies on the engine, with
  seeded dice, one game depending on its weights and its index only;
- :mod:`~backgammon_training.settings`: lambda, the learning rate and its schedule, the
  network's size, the seed;
- :mod:`~backgammon_training.evaluation`: the network against PubEval in the arena, the
  points of the learning curve;
- :mod:`~backgammon_training.campaign`: a run in its folder, in rounds of games that may
  be played by worker processes, with checkpoints that resume exactly and a curve;
- :mod:`~backgammon_training.cli`: the ``backgammon-train`` command.

Every public name of the modules, but the command's ``main``, is importable from here.

>>> settings = TrainingSettings(seed=1, hidden_units=3)
>>> weights = Weights.random(settings.seed, hidden_units=3, scale=0.1)
>>> learner = TDLearner(weights, trace_decay=settings.trace_decay)
>>> game = play_game(weights.network(), game_dice(settings.seed, 0))
>>> learner.learn_game(game, rate=settings.learning_rate(0))
"""

from importlib.metadata import version

from backgammon_training.campaign import (
    CURVE_FILE,
    CURVE_HEADER,
    GameJob,
    RunOptions,
    RunReport,
    TrainingRun,
    check_options,
    has_checkpoint,
    ignore_interrupt,
    play_job,
)
from backgammon_training.errors import (
    InvalidResultError,
    RunFolderError,
    TrainingError,
    TrainingSettingsError,
    UnfinishedGameError,
)
from backgammon_training.evaluation import evaluate_against_pubeval
from backgammon_training.learner import TDLearner, Traces
from backgammon_training.selfplay import (
    MOST_PLIES,
    Trajectory,
    game_dice,
    play_game,
)
from backgammon_training.settings import (
    ALGORITHM,
    PLANNED_GAMES,
    RATE_END,
    RATE_START,
    TRACE_DECAY,
    TrainingSettings,
)
from backgammon_training.targets import flip_outputs, flip_rows, result_vector
from backgammon_training.weights import Weights

__version__ = version("backgammon-training")

__all__ = [
    "ALGORITHM",
    "CURVE_FILE",
    "CURVE_HEADER",
    "MOST_PLIES",
    "PLANNED_GAMES",
    "RATE_END",
    "RATE_START",
    "TRACE_DECAY",
    "GameJob",
    "InvalidResultError",
    "RunFolderError",
    "RunOptions",
    "RunReport",
    "TDLearner",
    "Traces",
    "TrainingError",
    "TrainingRun",
    "TrainingSettings",
    "TrainingSettingsError",
    "Trajectory",
    "UnfinishedGameError",
    "Weights",
    "check_options",
    "evaluate_against_pubeval",
    "flip_outputs",
    "flip_rows",
    "game_dice",
    "has_checkpoint",
    "ignore_interrupt",
    "play_game",
    "play_job",
    "result_vector",
]
