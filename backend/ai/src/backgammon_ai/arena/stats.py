"""Confidence intervals for the arena's results.

Two intervals, at 95% confidence by default:

- :func:`wilson_interval`, for a rate such as a bot's share of wins: the Wilson score
  interval. It never leaves 0 to 1 and keeps its coverage close to them, where a bot
  that wins nine games in ten sits; the simpler Wald interval shrinks to a point when
  a bot wins every game.
- :func:`mean_interval`, for a mean such as points per game: the normal
  approximation, the mean plus or minus ``z`` standard errors. Points per game are
  bounded (at most 3 a game without the cube), so with hundreds of games the
  approximation is sound.

Both take the normal quantile ``z`` from :class:`statistics.NormalDist`: about 1.96 at
95%.
"""

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from backgammon_ai.arena.errors import InvalidSampleError

__all__ = ["CONFIDENCE", "Interval", "mean_interval", "wilson_interval"]

CONFIDENCE: Final = 0.95
"""The confidence of the arena's intervals unless another is asked for."""

_FEWEST_VALUES: Final = 2
"""A standard deviation, and so a mean's interval, needs two values at least."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Interval:
    """A confidence interval: the values between ``low`` and ``high``, both included.

    :param low: The lower end.
    :param high: The upper end.
    """

    low: float
    high: float


def wilson_interval(
    successes: int, trials: int, confidence: float = CONFIDENCE
) -> Interval:
    """Return the Wilson score interval of the rate ``successes / trials``.

    With ``p`` the observed rate, ``n`` the trials and ``z`` the normal quantile, the
    interval is centred on ``(p + z²/2n) / (1 + z²/n)``, and its half-width is
    ``z·√(p(1 - p)/n + z²/4n²) / (1 + z²/n)``. It ends exactly at 0 when there is no
    success, and at 1 when every trial is one.

    :param successes: The trials that succeeded, such as the games a bot won.
    :param trials: All the trials, at least one.
    :param confidence: The confidence, strictly between 0 and 1.
    :return: The interval, within 0 and 1.
    :raises InvalidSampleError: If there is no trial, if ``successes`` is not
        between 0 and ``trials``, or if the confidence is not between 0 and 1.

    >>> interval = wilson_interval(900, 1000)
    >>> round(interval.low, 4), round(interval.high, 4)
    (0.8798, 0.9171)
    """
    if trials < 1:
        msg = f"a rate needs at least one trial, not {trials}"
        raise InvalidSampleError(msg)
    if not 0 <= successes <= trials:
        msg = f"{successes} successes cannot come from {trials} trials"
        raise InvalidSampleError(msg)
    z = _quantile(confidence)
    rate = successes / trials
    spread = z * z / trials
    centre = (rate + spread / 2) / (1 + spread)
    margin = z * math.sqrt(rate * (1 - rate) / trials + spread / (4 * trials))
    margin /= 1 + spread
    low = 0.0 if successes == 0 else max(0.0, centre - margin)
    high = 1.0 if successes == trials else min(1.0, centre + margin)
    return Interval(low=low, high=high)


def mean_interval(values: Sequence[float], confidence: float = CONFIDENCE) -> Interval:
    """Return the normal-approximation interval of the mean of ``values``.

    The interval is the mean plus or minus ``z·s/√n``, with ``s`` the sample standard
    deviation of the ``n`` values. Equal values give an interval of zero width.

    :param values: The sample, such as the points a bot scored in each game.
    :param confidence: The confidence, strictly between 0 and 1.
    :return: The interval around the sample's mean.
    :raises InvalidSampleError: If there are fewer than two values, or if the
        confidence is not between 0 and 1.

    >>> interval = mean_interval([1, -1, 1, -1])
    >>> round(interval.low, 4), round(interval.high, 4)
    (-1.1316, 1.1316)
    """
    if len(values) < _FEWEST_VALUES:
        msg = f"a mean's interval needs at least two values, not {len(values)}"
        raise InvalidSampleError(msg)
    z = _quantile(confidence)
    mean = statistics.fmean(values)
    margin = z * statistics.stdev(values, mean) / math.sqrt(len(values))
    return Interval(low=mean - margin, high=mean + margin)


def _quantile(confidence: float) -> float:
    """Return the normal quantile that leaves ``(1 - confidence) / 2`` on each side.

    :raises InvalidSampleError: If the confidence is not strictly between 0 and 1.
    """
    if not 0 < confidence < 1:
        msg = f"a confidence lies strictly between 0 and 1, not {confidence}"
        raise InvalidSampleError(msg)
    return statistics.NormalDist().inv_cdf((1 + confidence) / 2)
