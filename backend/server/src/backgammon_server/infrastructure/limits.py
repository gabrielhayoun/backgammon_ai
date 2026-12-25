"""The rate limiter: counts calls under each key in a sliding window, in memory.

:class:`InMemoryRateLimiter` implements the application's ``RateLimiter`` port (BG-50):
at most ``limit`` calls under a key in any window of ``window``, measured on an injected
clock, so tests move time by hand. It keeps the times of each key's calls still in the
window (a sliding window log): exact, and at most ``limit`` times per key. A key whose
calls have all left the window is forgotten on a later call, oldest first, so a stream
of new keys (BG-52 keys guest creation by client address) cannot grow it for ever.

The server runs as one instance (ADR-005), so the counts live in its memory and a
restart forgets them.

>>> from datetime import UTC, datetime
>>> class Frozen:
...     def now(self) -> datetime:
...         return datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
>>> limiter = InMemoryRateLimiter(limit=2, window=timedelta(minutes=1), clock=Frozen())
>>> limiter.acquire("t-1"), limiter.acquire("t-1"), limiter.acquire("t-1")
(None, None, datetime.timedelta(seconds=60))
>>> limiter.acquire("t-2") is None
True
"""

from collections import OrderedDict, deque
from datetime import datetime, timedelta

from backgammon_server.application.ports import Clock

__all__ = ["InMemoryRateLimiter"]


class InMemoryRateLimiter:
    """At most ``limit`` calls under each key in any window of ``window``.

    :param limit: How many calls a key may make in a window; at least 1.
    :param window: How long a call counts; positive.
    :param clock: The time the calls are measured on.
    :raises ValueError: If ``limit`` is below 1, or ``window`` is not positive.
    """

    __slots__ = ("_calls", "_clock", "_limit", "_window")

    def __init__(self, *, limit: int, window: timedelta, clock: Clock) -> None:
        """Keep the limit and the clock; no key has called yet."""
        if limit < 1:
            msg = f"a rate limit admits at least one call, not {limit}"
            raise ValueError(msg)
        if window <= timedelta(0):
            msg = f"a rate limit's window is a positive time, not {window}"
            raise ValueError(msg)
        self._limit = limit
        self._window = window
        self._clock = clock
        self._calls: OrderedDict[str, deque[datetime]] = OrderedDict()

    def __len__(self) -> int:
        """Return how many keys the limiter remembers calls of."""
        return len(self._calls)

    def acquire(self, key: str) -> timedelta | None:
        """Count one call under ``key``, if the limit admits it.

        :param key: Whose calls are counted together.
        :return: ``None`` when the call is admitted, and counted; otherwise how long
            until the oldest counted call leaves the window, and nothing is counted.
        """
        now = self._clock.now()
        since = now - self._window
        self._forget_idle_keys(since)
        calls = self._calls.get(key)
        if calls is None:
            calls = self._calls[key] = deque()
        while calls and calls[0] <= since:
            calls.popleft()
        if len(calls) >= self._limit:
            return calls[0] - since
        calls.append(now)
        self._calls.move_to_end(key)
        return None

    def _forget_idle_keys(self, since: datetime) -> None:
        """Forget the keys whose every call left the window, oldest first.

        The keys are ordered by their last admitted call, so the first key that still
        has a call in the window ends the search.
        """
        while self._calls:
            key, calls = next(iter(self._calls.items()))
            if calls and calls[-1] > since:
                return
            del self._calls[key]
