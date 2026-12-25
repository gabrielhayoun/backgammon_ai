"""The session cookie, and who stands behind it: the principal of a request.

A browser proves who it is with one cookie, ``bg_session``, whose value is the id of its
session: an opaque, unguessable token that the application's id source made. The server
keeps the SHA-256 hash of the id, never the id (ADR-010, BG-52). The cookie is HttpOnly,
so scripts never read it; SameSite=Lax, so cross-site requests that change something
arrive without it; ``Path=/``, so the REST API and the WebSocket channel both receive
it; Secure unless local development turns that off (:class:`SessionCookie`); and it
lives as long as its session, which slides: a session in use is extended, and the
response that extends it sets the cookie again (:class:`~.renewal.SessionRenewal`).

Every protected route resolves the cookie into a
:class:`~backgammon_server.application.Principal` through the dependencies built by
:func:`principal_dependency`, which also counts the call against the user's rate. A
missing cookie, an unknown session and an expired one all raise the application's
:class:`~backgammon_server.application.AuthenticationError`, which the API answers with
401. The WebSocket channel (BG-24) reads the same cookie and calls :func:`authenticate`,
which never slides a session: a handshake cannot set the cookie.
"""

import math
from collections.abc import Awaitable, Callable
from typing import Annotated, Final

from fastapi import Request, Response, Security
from fastapi.security import APIKeyCookie

from backgammon_server.api.limits import admit
from backgammon_server.api.paths import GUEST_SESSIONS_PATH
from backgammon_server.application import (
    AuthenticationError,
    Principal,
    RateLimiter,
    ResolvedSession,
    ResolvePrincipal,
    SessionGrant,
    SessionId,
)

__all__ = [
    "GRANT_STATE_KEY",
    "SESSION_COOKIE_NAME",
    "SESSION_SCHEME",
    "OptionalPrincipalDependency",
    "PrincipalDependency",
    "SessionCookie",
    "authenticate",
    "identify",
    "optional_principal_dependency",
    "principal_dependency",
    "renew_session",
]

SESSION_COOKIE_NAME: Final = "bg_session"
"""The name of the session cookie."""

GRANT_STATE_KEY: Final = "session_grant"
"""Where a dependency leaves the cookie to write again, in the request's state."""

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

type PrincipalDependency = Callable[[Request, str | None], Awaitable[Principal]]
"""A dependency that gives a route the principal behind the request's cookie."""

type OptionalPrincipalDependency = Callable[
    [Request, str | None], Awaitable[Principal | None]
]
"""A dependency that gives a route the principal behind the request's cookie, or
``None`` when there is no valid session."""


