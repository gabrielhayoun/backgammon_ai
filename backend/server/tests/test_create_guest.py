"""Creating a guest: a real user behind a hashed session, in one unit of work."""

from datetime import timedelta

import pytest
from server_builders import NOW, run_async
from server_harness import Harness

from backgammon_server.application.create_guest import CreateGuest
from backgammon_server.application.identity import (
    DEFAULT_SESSION_LIFETIME,
    Principal,
    Role,
    Session,
    SessionGrant,
    SessionPolicy,
    User,
    UserKind,
)
from backgammon_server.application.ids import SessionId, TokenHash, UserId
from backgammon_server.infrastructure.tokens import Sha256SessionHasher

HASHER = Sha256SessionHasher()


@run_async
async def test_a_guest_is_a_player_user_with_a_session_committed_together() -> None:
    harness = Harness()

    guest = await harness.create_guest.execute()

    user = User(
        id=UserId("user-1"),
        kind=UserKind.GUEST,
        display_name="Guest ER-1",
        roles=frozenset({Role.PLAYER}),
        created_at=NOW,
    )
    session = Session(
        token_hash=HASHER.fingerprint("session-1"),
        user_id=UserId("user-1"),
        created_at=NOW,
        expires_at=NOW + DEFAULT_SESSION_LIFETIME,
    )
    assert guest.principal == Principal.of(user)
    assert guest.session == session
    async with harness.database.unit_of_work() as uow:
        assert await uow.users.get(UserId("user-1")) == user
        assert await uow.sessions.get(session.token_hash) == session


@run_async
async def test_the_store_keeps_the_hash_of_the_session_id_and_never_the_id() -> None:
    harness = Harness()

    guest = await harness.create_guest.execute()

    assert guest.grant == SessionGrant(
        secret=SessionId("session-1"), max_age=DEFAULT_SESSION_LIFETIME
    )
    assert guest.session.token_hash == HASHER.fingerprint("session-1")
    assert str(guest.session.token_hash) != str(guest.grant.secret)
    async with harness.database.unit_of_work() as uow:
        assert await uow.sessions.get(TokenHash("session-1")) is None
        assert await uow.sessions.get(guest.session.token_hash) == guest.session


def test_a_guest_session_lasts_thirty_days_by_default() -> None:
    assert timedelta(days=30) == DEFAULT_SESSION_LIFETIME


@run_async
async def test_the_session_policy_is_injected() -> None:
    harness = Harness()
    policy = SessionPolicy(lifetime=timedelta(hours=2), renewal=timedelta(hours=1))
    create_guest = CreateGuest(
        unit_of_work=harness.database.unit_of_work,
        clock=harness.clock,
        ids=harness.ids,
        hasher=HASHER,
        policy=policy,
    )

    guest = await create_guest.execute()

    assert guest.session.expires_at == NOW + timedelta(hours=2)
    assert guest.grant.max_age == timedelta(hours=2)


@run_async
async def test_every_guest_is_a_new_user_with_its_own_session() -> None:
    harness = Harness()

    first = await harness.create_guest.execute()
    second = await harness.create_guest.execute()

    assert first.principal.user_id != second.principal.user_id
    assert first.session.token_hash != second.session.token_hash
    assert first.grant.secret != second.grant.secret
    assert second.principal.display_name == "Guest ER-2"


@pytest.mark.parametrize(
    ("lifetime", "renewal"),
    [
        (timedelta(days=1), timedelta(0)),
        (timedelta(days=1), timedelta(seconds=-1)),
        (timedelta(days=1), timedelta(days=1)),
        (timedelta(days=1), timedelta(days=2)),
    ],
)
def test_a_session_renews_after_a_positive_time_that_is_under_its_lifetime(
    lifetime: timedelta, renewal: timedelta
) -> None:
    with pytest.raises(ValueError, match="positive and under its lifetime"):
        SessionPolicy(lifetime=lifetime, renewal=renewal)
