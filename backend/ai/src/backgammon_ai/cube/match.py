"""The match strategy: Janowski's lines in match-winning chances (spec BG-58, Q004).

In a match a point is not worth a point: what a game's result is worth depends on the
score. The **match equity table** (:mod:`backgammon_ai.cube.equity_table`) gives the
value of every score, as a chance of winning the match (MWC), and the strategy applies
the model of :mod:`backgammon_ai.cube.janowski` to it. For the side that decides, with
the chance ``q`` of winning the game and a cube ``k`` it owns:

- the **dead-cube** MWC is the table's value after each result, weighted by the
  chances: ``q * win + (1 - q) * lose``, where ``win`` and ``lose`` are the table's
  values after an average win and an average loss at the cube's stake, gammons and
  backgammons weighed by their shares;
- the **live-cube** MWC is the line from the value of the average loss, at ``q = 0``,
  to the value of cashing (winning ``k`` points when the other side drops a redouble),
  at the cash point; above that point the owner cashes. The cash point is one minus
  the take point of the other side's recube, which this same formula gives one doubling
  up. The recursion ends when the recube is dead: the owner needs no more than ``k``,
  so a single win already takes it to the match, or the maximum would be passed. There
  the live line is the dead cube's;
- the **cubeful** MWC is ``(1 - x)`` times the dead one plus ``x`` times the live one,
  with the cube-life index ``x``
  (:data:`~backgammon_ai.cube.janowski.DEFAULT_CUBE_LIFE`, 0.68).

The strategy then decides as the money one does:

- **take** when the taker's cubeful MWC with the cube at twice its value, owned by it,
  is at least the MWC of dropping, which gives the doubler the cube's value;
- **double** when what the double is worth to the roller, whether it is taken (the
  complement of the taker's cubeful MWC) or dropped (cashing), is at least the roller's
  cubeful MWC for keeping the cube, owned or centred.

**The rules of the games.** No double in the Crawford game; none from a side that needs
no more than the cube shows (a single win already wins it the match, so a double can
only help the opponent); none that would pass the maximum. A side that needs no more
than the cube shows when it is doubled takes (a drop gives the doubler the match). The
other cases come out of the table: a trailer after the Crawford game doubles as soon as
it has the better of it, and the leader one away takes only at the table's odds, a
"free drop" because dropping costs it little.

**Long matches.** The table goes to 15 away. In a longer match both scores are moved
down together until the larger is 15 away, which keeps the difference between them, the
approximation of a score by one nearer the table's edge (a side one away is never moved,
so the Crawford rule still applies).

**Which game is next.** The table values a score by the game about to start. After the
Crawford game, or a post-Crawford game, the next is post-Crawford; after any other game
that takes a side to one away, it is the Crawford game. A match without the Crawford
rule has no Crawford game: every game with a side one away is valued as a post-Crawford
one, since the trailer may double at once.
"""

from dataclasses import dataclass, replace
from typing import Final, override

from backgammon_ai.cube.chances import Chances
from backgammon_ai.cube.equity_table import KAZAROSS_XG2, MatchEquityTable
from backgammon_ai.cube.janowski import DEFAULT_CUBE_LIFE, check_cube_life
from backgammon_ai.cube.situation import CubeSituation
from backgammon_ai.cube.strategy import CubeStrategy
from backgammon_ai.errors import InvalidRequestError
from backgammon_engine import CrawfordStatus

__all__ = ["MatchStrategy"]

_TINY: Final = 1e-12
"""A floor for the lengths a line is divided by, so that a degenerate table cannot
divide by zero."""

type _Levels = tuple[float, float, float]
"""The shares of the wins (or of the losses) that are single games, gammons and
backgammons: they add up to 1."""


