"""Use case: create a guest, a real user behind a session (FR-201).

A visitor plays straight away: the delivery layer creates a guest for it, puts the
session's id in a cookie (BG-23), and resolves it on every later request
(:class:`~backgammon_server.application.resolve_principal.ResolvePrincipal`). Guests are
players, unrated, and named after their id until M3 lets them choose a name.

The store keeps the hash of the session's id, never the id (ADR-010): the id travels
once, in the :class:`~backgammon_server.application.identity.SessionGrant` the use case
returns, to the cookie.
"""

from dataclasses import dataclass

from backgammon_server.application.identity import (
    Principal,
    Role,
    Session,
    SessionGrant,
    SessionPolicy,
    User,
    UserKind,
)
from backgammon_server.application.ids import UserId
from backgammon_server.application.ports import (
    Clock,
    IdSource,
    SessionHasher,
    UnitOfWorkFactory,
)

__all__ = ["CreateGuest", "GuestSession"]


@dataclass(frozen=True, slots=True, kw_only=True)
class GuestSession:
    """A new guest, and the session that stands for it.

    :param principal: The guest, as the use cases will see it.
    :param session: Its session as the store keeps it: the hash of the id, no more.
    :param grant: What the delivery layer puts in the cookie: the session's id, and how
        long the cookie lives.
    """

    principal: Principal
    session: Session
    grant: SessionGrant


class CreateGuest:
    """Create a guest user and a session for it, in one unit of work.

    :param unit_of_work: Opens the unit of work.
    :param clock: Gives the creation time.
    :param ids: Gives the user's and the session's ids.
    :param hasher: Hashes the session's id, which the store keeps instead of it.
    :param policy: How long the session lasts; the default policy unless given.
    """

    __slots__ = ("_clock", "_hasher", "_ids", "_policy", "_unit_of_work")

    def __init__(
        self,
        *,
        unit_of_work: UnitOfWorkFactory,
        clock: Clock,
        ids: IdSource,
        hasher: SessionHasher,
        policy: SessionPolicy | None = None,
    ) -> None:
        """Keep the ports and the policy."""
        self._unit_of_work = unit_of_work
        self._clock = clock
        self._ids = ids
        self._hasher = hasher
        self._policy = SessionPolicy() if policy is None else policy

    async def execute(self) -> GuestSession:
        """Create the guest and its session, and commit them together.

        :return: The guest's principal, its stored session, and the cookie's grant.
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
        session_id = self._ids.new_session_id()
        session = Session(
            token_hash=self._hasher.fingerprint(session_id),
            user_id=user_id,
            created_at=now,
            expires_at=self._policy.expiry_from(now),
        )
        async with self._unit_of_work() as uow:
            await uow.users.add(user)
            await uow.sessions.add(session)
            await uow.commit()
        return GuestSession(
            principal=Principal.of(user),
            session=session,
            grant=SessionGrant(secret=session_id, max_age=self._policy.lifetime),
        )


def _guest_name(user_id: UserId) -> str:
    """Name a guest after the end of its id, which is random: ``Guest 7F3A``."""
    return f"Guest {user_id[-4:].upper()}"
