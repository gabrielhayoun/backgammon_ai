"""The session cookie and who stands behind it (spec BG-23, U003, U004)."""

from datetime import timedelta

import pytest
from fastapi import Response
from server_api import parse_set_cookie, store_session
from server_builders import ALICE, NOW, principal, run_async
from server_harness import Harness

from backgammon_server.api.sessions import (
    SESSION_COOKIE_NAME,
    SessionCookie,
    authenticate,
    cookie_max_age,
    identify,
    optional_principal_dependency,
    principal_dependency,
)
from backgammon_server.application import (
    AuthenticationError,
    Session,
    SessionExpiredError,
    SessionId,
    SessionNotFoundError,
    UserId,
)

THIRTY_DAYS = Session(
    id=SessionId("session-1"),
    user_id=UserId("user-1"),
    created_at=NOW,
    expires_at=NOW + timedelta(days=30),
)


def written(cookie: SessionCookie, session: Session) -> str:
    response = Response()
    cookie.write(response, session)
    (header,) = response.headers.getlist("set-cookie")
    return header


# --------------------------------------------------------------------- the cookie


def test_the_cookie_is_named_bg_session() -> None:
    assert SESSION_COOKIE_NAME == "bg_session"


def test_a_secure_cookie_carries_the_session_id_with_every_protection() -> None:
    cookie = parse_set_cookie(written(SessionCookie(secure=True), THIRTY_DAYS))

    assert (cookie.name, cookie.value) == ("bg_session", "session-1")
    assert cookie.attributes == {
        "httponly": "",
        "max-age": "2592000",
        "path": "/",
        "samesite": "lax",
        "secure": "",
    }


def test_local_development_may_leave_secure_out_and_nothing_else() -> None:
    cookie = parse_set_cookie(written(SessionCookie(secure=False), THIRTY_DAYS))

    assert cookie.attributes == {
        "httponly": "",
        "max-age": "2592000",
        "path": "/",
        "samesite": "lax",
    }


def test_cookies_are_secure_unless_told_otherwise() -> None:
    assert SessionCookie().secure is True
    assert SessionCookie(secure=False).secure is False


def test_the_cookie_lives_as_long_as_its_session() -> None:
    assert cookie_max_age(THIRTY_DAYS) == 30 * 24 * 60 * 60


def test_a_fraction_of_a_second_rounds_the_cookie_s_life_up() -> None:
    session = Session(
        id=SessionId("s"),
        user_id=UserId("u"),
        created_at=NOW,
        expires_at=NOW + timedelta(seconds=1, milliseconds=200),
    )

    assert cookie_max_age(session) == 2


# --------------------------------------------------------------------- principals


@pytest.mark.parametrize("session_id", [None, ""])
@run_async
async def test_a_request_without_a_session_is_not_authenticated(
    session_id: str | None,
) -> None:
    harness = Harness()

    with pytest.raises(AuthenticationError, match="POST /api/v1/guest-sessions"):
        await authenticate(harness.resolve_principal, session_id)
    assert await identify(harness.resolve_principal, session_id) is None


@run_async
async def test_an_unknown_session_is_not_authenticated() -> None:
    harness = Harness()

    with pytest.raises(SessionNotFoundError):
        await authenticate(harness.resolve_principal, "session-nobody")
    assert await identify(harness.resolve_principal, "session-nobody") is None


@run_async
async def test_an_expired_session_is_not_authenticated() -> None:
    harness = Harness()
    session = await store_session(harness, ALICE, lifetime=timedelta(hours=1))
    harness.clock.advance(timedelta(hours=1))

    with pytest.raises(SessionExpiredError):
        await authenticate(harness.resolve_principal, session.id)
    assert await identify(harness.resolve_principal, session.id) is None


@run_async
async def test_a_valid_session_gives_its_user_s_principal() -> None:
    harness = Harness()
    session = await store_session(harness, ALICE)

    assert await authenticate(harness.resolve_principal, session.id) == principal(ALICE)
    assert await identify(harness.resolve_principal, session.id) == principal(ALICE)


@run_async
async def test_the_dependencies_resolve_the_cookie_s_session() -> None:
    harness = Harness()
    session = await store_session(harness, ALICE)
    required = principal_dependency(harness.resolve_principal)
    optional = optional_principal_dependency(harness.resolve_principal)

    assert await required(session.id) == principal(ALICE)
    assert await optional(session.id) == principal(ALICE)
    assert await optional(None) is None
    with pytest.raises(AuthenticationError):
        await required(None)
