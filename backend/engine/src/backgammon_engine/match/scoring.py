"""Scoring: how much a game is won by, and the points it is worth.

A game is won when a side bears off its last checker, when a double is dropped, or
when a resignation is accepted. It is worth the cube's value times its level's
multiplier: 1 for a single game, 2 for a gammon (the loser has borne off no checker)
and 3 for a backgammon (the loser has also left a checker on the bar or in the
winner's home board). Under the Jacoby rule, in a money game, gammons and backgammons
count as single games while the cube is centred.
"""

from typing import Final

from backgammon_engine.board import Board
from backgammon_engine.cube import Cube
from backgammon_engine.points import BAR, OFF, POINTS, opposite
from backgammon_engine.side import Side
from backgammon_engine.state import MatchSettings, WinLevel

__all__ = ["game_points", "win_level"]

_HOME_POINTS: Final = 6
"""A side's home board is its points 1 to 6."""

_WINNERS_HOME: Final = tuple(opposite(point) for point in POINTS[:_HOME_POINTS])
"""The winner's home board, in the loser's numbering: the loser's points 24 to 19."""


def win_level(board: Board, winner: Side) -> WinLevel:
    """Return how much ``winner`` wins by, once it has borne off its last checker.

    Only the loser's checkers count: a single game if it has borne one off, a
    backgammon if it has borne none off and still has one on the bar or in the
    winner's home board, and a gammon otherwise.

    :param board: The final position.
    :param winner: The side that has borne off every checker.
    :return: The level of the win.

    White has borne everything off; Black's 18-point is White's 7, and Black's 22 is
    White's 3:

    >>> from backgammon_engine.points import counts_from
    >>> def black(placed: dict[int, int]) -> Board:
    ...     return Board(white=counts_from({0: 15}), black=counts_from(placed))
    >>> win_level(black({0: 1, 18: 14}), Side.WHITE)
    <WinLevel.SINGLE: 'single'>
    >>> win_level(black({18: 15}), Side.WHITE)
    <WinLevel.GAMMON: 'gammon'>
    >>> win_level(black({18: 14, 22: 1}), Side.WHITE)
    <WinLevel.BACKGAMMON: 'backgammon'>
    """
    loser = board.counts(winner.opponent)
    if loser[OFF] > 0:
        return WinLevel.SINGLE
    if loser[BAR] > 0 or any(loser[point] > 0 for point in _WINNERS_HOME):
        return WinLevel.BACKGAMMON
    return WinLevel.GAMMON


def game_points(settings: MatchSettings, cube: Cube, level: WinLevel) -> int:
    """Return the points a game won at ``level`` is worth.

    The cube's value times the level's multiplier; under the Jacoby rule (a money
    game that uses it), the cube's value alone while the cube is centred.

    :param settings: How the match is played.
    :param cube: The cube when the game ends; for a dropped double, before the
        double.
    :param level: How much the game is won by.
    :return: The winner's points.

    >>> match = MatchSettings(length=5, crawford=True, jacoby=False)
    >>> game_points(match, Cube(value=2, owner=Side.BLACK), WinLevel.GAMMON)
    4
    >>> money = MatchSettings(length=None, crawford=False, jacoby=True)
    >>> game_points(money, Cube(), WinLevel.GAMMON)  # the Jacoby rule
    1
    """
    if settings.jacoby and cube.is_centred:
        return cube.value
    return cube.value * level.multiplier