@dataclass(frozen=True, slots=True)
class _Frame:
    """A side's view of the game being played: the score, the next game, the results.

    :param away: The points this side needs.
    :param other: The points its opponent needs.
    :param post: Whether the game after this one is valued as a post-Crawford game.
    :param wins: The shares of its wins that are single, gammon and backgammon.
    :param losses: The shares of its losses.
    :param table: The match equity table.
    """

    away: int
    other: int
    post: bool
    wins: _Levels
    losses: _Levels
    table: MatchEquityTable

    def after(self, mine: int, theirs: int) -> float:
        """Return this side's MWC once the game ends with the points won by each."""
        return self.table.equity(
            self.away - mine, self.other - theirs, post_crawford=self.post
        )

    def win_equity(self, cube: int) -> float:
        """Return the MWC after an average win at ``cube``: gammons weighed in."""
        return sum(
            share * self.after(level * cube, 0)
            for level, share in enumerate(self.wins, start=1)
        )

    def lose_equity(self, cube: int) -> float:
        """Return the MWC after an average loss at ``cube``."""
        return sum(
            share * self.after(0, level * cube)
            for level, share in enumerate(self.losses, start=1)
        )

    def flipped(self) -> "_Frame":
        """Return the same game seen by the other side."""
        return replace(
            self,
            away=self.other,
            other=self.away,
            wins=self.losses,
            losses=self.wins,
        )


def _levels(total: float, gammons: float, backgammons: float) -> _Levels:
    """Return the shares of ``total`` that are single games, gammons and backgammons."""
    if total == 0.0:
        return (1.0, 0.0, 0.0)
    return (
        (total - gammons) / total,
        (gammons - backgammons) / total,
        backgammons / total,
    )


def _line(owner: _Frame, cube: int, max_cube: int) -> tuple[float, float, float]:
    """Return the live-cube MWC of the owner of the cube at ``cube``, as a line.

    :return: The MWC at a chance of 0, its slope, and the cap: the chance at which the
        owner cashes, so that the MWC at a chance ``q`` is
        ``start + slope * min(q, cap)``. When the owner cannot redouble, the line is the
        dead cube's, with a cap of 1.
    """
    start = owner.lose_equity(cube)
    if cube >= owner.away or 2 * cube > max_cube:
        return start, max(owner.win_equity(cube) - start, _TINY), 1.0
    cap = max(1.0 - _take_point(owner.flipped(), cube, max_cube), _TINY)
    return start, max(owner.after(cube, 0) - start, _TINY) / cap, cap


def _take_point(taker: _Frame, cube: int, max_cube: int) -> float:
    """Return the chance at which ``taker`` is indifferent to a double from ``cube``.

    It is the live-cube take point: its MWC with the cube it takes, at twice the value,
    equals the MWC of dropping.
    """
    start, slope, _ = _line(taker, 2 * cube, max_cube)
    return min(max((taker.after(0, cube) - start) / slope, 0.0), 1.0)


