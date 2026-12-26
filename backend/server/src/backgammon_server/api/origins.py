"""Which pages may act with a visitor's cookie: the allowlist of origins (BG-24, BG-52).

A browser sends its session cookie with every request to the server, whichever page
makes it. A hostile site could therefore open a match's socket in a visitor's browser
and play with the visitor's session (cross-site WebSocket hijacking), or post a form
that replaces the visitor's guest (cross-site request forgery). SameSite cookies do not
stop either everywhere, but the ``Origin`` header does: a browser names the page's
origin on every WebSocket handshake and on every unsafe request, and no page can change
or drop it.

So the socket admits a page only when its origin is on the allowlist that the
settings read from ``BG_ALLOWED_ORIGINS``, in the canonical form browsers write, and so
does every unsafe REST request that relies on the cookie (:func:`origin_dependency`):
``POST``, ``PUT``, ``PATCH`` and ``DELETE``. A client that sends no ``Origin`` at all
is not a browser, cannot borrow a visitor's cookie, and is judged by its cookie alone.
``null``, which a sandboxed frame or a ``data:`` page sends, is no origin on the list.
The Bot API authenticates with a Bearer token, which a page cannot attach, so its routes
carry no such check. The check is a pure function, shared by both.

>>> allowed = frozenset({"http://localhost:3000"})
>>> admits_origin("http://localhost:3000", allowed), admits_origin("null", allowed)
(True, False)
>>> admits_origin(None, allowed)
True
"""

import logging
from collections.abc import Awaitable, Callable, Iterable
from typing import Final

from fastapi import Request

from backgammon_server.application import OriginNotAllowedError
from backgammon_server.application.logs import event

__all__ = [
    "MAX_LOGGED_ORIGIN",
    "UNSAFE_METHODS",
    "OriginCheck",
    "admits_origin",
    "origin_dependency",
]

MAX_LOGGED_ORIGIN: Final = 200
"""How many characters of a refused ``Origin`` a log line shows: the header is the
client's, so it is cut."""

_LOGGER: Final = logging.getLogger(__name__)

UNSAFE_METHODS: Final = frozenset({"POST", "PUT", "PATCH", "DELETE"})
"""The methods that change something: a cookie request that uses one needs an allowed
origin. ``GET``, ``HEAD`` and ``OPTIONS`` change nothing."""

type OriginCheck = Callable[[Request], Awaitable[None]]
"""A dependency that refuses an unsafe request from a page that is not allowed."""

_REFUSAL: Final = (
    "this page may not change anything here: its origin is not on the server's list "
    "of allowed origins (BG_ALLOWED_ORIGINS)"
)


def admits_origin(origin: str | None, allowed: frozenset[str]) -> bool:
    """Tell whether a request whose headers name ``origin`` may go on.

    :param origin: The request's ``Origin`` header, as sent; ``None`` without one.
    :param allowed: The allowed origins, in canonical form.
    :return: ``True`` without an ``Origin``, or when it is on the allowlist exactly.
    """
    return origin is None or origin in allowed


def origin_dependency(allowed: Iterable[str]) -> OriginCheck:
    """Build the dependency that guards the cookie routes against cross-site requests.

    It runs before the session is read, so a refused request neither reads the store nor
    counts against a limit.

    :param allowed: The allowed origins, in canonical form (the settings'
        ``BG_ALLOWED_ORIGINS``).
    :return: A FastAPI dependency that lets safe methods through, and an unsafe one only
        if :func:`admits_origin` does.
    """
    allowlist = frozenset(allowed)

    async def check_origin(request: Request) -> None:
        """Refuse an unsafe request from a page that is not on the allowlist.

        :raises OriginNotAllowedError: If the method is unsafe and the ``Origin`` is
            neither absent nor allowed.
        """
        if request.method not in UNSAFE_METHODS:
            return
        origin = request.headers.get("origin")
        if not admits_origin(origin, allowlist):
            # A warning, so that a deployment that forgot its origin sees why.
            _LOGGER.warning(
                "a %s request from origin %r was refused: it is not on "
                "BG_ALLOWED_ORIGINS",
                request.method,
                origin,
                extra=event(
                    "http.origin_refused",
                    method=request.method,
                    origin=(origin or "")[:MAX_LOGGED_ORIGIN],
                ),
            )
            raise OriginNotAllowedError(_REFUSAL)

    return check_origin
