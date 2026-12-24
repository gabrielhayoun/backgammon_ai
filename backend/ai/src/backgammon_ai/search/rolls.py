"""The 21 distinct rolls of two dice, and the weight of each.

Two dice give 36 ordered rolls, but the order of the dice does not change the plays:
3-5 and 5-3 are the same roll. The search therefore looks at 21 rolls: the 6
doubles, each one of the 36 ordered rolls, and the 15 other rolls, each two of
them. A roll's weight is its share of the 36, and the weights add up to one.

The rolls come in a fixed order, from 1-1 to 6-6, so a search sums them in the same
order in every process and gets the same values to the last bit.

>>> len(ROLLS), sum(roll.ways for roll in ROLLS)
(21, 36)
>>> ROLLS[0], ROLLS[1].weight == 2 / 36
(Roll(dice=Dice(first=1, second=1), ways=1), True)
"""

from typing import Final, NamedTuple

from backgammon_engine import DIE_FACES, Dice

__all__ = ["ORDERED_ROLLS", "ROLLS", "Roll"]

ORDERED_ROLLS: Final = 36
"""The rolls of two dice, each order of a non-double counted apart: 6 times 6."""


class Roll(NamedTuple):
    """One of the 21 distinct rolls, with how many of the 36 ordered rolls give it.

    :param dice: The roll.
    :param ways: 1 for a double, 2 for any other roll.

    >>> Roll(Dice(5, 2), ways=2).weight == 2 / 36
    True
    """

    dice: Dice
    ways: int

    @property
    def weight(self) -> float:
        """The roll's chance: its share of the 36 ordered rolls."""
        return self.ways / ORDERED_ROLLS


ROLLS: Final = tuple(
    Roll(Dice(low, high), ways=1 if low == high else 2)
    for low in DIE_FACES
    for high in DIE_FACES
    if low <= high
)
"""The 21 distinct rolls, from 1-1, 1-2, ..., 1-6, 2-2, ... to 6-6; their ways add up
to 36, so their weights add up to one."""
