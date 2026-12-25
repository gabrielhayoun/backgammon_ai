"""The network's five outputs: the chances of each result, and the equity they give.

The network has five outputs, each a chance for the side on roll, cubeless, in this
order (:data:`OUTPUT_NAMES`; spec BG-53, Q004; ADR-013):

1. ``win``: it wins, by any margin;
2. ``win_gammon``: it wins a gammon or a backgammon;
3. ``win_backgammon``: it wins a backgammon;
4. ``lose_gammon``: it loses a gammon or a backgammon;
5. ``lose_backgammon``: it loses a backgammon.

Its chance of losing is what the win leaves, ``1 - win``.

**The clamp.** Five sigmoid units need not agree with each other: a network may
give a gammon more chances than a win. :func:`clamp_outputs` makes them consistent,
by taking each chance at most the one it is a kind of::

    win_gammon = min(win_gammon, win)
    win_backgammon = min(win_backgammon, win_gammon)
    lose_gammon = min(lose_gammon, 1 - win)
    lose_backgammon = min(lose_backgammon, lose_gammon)

It lives between the network and its readers: the network's forward pass gives the
raw outputs, which a learner differentiates, and the evaluator clamps them before
anyone reads a chance or an equity.

**The equity** (:func:`equities`, :attr:`Probabilities.equity`) is the search's
scale (spec BG-47, Q001): the points per game the side on roll expects in a money
game without the cube, from -3 to +3. A single game is worth 1, a gammon 2 and a
backgammon 3, so::

    equity = 2 win - 1 + win_gammon + win_backgammon - lose_gammon - lose_backgammon

since the wins are worth ``win + win_gammon + win_backgammon`` (a backgammon counts
in all three) and the losses ``(1 - win) + lose_gammon + lose_backgammon``.
"""

from dataclasses import dataclass
from typing import Final

import numpy as np

from backgammon_ai.td.encoding import FloatArray
from backgammon_ai.td.errors import InvalidNetworkError

__all__ = ["OUTPUTS", "OUTPUT_NAMES", "Probabilities", "clamp_outputs", "equities"]

OUTPUT_NAMES: Final = (
    "win",
    "win_gammon",
    "win_backgammon",
    "lose_gammon",
    "lose_backgammon",
)
"""The outputs' names, in their order: the fields of :class:`Probabilities`."""

OUTPUTS: Final = len(OUTPUT_NAMES)
"""How many outputs the network has: 5."""

_WIN, _WIN_GAMMON, _WIN_BACKGAMMON, _LOSE_GAMMON, _LOSE_BACKGAMMON = range(OUTPUTS)


