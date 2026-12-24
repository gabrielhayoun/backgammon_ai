"""Use case: resolve a session id to the principal of its user.

Every browser request and WebSocket connection carries a session id in its cookie; the
delivery layer turns it into a principal here before calling any other use case, and
answers 401 when this refuses (BG-23, BG-24).
"""

from backgammon_server.application.errors import (
    SessionExpiredError,
    SessionNotFoundError,
)
from backgammon_server.application.identity import Principal
from backgammon_server.application.ids import SessionId
from backgammon_server.application.ports import Clock, UnitOfWorkFactory

__all__ = ["ResolvePrincipal"]


class ResolvePrincipal:
    """Find who stands behind a session id.

    :param unit_of_work: Opens the unit of work.
    :param clock: Tells whether the session has expired.
    """

    __slots__ = ("_clock", "_unit_of_work")

    def __init__(self, *, unit_of_work: UnitOfWorkFactory, clock: Clock) -> None:
        """Keep the ports."""
        self._unit_of_work = unit_of_work
        self._clock = clock

    async def execute(self, session_id: SessionId) -> Principal:
        """Return the principal of the session's user.

        :param session_id: The id the client presented.
        :raises SessionNotFoundError: If no session has this id, or its user is gone.
        :raises SessionExpiredError: If the session has expired.
        """
        async with self._unit_of_work() as uow:
            session = await uow.sessions.get(session_id)
            user = None if session is None else await uow.users.get(session.user_id)
        if session is None or user is None:
            msg = "no session matches this id: sign in again or start as a guest"
            raise SessionNotFoundError(msg)
        if session.is_expired(self._clock.now()):
            msg = f"the session expired at {session.expires_at.isoformat()}"
            raise SessionExpiredError(msg)
        return Principal.of(user)
