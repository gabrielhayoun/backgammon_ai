"""Resolving a session to the principal of its user, as every request will (BG-23)."""

from datetime import timedelta

import pytest
from server_builders import NOW, run_async
from server_harness import Harness

from backgammon_server.application.errors import (
    SessionExpiredError,
    SessionNotFoundError,
)
from backgammon_server.application.identity import Session
from backgammon_server.application.ids import SessionId, UserId


@run_async
async def test_a_valid_session_resolves_to_its_users_principal() -> None:
    harness = Harness()
    guest = await harness.create_guest.execute()

    principal = await harness.resolve_principal.execute(guest.session.id)

    assert principal == guest.principal


@run_async
async def test_an_unknown_session_is_refused() -> None:
    harness = Harness()

    with pytest.raises(SessionNotFoundError, match="no session"):
        await harness.resolve_principal.execute(SessionId("forged"))


@run_async
async def test_a_session_whose_user_is_gone_is_refused() -> None:
    harness = Harness()
    dangling = Session(
        id=SessionId("s-9"),
        user_id=UserId("ghost"),
        created_at=NOW,
        expires_at=NOW + timedelta(days=1),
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
    lifetime = guest.session.expires_at - NOW

    harness.clock.advance(lifetime - timedelta(seconds=1))
    assert await harness.resolve_principal.execute(guest.session.id) == guest.principal

    harness.clock.advance(timedelta(seconds=1))
    with pytest.raises(SessionExpiredError, match="expired at"):
        await harness.resolve_principal.execute(guest.session.id)
