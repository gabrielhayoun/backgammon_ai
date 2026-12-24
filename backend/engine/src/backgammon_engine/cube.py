"""The doubling cube."""

from dataclasses import dataclass
from typing import Final

from backgammon_engine.errors import InvalidCubeError
from backgammon_engine.side import Side

__all__ = ["DEFAULT_MAX_CUBE", "Cube", "is_valid_cube_value"]

DEFAULT_MAX_CUBE: Final = 64
"""The highest value the cube may reach unless a match says otherwise.

64 is the highest face of a physical doubling cube (PRD OQ-13, spec BG-12 Q007). In
a match, a cube worth the match's length already decides it with any win, so 64
limits nothing in matches up to 64 points; in money sessions it caps the stake.
"""


def is_valid_cube_value(value: int) -> bool:
    """Tell whether the doubling cube can show ``value``: a power of two, from 1.

    :param value: The number to check.
    :return: ``True`` for 1, 2, 4, 8 and so on.

    >>> [number for number in range(1, 20) if is_valid_cube_value(number)]
    [1, 2, 4, 8, 16]
    """
    return value >= 1 and value.bit_count() == 1


@dataclass(frozen=True, slots=True, kw_only=True)
class Cube:
    """The doubling cube: the value it shows and the side that owns it.

    A game starts with the cube centred at 1. A side that accepts a double takes the
    cube at twice the value and owns it; only the owner may double next. The highest
    value a match allows is one of its settings, so it is checked by
    :class:`~backgammon_engine.state.MatchState`, not here.

    :param value: The value shown: 1, 2, 4, 8 and so on.
    :param owner: The side that owns the cube, or ``None`` while it is centred.
    :raises InvalidCubeError: If ``value`` is not a power of two of at least 1.

    >>> Cube()
    Cube(value=1, owner=None)
    >>> Cube(value=2, owner=Side.BLACK).is_centred
    False
    """

    value: int = 1
    owner: Side | None = None

    def __post_init__(self) -> None:
        """Refuse a value that is not a power of two."""
        if not is_valid_cube_value(self.value):
            msg = f"the cube shows a power of two (1, 2, 4, 8...), not {self.value}"
            raise InvalidCubeError(msg)

    @property
    def is_centred(self) -> bool:
        """Whether nobody owns the cube yet."""
        return self.owner is None
