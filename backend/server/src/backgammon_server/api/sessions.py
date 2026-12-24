"""The session cookie, and who stands behind it: the principal of a request.

A browser proves who it is with one cookie, ``bg_session``, whose value is the id of its
session: an opaque, unguessable token that the application's id source made and its
session repository keeps. The cookie is HttpOnly, so scripts never read it;
SameSite=Lax, so cross-site requests that change something arrive without it;
``Path=/``, so the REST API and the WebSocket channel both receive it; Secure unless
local development turns that off (:class:`SessionCookie`); and it lives exactly as long
as its session.

Every protected route resolves the cookie into a
:class:`~backgammon_server.application.Principal` with :func:`authenticate`, through the
dependencies built by :func:`principal_dependency`. A missing cookie, an unknown session
and an expired one all raise the application's
:class:`~backgammon_server.application.AuthenticationError`, which the API answers with
401. The WebSocket channel (BG-24) reads the same cookie and calls the same function.
"""

import math
from collections.abc import Awaitable, Callable
from typing import Annotated, Final

from fastapi import Response, Security
from fastapi.security import APIKeyCookie

from backgammon_server.api.paths import GUEST_SESSIONS_PATH
from backgammon_server.application import (
    AuthenticationError,
    Principal,
    ResolvePrincipal,
    Session,
    SessionId,
)

__all__ = [
    "SESSION_COOKIE_NAME",
    "SESSION_SCHEME",
    "SessionCookie",
    "authenticate",
    "cookie_max_age",
    "identify",
    "optional_principal_dependency",
    "principal_dependency",
]

SESSION_COOKIE_NAME: Final = "bg_session"
"""The name of the session cookie."""

SESSION_SCHEME: Final = APIKeyCookie(
    name=SESSION_COOKIE_NAME,
    scheme_name="SessionCookie",
    description=(
        f"The session cookie that POST {GUEST_SESSIONS_PATH} sets: an opaque session "
        "id, HttpOnly and SameSite=Lax. Browsers send it by themselves."
    ),
    auto_error=False,
)
"""Reads the session cookie for a route, and describes it in the OpenAPI document.

It never refuses a request itself: :func:`authenticate` does, with an error the API
answers as every other refusal."""


def cookie_max_age(session: Session) -> int:
    """Return how long the cookie of ``session`` lives: as long as the session.

    :param session: The session the cookie carries.
    :return: The session's lifetime in seconds, rounded up, so that a cookie never
        expires before its session.

    >>> from datetime import UTC, datetime, timedelta
    >>> from backgammon_server.application import UserId
    >>> start = datetime(2026, 12, 24, tzinfo=UTC)
    >>> session = Session(
    ...     id=SessionId("s-1"),
    ...     user_id=UserId("u-1"),
    ...     created_at=start,
    ...     expires_at=start + timedelta(days=30),
    ... )
    >>> cookie_max_age(session)
    2592000
    """
    return math.ceil((session.expires_at - session.created_at).total_seconds())


class SessionCookie:
    """Writes the session cookie on a response.

    The cookie is always HttpOnly, SameSite=Lax, ``Path=/`` and host-only, and its
    ``Max-Age`` is its session's lifetime (:func:`cookie_max_age`).

    :param secure: Whether the cookie carries the Secure attribute, so that browsers
        send it over HTTPS only. Some browsers refuse a Secure cookie over
        ``http://localhost``, so local development turns it off; the settings refuse
        that in production.
    """

    __slots__ = ("_secure",)

    def __init__(self, *, secure: bool = True) -> None:
        """Keep the Secure flag."""
        self._secure = secure

    @property
    def secure(self) -> bool:
        """Whether the cookie carries the Secure attribute."""
        return self._secure

    def write(self, response: Response, session: Session) -> None:
        """Set the cookie of ``session`` on ``response``.

        :param response: The response that starts the session.
        :param session: The session the cookie stands for.
        """
        response.set_cookie(
            SESSION_COOKIE_NAME,
            session.id,
            max_age=cookie_max_age(session),
            path="/",
            secure=self._secure,
            httponly=True,
            samesite="lax",
        )


async def authenticate(
    resolve_principal: ResolvePrincipal, session_id: str | None
) -> Principal:
    """Return the principal of the session a request's cookie names.

    :param resolve_principal: The use case that resolves a session id.
    :param session_id: The cookie's value; ``None`` without a cookie.
    :return: The principal of the session's user.
    :raises AuthenticationError: If there is no cookie, or an empty one.
    :raises SessionNotFoundError: If no session has this id.
    :raises SessionExpiredError: If the session has expired.
    """
    if not session_id:
        msg = (
            "the request carries no session cookie: start a guest session with "
            f"POST {GUEST_SESSIONS_PATH}"
        )
        raise AuthenticationError(msg)
    return await resolve_principal.execute(SessionId(session_id))


async def identify(
    resolve_principal: ResolvePrincipal, session_id: str | None
) -> Principal | None:
    """Return the principal of a request's session, or ``None`` if it has no valid one.

    :param resolve_principal: The use case that resolves a session id.
    :param session_id: The cookie's value; ``None`` without a cookie.
    :return: The principal, or ``None`` wherever :func:`authenticate` would refuse.
    """
    try:
        return await authenticate(resolve_principal, session_id)
    except AuthenticationError:
        return None


def principal_dependency(
    resolve_principal: ResolvePrincipal,
) -> Callable[[str | None], Awaitable[Principal]]:
    """Build the dependency of the routes that need a session.

    :param resolve_principal: The wired use case.
    :return: A FastAPI dependency that reads the cookie and returns its principal, or
        raises as :func:`authenticate` does.
    """

    async def current_principal(
        session_id: Annotated[str | None, Security(SESSION_SCHEME)],
    ) -> Principal:
        """Return the principal of the request's session."""
        return await authenticate(resolve_principal, session_id)

    return current_principal


def optional_principal_dependency(
    resolve_principal: ResolvePrincipal,
) -> Callable[[str | None], Awaitable[Principal | None]]:
    """Build the dependency of the routes where a session is optional.

    :param resolve_principal: The wired use case.
    :return: A FastAPI dependency that reads the cookie and returns its principal, or
        ``None`` as :func:`identify` does.
    """

    async def current_principal_if_any(
        session_id: Annotated[str | None, Security(SESSION_SCHEME)],
    ) -> Principal | None:
        """Return the principal of the request's session, if it has a valid one."""
        return await identify(resolve_principal, session_id)

    return current_principal_if_any
