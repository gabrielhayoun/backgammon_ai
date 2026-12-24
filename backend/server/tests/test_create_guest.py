"""Creating a guest: a real user behind a session, in one unit of work (FR-201)."""

from datetime import timedelta

import pytest
from server_builders import NOW, run_async
from server_harness import Harness

from backgammon_server.application.create_guest import (
    DEFAULT_SESSION_LIFETIME,
    CreateGuest,
)
from backgammon_server.application.identity import (
    Principal,
    Role,
    Session,
    User,
    UserKind,
)
from backgammon_server.application.ids import SessionId, UserId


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
        id=SessionId("session-1"),
        user_id=UserId("user-1"),
        created_at=NOW,
        expires_at=NOW + DEFAULT_SESSION_LIFETIME,
    )
    assert guest.principal == Principal.of(user)
    assert guest.session == session
    async with harness.database.unit_of_work() as uow:
        assert await uow.users.get(UserId("user-1")) == user
        assert await uow.sessions.get(SessionId("session-1")) == session


def test_a_guest_session_lasts_thirty_days_by_default() -> None:
    assert timedelta(days=30) == DEFAULT_SESSION_LIFETIME


@run_async
async def test_the_session_lifetime_is_injected() -> None:
    harness = Harness()
    create_guest = CreateGuest(
        unit_of_work=harness.database.unit_of_work,
        clock=harness.clock,
        ids=harness.ids,
        session_lifetime=timedelta(hours=2),
    )

    guest = await create_guest.execute()

    assert guest.session.expires_at == NOW + timedelta(hours=2)


@pytest.mark.parametrize("lifetime", [timedelta(0), timedelta(seconds=-1)])
def test_a_session_lifetime_must_be_positive(lifetime: timedelta) -> None:
    harness = Harness()

    with pytest.raises(ValueError, match="positive"):
        CreateGuest(
            unit_of_work=harness.database.unit_of_work,
            clock=harness.clock,
            ids=harness.ids,
            session_lifetime=lifetime,
        )


@run_async
async def test_every_guest_is_a_new_user_with_its_own_session() -> None:
    harness = Harness()

    first = await harness.create_guest.execute()
    second = await harness.create_guest.execute()

    assert first.principal.user_id != second.principal.user_id
    assert first.session.id != second.session.id
    assert second.principal.display_name == "Guest ER-2"
