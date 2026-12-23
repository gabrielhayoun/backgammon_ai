"""The board: where every checker of both sides is.

The board follows GNU Backgammon's layout: one tuple of 26 counts per side, each
indexed by that side's own pip numbers (slot 0 is borne off, 1 to 24 are the points
and 25 is the bar; see :mod:`backgammon_engine.points`). White's point ``p`` is
Black's point ``25 - p``.

Because each side's counts are already in its own numbering, code that works
something out for one side reads ``board.counts(side)`` and
``board.counts(side.opponent)``, and never has to renumber a whole board.
"""

from dataclasses import dataclass, replace

from backgammon_engine.errors import (
    CheckerCountError,
    InvalidBoardError,
    NegativeCountError,
    SharedPointError,
)
from backgammon_engine.points import BAR, POINTS, SLOTS, Counts, opposite
from backgammon_engine.side import Side
from backgammon_engine.variants import STANDARD, Variant

__all__ = ["Board", "flip", "pip_count", "starting_board"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Board:
    """Both sides' checkers, each side counted in its own pip numbers.

    Building a board checks, side by side (White, then Black), that each side has 26
    slots, no negative count, and exactly the variant's number of checkers, counting
    the bar and the borne-off checkers. It then checks that no point holds checkers
    of both sides. The first broken rule is reported, in that order.

    :param white: White's 26 counts, in White's numbering.
    :param black: Black's 26 counts, in Black's numbering.
    :param variant: The variant the position belongs to; it sets how many checkers
        each side has.
    :raises InvalidBoardError: If a side does not have exactly 26 slots.
    :raises NegativeCountError: If a slot holds a negative number of checkers.
    :raises CheckerCountError: If a side does not have the variant's checkers.
    :raises SharedPointError: If a point holds checkers of both sides.

    >>> board = starting_board()
    >>> board.counts(Side.WHITE)[24], board.counts(Side.BLACK)[13]
    (2, 5)
    """

    white: Counts
    black: Counts
    variant: Variant = STANDARD

    def __post_init__(self) -> None:
        """Refuse counts that no game can reach."""
        for side in Side:
            counts = self.counts(side)
            name = side.name.title()
            if len(counts) != SLOTS:
                msg = (
                    f"{name} has {len(counts)} slots; a side has {SLOTS}: off, the "
                    "24 points and the bar"
                )
                raise InvalidBoardError(msg)
            for slot, count in enumerate(counts):
                if count < 0:
                    msg = (
                        f"{name} has {count} checkers in slot {slot}; a count cannot "
                        "be negative"
                    )
                    raise NegativeCountError(msg)
            total = sum(counts)
            if total != self.variant.checkers_per_side:
                msg = (
                    f"{name} has {total} checkers, but the {self.variant.name} variant "
                    f"needs {self.variant.checkers_per_side} per side, counting the "
                    "bar and the borne-off checkers"
                )
                raise CheckerCountError(msg)
        for point in POINTS:
            if self.white[point] > 0 and self.black[opposite(point)] > 0:
                msg = (
                    f"White's point {point} is Black's point {opposite(point)}, and "
                    "both sides have checkers there"
                )
                raise SharedPointError(msg)

    def counts(self, side: Side) -> Counts:
        """Return one side's 26 counts, indexed by that side's own pip numbers.

        :param side: The side to read.
        :return: ``white`` or ``black``.
        """
        return self.white if side is Side.WHITE else self.black


def starting_board(variant: Variant = STANDARD) -> Board:
    """Return the position a game of ``variant`` starts from.

    Both sides get the variant's start layout, each in its own numbering.

    :param variant: The variant to start; standard backgammon by default.
    :return: The starting position.

    >>> board = starting_board()
    >>> board.counts(Side.WHITE) == board.counts(Side.BLACK) == STANDARD.start_layout
    True
    """
    return Board(
        white=variant.start_layout, black=variant.start_layout, variant=variant
    )


def flip(board: Board) -> Board:
    """Return the board with the two sides swapped.

    White gets Black's counts and Black gets White's, each still in its own pip
    numbers. The result is the board as the other player sees it: anything worked
    out for Black on ``board`` can be worked out for White on ``flip(board)``, which
    is what the mirror-symmetry properties rely on. Flipping twice gives back an
    equal board, and the variant is kept.

    :param board: The board to flip.
    :return: A new board with the sides swapped.

    >>> board = starting_board()
    >>> flip(board) == board  # the start is symmetric
    True
    >>> flip(flip(board)) == board
    True
    """
    return replace(board, white=board.black, black=board.white)


def pip_count(board: Board, side: Side) -> int:
    """Return how many pips ``side`` must move to bear off all its checkers.

    Each checker counts its point number in the side's own numbering; a checker on
    the bar counts 25 and a borne-off checker counts nothing.

    :param board: The position.
    :param side: The side whose pips are counted.
    :return: The side's pip count, from 0 (every checker borne off) up.

    >>> pip_count(starting_board(), Side.WHITE)
    167
    """
    counts = board.counts(side)
    return sum(slot * counts[slot] for slot in (*POINTS, BAR))