class MatchStrategy(CubeStrategy):
    """Doubles and takes by match-winning chances, from a match equity table.

    It keeps only its table and its cube-life index, so a pickled copy answers as the
    original.

    :param table: The match equity table; Kazaross-XG2 by default.
    :param cube_life: The cube-life index ``x`` from 0 (a dead cube) to 1 (a live
        one); Janowski's 0.68 by default.
    :raises InvalidConfigurationError: If the cube-life index is not from 0 to 1.

    >>> from backgammon_ai.cube import Chances, CubeSituation
    >>> five = CubeSituation(length=5, crawford_rule=True)
    >>> MatchStrategy().should_take(five, Chances(0.25, 0.0, 0.0, 0.0, 0.0))
    True
    >>> crawford = CubeSituation(
    ...     length=5,
    ...     their_score=4,
    ...     crawford_rule=True,
    ...     crawford=CrawfordStatus.CRAWFORD,
    ... )
    >>> MatchStrategy().should_double(crawford, Chances(0.9, 0.0, 0.0, 0.0, 0.0))
    False
    """

    __slots__ = ("cube_life", "table")

    def __init__(
        self,
        table: MatchEquityTable = KAZAROSS_XG2,
        cube_life: float = DEFAULT_CUBE_LIFE,
    ) -> None:
        """Check the cube-life index and keep it with the table."""
        check_cube_life(cube_life)
        self.table = table
        self.cube_life = cube_life

    @override
    def should_double(self, situation: CubeSituation, chances: Chances) -> bool:
        """Tell whether the side on roll doubles: the double beats keeping the cube.

        Never in the Crawford game, never from a side that needs no more than the cube
        shows, never past the maximum.
        """
        _check_match(situation)
        cube = situation.cube
        if (
            situation.crawford is CrawfordStatus.CRAWFORD
            or situation.my_away <= cube
            or 2 * cube > situation.max_cube
        ):
            return False
        bounded = chances.bounded()
        frame = self._frame(situation, bounded)
        after_take = 1.0 - self._cubeful(
            frame.flipped(), bounded.lose, 2 * cube, situation.max_cube
        )
        doubled = min(after_take, frame.after(cube, 0))
        return doubled >= self._kept(frame, bounded.win, situation)

    @override
    def should_take(self, situation: CubeSituation, chances: Chances) -> bool:
        """Tell whether the side doubled takes: taking is worth at least dropping."""
        _check_match(situation)
        bounded = chances.bounded()
        frame = self._frame(situation, bounded)
        taken = self._cubeful(
            frame, bounded.win, 2 * situation.cube, situation.max_cube
        )
        return taken >= frame.after(0, situation.cube)

    def _frame(self, situation: CubeSituation, chances: Chances) -> _Frame:
        """Return the game as the deciding side sees it, with its chances' shares.

        A match longer than the table is played with both scores moved down together,
        so that the larger is at most the table's size and the difference between them
        stays: the table's own edge would flatten every difference beyond it.
        """
        away, other = situation.my_away, situation.their_away
        shift = min(max(0, max(away, other) - self.table.size), min(away, other) - 1)
        return _Frame(
            away=away - shift,
            other=other - shift,
            post=not situation.crawford_rule
            or situation.crawford is not CrawfordStatus.NONE,
            wins=_levels(chances.win, chances.win_gammon, chances.win_backgammon),
            losses=_levels(chances.lose, chances.lose_gammon, chances.lose_backgammon),
            table=self.table,
        )

    def _cubeful(self, owner: _Frame, chance: float, cube: int, max_cube: int) -> float:
        """Return the cubeful MWC of the owner of the cube at ``cube``."""
        start, slope, cap = _line(owner, cube, max_cube)
        dead = chance * owner.win_equity(cube) + (1.0 - chance) * start
        live = start + slope * min(chance, cap)
        return (1.0 - self.cube_life) * dead + self.cube_life * live

    def _kept(self, frame: _Frame, chance: float, situation: CubeSituation) -> float:
        """Return the cubeful MWC of the roller that does not double.

        The roller owns the cube, or shares it: a centred cube may be doubled by the
        other side too, unless that side needs no more than the cube shows and would
        gain nothing by it.
        """
        cube, max_cube = situation.cube, situation.max_cube
        start, slope, cap = _line(frame, cube, max_cube)
        dead = chance * frame.win_equity(cube) + (1.0 - chance) * start
        if situation.centred and situation.their_away > cube:
            # The line from where the other side cashes to where this side does.
            low = _take_point(frame, cube, max_cube)
            floor, ceiling = frame.after(0, cube), frame.after(cube, 0)
            reach = min(1.0, max(0.0, (chance - low) / max(cap - low, _TINY)))
            live = floor + (ceiling - floor) * reach
        else:
            live = start + slope * min(chance, cap)
        return (1.0 - self.cube_life) * dead + self.cube_life * live


def _check_match(situation: CubeSituation) -> None:
    """Raise unless ``situation`` is a match's."""
    if situation.length is None:
        msg = (
            "the match strategy plays matches: a money game needs the Janowski strategy"
        )
        raise InvalidRequestError(msg)
