"""``HeuristicEvaluator``: BG-32's evaluation, as the equity the search needs.

BG-32's evaluation (:func:`~backgammon_ai.policies.heuristic.features`) scores the
side that has just played, in pips: the race, the risk on its blots, its made
points, its prime, its back checkers, the bar and its borne-off checkers. It is
one-sided: of the opponent, about to roll, it sees only what the race and the bar
show. Negated for the opponent, it plays as the heuristic bot at 0 plies, but a
1-ply search on it lost 0.3 points per game to that bot (spec BG-47, Q002): after
the opponent's reply, the side to move is the searcher, whose own points and prime
the one-sided score of the opponent does not see.

So the evaluator works in two steps.

1. **The two-sided score** (:func:`position_score`), in pips, for the side that has
   just played: its whole evaluation, minus the opponent's own terms, those that
   describe only the opponent's checkers (its made points, its prime, its back
   checkers, its borne-off checkers and, in a race, its bear-in). The race and the
   bar already count both sides; the blots count for the side that has just played
   only, since its opponent rolls next.
2. **The calibration**: the chance that the side that has just played wins, fitted
   on 194,331 positions of 4,000 self-play games of the evaluator's own 0-ply bot,
   is ``logistic((score - ROLL_VALUE) / SCALE)``, with ``logistic(x)`` the
   function ``1 / (1 + exp(-x))``. The cubeless equity of the side on roll, which
   knows nothing of gammons, follows: ``1 - 2 * logistic(...)``, computed as
   ``tanh((ROLL_VALUE - score) / (2 * SCALE))``.

The equity is a decreasing function of the score, so at 0 plies the search on this
evaluator plays the play with the best two-sided score.
"""

import math
from collections.abc import Sequence
from typing import Final, override

from backgammon_ai.policies.heuristic import Features, features_from_counts
from backgammon_ai.search.evaluator import Evaluator, Position

__all__ = ["ROLL_VALUE", "SCALE", "HeuristicEvaluator", "position_score"]

SCALE: Final = 22.9
"""Pips: the score's scale in the calibration. A lead of this many pips over
:data:`ROLL_VALUE` raises the chance of winning from one half to about 0.73.
Fitted by logistic regression on 194,331 positions of 4,000 self-play games of the
0-ply bot, with a log loss of 0.490 (0.693 for a coin)."""

ROLL_VALUE: Final = 4.3
"""Pips: the score at which the side that has just played wins half its games. Its
opponent is on roll, which is worth about half an average roll (49/12 pips), as at
the start, where both sides' scores are level."""


def position_score(position: Position) -> float:
    """Return the two-sided score of the side that has just played, in pips.

    It is the total of the side's
    :class:`~backgammon_ai.policies.heuristic.Features`, minus the opponent's own
    terms: its made points, its prime, its back checkers, its borne-off checkers and
    its bear-in.

    :param position: A position, the opponent of the side that has just played on
        roll.
    :return: The score, in pips: the higher, the better for the side that has just
        played.

    >>> from backgammon_engine import STANDARD
    >>> position_score(Position(STANDARD.start_layout, STANDARD.start_layout))
    0.0
    """
    mover = features_from_counts(position.opponent, position.on_roll)
    other = features_from_counts(position.on_roll, position.opponent)
    return mover.total - _own_terms(other)


def _own_terms(terms: Features) -> float:
    """Return the terms of an evaluation that describe only its side's checkers."""
    return terms.points + terms.prime + terms.back + terms.borne_off + terms.bear_in


class HeuristicEvaluator(Evaluator):
    """Values positions for their side on roll from BG-32's evaluation.

    Each value is the calibrated cubeless equity of the side on roll, between -1
    and +1. It has no settings and keeps no state, so a pickled copy values every
    position exactly as the original.

    >>> from backgammon_engine import STANDARD
    >>> start = Position(STANDARD.start_layout, STANDARD.start_layout)
    >>> round(HeuristicEvaluator().evaluate([start])[0], 3)  # on roll: a favourite
    0.094
    """

    __slots__ = ()

    @override
    def evaluate(self, positions: Sequence[Position]) -> list[float]:
        """Return the side on roll's equity in each position, in order."""
        return [
            math.tanh((ROLL_VALUE - position_score(position)) / (2 * SCALE))
            for position in positions
        ]
