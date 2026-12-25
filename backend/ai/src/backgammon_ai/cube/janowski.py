"""Janowski's model of the doubling cube, for money games (spec BG-58, Q003).

Rick Janowski (1993) described the cubeful equity of a position as a mix of two
equities, weighted by a **cube-life index** ``x`` between 0 and 1:

.. code-block:: text

    E(p) = (1 - x) * dead(p) + x * live(p)

- the **dead-cube** equity is that of a game played out at today's stake, with nobody
  able to turn the cube: ``dead(p) = p W - (1 - p) L``, where ``p`` is the chance of
  winning and ``W`` and ``L`` are the average points of a win and of a loss in cube
  units, gammons and backgammons included
  (:attr:`~backgammon_ai.cube.chances.Chances.win_value` and ``lose_value``);
- the **live-cube** equity is that of a cube nobody ever loses a market on: the owner
  doubles at the last moment, when the other side is at its take point. With the cube
  owned it is the line from ``-L`` at ``p = 0`` to ``+1`` at the cash point
  ``(L + 1) / (W + L + 1/2)``, and above that point the owner cashes: ``+1``. With the
  cube centred it is the line from ``-1`` at ``(L - 1/2) / (W + L + 1/2)``, where the
  other side cashes, to ``+1`` at the cash point.

:class:`JanowskiStrategy` decides from these equities, in units of the cube's value
before the double:

- **take** when the taker's own equity, with the cube it would own at twice the
  value, is at least ``-1/2``: a drop costs one point, a take plays for two. Without
  gammons the take point is ``1 / (4 + x)``: 25% with a dead cube, 20% with a live
  one, and 21.4% at ``x = 0.68``; in general it is :func:`take_point`;
- **double** when what the double is worth, whether the other side takes or drops, is
  at least what keeping the cube is worth: ``min(1, -2 E_taker(1 - p)) >= E(p)``. A
  position too good to double, whose equity passes the 1 a drop would give, is played
  on for the gammon.

**Gammons.** The strategy reads the network's chances through
:meth:`~backgammon_ai.cube.chances.Chances.bounded`.

**The Jacoby rule.** Gammons count only once the cube has been turned, so a centred
cube's equity is that of a game without them (``W = L = 1``), while the position
after a double, whose taker owns the cube, counts them.

**The maximum.** A double to the highest value leaves the taker no redouble, so the
taker's cube is dead (``x = 0``).

The cube-life index is Janowski's 0.68 (:data:`DEFAULT_CUBE_LIFE`): one number for
every position, races and primes alike, since the chances do not say which a position
is.
"""

from typing import Final, override

from backgammon_ai.cube.chances import Chances
from backgammon_ai.cube.situation import CubeSituation
from backgammon_ai.cube.strategy import CubeStrategy
from backgammon_ai.errors import InvalidConfigurationError, InvalidRequestError

__all__ = ["DEFAULT_CUBE_LIFE", "JanowskiStrategy", "check_cube_life", "take_point"]

DEFAULT_CUBE_LIFE: Final = 0.68
"""Janowski's cube-life index for typical positions: 0.68. With it the take point is
21.4%, the first double point about 69% and the redouble point about 72%, the usual
figures of money play (spec BG-58, Q003)."""

_HALF: Final = 0.5
"""What a drop costs the taker, in units of the cube after the take."""


def check_cube_life(cube_life: float) -> None:
    """Raise unless ``cube_life`` is a number from 0 to 1, as a cube-life index is.

    :param cube_life: The index to check.
    :raises InvalidConfigurationError: If it is not.
    """
    if not 0.0 <= cube_life <= 1.0:
        msg = f"the cube-life index lies between 0 and 1, not {cube_life}"
        raise InvalidConfigurationError(msg)


def take_point(win_value: float, lose_value: float, cube_life: float) -> float:
    """Return the chance at which a double is just worth taking, in Janowski's model.

    :param win_value: ``W``: the points an average win of the taker is worth, in cube
        units, 1 without gammons.
    :param lose_value: ``L``: the points an average loss of the taker costs.
    :param cube_life: The cube-life index ``x``.
    :return: ``(L - 1/2) / (W + L + x/2)``: below it the taker drops.

    >>> take_point(1.0, 1.0, 0.0), take_point(1.0, 1.0, 1.0)
    (0.25, 0.2)
    >>> round(take_point(1.5, 1.5, 0.0), 4)
    0.3333
    """
    return (lose_value - _HALF) / (win_value + lose_value + _HALF * cube_life)