@dataclass(frozen=True, slots=True)
class Probabilities:
    """The chances of each result for the side on roll, cubeless.

    Each chance lies between 0 and 1, a win is at least a gammon and a gammon at
    least a backgammon, and likewise for the loss, whose chance is ``1 - win``.

    :param win: The chance that the side on roll wins, by any margin.
    :param win_gammon: The chance that it wins a gammon or a backgammon.
    :param win_backgammon: The chance that it wins a backgammon.
    :param lose_gammon: The chance that it loses a gammon or a backgammon.
    :param lose_backgammon: The chance that it loses a backgammon.
    :raises InvalidNetworkError: If the chances contradict each other.

    >>> chances = Probabilities(0.75, 0.25, 0.0, 0.125, 0.0)
    >>> chances.lose, chances.equity
    (0.25, 0.625)
    >>> theirs = chances.flipped()
    >>> theirs.win, theirs.win_gammon, theirs.lose_gammon, theirs.equity
    (0.25, 0.125, 0.25, -0.625)
    """

    win: float
    win_gammon: float
    win_backgammon: float
    lose_gammon: float
    lose_backgammon: float

    def __post_init__(self) -> None:
        """Check that every chance is one, and that they agree with each other."""
        chances = (
            self.win,
            self.win_gammon,
            self.win_backgammon,
            self.lose_gammon,
            self.lose_backgammon,
        )
        if not all(0.0 <= chance <= 1.0 for chance in chances):
            msg = f"chances lie between 0 and 1, not {chances}"
            raise InvalidNetworkError(msg)
        if not self.win_backgammon <= self.win_gammon <= self.win:
            msg = (
                "a win at least a gammon, a gammon at least a backgammon, not "
                f"{self.win}, {self.win_gammon} and {self.win_backgammon}"
            )
            raise InvalidNetworkError(msg)
        if not self.lose_backgammon <= self.lose_gammon <= self.lose:
            msg = (
                "a loss at least a gammon, a gammon at least a backgammon, not "
                f"{self.lose}, {self.lose_gammon} and {self.lose_backgammon}"
            )
            raise InvalidNetworkError(msg)

    @property
    def lose(self) -> float:
        """The chance that the side on roll loses: what the win leaves."""
        return 1.0 - self.win

    @property
    def equity(self) -> float:
        """The cubeless equity of the side on roll, from -3 to +3.

        It is computed as :func:`equities` computes it, term by term in the same
        order, so the two agree to the last bit.
        """
        return (
            2.0 * self.win
            - 1.0
            + self.win_gammon
            + self.win_backgammon
            - self.lose_gammon
            - self.lose_backgammon
        )

    def flipped(self) -> "Probabilities":
        """Return the same chances for the other side.

        Its win is this loss, its gammons won are the gammons lost here, and the
        other way round. The win is ``1 - win``, rounded once, so flipping twice
        gives the chances back up to that rounding; the loss side is clamped again by
        at most the same rounding, so that the result passes its own checks.
        """
        win = 1.0 - self.win
        lose_gammon = min(self.win_gammon, 1.0 - win)
        return Probabilities(
            win=win,
            win_gammon=self.lose_gammon,
            win_backgammon=self.lose_backgammon,
            lose_gammon=lose_gammon,
            lose_backgammon=min(self.win_backgammon, lose_gammon),
        )


def clamp_outputs(outputs: FloatArray) -> FloatArray:
    """Return the outputs made consistent: each chance at most the one it is a kind of.

    :param outputs: Raw outputs: five a row, as one row of shape ``(5,)`` or a batch
        of shape ``(n, 5)``, each between 0 and 1.
    :return: The clamped outputs, of the same shape.
    :raises InvalidNetworkError: If the last axis does not hold five outputs.

    >>> clamp_outputs(np.array([0.4, 0.5, 0.1, 0.7, 0.0])).tolist()
    [0.4, 0.4, 0.1, 0.6, 0.0]
    """
    if outputs.shape[-1:] != (OUTPUTS,):
        msg = f"{OUTPUTS} outputs a row, not an array of shape {outputs.shape}"
        raise InvalidNetworkError(msg)
    win = outputs[..., _WIN]
    win_gammon = np.minimum(outputs[..., _WIN_GAMMON], win)
    win_backgammon = np.minimum(outputs[..., _WIN_BACKGAMMON], win_gammon)
    lose_gammon = np.minimum(outputs[..., _LOSE_GAMMON], 1.0 - win)
    lose_backgammon = np.minimum(outputs[..., _LOSE_BACKGAMMON], lose_gammon)
    return np.stack(
        [win, win_gammon, win_backgammon, lose_gammon, lose_backgammon], axis=-1
    )


def equities(outputs: FloatArray) -> FloatArray:
    """Return the cubeless equity of the side on roll for each row of outputs.

    :param outputs: Clamped outputs, as :func:`clamp_outputs` gives them: one row of
        shape ``(5,)`` or a batch of shape ``(n, 5)``.
    :return: One equity a row, from -3 to +3: a number, or an array of shape
        ``(n,)``.

    >>> equities(np.array([[1.0, 1.0, 0.0, 0.0, 0.0], [0.5, 0.0, 0.0, 0.0, 0.0]]))
    array([2., 0.])
    """
    equity: FloatArray = (
        2.0 * outputs[..., _WIN]
        - 1.0
        + outputs[..., _WIN_GAMMON]
        + outputs[..., _WIN_BACKGAMMON]
        - outputs[..., _LOSE_GAMMON]
        - outputs[..., _LOSE_BACKGAMMON]
    )
    return equity
