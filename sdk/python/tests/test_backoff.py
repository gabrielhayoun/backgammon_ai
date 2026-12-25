"""The wait between two attempts to reconnect (BG-51, F003, L006)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from backgammon_bot.backoff import Backoff


def test_the_wait_doubles_with_each_attempt() -> None:
    backoff = Backoff(initial=0.5, factor=2.0, maximum=30.0, jitter=0.0)

    assert [backoff.delay(n) for n in range(4)] == [0.5, 1.0, 2.0, 4.0]


def test_the_wait_never_passes_the_maximum() -> None:
    backoff = Backoff(initial=1.0, factor=10.0, maximum=30.0, jitter=0.0)

    assert [backoff.delay(n) for n in (1, 2, 3, 500)] == [10.0, 30.0, 30.0, 30.0]


def test_a_factor_that_overflows_waits_the_maximum() -> None:
    backoff = Backoff(initial=1.0, factor=1e300, maximum=30.0, jitter=0.0)

    assert backoff.delay(60) == 30.0


def test_jitter_shortens_the_wait_by_up_to_its_share() -> None:
    backoff = Backoff(initial=4.0, factor=2.0, maximum=30.0, jitter=0.25)

    assert backoff.delay(0, 0.0) == 4.0
    assert backoff.delay(0, 0.5) == 3.5
    assert backoff.delay(0, 1.0) == 3.0


def test_the_default_waits_half_a_second_first() -> None:
    assert Backoff().delay(0) == 0.5


@pytest.mark.parametrize(
    "arguments",
    [
        {"initial": 0.0},
        {"initial": -1.0},
        {"factor": 0.5},
        {"initial": 2.0, "maximum": 1.0},
        {"jitter": -0.1},
        {"jitter": 1.5},
    ],
)
def test_a_backoff_that_cannot_work_is_refused(arguments: dict[str, float]) -> None:
    with pytest.raises(ValueError, match="backoff"):
        Backoff(**arguments)


@given(
    initial=st.floats(min_value=0.01, max_value=5.0),
    factor=st.floats(min_value=1.0, max_value=4.0),
    extra=st.floats(min_value=0.0, max_value=60.0),
    jitter=st.floats(min_value=0.0, max_value=1.0),
    attempt=st.integers(min_value=0, max_value=5_000),
    unit=st.floats(min_value=0.0, max_value=0.999),
)
def test_a_wait_is_never_negative_nor_above_the_maximum(  # noqa: PLR0913
    *,
    initial: float,
    factor: float,
    extra: float,
    jitter: float,
    attempt: int,
    unit: float,
) -> None:
    backoff = Backoff(
        initial=initial, factor=factor, maximum=initial + extra, jitter=jitter
    )

    waited = backoff.delay(attempt, unit)

    assert 0.0 <= waited <= backoff.maximum
    unjittered = backoff.delay(attempt)
    assert waited >= unjittered * (1.0 - jitter) - 1e-9