def _dead(chance: float, win_value: float, lose_value: float) -> float:
    """Return the equity of a game played out at its stake: no cube to turn."""
    return chance * win_value - (1.0 - chance) * lose_value


def _owned(
    chance: float, win_value: float, lose_value: float, cube_life: float
) -> float:
    """Return the cubeful equity of the side that owns the cube, in units of it.

    The live part is the line from ``-L`` to ``+1`` at the cash point, and ``+1``
    beyond it.
    """
    slope = win_value + lose_value + _HALF
    live = min(1.0, slope * chance - lose_value)
    dead = _dead(chance, win_value, lose_value)
    return (1.0 - cube_life) * dead + cube_life * live


def _centred(
    chance: float, win_value: float, lose_value: float, cube_life: float
) -> float:
    """Return the cubeful equity of a side with the cube in the middle.

    The live part is the line between the two cash points: ``-1`` where the other side
    doubles and is dropped, ``+1`` where this side does.
    """
    slope = win_value + lose_value + _HALF
    low = (lose_value - _HALF) / slope
    high = (lose_value + 1.0) / slope
    reach = min(1.0, max(0.0, (chance - low) / (high - low)))
    live = -1.0 + 2.0 * reach
    dead = _dead(chance, win_value, lose_value)
    return (1.0 - cube_life) * dead + cube_life * live


class JanowskiStrategy(CubeStrategy):
    """Doubles and takes by Janowski's model of the cube in money games.

    It keeps only its cube-life index, so a pickled copy answers as the original.

    :param cube_life: The cube-life index ``x`` from 0 (a dead cube) to 1 (a live
        one); Janowski's 0.68 by default.
    :raises InvalidConfigurationError: If it is not a number from 0 to 1.

    >>> from backgammon_ai.cube import Chances, CubeSituation
    >>> strategy = JanowskiStrategy()
    >>> strategy.should_take(CubeSituation(), Chances(0.22, 0.0, 0.0, 0.0, 0.0))
    True
    >>> strategy.should_take(CubeSituation(), Chances(0.20, 0.0, 0.0, 0.0, 0.0))
    False
    >>> strategy.should_double(CubeSituation(), Chances(0.75, 0.0, 0.0, 0.0, 0.0))
    True
    """

    __slots__ = ("cube_life",)

    def __init__(self, cube_life: float = DEFAULT_CUBE_LIFE) -> None:
        """Check the cube-life index and keep it."""
        check_cube_life(cube_life)
        self.cube_life = cube_life

    @override
    def should_double(self, situation: CubeSituation, chances: Chances) -> bool:
        """Tell whether the side on roll doubles: the double is worth the cube.

        Never for a double the maximum forbids. It doubles when the equity after the
        double, if the other side takes or drops as it should, is at least that of
        keeping the cube, and the position is not too good to double.
        """
        _check_money(situation)
        if 2 * situation.cube > situation.max_cube:
            return False
        bounded = chances.bounded()
        win_value, lose_value = bounded.win_value, bounded.lose_value
        taker_life = 0.0 if self._taker_cube_is_dead(situation) else self.cube_life
        after_take = -2.0 * _owned(bounded.lose, lose_value, win_value, taker_life)
        doubled = min(1.0, after_take)
        if situation.centred:
            # Gammons do not count while the cube is centred under the Jacoby rule.
            won, lost = (1.0, 1.0) if situation.jacoby else (win_value, lose_value)
            kept = _centred(bounded.win, won, lost, self.cube_life)
        else:
            kept = _owned(bounded.win, win_value, lose_value, self.cube_life)
        return doubled >= kept

    @override
    def should_take(self, situation: CubeSituation, chances: Chances) -> bool:
        """Tell whether the side doubled takes: its equity with the cube is -1/2."""
        _check_money(situation)
        bounded = chances.bounded()
        cube_life = 0.0 if self._taker_cube_is_dead(situation) else self.cube_life
        taken = _owned(bounded.win, bounded.win_value, bounded.lose_value, cube_life)
        return taken >= -_HALF

    @staticmethod
    def _taker_cube_is_dead(situation: CubeSituation) -> bool:
        """Tell whether a taker could not redouble: its cube would pass the maximum."""
        return 4 * situation.cube > situation.max_cube


def _check_money(situation: CubeSituation) -> None:
    """Raise unless ``situation`` is a money game's."""
    if situation.length is not None:
        msg = (
            "the Janowski strategy plays money games: a match needs the match strategy"
        )
        raise InvalidRequestError(msg)
