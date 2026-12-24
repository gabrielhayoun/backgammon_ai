"""Evaluators for the search's tests, importable by spawned worker processes.

A worker unpickles an evaluator by importing its class from its module, as it does a
policy (see :mod:`ai_test_policies`): the root ``pyproject.toml`` puts this folder on
pytest's ``pythonpath``. Each evaluator here is stateless and picklable, as the
``Evaluator`` contract requires, and simple enough that a test can work out by hand
what the search makes of it.
"""

import math
from collections.abc import Sequence
from typing import Final, override

from backgammon_ai.search.evaluator import Evaluator, Position
from backgammon_engine import BAR, POINTS, Counts

PIP_SCALE: Final = 40.0
"""Pips: :class:`PipEvaluator`'s equity is ``tanh`` of the pip lead over this."""


class ConstantEvaluator(Evaluator):
    """Values every position the same, so only finished games tell plays apart.

    :param value: The value of every position, for its side on roll.
    """

    __slots__ = ("value",)

    def __init__(self, value: float = 0.0) -> None:
        """Keep the value."""
        self.value = value

    @override
    def evaluate(self, positions: Sequence[Position]) -> list[float]:
        """Return :attr:`value` for every position."""
        return [self.value] * len(positions)


class PipEvaluator(Evaluator):
    """Values a position by the race alone: the pip lead of the side on roll.

    The value is ``tanh(lead / 40)``, between -1 and 1: a crude equity that ignores
    everything but the pip counts, enough for the search to have something to
    compare.
    """

    __slots__ = ()

    @override
    def evaluate(self, positions: Sequence[Position]) -> list[float]:
        """Return each position's pip lead for its side on roll, squashed."""
        return [
            math.tanh((pips(position.opponent) - pips(position.on_roll)) / PIP_SCALE)
            for position in positions
        ]


def pips(counts: Counts) -> int:
    """Return a side's pip count: each checker its point, 25 on the bar."""
    return sum(point * counts[point] for point in (*POINTS, BAR))
