"""Resolving a session to the principal of its user, and sliding it (BG-23, BG-52)."""

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st
from server_builders import NOW, run_async
from server_fakes import JournalingUnitOfWork, WrappedUnitOfWork
from server_harness import Harness
from server_sessions import OverlapMeter

from backgammon_server.application.errors import (
    SessionExpiredError,
    SessionNotFoundError,
)
from backgammon_server.application.identity import (
    Session,
    SessionGrant,
    SessionPolicy,
)
from backgammon_server.application.ids import SessionId, TokenHash, UserId
from backgammon_server.application.ports import (
    SessionRepository,
    UnitOfWork,
    UnitOfWorkFactory,
)

DAY = timedelta(days=1)
POLICY = SessionPolicy(lifetime=30 * DAY, renewal=DAY)


async def expiry_of(harness: Harness, session: Session) -> datetime:
    async with harness.database.unit_of_work() as uow:
        stored = await uow.sessions.get(session.token_hash)
    assert stored is not None
    return stored.expires_at


# --------------------------------------------------------------------- resolving


@run_async
async def test_a_valid_session_resolves_to_its_users_principal() -> None:
    harness = Harness()
    guest = await harness.create_guest.execute()

    principal = await harness.resolve_principal.execute(guest.grant.secret)

    assert principal == guest.principal


@run_async
async def test_an_unknown_session_is_refused() -> None:
    harness = Harness()

    with pytest.raises(SessionNotFoundError, match="no session"):
        await harness.resolve_principal.execute(SessionId("forged"))


@run_async
async def test_a_hash_is_not_a_session_id() -> None:
    harness = Harness()
    guest = await harness.create_guest.execute()

    with pytest.raises(SessionNotFoundError):
        await harness.resolve_principal.execute(SessionId(guest.session.token_hash))


@run_async
async def test_a_session_whose_user_is_gone_is_refused() -> None:
    harness = Harness()
    dangling = Session(
        token_hash=harness.hasher.fingerprint("s-9"),
        user_id=UserId("ghost"),
        created_at=NOW,
        expires_at=NOW + DAY,
    )
    async with harness.database.unit_of_work() as uow:
        await uow.sessions.add(dangling)
        await uow.commit()

    with pytest.raises(SessionNotFoundError):
        await harness.resolve_principal.execute(SessionId("s-9"))


@run_async
async def test_a_session_is_valid_until_its_expiry_and_refused_from_then_on() -> None:
    harness = Harness()
    guest = await harness.create_guest.execute()
    secret = guest.grant.secret
    lifetime = guest.session.expires_at - NOW

    harness.clock.advance(lifetime - timedelta(seconds=1))
    assert await harness.resolve_principal.execute(secret) == guest.principal

    harness.clock.advance(timedelta(seconds=1))
    with pytest.raises(SessionExpiredError, match="expired at"):
        await harness.resolve_principal.execute(secret)


class LooseSessions:
    """A store that answers every lookup with the same session, whatever its key."""

    def __init__(self, inner: SessionRepository) -> None:
        self._inner = inner

    async def add(self, session: Session) -> None:
        await self._inner.add(session)

    async def get(self, token_hash: TokenHash) -> Session | None:
        found = await self._inner.get(token_hash)
        return None if found is None else replace(found, token_hash=TokenHash("0" * 64))

    async def extend(self, token_hash: TokenHash, *, expires_at: datetime) -> None:
        await self._inner.extend(token_hash, expires_at=expires_at)


class LooseUnitOfWork(WrappedUnitOfWork):
    @property
    def sessions(self) -> SessionRepository:
        return LooseSessions(self._inner.sessions)


@run_async
async def test_a_store_that_matches_loosely_cannot_open_a_session() -> None:
    def loose(factory: UnitOfWorkFactory) -> UnitOfWorkFactory:
        def open_unit() -> UnitOfWork:
            async def nothing() -> None: ...

            return LooseUnitOfWork(
                factory(), before_commit=nothing, after_commit=lambda: None
            )

        return open_unit

    harness = Harness(wrap=loose)
    guest = await harness.create_guest.execute()

    with pytest.raises(SessionNotFoundError) as refused:
        await harness.resolve_principal.execute(guest.grant.secret)

    assert guest.grant.secret not in str(refused.value)


# --------------------------------------------------------------------- sliding


