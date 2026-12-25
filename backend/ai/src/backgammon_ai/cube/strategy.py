"""The ``CubeStrategy`` port: whether to double, and whether to take.

A strategy answers the two questions of the doubling cube from numbers (spec BG-58,
Q002): the cube's :class:`~backgammon_ai.cube.situation.CubeSituation` and the
position's :class:`~backgammon_ai.cube.chances.Chances`. It knows no network and no
match: a policy that has a network to ask for the chances and a match to build the
situation from (:class:`~backgammon_ai.search.cube_play.CubePlayer`) delegates its
cube decisions to one, so that a new strategy replaces another without touching the
network or the search.

Like a policy, a strategy keeps no state between questions, so a pickled copy answers
as the original (ADR-012).
"""

from typing import Protocol

from backgammon_ai.cube.chances import Chances
from backgammon_ai.cube.situation import CubeSituation

__all__ = ["CubeStrategy"]


class CubeStrategy(Protocol):
    """Decides the doubling cube from the cube's situation and the position's chances.

    Implementations may subclass the protocol explicitly, so that the type checker
    checks each method where the class is defined, or simply provide the methods.
    """

    __slots__ = ()

    def should_double(self, situation: CubeSituation, chances: Chances) -> bool:
        """Tell whether the side on roll doubles, before rolling.

        :param situation: The cube and the score for the side on roll; the cube is
            centred or the side's own.
        :param chances: The side on roll's chances in the position, before its roll.
        :return: ``True`` to double, ``False`` to roll. Never ``True`` for a double the
            rules forbid.
        """
        ...

    def should_take(self, situation: CubeSituation, chances: Chances) -> bool:
        """Tell whether the side doubled takes.

        :param situation: The cube and the score for the side doubled; the cube shows
            its value before the double.
        :param chances: The side doubled's own chances in the position, before the
            doubler's roll.
        :return: ``True`` to take, ``False`` to drop.
        """
        ...