class SessionCookie:
    """Writes the session cookie on a response.

    The cookie is always HttpOnly, SameSite=Lax, ``Path=/`` and host-only, and its
    ``Max-Age`` is how long the grant says it lives: the session's lifetime, rounded up
    to whole seconds, so that a cookie never expires before its session.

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

    def write(self, response: Response, grant: SessionGrant) -> None:
        """Set the cookie of ``grant`` on ``response``.

        :param response: The response that starts or extends the session.
        :param grant: The session's id, and how long the cookie lives.
        """
        response.set_cookie(
            SESSION_COOKIE_NAME,
            grant.secret,
            max_age=math.ceil(grant.max_age.total_seconds()),
            path="/",
            secure=self._secure,
            httponly=True,
            samesite="lax",
        )

    def header(self, grant: SessionGrant) -> str:
        """Return the ``Set-Cookie`` header value of ``grant``.

        :param grant: The session's id, and how long the cookie lives.
        """
        response = Response()
        self.write(response, grant)
        return response.headers["set-cookie"]


async def renew_session(
    resolve_principal: ResolvePrincipal, session_id: str | None
) -> ResolvedSession:
    """Return the principal of a request's session, extending the session if due.

    :param resolve_principal: The use case that resolves a session id.
    :param session_id: The cookie's value; ``None`` without a cookie.
    :return: The principal, and the cookie to write again when the session slid.
    :raises AuthenticationError: If there is no cookie, or an empty one.
    :raises SessionNotFoundError: If no session has this id.
    :raises SessionExpiredError: If the session has expired.
    """
    return await resolve_principal.execute_and_renew(_presented(session_id))


async def authenticate(
    resolve_principal: ResolvePrincipal, session_id: str | None
) -> Principal:
    """Return the principal of the session a request's cookie names, as it stands.

    The session is not extended: this is for the match socket, whose handshake cannot
    set the cookie again.

    :param resolve_principal: The use case that resolves a session id.
    :param session_id: The cookie's value; ``None`` without a cookie.
    :return: The principal of the session's user.
    :raises AuthenticationError: If there is no cookie, or an empty one.
    :raises SessionNotFoundError: If no session has this id.
    :raises SessionExpiredError: If the session has expired.
    """
    return await resolve_principal.execute(_presented(session_id))


async def identify(
    resolve_principal: ResolvePrincipal, session_id: str | None
) -> ResolvedSession | None:
    """Return a request's session, extended if due, or ``None`` if it has no valid one.

    :param resolve_principal: The use case that resolves a session id.
    :param session_id: The cookie's value; ``None`` without a cookie.
    :return: The principal and the cookie to write again, or ``None`` wherever
        :func:`renew_session` would refuse.
    """
    try:
        return await renew_session(resolve_principal, session_id)
    except AuthenticationError:
        return None


def principal_dependency(
    resolve_principal: ResolvePrincipal, calls: RateLimiter
) -> PrincipalDependency:
    """Build the dependency of the routes that need a session.

    :param resolve_principal: The wired use case.
    :param calls: The limiter of the users' cookie calls, keyed by user.
    :return: A FastAPI dependency that reads the cookie, extends the session if due
        (leaving the cookie to write again on the request), counts the call, and returns
        the principal, or raises as :func:`renew_session` and :func:`admit` do.
    """

    async def current_principal(
        request: Request,
        session_id: Annotated[str | None, Security(SESSION_SCHEME)],
    ) -> Principal:
        """Return the principal of the request's session."""
        resolved = await renew_session(resolve_principal, session_id)
        return _counted(request, resolved, calls)

    return current_principal


def optional_principal_dependency(
    resolve_principal: ResolvePrincipal, calls: RateLimiter
) -> OptionalPrincipalDependency:
    """Build the dependency of the routes where a session is optional.

    :param resolve_principal: The wired use case.
    :param calls: The limiter of the users' cookie calls, keyed by user.
    :return: A FastAPI dependency that reads the cookie and returns its principal as
        :func:`principal_dependency` does, or ``None`` when there is no valid session; a
        request without one counts against no user.
    """

    async def current_principal_if_any(
        request: Request,
        session_id: Annotated[str | None, Security(SESSION_SCHEME)],
    ) -> Principal | None:
        """Return the principal of the request's session, if it has a valid one."""
        resolved = await identify(resolve_principal, session_id)
        return None if resolved is None else _counted(request, resolved, calls)

    return current_principal_if_any


def _counted(
    request: Request, resolved: ResolvedSession, calls: RateLimiter
) -> Principal:
    """Keep the cookie to write again, if any, then count the call against its user.

    The cookie comes first: a session that slid must have its cookie written again even
    when the call is refused, or the session would outlive its cookie.
    """
    principal = resolved.principal
    if resolved.grant is not None:
        setattr(request.state, GRANT_STATE_KEY, resolved.grant)
    admit(calls, principal.user_id, what="calls from this guest")
    return principal


def _presented(session_id: str | None) -> SessionId:
    """Return the cookie's value as a session id.

    :raises AuthenticationError: If there is no cookie, or an empty one.
    """
    if not session_id:
        msg = (
            "the request carries no session cookie: start a guest session with "
            f"POST {GUEST_SESSIONS_PATH}"
        )
        raise AuthenticationError(msg)
    return SessionId(session_id)
