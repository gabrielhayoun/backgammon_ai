"""The middleware that writes the session cookie again when a session slid (BG-52).

A session in use is extended (:class:`~backgammon_server.application.ResolvePrincipal`),
and the cookie must follow, or the browser would drop it on its old schedule while the
session lived on. The cookie dependencies leave the cookie to write on the request's
state (:data:`~backgammon_server.api.sessions.GRANT_STATE_KEY`); :class:`SessionRenewal`
appends the ``Set-Cookie`` header when the response starts.

It is a plain ASGI middleware, not Starlette's ``BaseHTTPMiddleware``, for two reasons.
FastAPI merges the headers a dependency sets only into responses it builds itself, and
every route here returns its own, so a header set in the route or the dependency would
be lost; and ``BaseHTTPMiddleware`` runs the app in a task of its own and wraps
``receive``, which the Bot API's long-poll reads to learn that its client left. This one
wraps ``send`` only, and lets websocket and lifespan scopes through untouched.
"""

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from backgammon_server.api.sessions import GRANT_STATE_KEY, SessionCookie
from backgammon_server.application import SessionGrant

__all__ = ["SessionRenewal"]


class SessionRenewal:
    """Sets the session cookie on the response of a request whose session slid.

    :param app: The ASGI app it wraps.
    :param cookie: Writes the cookie, Secure or not.
    """

    __slots__ = ("_app", "_cookie")

    def __init__(self, app: ASGIApp, *, cookie: SessionCookie) -> None:
        """Keep the app and the cookie."""
        self._app = app
        self._cookie = cookie

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Run the app, setting the cookie on the response when the request asks."""
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        async def send_with_cookie(message: Message) -> None:
            if message["type"] == "http.response.start":
                grant = scope.get("state", {}).get(GRANT_STATE_KEY)
                if isinstance(grant, SessionGrant):
                    MutableHeaders(scope=message).append(
                        "set-cookie", self._cookie.header(grant)
                    )
            await send(message)

        await self._app(scope, receive, send_with_cookie)
