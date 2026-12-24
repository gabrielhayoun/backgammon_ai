"""The arena's statistics: Wilson's interval for a rate, and a mean's interval.

The known values were computed independently, with 50-digit decimals, and agree with
the published tables of the Wilson score interval.
"""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from backgammon_ai.arena.errors import InvalidSampleError
from backgammon_ai.arena.stats import Interval, mean_interval, wilson_interval

CLOSE = 5e-5
"""How close a computed bound must be to a known value given to four decimals."""


@pytest.mark.parametrize(
    ("successes", "trials", "low", "high"),
    [
        (5, 10, 0.2366, 0.7634),
        (0, 10, 0.0, 0.2775),
        (10, 10, 0.7225, 1.0),
        (900, 1000, 0.8798, 0.9171),
        (1, 1, 0.2065, 1.0),
        (0, 1, 0.0, 0.7935),
        (93, 100, 0.8625, 0.9657),
    ],
)
def test_the_wilson_interval_matches_known_values(
    successes: int, trials: int, low: float, high: float
) -> None:
    interval = wilson_interval(successes, trials)

    assert interval.low == pytest.approx(low, abs=CLOSE)
    assert interval.high == pytest.approx(high, abs=CLOSE)


def test_a_higher_confidence_gives_a_wider_interval() -> None:
    usual = wilson_interval(45, 100)
    stricter = wilson_interval(45, 100, confidence=0.99)

    assert stricter.low < usual.low
    assert stricter.high > usual.high


def test_an_interval_that_reaches_a_bound_stays_inside_it() -> None:
    assert wilson_interval(0, 3).low == 0.0
    assert wilson_interval(3, 3).high == 1.0


@pytest.mark.parametrize(
    ("values", "low", "high"),
    [
        ([1, -1, 1, -1], -1.1316, 1.1316),
        ([3, 1, -2, 2, 1], -0.6398, 2.6398),
        ([2, 2, 2], 2.0, 2.0),
        ([0.5, -0.5], -0.9800, 0.9800),
    ],
)
def test_the_mean_interval_matches_known_values(
    values: list[float], low: float, high: float
) -> None:
    interval = mean_interval(values)

    assert interval.low == pytest.approx(low, abs=CLOSE)
    assert interval.high == pytest.approx(high, abs=CLOSE)


def test_the_mean_interval_is_centred_on_the_mean() -> None:
    interval = mean_interval([3, 1, -2, 2, 1])

    assert (interval.low + interval.high) / 2 == pytest.approx(1.0)


@pytest.mark.parametrize(
    ("successes", "trials"),
    [(0, 0), (1, 0), (-1, 5), (6, 5)],
)
def test_a_rate_needs_a_trial_and_successes_among_the_trials(
    successes: int, trials: int
) -> None:
    with pytest.raises(InvalidSampleError, match="trial"):
        wilson_interval(successes, trials)


@pytest.mark.parametrize("values", [[], [1.0]])
def test_a_mean_interval_needs_two_values(values: list[float]) -> None:
    with pytest.raises(InvalidSampleError, match="two values"):
        mean_interval(values)


@pytest.mark.parametrize("confidence", [0.0, 1.0, -0.5, 1.5])
def test_a_confidence_lies_strictly_between_nothing_and_certainty(
    confidence: float,
) -> None:
    with pytest.raises(InvalidSampleError, match="confidence"):
        wilson_interval(1, 2, confidence=confidence)
    with pytest.raises(InvalidSampleError, match="confidence"):
        mean_interval([1.0, 2.0], confidence=confidence)


def test_an_interval_is_a_value() -> None:
    assert Interval(low=0.25, high=0.75) == Interval(low=0.25, high=0.75)


@st.composite
def samples(draw: st.DrawFn) -> tuple[int, int]:
    """Draw a number of trials, from 1 to 5,000, and the successes among them."""
    trials = draw(st.integers(min_value=1, max_value=5_000))
    return draw(st.integers(min_value=0, max_value=trials)), trials


@given(samples())
def test_the_wilson_interval_holds_the_observed_rate_within_zero_and_one(
    sample: tuple[int, int],
) -> None:
    successes, trials = sample

    interval = wilson_interval(successes, trials)

    assert 0.0 <= interval.low <= successes / trials <= interval.high <= 1.0


@given(samples())
def test_the_wilson_interval_of_the_failures_mirrors_that_of_the_successes(
    sample: tuple[int, int],
) -> None:
    successes, trials = sample

    interval = wilson_interval(successes, trials)
    mirrored = wilson_interval(trials - successes, trials)

    assert mirrored.low == pytest.approx(1 - interval.high, abs=1e-12)
    assert mirrored.high == pytest.approx(1 - interval.low, abs=1e-12)
