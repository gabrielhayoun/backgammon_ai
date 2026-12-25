"""The session cookie and who stands behind it (spec BG-23, U003, U004; BG-52, U008)."""

from datetime import datetime, timedelta

import pytest
from fastapi import Request, Response
from server_api import StoredSession, parse_set_cookie, store_session
from server_builders import ALICE, BOB, NOW, principal, run_async
from server_harness import Harness

from backgammon_server.api.sessions import (
    GRANT_STATE_KEY,
    SESSION_COOKIE_NAME,
    SessionCookie,
    authenticate,
    identify,
    optional_principal_dependency,
    principal_dependency,
    renew_session,
)
from backgammon_server.application import (
    AuthenticationError,
    RateLimitedError,
    SessionExpiredError,
    SessionGrant,
    SessionId,
    SessionNotFoundError,
    SessionPolicy,
)

THIRTY_DAYS = SessionGrant(secret=SessionId("a-session-id"), max_age=timedelta(days=30))
DAY = timedelta(days=1)


def written(cookie: SessionCookie, grant: SessionGrant) -> str:
    response = Response()
    cookie.write(response, grant)
    (header,) = response.headers.getlist("set-cookie")
    return header


def a_request() -> Request:
    return Request({"type": "http", "headers": []})


async def expiry_of(harness: Harness, stored: StoredSession) -> datetime:
    async with harness.database.unit_of_work() as uow:
        session = await uow.sessions.get(stored.session.token_hash)
    assert session is not None
    return session.expires_at


# --------------------------------------------------------------------- the cookie


def test_the_cookie_is_named_bg_session() -> None:
    assert SESSION_COOKIE_NAME == "bg_session"


def test_a_secure_cookie_carries_the_session_id_with_every_protection() -> None:
    cookie = parse_set_cookie(written(SessionCookie(secure=True), THIRTY_DAYS))

    assert (cookie.name, cookie.value) == ("bg_session", "a-session-id")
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


def test_the_cookie_lives_as_long_as_its_grant_says() -> None:
    grant = SessionGrant(secret=SessionId("s"), max_age=timedelta(hours=1))

    cookie = parse_set_cookie(written(SessionCookie(), grant))

    assert cookie.attributes["max-age"] == "3600"


def test_a_fraction_of_a_second_rounds_the_cookie_s_life_up() -> None:
    grant = SessionGrant(
        secret=SessionId("s"), max_age=timedelta(seconds=1, milliseconds=200)
    )

    cookie = parse_set_cookie(written(SessionCookie(), grant))

    assert cookie.attributes["max-age"] == "2"


@pytest.mark.parametrize("secure", [True, False])
def test_the_header_is_what_write_sets(secure: bool) -> None:
    cookie = SessionCookie(secure=secure)

    assert cookie.header(THIRTY_DAYS) == written(cookie, THIRTY_DAYS)


def test_a_grant_never_shows_its_secret_in_a_repr() -> None:
    assert "a-session-id" not in repr(THIRTY_DAYS)


# --------------------------------------------------------------------- principals


@pytest.mark.parametrize("session_id", [None, ""])
@run_async
async def test_a_request_without_a_session_is_not_authenticated(
    session_id: str | None,
) -> None:
    harness = Harness()

    with pytest.raises(AuthenticationError, match="POST /api/v1/guest-sessions"):
        await authenticate(harness.resolve_principal, session_id)
    with pytest.raises(AuthenticationError):
        await renew_session(harness.resolve_principal, session_id)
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
    stored = await store_session(harness, ALICE, lifetime=timedelta(hours=1))
    harness.clock.advance(timedelta(hours=1))

    with pytest.raises(SessionExpiredError):
        await authenticate(harness.resolve_principal, stored.secret)
    assert await identify(harness.resolve_principal, stored.secret) is None


@run_async
async def test_a_valid_session_gives_its_user_s_principal() -> None:
    harness = Harness()
    stored = await store_session(harness, ALICE)

    assert await authenticate(harness.resolve_principal, stored.secret) == principal(
        ALICE
    )
    resolved = await identify(harness.resolve_principal, stored.secret)
    assert resolved is not None
    assert resolved.principal == principal(ALICE)


