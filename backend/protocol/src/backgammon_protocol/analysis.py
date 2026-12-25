"""The network's analysis of a position, as the wire carries it (spec BG-64, F005).

A replay frame (and, with BG-66, a comment) may carry the chances that the TD network
gives each side in the position it shows: a :class:`PositionAnalysis` of two
:class:`SideChances`. The chances are for a single game, without the cube, and the
network's own: they are not an equity with the cube and not a solved position.

Both sides are written, so a client reads the side it shows without flipping anything:
``black.win`` is ``1 - white.win``, and the chance that one side loses a gammon is the
other side's ``gammon``.
"""

from typing import Annotated

from pydantic import Field

from backgammon_protocol.base import WireModel

__all__ = ["PositionAnalysis", "SideChances"]

type Chance = Annotated[float, Field(ge=0.0, le=1.0)]
"""A chance: a number from 0 to 1."""

type Equity = Annotated[float, Field(ge=-3.0, le=3.0)]
"""Points a game: from -3, a backgammon lost, to +3, a backgammon won."""


class SideChances(WireModel):
    """One side's chances in a position, cubeless, for a single game."""

    win: Chance
    """The chance that the side wins the game, by any margin."""

    gammon: Chance
    """The chance that it wins a gammon or a backgammon; at most ``win``."""

    backgammon: Chance
    """The chance that it wins a backgammon; at most ``gammon``."""

    equity: Equity
    """The points a game the side expects without the cube: a win counts 1, a gammon
    2 and a backgammon 3, and a loss counts the same, negative."""


class PositionAnalysis(WireModel):
    """The network's chances for both sides in the position of a frame."""

    white: SideChances
    """White's chances."""

    black: SideChances
    """Black's chances."""
