"""``PubEvalEvaluator``: BG-33's PubEval behind the search's evaluator contract.

PubEval scores the position after a play, for the side that has just played, with
Tesauro's race or contact weights (:mod:`~backgammon_ai.policies.pubeval`). Its
scores rank the plays of one roll, which is what it was fitted to do, but they say
little about who wins: on 126,246 positions of 2,000 PubEval self-play games, a
logistic fit of the result on the score has a log loss of 0.680 in contact, against
0.693 for a coin, and in races the score even falls as the chances of winning rise
(spec BG-47, Q003). A 1-ply search on it lost 1.4 points per game to PubEval itself.

So the adapter keeps PubEval's choices and nothing more: the value of a position for
its side on roll is ``tanh((CENTRE - score) / (2 * SCALE))``, a decreasing function of
the score of the side that has just played, with the contact fit's constants. At 0
plies the search on it plays as :class:`~backgammon_ai.policies.PubEvalPolicy`,
except where a play breaks contact: the policy scores every play with the weights of
the position before the roll, the adapter each position with its own. It serves the
contract's tests and BG-48's benchmarks; no search bot is built on it.
"""

import math
from collections.abc import Sequence
from typing import Final, override

from backgammon_ai.policies.pubeval import PubEvalPosition, is_race, pubeval_score
from backgammon_ai.search.evaluator import Evaluator, Position
from backgammon_engine import BAR, OFF, POINTS

__all__ = ["CENTRE", "SCALE", "PubEvalEvaluator", "pubeval_array"]

CENTRE: Final = 12.1
"""The PubEval score at which the side that has just played wins half its games, in
contact positions of PubEval's self-play games."""

SCALE: Final = 18.7
"""The score's scale in the same fit: a score this much above :data:`CENTRE` raises
the chance of winning from one half to about 0.73."""

_FACING: Final = 25
"""A point's two numbers add up to 25: the side's point ``p`` is the opponent's
``25 - p``."""


def pubeval_array(position: Position) -> PubEvalPosition:
    """Return the reference's ``pos[]`` for the side that has just played.

    It is :func:`~backgammon_ai.policies.pubeval.pubeval_position` on counts: the
    side that has just played, ``position.opponent``, is the reference's side to
    play.

    :param position: A position, the opponent of the side that has just played on
        roll.
    :return: The 28 slots of ``pos[]``.

    >>> from backgammon_engine import STANDARD
    >>> start = pubeval_array(Position(STANDARD.start_layout, STANDARD.start_layout))
    >>> start[24], start[1], start[25], start[26]
    (2, -2, 0, 0)
    """
    mine = position.opponent
    theirs = position.on_roll
    return (
        -theirs[BAR],
        *(mine[point] - theirs[_FACING - point] for point in POINTS),
        mine[BAR],
        mine[OFF],
        -theirs[OFF],
    )


class PubEvalEvaluator(Evaluator):
    """Values positions for their side on roll by PubEval's score, transformed.

    Each value is between -1 and +1 and falls as the score of the side that has
    just played rises. It has no settings and keeps no state.

    >>> from backgammon_engine import STANDARD
    >>> start = Position(STANDARD.start_layout, STANDARD.start_layout)
    >>> round(PubEvalEvaluator().evaluate([start])[0], 2)
    0.14
    """

    __slots__ = ()

    @override
    def evaluate(self, positions: Sequence[Position]) -> list[float]:
        """Return each position's value for its side on roll, in order."""
        values = []
        for position in positions:
            array = pubeval_array(position)
            score = pubeval_score(array, race=is_race(array))
            values.append(math.tanh((CENTRE - score) / (2 * SCALE)))
        return values
