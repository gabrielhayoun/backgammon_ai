"""The n-ply search: an evaluator contract, and expectiminimax over the rolls.

The search rung of the bot ladder looks past a play at what the opponent can roll
and reply (spec BG-47):

- :mod:`~backgammon_ai.search.evaluator` holds the contract: an :class:`Evaluator`
  values a batch of :class:`Position` values, each for its side on roll, as a
  cubeless equity;
- :mod:`~backgammon_ai.search.rolls` lists the 21 distinct rolls and their weights;
- :mod:`~backgammon_ai.search.expectiminimax` holds :class:`Expectiminimax`, which
  values plays and positions to any depth, with a top-k filter, and scores finished
  games exactly;
- :mod:`~backgammon_ai.search.fast` holds :class:`FastExpectiminimax`, which gives
  the same values sooner, with batches of a chance node, a transposition table
  (:mod:`~backgammon_ai.search.table`) and iterative deepening within a time budget
  (spec BG-48);
- :mod:`~backgammon_ai.search.policy` holds :class:`SearchPolicy`, the bot, which
  searches with the fast search;
- :mod:`~backgammon_ai.search.cube_play` holds :class:`CubePlayer`, which a bot is
  given to decide the doubling cube with a cube strategy (spec BG-58).

The search knows evaluators only through their contract: the concrete ones live in
:mod:`backgammon_ai.evaluators`, and an import contract keeps it that way. Every
public name of the modules is importable from here.

>>> from backgammon_ai.evaluators import HeuristicEvaluator
>>> from backgammon_engine import STANDARD
>>> start = Position(STANDARD.start_layout, STANDARD.start_layout)
>>> search = Expectiminimax(HeuristicEvaluator())
>>> 0 < search.position_value(start, plies=0) < 0.2
True
"""

from backgammon_ai.search.cube_play import ChanceEvaluator, CubePlayer, situation_of
from backgammon_ai.search.evaluator import Evaluator, Position
from backgammon_ai.search.expectiminimax import (
    DEFAULT_TOP_K,
    Expectiminimax,
    check_settings,
    child,
    points_won,
)
from backgammon_ai.search.fast import (
    MAX_PLIES,
    Clock,
    Deepening,
    FastExpectiminimax,
    check_budget,
    check_depth,
)
from backgammon_ai.search.policy import DEFAULT_PLIES, SearchPolicy
from backgammon_ai.search.rolls import ORDERED_ROLLS, ROLLS, Roll
from backgammon_ai.search.table import (
    DEFAULT_TABLE_SIZE,
    TranspositionTable,
    table_key,
)

__all__ = [
    "DEFAULT_PLIES",
    "DEFAULT_TABLE_SIZE",
    "DEFAULT_TOP_K",
    "MAX_PLIES",
    "ORDERED_ROLLS",
    "ROLLS",
    "ChanceEvaluator",
    "Clock",
    "CubePlayer",
    "Deepening",
    "Evaluator",
    "Expectiminimax",
    "FastExpectiminimax",
    "Position",
    "Roll",
    "SearchPolicy",
    "TranspositionTable",
    "check_budget",
    "check_depth",
    "check_settings",
    "child",
    "points_won",
    "situation_of",
    "table_key",
]
