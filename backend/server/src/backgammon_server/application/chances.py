"""The values of position analysis: a position to value, and the chances it has.

The network's answer for a position (spec BG-64, F001) is cubeless and for a single
game: each side's chance of winning, of winning a gammon or a backgammon, and of
winning a backgammon, and the equity those chances give, from -3 to +3. It is written
for both sides, so a reader takes the side it shows without flipping anything.
"""

from dataclasses import dataclass
from typing import Self

from backgammon_engine import Board, Side, WinLevel

__all__ = ["AnalysisPosition", "PositionAnalysis", "SideChances"]


@dataclass(frozen=True, slots=True, kw_only=True)
class AnalysisPosition:
    """A position to value: the board, and the side that is about to roll.

    The value is for the position before that side rolls: the dice a frame may show
    are not part of it. It is hashable, so a batch can hold each position once.

    :param board: The checkers of both sides.
    :param on_roll: The side about to roll.
    """

    board: Board
    on_roll: Side


@dataclass(frozen=True, slots=True, kw_only=True)
class SideChances:
    """One side's chances in a position, cubeless, for a single game.

    :param win: The chance that the side wins, by any margin.
    :param gammon: The chance that it wins a gammon or a backgammon.
    :param backgammon: The chance that it wins a backgammon.
    :param equity: The points a game it expects, from -3 to +3: a win counts 1, a
        gammon 2 and a backgammon 3, and a loss counts the same, negative.
    """

    win: float
    gammon: float
    backgammon: float
    equity: float


@dataclass(frozen=True, slots=True, kw_only=True)
class PositionAnalysis:
    """The chances of both sides in a position.

    The sides' wins add up to one, and the chance that one side loses a gammon or a
    backgammon is the other side's ``gammon``.

    :param white: White's chances.
    :param black: Black's chances.
    """

    white: SideChances
    black: SideChances

    def of(self, side: Side) -> SideChances:
        """Return the chances of ``side``.

        :param side: The side to read.
        """
        return self.white if side is Side.WHITE else self.black

    @classmethod
    def decided(cls, winner: Side, level: WinLevel) -> Self:
        """Return the exact result of a game that ``winner`` won by ``level``.

        The result is cubeless: a gammon counts 2 whatever the cube says.

        :param winner: The side that won.
        :param level: How much it won by.
        """
        won = SideChances(
            win=1.0,
            gammon=0.0 if level is WinLevel.SINGLE else 1.0,
            backgammon=1.0 if level is WinLevel.BACKGAMMON else 0.0,
            equity=float(level.multiplier),
        )
        lost = SideChances(
            win=0.0, gammon=0.0, backgammon=0.0, equity=-float(level.multiplier)
        )
        if winner is Side.WHITE:
            return cls(white=won, black=lost)
        return cls(white=lost, black=won)
