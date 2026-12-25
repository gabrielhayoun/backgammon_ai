"""Counting a call and naming a client at the edge (spec BG-52, U007)."""

from datetime import timedelta

import pytest
from server_builders import NOW
from server_fakes import ManualClock

from backgammon_server.api.limits import UNKNOWN_CLIENT, admit, client_key
from backgammon_server.application import RateLimitedError
from backgammon_server.infrastructure.limits import InMemoryRateLimiter


def a_limit(limit: int, clock: ManualClock) -> InMemoryRateLimiter:
    return InMemoryRateLimiter(limit=limit, window=timedelta(minutes=1), clock=clock)


def test_a_call_within_the_limit_is_counted_and_goes_on() -> None:
    limiter = a_limit(2, ManualClock(NOW))

    admit(limiter, "key", what="calls")
    admit(limiter, "key", what="calls")

    assert limiter.acquire("key") is not None


def test_a_call_past_the_limit_is_refused_with_the_wait_and_its_own_words() -> None:
    clock = ManualClock(NOW)
    limiter = a_limit(1, clock)
    admit(limiter, "key", what="calls from this guest")
    clock.advance(timedelta(seconds=20))

    with pytest.raises(RateLimitedError) as refused:
        admit(limiter, "key", what="calls from this guest")

    assert refused.value.retry_after == timedelta(seconds=40)
    assert str(refused.value) == "too many calls from this guest: call again in 40 s"


def test_a_wait_under_a_second_is_told_as_one_second() -> None:
    clock = ManualClock(NOW)
    limiter = a_limit(1, clock)
    admit(limiter, "key", what="calls")
    clock.advance(timedelta(minutes=1) - timedelta(milliseconds=200))

    with pytest.raises(RateLimitedError, match="call again in 1 s"):
        admit(limiter, "key", what="calls")


def test_a_refused_call_is_not_counted() -> None:
    clock = ManualClock(NOW)
    limiter = a_limit(1, clock)
    admit(limiter, "key", what="calls")
    for _ in range(5):
        with pytest.raises(RateLimitedError):
            admit(limiter, "key", what="calls")

    clock.advance(timedelta(minutes=1))

    admit(limiter, "key", what="calls")


@pytest.mark.parametrize(
    ("host", "key"),
    [
        ("203.0.113.7", "203.0.113.7"),
        ("::ffff:203.0.113.7", "203.0.113.7"),
        ("2001:db8:1:2:aaaa:bbbb:cccc:dddd", "2001:db8:1:2::/64"),
        ("2001:db8:1:2::1", "2001:db8:1:2::/64"),
        ("2001:db8:1:3::1", "2001:db8:1:3::/64"),
        ("::1", "::/64"),
        ("testclient", UNKNOWN_CLIENT),
        ("", UNKNOWN_CLIENT),
        (None, UNKNOWN_CLIENT),
    ],
)
def test_a_client_is_named_by_its_address_or_its_ipv6_network(
    host: str | None, key: str
) -> None:
    assert client_key(host) == key
