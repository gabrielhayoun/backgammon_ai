"""The evaluator contract: a value for each position, for its side on roll.

The search (:mod:`backgammon_ai.search.expectiminimax`) looks past a play at what the
opponent can roll and reply, and compares what it finds there with an
:class:`Evaluator`'s values. It averages values of different positions, reached
after different rolls, and of both sides, so every evaluator speaks one scale and
one perspective (spec BG-47, Q001):

- **The scale is the cubeless equity**: the points per game the side expects in a
  single money game without the cube, the arena's game, from -3 (it loses a
  backgammon) to +3 (it wins one). An evaluator that knows nothing of gammons stays
  between -1 and +1. Equity is linear in the chances of each result, so averaging
  it over the rolls gives the equity of the position before the roll: the average
  the search needs.
- **The perspective is the side on roll's.** The value of a position for the other
  side is its negation: what one side wins, the other loses.
- **Positions are games in progress.** The search scores a finished game itself,
  exactly: +1, +2 or +3 for the winner.

A :class:`Position` holds the two sides' counts, the side on roll first. It has no
colour, so the same value serves a position whichever side is White.
"""

from collections.abc import Sequence
from typing import NamedTuple, Protocol

from backgammon_engine import Counts

__all__ = ["Evaluator", "Position"]


class Position(NamedTuple):
    """A position, seen by the side on roll: its counts, then its opponent's.

    Each field is one side's 26 counts in that side's own numbering, as
    :meth:`~backgammon_engine.Board.counts` returns them: slot 0 holds the checkers
    borne off, 1 to 24 the points and 25 the bar. A position is a tuple, so it is
    immutable and hashable.

    :param on_roll: The counts of the side about to roll.
    :param opponent: The counts of the side that has just played.

    >>> from backgammon_engine import Side, starting_board
    >>> board = starting_board()
    >>> start = Position(board.counts(Side.WHITE), board.counts(Side.BLACK))
    >>> start.on_roll[24], start.opponent[6]
    (2, 5)
    """

    on_roll: Counts
    opponent: Counts


class Evaluator(Protocol):
    """Estimates positions: one value for each, for its side on roll.

    An evaluator is part of a policy's configuration, so, like a policy, it must be
    picklable and keep no state (ADR-012): its values depend only on its own
    settings and the positions.
    """

    __slots__ = ()

    def evaluate(self, positions: Sequence[Position]) -> Sequence[float]:
        """Return the value of each position for its side on roll, in order.

        Each value is the cubeless equity of the side on roll: the points per game
        it expects, from -3 to +3, and a finite number. The search never asks about
        a finished game.

        :param positions: Positions of games in progress, any number of them, none
            included.
        :return: As many values as positions, in the same order.
        """
        ...