@run_async
async def test_authenticating_for_a_socket_never_slides_the_session() -> None:
    harness = Harness(policy=SessionPolicy(lifetime=30 * DAY, renewal=DAY))
    stored = await store_session(harness, ALICE, lifetime=2 * DAY)
    harness.clock.advance(DAY)
    before = await expiry_of(harness, stored)

    await authenticate(harness.resolve_principal, stored.secret)

    assert await expiry_of(harness, stored) == before


@run_async
async def test_renewing_slides_a_session_that_is_due_and_returns_its_cookie() -> None:
    harness = Harness(policy=SessionPolicy(lifetime=30 * DAY, renewal=DAY))
    stored = await store_session(harness, ALICE, lifetime=2 * DAY)
    harness.clock.advance(DAY)

    resolved = await renew_session(harness.resolve_principal, stored.secret)

    assert resolved.grant == SessionGrant(secret=stored.secret, max_age=30 * DAY)
    assert await expiry_of(harness, stored) == NOW + 31 * DAY


# --------------------------------------------------------------------- dependencies


@run_async
async def test_the_dependencies_resolve_the_cookie_s_session() -> None:
    harness = Harness()
    stored = await store_session(harness, ALICE)
    required = principal_dependency(harness.resolve_principal, harness.session_calls)
    optional = optional_principal_dependency(
        harness.resolve_principal, harness.session_calls
    )

    assert await required(a_request(), stored.secret) == principal(ALICE)
    assert await optional(a_request(), stored.secret) == principal(ALICE)
    assert await optional(a_request(), None) is None
    with pytest.raises(AuthenticationError):
        await required(a_request(), None)


@run_async
async def test_a_dependency_leaves_the_cookie_to_write_when_the_session_slid() -> None:
    harness = Harness(policy=SessionPolicy(lifetime=30 * DAY, renewal=DAY))
    stored = await store_session(harness, ALICE, lifetime=2 * DAY)
    harness.clock.advance(DAY)
    required = principal_dependency(harness.resolve_principal, harness.session_calls)
    request = a_request()

    await required(request, stored.secret)

    grant = getattr(request.state, GRANT_STATE_KEY)
    assert grant == SessionGrant(secret=stored.secret, max_age=30 * DAY)

    again = a_request()
    await required(again, stored.secret)

    assert not hasattr(again.state, GRANT_STATE_KEY)


@run_async
async def test_a_dependency_counts_each_call_against_its_user() -> None:
    harness = Harness(session_calls=2)
    alice = await store_session(harness, ALICE)
    bob = await store_session(harness, BOB)
    required = principal_dependency(harness.resolve_principal, harness.session_calls)

    await required(a_request(), alice.secret)
    await required(a_request(), alice.secret)
    with pytest.raises(RateLimitedError, match="calls from this guest"):
        await required(a_request(), alice.secret)

    assert await required(a_request(), bob.secret) == principal(BOB)


@run_async
async def test_a_request_without_a_session_counts_against_no_user() -> None:
    harness = Harness(session_calls=1)
    optional = optional_principal_dependency(
        harness.resolve_principal, harness.session_calls
    )

    for _ in range(3):
        assert await optional(a_request(), None) is None


@run_async
async def test_a_session_that_slid_still_gets_its_cookie_when_the_call_is_refused() -> (
    None
):
    harness = Harness(
        policy=SessionPolicy(lifetime=30 * DAY, renewal=DAY), session_calls=1
    )
    stored = await store_session(harness, ALICE, lifetime=2 * DAY)
    harness.clock.advance(DAY)
    required = principal_dependency(harness.resolve_principal, harness.session_calls)
    harness.session_calls.acquire(principal(ALICE).user_id)
    request = a_request()

    with pytest.raises(RateLimitedError):
        await required(request, stored.secret)

    assert getattr(request.state, GRANT_STATE_KEY).secret == stored.secret
