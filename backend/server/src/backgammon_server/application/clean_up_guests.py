"""Use case: remove the guests that never played and whose sessions are long gone.

A guest is a user behind a cookie, and nothing stops a visitor from making one and
never playing, or from clearing its cookies and starting over (ADR-010). The guests that
never started a match, and whose sessions expired more than the retention ago, have no
way back in and own nothing: the operator's clean-up removes them, with their sessions,
and says how many (BG-52, PRD OQ-06).

A guest with any match is never removed, however old its sessions: its user, its
matches, their logs and their history stay, which is what a history or a replay needs.
Neither is a bot. The unit of work's repositories decide who is idle
(:meth:`~backgammon_server.application.ports.UserRepository.remove_idle_guests`); this
use case fixes the cutoff and reports.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from backgammon_server.application.ports import Clock, UnitOfWorkFactory

__all__ = ["CleanUpGuests", "CleanUpReport"]


@dataclass(frozen=True, slots=True, kw_only=True)
class CleanUpReport:
    """What one run of the clean-up removed.

    :param guests: How many guests.
    :param sessions: How many sessions, theirs.
    :param cutoff: The time before which a session had to expire for its guest to go.
    """

    guests: int
    sessions: int
    cutoff: datetime


class CleanUpGuests:
    """Remove the idle guests, in one unit of work.

    :param unit_of_work: Opens the unit of work.
    :param clock: Tells now, from which the retention counts back.
    :param retention: How long a guest's last session must have been expired for the
        guest to go; positive.
    :raises ValueError: If ``retention`` is not positive.
    """

    __slots__ = ("_clock", "_retention", "_unit_of_work")

    def __init__(
        self, *, unit_of_work: UnitOfWorkFactory, clock: Clock, retention: timedelta
    ) -> None:
        """Keep the ports, and check the retention."""
        if retention <= timedelta(0):
            msg = f"the retention of a guest is a positive time, not {retention}"
            raise ValueError(msg)
        self._unit_of_work = unit_of_work
        self._clock = clock
        self._retention = retention

    async def execute(self) -> CleanUpReport:
        """Remove the idle guests, and commit.

        :return: How many guests and sessions went, and the cutoff it used.
        """
        cutoff = self._clock.now() - self._retention
        async with self._unit_of_work() as uow:
            removed = await uow.users.remove_idle_guests(session_expired_before=cutoff)
            await uow.commit()
        return CleanUpReport(
            guests=removed.guests, sessions=removed.sessions, cutoff=cutoff
        )
