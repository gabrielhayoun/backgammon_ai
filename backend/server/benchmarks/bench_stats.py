"""The statistics of the server benchmark: percentiles and summaries (BG-75).

The benchmark times thousands of commands, so it reports each set of times as a
:class:`Summary`: how many, the median, the 95th and 99th percentiles, the slowest and
the mean. The percentile is the one most tools use (linear interpolation between the
two nearest ranks), so a figure here is the figure a spreadsheet gives for the same
numbers.

>>> percentile([1.0, 2.0, 3.0, 4.0], 0.5)
2.5
>>> summarise([0.010, 0.020, 0.030]).p50
0.02
"""

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Final

__all__ = ["MILLISECONDS", "Summary", "percentile", "summarise"]

MILLISECONDS: Final = 1000.0
"""Milliseconds in a second: times are measured in seconds, printed in ms."""


def percentile(ordered: Sequence[float], fraction: float) -> float:
    """Return the value below which ``fraction`` of ``ordered`` lies.

    :param ordered: The values, smallest first; at least one.
    :param fraction: A number from 0 (the smallest) to 1 (the largest).
    :raises ValueError: If there is no value, or the fraction is outside 0 to 1.
    """
    if not ordered:
        msg = "a percentile needs at least one value"
        raise ValueError(msg)
    if not 0.0 <= fraction <= 1.0:
        msg = f"a percentile's fraction is from 0 to 1, not {fraction}"
        raise ValueError(msg)
    rank = fraction * (len(ordered) - 1)
    below = math.floor(rank)
    above = math.ceil(rank)
    if below == above:
        return ordered[below]
    return ordered[below] + (ordered[above] - ordered[below]) * (rank - below)


@dataclass(frozen=True, slots=True)
class Summary:
    """The figures of one set of times, in seconds.

    :param count: How many times were measured.
    :param p50: The median.
    :param p95: The 95th percentile.
    :param p99: The 99th percentile.
    :param maximum: The slowest.
    :param mean: The average.
    """

    count: int
    p50: float
    p95: float
    p99: float
    maximum: float
    mean: float

    def milliseconds(self, name: str) -> float:
        """Return one figure in milliseconds.

        :param name: ``p50``, ``p95``, ``p99``, ``maximum`` or ``mean``.
        :raises ValueError: If the name is none of these.
        """
        if name not in {"p50", "p95", "p99", "maximum", "mean"}:
            msg = f"{name!r} is not a figure of a summary"
            raise ValueError(msg)
        value: float = getattr(self, name)
        return value * MILLISECONDS


def summarise(values: Iterable[float]) -> Summary:
    """Return the :class:`Summary` of some times.

    :param values: The times in seconds, in any order; at least one.
    :raises ValueError: If there is none.
    """
    ordered = sorted(values)
    if not ordered:
        msg = "a summary needs at least one value"
        raise ValueError(msg)
    return Summary(
        count=len(ordered),
        p50=percentile(ordered, 0.50),
        p95=percentile(ordered, 0.95),
        p99=percentile(ordered, 0.99),
        maximum=ordered[-1],
        mean=math.fsum(ordered) / len(ordered),
    )
