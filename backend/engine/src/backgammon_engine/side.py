"""The two sides of a backgammon game."""

from enum import Enum

__all__ = ["Side"]


class Side(Enum):
    """One of the two players.

    ``WHITE`` and ``BLACK`` are labels, not colours: the theme decides what the
    checkers look like. Each side numbers the points from its own point of view, as
    :mod:`backgammon_engine.points` explains.

    >>> Side.WHITE.opponent
    <Side.BLACK: 'black'>
    >>> Side("black") is Side.BLACK
    True
    """

    WHITE = "white"
    BLACK = "black"

    @property
    def opponent(self) -> "Side":
        """The other side."""
        return Side.BLACK if self is Side.WHITE else Side.WHITE
