"""Use case: resolve a session id to the principal of its user.

Every browser request and WebSocket connection carries a session id in its cookie; the
delivery layer turns it into a principal here before calling any other use case, and
answers 401 when this refuses (BG-23, BG-24).

The id is hashed first (ADR-010): the store is keyed by the hash, so it never sees the
id, and the lookup compares the digests in constant time. A refusal never repeats the
id.

A session slides (BG-52): :meth:`ResolvePrincipal.execute_and_renew` extends a session
in use to its full lifetime, at most once per
:attr:`~backgammon_server.application.identity.SessionPolicy.renewal`, and tells the
delivery layer to write the cookie again. The match socket calls
:meth:`~ResolvePrincipal.execute`, which never extends: a handshake cannot set the
cookie, and a session that slid without its cookie would outlive the cookie that
carries it.
"""

import hmac

from backgammon_server.application.errors import (
    SessionExpiredError,
    SessionNotFoundError,
)
from backgammon_server.application.identity import (
    Principal,
    ResolvedSession,
    SessionGrant,
    SessionPolicy,
)
from backgammon_server.application.ids import SessionId
from backgammon_server.application.ports import (
    Clock,
    SessionHasher,
    UnitOfWorkFactory,
)

__all__ = ["ResolvePrincipal"]


class ResolvePrincipal:
    """Find who stands behind a session id.

    :param unit_of_work: Opens the unit of work.
    :param clock: Tells whether the session has expired, and when it slides.
    :param hasher: Hashes the id, which the store never sees.
    :param policy: How a session slides; the default policy unless given.
    """

    __slots__ = ("_clock", "_hasher", "_policy", "_unit_of_work")

    def __init__(
        self,
        *,
        unit_of_work: UnitOfWorkFactory,
        clock: Clock,
        hasher: SessionHasher,
        policy: SessionPolicy | None = None,
    ) -> None:
        """Keep the ports and the policy."""
        self._unit_of_work = unit_of_work
        self._clock = clock
        self._hasher = hasher
        self._policy = SessionPolicy() if policy is None else policy

    async def execute(self, session_id: SessionId) -> Principal:
        """Return the principal of the session's user, without extending the session.

        :param session_id: The id the client presented.
        :raises SessionNotFoundError: If no session has this id, or its user is gone.
        :raises SessionExpiredError: If the session has expired.
        """
        return (await self._resolve(session_id, renew=False)).principal

    async def execute_and_renew(self, session_id: SessionId) -> ResolvedSession:
        """Return the principal of the session's user, extending the session if due.

        The extension is committed before this returns, so a session that slid is
        extended for every request that follows.

        :param session_id: The id the client presented.
        :return: The principal, and the cookie to write again when the session slid.
        :raises SessionNotFoundError: If no session has this id, or its user is gone.
        :raises SessionExpiredError: If the session has expired: it is never revived.
        """
        return await self._resolve(session_id, renew=True)

    async def _resolve(self, session_id: SessionId, *, renew: bool) -> ResolvedSession:
        """Find the session, and extend it when asked to and when it is due."""
        digest = self._hasher.fingerprint(session_id)
        grant: SessionGrant | None = None
        async with self._unit_of_work() as uow:
            session = await uow.sessions.get(digest)
            user = None if session is None else await uow.users.get(session.user_id)
            if (
                session is None
                or user is None
                or not hmac.compare_digest(session.token_hash.encode(), digest.encode())
            ):
                msg = "no session matches this id: start a guest session"
                raise SessionNotFoundError(msg)
            now = self._clock.now()
            if session.is_expired(now):
                msg = f"the session expired at {session.expires_at.isoformat()}"
                raise SessionExpiredError(msg)
            if renew and self._policy.is_due(session, now):
                await uow.sessions.extend(
                    digest, expires_at=self._policy.expiry_from(now)
                )
                await uow.commit()
                grant = SessionGrant(secret=session_id, max_age=self._policy.lifetime)
        return ResolvedSession(principal=Principal.of(user), grant=grant)
