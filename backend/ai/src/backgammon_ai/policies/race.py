"""Race measures: whether the sides are in contact, and how far each is from home.

A race is what is left of a game once the two sides have passed each other: no
checker can be hit or blocked any more, and the game goes to the side that bears off
first. These measures read one side's counts (:data:`~backgammon_engine.points.Counts`,
in that side's own numbering), the engine's own representation, so they serve whole
boards and the positions a policy works out after each play alike. The heuristic
bot's race terms and the baseline cube rule both use them.

The Keith count (Tom Keith, 2004) is a pip count adjusted for a home board that bears
off badly, the best-known way to judge a race at the table.
"""

from typing import Final

from backgammon_engine import BAR, OFF, POINTS, Counts

__all__ = ["in_contact", "keith_count", "wastage"]

_OPPOSITE_SUM: Final = 25
"""A point's two numbers add up to 25: my point ``p`` is my opponent's ``25 - p``."""

_SLOTS_DOWN: Final = (BAR, *reversed(POINTS))
"""Every slot of a checker still to bear off, from the bar down to the 1-point."""

_STACK_WASTAGE: Final = ((1, 1, 2), (2, 1, 1), (3, 3, 1))
"""The Keith count's stacks, as (point, checkers that waste nothing, pips for each
checker beyond them): 2 pips for each checker beyond the first on the 1-point, 1 for
each beyond the first on the 2-point, 1 for each beyond the third on the 3-point."""

_GAP_POINTS: Final = (4, 5, 6)
"""The Keith count adds 1 pip for each of these points that is empty."""


def in_contact(mine: Counts, theirs: Counts) -> bool:
    """Tell whether a checker of one side still has opposing checkers ahead of it.

    Each side's rearmost checker is counted in its own numbering (the bar is 25, a
    side with every checker borne off counts 0). Its slot ``s`` is the other side's
    ``25 - s``, so the sides are in contact while the two numbers add up to more than
    25: a hit or a block is still possible. It is the rule of
    :func:`~backgammon_ai.resignation.best_reachable_level`, on counts. The answer
    does not depend on the order of the arguments.

    :param mine: One side's counts, in its own numbering.
    :param theirs: The other side's counts, in its own numbering.
    :return: ``True`` while the sides are in contact, ``False`` in a race.

    >>> from backgammon_engine import STANDARD, counts_from
    >>> in_contact(STANDARD.start_layout, STANDARD.start_layout)
    True
    >>> home = counts_from({6: 5, 5: 5, 4: 5})
    >>> in_contact(home, home)
    False
    """
    return _rearmost(mine) + _rearmost(theirs) > _OPPOSITE_SUM


def wastage(counts: Counts) -> int:
    """Return the pips the Keith count adds for a home board that bears off badly.

    Checkers stacked deep waste pips when they bear off, and an empty high point
    wastes the numbers that would land there:

    - 2 pips for each checker beyond the first on the 1-point;
    - 1 pip for each checker beyond the first on the 2-point;
    - 1 pip for each checker beyond the third on the 3-point;
    - 1 pip for each of the 4-, 5- and 6-points that is empty.

    :param counts: One side's counts, in its own numbering.
    :return: The adjustment, in pips.

    >>> from backgammon_engine import counts_from
    >>> wastage(counts_from({6: 4, 5: 4, 4: 4, 1: 3}))  # two checkers too many
    4
    """
    stacked = sum(
        pips * max(0, counts[point] - free) for point, free, pips in _STACK_WASTAGE
    )
    gaps = sum(1 for point in _GAP_POINTS if counts[point] == 0)
    return stacked + gaps


def keith_count(counts: Counts) -> int:
    """Return a side's Keith count: its pip count plus its :func:`wastage`.

    A checker counts its point number in the side's own numbering, 25 on the bar, and
    nothing once borne off. The count is the side's own; the cube rule adds a seventh
    to the count of the side on roll (see
    :mod:`~backgammon_ai.policies.cube_baseline`).

    :param counts: One side's counts, in its own numbering.
    :return: The adjusted pip count.

    >>> from backgammon_engine import STANDARD
    >>> keith_count(STANDARD.start_layout)  # 167 pips, the 4- and 5-points empty
    169
    """
    pips = sum(slot * counts[slot] for slot in _SLOTS_DOWN)
    return pips + wastage(counts)


def _rearmost(counts: Counts) -> int:
    """Return the furthest slot from home that holds a checker; 0 if none does."""
    for slot in _SLOTS_DOWN:
        if counts[slot]:
            return slot
    return OFF
