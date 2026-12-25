"""The in-memory rate limiter on a manual clock (spec BG-50, F012, U002, Q010)."""

from datetime import timedelta
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st
from server_builders import NOW
from server_fakes import ManualClock

from backgammon_server.application.ports import RateLimiter
from backgammon_server.infrastructure.limits import InMemoryRateLimiter

MINUTE: Final = timedelta(minutes=1)


def a_limiter(
    limit: int = 3, window: timedelta = MINUTE
) -> tuple[InMemoryRateLimiter, ManualClock]:
    clock = ManualClock(NOW)
    return InMemoryRateLimiter(limit=limit, window=window, clock=clock), clock


def test_the_limiter_is_a_rate_limiter() -> None:
    limiter: RateLimiter = a_limiter()[0]

    assert limiter.acquire("t-1") is None


def test_a_key_makes_its_limit_of_calls_then_waits_for_the_oldest_to_leave() -> None:
    limiter, clock = a_limiter()
    for seconds in (0, 10, 20):
        clock.advance(timedelta(seconds=seconds) - (clock.now() - NOW))
        assert limiter.acquire("t-1") is None

    clock.advance(timedelta(seconds=5))

    assert limiter.acquire("t-1") == timedelta(seconds=35)


def test_a_call_is_admitted_again_once_the_oldest_left_the_window() -> None:
    limiter, clock = a_limiter(limit=2)
    limiter.acquire("t-1")
    clock.advance(timedelta(seconds=30))
    limiter.acquire("t-1")
    assert limiter.acquire("t-1") == timedelta(seconds=30)

    clock.advance(timedelta(seconds=30))

    assert limiter.acquire("t-1") is None
    assert limiter.acquire("t-1") == timedelta(seconds=30)


def test_a_refused_call_is_not_counted() -> None:
    limiter, clock = a_limiter(limit=1)
    limiter.acquire("t-1")
    for _ in range(5):
        clock.advance(timedelta(seconds=10))
        assert limiter.acquire("t-1") is not None

    clock.advance(timedelta(seconds=10))

    assert limiter.acquire("t-1") is None


def test_keys_are_counted_apart() -> None:
    limiter, _ = a_limiter(limit=1)

    assert limiter.acquire("t-1") is None
    assert limiter.acquire("t-2") is None
    assert limiter.acquire("t-1") == MINUTE
    assert limiter.acquire("t-2") == MINUTE


def test_keys_whose_calls_left_the_window_are_forgotten() -> None:
    limiter, clock = a_limiter()
    for number in range(100):
        limiter.acquire(f"address-{number}")
    clock.advance(timedelta(seconds=30))
    limiter.acquire("address-recent")
    assert len(limiter) == 101

    clock.advance(timedelta(seconds=30))
    limiter.acquire("address-new")

    assert len(limiter) == 2


@pytest.mark.parametrize(
    ("limit", "window", "expected"),
    [
        (0, MINUTE, "at least one call"),
        (1, timedelta(0), "positive time"),
        (1, -MINUTE, "positive time"),
    ],
)
def test_a_limit_admits_a_call_in_a_positive_window(
    limit: int, window: timedelta, expected: str
) -> None:
    with pytest.raises(ValueError, match=expected):
        InMemoryRateLimiter(limit=limit, window=window, clock=ManualClock(NOW))


@given(
    limit=st.integers(min_value=1, max_value=5),
    steps=st.lists(st.integers(min_value=0, max_value=40), max_size=40),
)
def test_no_window_ever_holds_more_than_the_limit(limit: int, steps: list[int]) -> None:
    limiter, clock = a_limiter(limit=limit)
    admitted: list[timedelta] = []

    for step in steps:
        clock.advance(timedelta(seconds=step))
        elapsed = clock.now() - NOW
        wait = limiter.acquire("t-1")
        recent = [at for at in admitted if at > elapsed - MINUTE]
        if wait is None:
            assert len(recent) < limit
            admitted.append(elapsed)
        else:
            assert len(recent) == limit
            assert wait == recent[0] - (elapsed - MINUTE)
            assert timedelta(0) < wait <= MINUTE
