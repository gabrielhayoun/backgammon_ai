"""Helpers for the REST API's tests: the app over the harness, sessions and cookies.

The tests import this module as ``server_api``. The app is BG-23's ``create_api`` over
a BG-21 ``Harness``: the real use cases and in-memory database, with a manual clock,
counted ids and scripted dice. Clients talk to ``https://testserver`` by default, so
that the Secure session cookie travels back like in a browser. Sessions are stored
straight into the harness's database, for any of its users, as the hash of their ids,
which only the cookie knows; ``Set-Cookie`` headers are parsed into their name, value
and attributes.
"""

import asyncio
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import Final

from fastapi import FastAPI
from fastapi.testclient import TestClient
from server_builders import RANDOM
from server_harness import Harness

from backgammon_server.api.app import create_api
from backgammon_server.api.sessions import SESSION_COOKIE_NAME, SessionCookie
from backgammon_server.application.identity import Session, User
from backgammon_server.application.ids import SessionId, UserId
from backgammon_server.application.metrics import (
    NO_METRICS,
    Metrics,
    MetricsExposition,
)

SECURE_BASE_URL: Final = "https://testserver"
"""Where clients send requests by default: over HTTPS, as Secure cookies need."""

PLAIN_BASE_URL: Final = "http://testserver"
"""Where clients send requests for cookies without the Secure attribute."""


def api_for(  # noqa: PLR0913 (the app's knobs, all keyword-only)
    harness: Harness,
    *,
    secure: bool = True,
    random_bot_id: UserId = RANDOM.id,
    allowed_origins: Iterable[str] = (),
    metrics: Metrics = NO_METRICS,
    exposition: MetricsExposition | None = None,
    metrics_token: str | None = None,
) -> FastAPI:
    """Return the REST API over the harness's use cases.

    :param harness: The harness.
    :param secure: Whether the session cookie is Secure.
    :param random_bot_id: The user that ``random`` names; the harness's Random bot by
        default.
    :param allowed_origins: The origins whose pages may change something with a
        cookie; none by default, so a request that names its origin is refused.
    :param metrics: What each request is recorded to; nothing by default (BG-74).
    :param exposition: Serves ``/metrics``; without it the route does not exist.
    :param metrics_token: The token ``/metrics`` asks for; none lets anyone read.
    """
    return create_api(
        harness,
        session_cookie=SessionCookie(secure=secure),
        random_bot_id=random_bot_id,
        allowed_origins=allowed_origins,
        metrics=metrics,
        exposition=exposition,
        metrics_token=metrics_token,
    )


def client_for(
    app: FastAPI, *, secure: bool = True, raise_server_exceptions: bool = True
) -> TestClient:
    """Return a test client of ``app``, over HTTPS unless ``secure`` is false.

    :param app: The app.
    :param secure: Whether to send requests over HTTPS.
    :param raise_server_exceptions: Whether an unhandled exception fails the test
        rather than answering 500.
    """
    return TestClient(
        app,
        base_url=SECURE_BASE_URL if secure else PLAIN_BASE_URL,
        raise_server_exceptions=raise_server_exceptions,
    )


@dataclass(frozen=True, slots=True)
class StoredSession:
    """A session a test stored: what the cookie carries, and what the store keeps.

    :param secret: The session's id, which the cookie carries.
    :param session: The session as the store keeps it: the hash of the id.
    """

    secret: SessionId
    session: Session


def sign_in(harness: Harness, user: User, client: TestClient) -> StoredSession:
    """Give ``user`` a session in the harness, and ``client`` its cookie.

    :param harness: The harness.
    :param user: One of its users.
    :param client: The client that acts for the user from now on.
    :return: The session.
    """
    stored = asyncio.run(store_session(harness, user))
    client.cookies.set(SESSION_COOKIE_NAME, stored.secret)
    return stored


async def store_session(
    harness: Harness, user: User, *, lifetime: timedelta = timedelta(days=1)
) -> StoredSession:
    """Store a session for ``user`` in the harness's database, from its clock's now.

    :param harness: The harness.
    :param user: One of its users.
    :param lifetime: How long the session lasts.
    :return: The session, whose id is ``session-`` followed by the user's id.
    """
    now = harness.clock.now()
    secret = SessionId(f"session-{user.id}")
    session = Session(
        token_hash=harness.hasher.fingerprint(secret),
        user_id=user.id,
        created_at=now,
        expires_at=now + lifetime,
    )
    async with harness.database.unit_of_work() as uow:
        await uow.sessions.add(session)
        await uow.commit()
    return StoredSession(secret=secret, session=session)


@dataclass(frozen=True, slots=True)
class SetCookie:
    """A ``Set-Cookie`` header, parsed.

    :param name: The cookie's name.
    :param value: Its value.
    :param attributes: Its attributes by lower-case name; a flag such as ``HttpOnly``
        has an empty value.
    """

    name: str
    value: str
    attributes: Mapping[str, str]


def parse_set_cookie(header: str) -> SetCookie:
    """Parse a ``Set-Cookie`` header as Starlette writes it.

    :param header: The header's value.
    """
    pair, *attributes = header.split("; ")
    name, _, value = pair.partition("=")
    parsed: dict[str, str] = {}
    for attribute in attributes:
        key, _, attribute_value = attribute.partition("=")
        parsed[key.lower()] = attribute_value
    return SetCookie(name=name, value=value, attributes=parsed)
