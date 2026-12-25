"""The standard strategy: Janowski for money games, the match table for matches.

:class:`StandardStrategy` is the strategy the TD bots play (spec BG-58, Q006): it asks
:class:`~backgammon_ai.cube.janowski.JanowskiStrategy` about a money game and
:class:`~backgammon_ai.cube.match.MatchStrategy` about a match, so that a policy needs
to know only one :class:`~backgammon_ai.cube.strategy.CubeStrategy`.
"""

from typing import Final, override

from backgammon_ai.cube.chances import Chances
from backgammon_ai.cube.janowski import JanowskiStrategy
from backgammon_ai.cube.match import MatchStrategy
from backgammon_ai.cube.situation import CubeSituation
from backgammon_ai.cube.strategy import CubeStrategy

__all__ = ["STANDARD_STRATEGY", "StandardStrategy"]


class StandardStrategy(CubeStrategy):
    """Picks the strategy of the game: money games and matches have one each.

    It keeps only its two strategies, so a pickled copy answers as the original.

    :param money: The strategy of money games; Janowski's model by default.
    :param match: The strategy of matches; the match equity table by default.

    >>> from backgammon_ai.cube import Chances, CubeSituation
    >>> chances = Chances(0.75, 0.0, 0.0, 0.0, 0.0)
    >>> StandardStrategy().should_double(CubeSituation(), chances)
    True
    >>> StandardStrategy().should_double(CubeSituation(length=1), chances)
    False
    """

    __slots__ = ("match", "money")

    def __init__(
        self, money: CubeStrategy | None = None, match: CubeStrategy | None = None
    ) -> None:
        """Keep the two strategies, the defaults where none is given."""
        self.money = JanowskiStrategy() if money is None else money
        self.match = MatchStrategy() if match is None else match

    @override
    def should_double(self, situation: CubeSituation, chances: Chances) -> bool:
        """Ask the money strategy about a money game, the match strategy otherwise."""
        return self._of(situation).should_double(situation, chances)

    @override
    def should_take(self, situation: CubeSituation, chances: Chances) -> bool:
        """Ask the money strategy about a money game, the match strategy otherwise."""
        return self._of(situation).should_take(situation, chances)

    def _of(self, situation: CubeSituation) -> CubeStrategy:
        """Return the strategy of ``situation``'s game."""
        return self.money if situation.length is None else self.match


STANDARD_STRATEGY: Final = StandardStrategy()
"""The strategy of the TD bots: Janowski's model in money games, the Kazaross-XG2 table
in matches, both at a cube-life index of 0.68."""
