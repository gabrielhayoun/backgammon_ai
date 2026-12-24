"""Use case: create a guest, a real user behind a session (FR-201).

A visitor plays straight away: the delivery layer creates a guest for it, puts the
session's id in a cookie (BG-23), and resolves it on every later request
(:class:`~backgammon_server.application.resolve_principal.ResolvePrincipal`). Guests are
players, unrated, and named after their id until M3 lets them choose a name.
"""

from dataclasses import dataclass
from datetime import timedelta
from typing import Final

from backgammon_server.application.identity import (
    Principal,
    Role,
    Session,
    User,
    UserKind,
)
from backgammon_server.application.ids import UserId
from backgammon_server.application.ports import Clock, IdSource, UnitOfWorkFactory

__all__ = ["DEFAULT_SESSION_LIFETIME", "CreateGuest", "GuestSession"]

DEFAULT_SESSION_LIFETIME: Final = timedelta(days=30)
"""How long a guest's session stays valid unless the composition root says otherwise."""


@dataclass(frozen=True, slots=True, kw_only=True)
class GuestSession:
    """A new guest, and the session that stands for it.

    :param principal: The guest, as the use cases will see it.
    :param session: Its session; the delivery layer puts its id in a cookie.
    """

    principal: Principal
    session: Session


class CreateGuest:
    """Create a guest user and a session for it, in one unit of work.

    :param unit_of_work: Opens the unit of work.
    :param clock: Gives the creation time.
    :param ids: Gives the user's and the session's ids.
    :param session_lifetime: How long the session stays valid; positive.
    :raises ValueError: If ``session_lifetime`` is not positive.
    """

    __slots__ = ("_clock", "_ids", "_session_lifetime", "_unit_of_work")

    def __init__(
        self,
        *,
        unit_of_work: UnitOfWorkFactory,
        clock: Clock,
        ids: IdSource,
        session_lifetime: timedelta = DEFAULT_SESSION_LIFETIME,
    ) -> None:
        """Keep the ports, and check the session lifetime."""
        if session_lifetime <= timedelta(0):
            msg = f"a session lifetime is positive, not {session_lifetime}"
            raise ValueError(msg)
        self._unit_of_work = unit_of_work
        self._clock = clock
        self._ids = ids
        self._session_lifetime = session_lifetime

    async def execute(self) -> GuestSession:
        """Create the guest and its session, and commit them together.

        :return: The guest's principal and its session.
        """
        now = self._clock.now()
        user_id = self._ids.new_user_id()
        user = User(
            id=user_id,
            kind=UserKind.GUEST,
            display_name=_guest_name(user_id),
            roles=frozenset({Role.PLAYER}),
            created_at=now,
        )
        session = Session(
            id=self._ids.new_session_id(),
            user_id=user_id,
            created_at=now,
            expires_at=now + self._session_lifetime,
        )
        async with self._unit_of_work() as uow:
            await uow.users.add(user)
            await uow.sessions.add(session)
            await uow.commit()
        return GuestSession(principal=Principal.of(user), session=session)


def _guest_name(user_id: UserId) -> str:
    """Name a guest after the end of its id, which is random: ``Guest 7F3A``."""
    return f"Guest {user_id[-4:].upper()}"
