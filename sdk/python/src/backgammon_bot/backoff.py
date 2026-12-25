"""How long a runner waits before it tries to reconnect (BG-51, F003).

Each failed attempt waits longer than the last, up to a ceiling, so that a server that
is down is not hammered and a fleet of bots does not come back all at once.

>>> backoff = Backoff(initial=1.0, factor=2.0, maximum=10.0, jitter=0.0)
>>> [backoff.delay(attempt) for attempt in range(5)]
[1.0, 2.0, 4.0, 8.0, 10.0]
"""

from dataclasses import dataclass

__all__ = ["Backoff"]

_MOST_DOUBLINGS = 64
"""Past this many attempts the wait is the maximum anyway; it keeps ``factor ** n`` from
overflowing."""


@dataclass(frozen=True, slots=True)
class Backoff:
    """An exponential wait with a ceiling and a little jitter.

    :param initial: The wait before the first retry, in seconds.
    :param factor: What each wait is multiplied by to give the next; at least 1.
    :param maximum: The longest wait, in seconds.
    :param jitter: The share of a wait that chance may take away, from 0 (none) to 1.
    :raises ValueError: If the numbers cannot make a wait.
    """

    initial: float = 0.5
    factor: float = 2.0
    maximum: float = 30.0
    jitter: float = 0.25

    def __post_init__(self) -> None:
        """Refuse numbers that cannot make a wait."""
        if self.initial <= 0 or self.factor < 1 or self.maximum < self.initial:
            msg = (
                "a backoff needs an initial wait above 0, a factor of at least 1 and a "
                "maximum of at least the initial wait"
            )
            raise ValueError(msg)
        if not 0 <= self.jitter <= 1:
            msg = "a backoff's jitter is a share from 0 to 1"
            raise ValueError(msg)

    def delay(self, attempt: int, unit: float = 0.0) -> float:
        """Return the seconds to wait before the retry after ``attempt`` failures.

        :param attempt: How many attempts have failed in a row; 0 for the first
            retry.
        :param unit: A random number from 0 up to, not including, 1, which takes up to
            ``jitter`` of the wait away; 0 by default, which waits the whole time.
        """
        try:
            grown = self.initial * self.factor ** min(attempt, _MOST_DOUBLINGS)
        except OverflowError:
            grown = self.maximum
        return min(self.maximum, grown) * (1.0 - self.jitter * unit)
