"""The system clock, in UTC."""

from datetime import UTC, datetime

__all__ = ["SystemClock"]


class SystemClock:
    """The time of the machine, timezone-aware, in UTC.

    >>> SystemClock().now().tzinfo
    datetime.timezone.utc
    """

    __slots__ = ()

    def now(self) -> datetime:
        """Return the current time in UTC."""
        return datetime.now(UTC)
