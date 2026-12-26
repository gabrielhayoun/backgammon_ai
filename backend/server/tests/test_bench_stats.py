"""The server benchmark's statistics: percentiles, summaries and their units (BG-75)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from bench_stats import Summary, percentile, summarise

FLOATS = st.floats(min_value=0.0, max_value=1e6, allow_nan=False)


@pytest.mark.parametrize(
    ("values", "fraction", "expected"),
    [
        ([5.0], 0.0, 5.0),
        ([5.0], 0.99, 5.0),
        ([1.0, 2.0, 3.0, 4.0], 0.5, 2.5),
        ([1.0, 2.0, 3.0, 4.0], 0.0, 1.0),
        ([1.0, 2.0, 3.0, 4.0], 1.0, 4.0),
        ([10.0, 20.0, 30.0, 40.0, 50.0], 0.95, 48.0),
        ([0.0, 100.0], 0.25, 25.0),
    ],
)
def test_a_percentile_interpolates_between_the_nearest_ranks(
    values: list[float], fraction: float, expected: float
) -> None:
    assert percentile(values, fraction) == pytest.approx(expected)


def test_a_percentile_of_no_value_is_refused() -> None:
    with pytest.raises(ValueError, match="at least one"):
        percentile([], 0.5)


@pytest.mark.parametrize("fraction", [-0.1, 1.1])
def test_a_percentile_outside_zero_to_one_is_refused(fraction: float) -> None:
    with pytest.raises(ValueError, match="0 to 1"):
        percentile([1.0, 2.0], fraction)


def test_a_summary_has_the_count_the_percentiles_the_slowest_and_the_mean() -> None:
    summary = summarise([0.030, 0.010, 0.020, 0.040])

    assert summary.count == 4
    assert summary.p50 == pytest.approx(0.025)
    assert summary.p95 == pytest.approx(0.0385)
    assert summary.p99 == pytest.approx(0.0397)
    assert summary.maximum == 0.040
    assert summary.mean == pytest.approx(0.025)


def test_a_summary_reads_any_iterable_and_ignores_the_order() -> None:
    assert summarise(iter([3.0, 1.0, 2.0])) == summarise([1.0, 2.0, 3.0])


def test_a_summary_of_no_value_is_refused() -> None:
    with pytest.raises(ValueError, match="at least one"):
        summarise([])


def test_a_summary_is_read_in_milliseconds() -> None:
    summary = summarise([0.002, 0.004])

    assert summary.milliseconds("p50") == pytest.approx(3.0)
    assert summary.milliseconds("maximum") == pytest.approx(4.0)
    assert summary.milliseconds("mean") == pytest.approx(3.0)


def test_a_figure_that_a_summary_lacks_is_refused() -> None:
    with pytest.raises(ValueError, match="not a figure"):
        summarise([1.0]).milliseconds("count")


@given(st.lists(FLOATS, min_size=1, max_size=50))
def test_the_percentiles_are_ordered_and_within_the_values(values: list[float]) -> None:
    summary: Summary = summarise(values)

    assert min(values) <= summary.p50 <= summary.p95 <= summary.p99 <= summary.maximum
    assert summary.maximum == max(values)
    assert min(values) - 1e-6 <= summary.mean <= max(values) + 1e-6
