"""The dice: the two faces of a roll."""

from dataclasses import dataclass
from typing import Final, Literal

from backgammon_engine.errors import InvalidDiceError

__all__ = ["DIE_FACES", "Dice", "DieFace"]

type DieFace = Literal[1, 2, 3, 4, 5, 6]
"""The face a die shows."""

DIE_FACES: Final[tuple[DieFace, ...]] = (1, 2, 3, 4, 5, 6)
"""Every face of a die, from 1 to 6."""


@dataclass(frozen=True, slots=True)
class Dice:
    """The two dice of a roll, in the order they were rolled.

    The order is kept as rolled, so ``Dice(3, 5)`` and ``Dice(5, 3)`` are different
    values. A double is played four times; that rule belongs to move generation, and
    :attr:`is_double` only tells whether the roll is one.

    :param first: The first die.
    :param second: The second die.
    :raises InvalidDiceError: If a die shows something other than 1 to 6.

    >>> Dice(6, 1).is_double
    False
    >>> Dice(4, 4).is_double
    True
    """

    first: DieFace
    second: DieFace

    def __post_init__(self) -> None:
        """Refuse a die that does not show 1 to 6."""
        for die in (self.first, self.second):
            if die not in DIE_FACES:
                msg = f"a die shows 1 to 6, not {die!r}"
                raise InvalidDiceError(msg)

    @property
    def is_double(self) -> bool:
        """Whether both dice show the same face."""
        return self.first == self.second
