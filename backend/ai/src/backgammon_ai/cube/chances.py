"""The chances a cube strategy reads: the five results of a position, cubeless.

A cube strategy is a function of numbers (spec BG-58, Q002), so it reads the
position's chances as :class:`Chances` and not as the network's own type: the network's
package imports numpy, this one does not, and the strategy can be tested without a
network. :class:`Chances` holds the five chances of the side on roll, as the TD network
gives them (:mod:`backgammon_ai.td.outputs`):

1. ``win``: it wins, by any margin;
2. ``win_gammon``: it wins a gammon or a backgammon;
3. ``win_backgammon``: it wins a backgammon;
4. ``lose_gammon``: it loses a gammon or a backgammon;
5. ``lose_backgammon``: it loses a backgammon.

Its chance of losing is what the win leaves. :func:`Chances.of` reads them from
anything that holds the five values, such as the network's ``Probabilities``.

**The bounds.** The network's gammon outputs are the weakest of its five (spec BG-58,
Q005), and a cube decision hinges on them, so :meth:`Chances.bounded` cuts the tails:
a gammon is at most :data:`MAX_GAMMON_SHARE` of the wins (or of the losses) and a
backgammon at most :data:`MAX_BACKGAMMON_SHARE` of the gammons.
"""

from dataclasses import dataclass
from typing import Final, Protocol, Self

from backgammon_ai.errors import InvalidRequestError

__all__ = ["MAX_BACKGAMMON_SHARE", "MAX_GAMMON_SHARE", "ChanceValues", "Chances"]

MAX_GAMMON_SHARE: Final = 0.5
"""The most that gammons and backgammons make of the wins, or of the losses: half. In
real play a gammon wins at most about half of the games of the most lopsided positions
(blitzes); the network's outliers above it are noise (spec BG-58, Q005)."""

MAX_BACKGAMMON_SHARE: Final = 0.25
"""The most that backgammons make of the gammons, a quarter: they are rare, and the
network's backgammon outputs, up to all the gammons, are the least reliable."""


class ChanceValues(Protocol):
    """Anything that holds the five chances: the network's ``Probabilities`` does."""

    __slots__ = ()

    @property
    def win(self) -> float:
        """The chance that the side on roll wins, by any margin."""
        ...

    @property
    def win_gammon(self) -> float:
        """The chance that it wins a gammon or a backgammon."""
        ...

    @property
    def win_backgammon(self) -> float:
        """The chance that it wins a backgammon."""
        ...

    @property
    def lose_gammon(self) -> float:
        """The chance that it loses a gammon or a backgammon."""
        ...

    @property
    def lose_backgammon(self) -> float:
        """The chance that it loses a backgammon."""
        ...


@dataclass(frozen=True, slots=True)
class Chances:
    """The chances of each result for the side on roll, cubeless.

    Each chance lies between 0 and 1, a win is at least a gammon and a gammon at least
    a backgammon, and likewise for the loss, whose chance is ``1 - win``.

    :param win: The chance that the side on roll wins, by any margin.
    :param win_gammon: The chance that it wins a gammon or a backgammon.
    :param win_backgammon: The chance that it wins a backgammon.
    :param lose_gammon: The chance that it loses a gammon or a backgammon.
    :param lose_backgammon: The chance that it loses a backgammon.
    :raises InvalidRequestError: If the chances contradict each other.

    >>> chances = Chances(0.75, 0.25, 0.0, 0.125, 0.0)
    >>> chances.lose, chances.win_value, chances.lose_value
    (0.25, 1.3333333333333333, 1.5)
    >>> chances.flipped().win
    0.25
    """

    win: float
    win_gammon: float
    win_backgammon: float
    lose_gammon: float
    lose_backgammon: float

    def __post_init__(self) -> None:
        """Check that every chance is one, and that they agree with each other."""
        values = (
            self.win,
            self.win_gammon,
            self.win_backgammon,
            self.lose_gammon,
            self.lose_backgammon,
        )
        if not all(0.0 <= value <= 1.0 for value in values):
            msg = f"chances lie between 0 and 1, not {values}"
            raise InvalidRequestError(msg)
        if not self.win_backgammon <= self.win_gammon <= self.win:
            msg = (
                "a win is at least a gammon and a gammon at least a backgammon, not "
                f"{self.win}, {self.win_gammon} and {self.win_backgammon}"
            )
            raise InvalidRequestError(msg)
        if not self.lose_backgammon <= self.lose_gammon <= self.lose:
            msg = (
                "a loss is at least a gammon and a gammon at least a backgammon, not "
                f"{self.lose}, {self.lose_gammon} and {self.lose_backgammon}"
            )
            raise InvalidRequestError(msg)

    @classmethod
    def of(cls, values: ChanceValues) -> Self:
        """Return the chances held by ``values``.

        :param values: Anything with the five chances, such as the network's
            ``Probabilities``.
        :raises InvalidRequestError: If they contradict each other.
        """
        return cls(
            values.win,
            values.win_gammon,
            values.win_backgammon,
            values.lose_gammon,
            values.lose_backgammon,
        )

    @property
    def lose(self) -> float:
        """The chance that the side on roll loses: what the win leaves."""
        return 1.0 - self.win

    @property
    def win_value(self) -> float:
        """The points an average win is worth, in cube units: 1 or more.

        Gammons and backgammons count twice and thrice: ``(win + win_gammon +
        win_backgammon) / win``, or 1 when the side cannot win.
        """
        if self.win == 0.0:
            return 1.0
        return (self.win + self.win_gammon + self.win_backgammon) / self.win

    @property
    def lose_value(self) -> float:
        """The points an average loss costs, in cube units: 1 or more.

        ``(lose + lose_gammon + lose_backgammon) / lose``, or 1 when the side cannot
        lose.
        """
        if self.lose == 0.0:
            return 1.0
        return (self.lose + self.lose_gammon + self.lose_backgammon) / self.lose

    def flipped(self) -> "Chances":
        """Return the same chances for the other side.

        Its win is this loss, its gammons won are the gammons lost here, and the other
        way round. The win is ``1 - win``, rounded once, so flipping twice gives the
        chances back up to that rounding; the loss side is cut by at most the same
        rounding, so that the result passes its own checks.
        """
        win = 1.0 - self.win
        lose_gammon = min(self.win_gammon, 1.0 - win)
        return Chances(
            win=win,
            win_gammon=self.lose_gammon,
            win_backgammon=self.lose_backgammon,
            lose_gammon=lose_gammon,
            lose_backgammon=min(self.win_backgammon, lose_gammon),
        )

    def bounded(self) -> "Chances":
        """Return the chances with their gammons and backgammons cut to the bounds.

        A gammon is at most :data:`MAX_GAMMON_SHARE` of the wins and of the losses, and
        a backgammon at most :data:`MAX_BACKGAMMON_SHARE` of the gammons. The win
        stays: only what the network is least sure of is cut.
        """
        win_gammon = min(self.win_gammon, MAX_GAMMON_SHARE * self.win)
        lose_gammon = min(self.lose_gammon, MAX_GAMMON_SHARE * self.lose)
        return Chances(
            win=self.win,
            win_gammon=win_gammon,
            win_backgammon=min(self.win_backgammon, MAX_BACKGAMMON_SHARE * win_gammon),
            lose_gammon=lose_gammon,
            lose_backgammon=min(
                self.lose_backgammon, MAX_BACKGAMMON_SHARE * lose_gammon
            ),
        )
