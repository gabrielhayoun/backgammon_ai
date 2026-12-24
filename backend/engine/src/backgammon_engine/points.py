"""Point numbers: the 26 slots in which each side counts its checkers.

Each side numbers the board from its own point of view. Its home board is points 1
to 6, and it moves its checkers from its 24-point down toward its 1-point, then off.
A side's checkers are counted in 26 slots indexed by its own numbers:

- slot 0 (:data:`OFF`) holds the checkers it has borne off;
- slots 1 to 24 (:data:`POINTS`) are the points;
- slot 25 (:data:`BAR`) holds its checkers on the bar.

The two numberings run in opposite directions, so my point ``p`` is my opponent's
point ``25 - p`` (:func:`opposite`). The bar and the borne-off tray are not shared:
each side has its own.
"""

from collections.abc import Mapping
from typing import Final, NewType

from backgammon_engine.errors import InvalidPointError

__all__ = [
    "BAR",
    "OFF",
    "POINTS",
    "SLOTS",
    "Counts",
    "Point",
    "counts_from",
    "opposite",
]

Point = NewType("Point", int)
"""A slot number in one side's own numbering: 0 is off, 1 to 24 are the points and 25
is the bar."""

OFF: Final = Point(0)
"""The slot of a side's borne-off checkers."""

BAR: Final = Point(25)
"""The slot of a side's checkers on the bar."""

SLOTS: Final = 26
"""How many slots a side's counts have: off, the 24 points and the bar."""

POINTS: Final = tuple(Point(number) for number in range(1, 25))
"""The 24 points, from 1 to 24."""

type Counts = tuple[int, ...]
"""One side's checker counts: 26 numbers indexed by that side's own slot numbers."""


def opposite(point: Point) -> Point:
    """Return the number the opponent gives to the same point.

    The two sides number the board in opposite directions, so my point ``p`` is my
    opponent's point ``25 - p``.

    :param point: A point from 1 to 24, in one side's numbering.
    :return: The same point in the other side's numbering.
    :raises InvalidPointError: If ``point`` is not one of the 24 points. The bar and
        the borne-off tray have no opposite, because each side has its own.

    >>> opposite(Point(6))
    19
    >>> opposite(opposite(Point(13)))
    13
    """
    if point not in POINTS:
        msg = f"only points 1 to 24 have an opposite number, not {point}"
        raise InvalidPointError(msg)
    return Point(25 - point)


def counts_from(placements: Mapping[int, int]) -> Counts:
    """Return a side's 26 counts, with checkers only in the listed slots.

    This is a convenient way to write a position by hand. The counts themselves are
    checked by :class:`~backgammon_engine.board.Board` and
    :class:`~backgammon_engine.variants.Variant`, not here.

    :param placements: The number of checkers in each occupied slot, in the side's
        own numbering.
    :return: The side's counts; unlisted slots hold no checker.
    :raises InvalidPointError: If a slot is outside 0 (off) to 25 (the bar).

    >>> start = counts_from({24: 2, 13: 5, 8: 3, 6: 5})
    >>> start[24], start[13], start[8], start[6], sum(start)
    (2, 5, 3, 5, 15)
    """
    outside = sorted(slot for slot in placements if not OFF <= slot <= BAR)
    if outside:
        msg = f"slots run from 0 (off) to 25 (the bar); these are outside: {outside}"
        raise InvalidPointError(msg)
    return tuple(placements.get(slot, 0) for slot in range(SLOTS))