@run_async
async def test_a_session_used_within_the_interval_costs_no_write() -> None:
    journal: list[str] = []
    harness = Harness(
        policy=POLICY, wrap=lambda factory: JournalingUnitOfWork(factory, journal)
    )
    guest = await harness.create_guest.execute()
    journal.clear()
    harness.clock.advance(DAY - timedelta(seconds=1))

    resolved = await harness.resolve_principal.execute_and_renew(guest.grant.secret)

    assert resolved.principal == guest.principal
    assert resolved.grant is None
    assert journal == []
    assert await expiry_of(harness, guest.session) == guest.session.expires_at


@run_async
async def test_a_session_used_after_the_interval_is_extended_to_its_full_lifetime() -> (
    None
):
    harness = Harness(policy=POLICY)
    guest = await harness.create_guest.execute()
    harness.clock.advance(DAY)

    resolved = await harness.resolve_principal.execute_and_renew(guest.grant.secret)

    assert resolved.principal == guest.principal
    assert resolved.grant == SessionGrant(secret=guest.grant.secret, max_age=30 * DAY)
    assert await expiry_of(harness, guest.session) == NOW + 31 * DAY


@run_async
async def test_a_session_slides_once_per_interval_for_as_long_as_it_is_used() -> None:
    harness = Harness(policy=POLICY)
    guest = await harness.create_guest.execute()
    secret = guest.grant.secret
    slid = 0

    for _ in range(100):
        harness.clock.advance(timedelta(hours=6))
        resolved = await harness.resolve_principal.execute_and_renew(secret)
        slid += resolved.grant is not None

    assert slid == 25
    assert await expiry_of(harness, guest.session) > NOW + 30 * DAY


@run_async
async def test_a_session_that_is_not_used_for_its_lifetime_is_lost() -> None:
    harness = Harness(policy=POLICY)
    guest = await harness.create_guest.execute()
    harness.clock.advance(15 * DAY)
    await harness.resolve_principal.execute_and_renew(guest.grant.secret)
    harness.clock.advance(30 * DAY)

    with pytest.raises(SessionExpiredError):
        await harness.resolve_principal.execute_and_renew(guest.grant.secret)


@run_async
async def test_an_expired_session_is_never_revived() -> None:
    harness = Harness(policy=POLICY)
    guest = await harness.create_guest.execute()
    harness.clock.advance(30 * DAY)

    with pytest.raises(SessionExpiredError):
        await harness.resolve_principal.execute_and_renew(guest.grant.secret)

    assert await expiry_of(harness, guest.session) == guest.session.expires_at


@run_async
async def test_reading_a_session_for_a_socket_never_slides_it() -> None:
    harness = Harness(policy=POLICY)
    guest = await harness.create_guest.execute()
    harness.clock.advance(10 * DAY)

    await harness.resolve_principal.execute(guest.grant.secret)

    assert await expiry_of(harness, guest.session) == guest.session.expires_at


@run_async
async def test_an_unknown_session_is_not_renewed() -> None:
    harness = Harness()

    with pytest.raises(SessionNotFoundError):
        await harness.resolve_principal.execute_and_renew(SessionId("forged"))


@run_async
async def test_two_requests_that_find_the_session_due_extend_it_to_the_same_time() -> (
    None
):
    meter = OverlapMeter()
    harness = Harness(policy=POLICY, wrap=meter.wrap)
    guest = await harness.create_guest.execute()
    harness.clock.advance(DAY)

    first, second = await asyncio.gather(
        harness.resolve_principal.execute_and_renew(guest.grant.secret),
        harness.resolve_principal.execute_and_renew(guest.grant.secret),
    )

    assert meter.most == 2
    assert first.grant == second.grant
    assert first.grant is not None
    assert await expiry_of(harness, guest.session) == NOW + 31 * DAY


# --------------------------------------------------------------------- the policy


@given(
    lifetime=st.integers(min_value=2, max_value=10_000),
    renewal_share=st.floats(min_value=0.01, max_value=0.99),
    elapsed=st.integers(min_value=0, max_value=20_000),
)
def test_a_session_is_due_exactly_one_interval_after_its_last_extension(
    lifetime: int, renewal_share: float, elapsed: int
) -> None:
    renewal = max(1, min(lifetime - 1, int(lifetime * renewal_share)))
    policy = SessionPolicy(
        lifetime=timedelta(seconds=lifetime), renewal=timedelta(seconds=renewal)
    )
    session = Session(
        token_hash=TokenHash("h"),
        user_id=UserId("u"),
        created_at=NOW,
        expires_at=policy.expiry_from(NOW),
    )
    now = NOW + timedelta(seconds=elapsed)

    if elapsed < lifetime:
        assert policy.is_due(session, now) is (elapsed >= renewal)
    if policy.is_due(session, now):
        assert policy.expiry_from(now) > session.expires_at
