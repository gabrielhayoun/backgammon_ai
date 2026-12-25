"""The evaluators: existing evaluations adapted to the search's contract.

An evaluator values positions for their side on roll, as a cubeless equity
(:mod:`backgammon_ai.search.evaluator`). This package adapts the evaluations the
bot ladder already has:

- :class:`HeuristicEvaluator` turns BG-32's evaluation into a two-sided score and
  calibrates it into an equity; the search bots of the arena play on it;
- :class:`PubEvalEvaluator` keeps PubEval's choices, but its scores rank plays, not
  positions, so no search bot is built on it.

The TD network's evaluator, :class:`~backgammon_ai.td.TDEvaluator`, implements the
same contract in :mod:`backgammon_ai.td`, which imports numpy: this package leaves it
out, so the arena's bots never load numpy. The search itself never imports this
package: it receives an evaluator.

>>> from backgammon_ai.search import Position
>>> from backgammon_engine import STANDARD
>>> start = Position(STANDARD.start_layout, STANDARD.start_layout)
>>> [round(value, 2) for value in HeuristicEvaluator().evaluate([start, start])]
[0.09, 0.09]
"""

from backgammon_ai.evaluators.heuristic import HeuristicEvaluator, position_score
from backgammon_ai.evaluators.pubeval import PubEvalEvaluator, pubeval_array

__all__ = ["HeuristicEvaluator", "PubEvalEvaluator", "position_score", "pubeval_array"]
