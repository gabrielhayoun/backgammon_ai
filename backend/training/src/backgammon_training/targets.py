"""The perspective flip and the terminal targets: where TD-Gammon learners go wrong.

Everything the network says is for the side on roll (ADR-013). After a move the next
position is the opponent's to roll, so its outputs are the opponent's chances, and
what the mover's earlier position should have said is their flip. The sign errors that
sink most TD-Gammon reproductions sit here, so this module is small, pure and tested
on its own (spec BG-54, Q002).

The five outputs are, in order, the side on roll's chances of a win, of winning a
gammon or better, of winning a backgammon, of losing a gammon or worse and of losing a
backgammon. For the other side the win and the loss swap, and so do the gammons won and
lost::

    flip([win, win_gammon, win_backgammon, lose_gammon, lose_backgammon])
        = [1 - win, lose_gammon, lose_backgammon, win_gammon, win_backgammon]

The flip is an affine map, ``F(v) = A v + c``: ``A`` swaps the outputs in pairs and
negates the win, and ``c`` adds the 1 that ``1 - win`` needs. Its linear part ``A``
flips the rows of a gradient (:func:`flip_rows`): the gradient of ``1 - win`` is minus
the gradient of the win. ``A`` is its own inverse and its own transpose.

A finished game gives the target outright: the actual result, as a five-vector
(:func:`result_vector`, the winner's; the loser's is its flip: ``[0, 0, 0, gammon,
backgammon]``). The last move of a game is always the winner's, so the learner meets
only the winner's.
"""

from typing import Final

import numpy as np

from backgammon_ai.td import OUTPUTS, FloatArray
from backgammon_training.errors import InvalidResultError

__all__ = ["flip_outputs", "flip_rows", "result_vector"]

_PAIRS: Final = (0, 3, 4, 1, 2)
"""Output ``k`` of the other side is output ``_PAIRS[k]`` of this one, apart from the
win's ``1 -``."""

_WIN: Final = 0
"""The win's index."""

_WIN_GAMMON: Final = 1
"""The index of the chance of winning a gammon or better."""

_WIN_BACKGAMMON: Final = 2
"""The index of the chance of winning a backgammon."""

_GAMMON: Final = 2
"""The points of a gammon: a win by a gammon or better is worth at least this."""

_BACKGAMMON: Final = 3
"""The points of a backgammon."""


def flip_outputs(outputs: FloatArray) -> FloatArray:
    """Return the same chances for the other side.

    :param outputs: Five outputs, as one row of shape ``(5,)`` or a batch of shape
        ``(n, 5)``.
    :return: The outputs of the opponent, of the same shape; flipping twice gives the
        outputs back, up to rounding.

    >>> flip_outputs(np.array([0.75, 0.25, 0.0, 0.125, 0.0])).tolist()
    [0.25, 0.125, 0.0, 0.25, 0.0]
    """
    flipped: FloatArray = outputs[..., _PAIRS]
    flipped[..., _WIN] = 1.0 - flipped[..., _WIN]
    return flipped


def flip_rows(rows: FloatArray) -> FloatArray:
    """Return ``A`` times ``rows``: the flip's linear part, on the first axis.

    It turns the gradients of the outputs into the gradients of the other side's: the
    five rows are swapped as the outputs are, and the win's is negated.

    :param rows: An array whose first axis has five entries, one for each output.
    :return: A new array of the same shape.

    >>> flip_rows(np.array([1.0, 2.0, 3.0, 4.0, 5.0])).tolist()
    [-1.0, 4.0, 5.0, 2.0, 3.0]
    """
    flipped: FloatArray = rows[list(_PAIRS)]
    flipped[_WIN] = -flipped[_WIN]
    return flipped


def result_vector(points: int) -> FloatArray:
    """Return the winner's target: the chances of a game won for ``points`` points.

    :param points: What the winner wins: 1 for a single game, 2 for a gammon, 3 for a
        backgammon.
    :return: ``[1, gammon, backgammon, 0, 0]``, the gammon entry 1 from a gammon up
        and the backgammon entry 1 for a backgammon.
    :raises InvalidResultError: If ``points`` is not 1, 2 or 3.

    >>> result_vector(2).tolist()
    [1.0, 1.0, 0.0, 0.0, 0.0]
    """
    if points not in {1, _GAMMON, _BACKGAMMON}:
        msg = f"a game is won for 1, 2 or 3 points, not {points}"
        raise InvalidResultError(msg)
    target = np.zeros(OUTPUTS)
    target[_WIN] = 1.0
    target[_WIN_GAMMON] = float(points >= _GAMMON)
    target[_WIN_BACKGAMMON] = float(points == _BACKGAMMON)
    return target
