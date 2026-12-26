"""The request line, the request id and the connection id (BG-73, ADR-018).

:class:`RequestLog` is the outermost layer of the app, outside Starlette's error
middleware, so it sees the answer of every request, a failure's 500 included:

- an HTTP request gets a request id, the client's ``X-Request-ID`` when it is well
  formed (:func:`accepted_request_id`) and a new one otherwise; the id is in the
  correlation of every line the request writes and echoed in the response's header;
- when the response is done it writes one line, ``http.request``: the method, the route
  template (never the path of an unmatched route, never a query string, never a body),
  the status, the duration in milliseconds and, for a refusal, the error code. uvicorn's
  access log is off, so this is the only line of the request; the same facts, but no
  line, go to the metrics (BG-74);
- a WebSocket gets a connection id, in the correlation of every line of the socket and
  of the commands it sends; its connects and closes are logged where the socket is
  served,
  since only there are the match, the user and the close code known;
- an exception that nothing handled is logged here once, with its traceback, and the
  request is answered with the 500 that the error handlers sent: the exception does not
  travel on to uvicorn, which would log it again (PY510).

It is a plain ASGI middleware, not ``BaseHTTPMiddleware``, for the reasons the session
renewal gives: no task of its own, and ``receive`` untouched, which the Bot API's
long-poll reads.
"""

import contextlib
import itertools
import logging
import re
import time
from collections.abc import Callable
from typing import Final

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from backgammon_server.application.logs import bind, event
from backgammon_server.application.metrics import NO_METRICS, Metrics

__all__ = [
    "ERROR_CODE_STATE_KEY",
    "QUIET_ROUTES",
    "REQUEST_ID_HEADER",
    "IdFactory",
    "RequestLog",
    "accepted_request_id",
    "sequential_ids",
]

_LOGGER: Final = logging.getLogger(__name__)

REQUEST_ID_HEADER: Final = "X-Request-ID"
"""The header that carries a request id, in and out."""

ERROR_CODE_STATE_KEY: Final = "error_code"
"""The key of the request's state where an error handler leaves the code it answered
with, for the request line."""

QUIET_ROUTES: Final = frozenset({"/api/v1/health", "/metrics"})
"""Routes that probes and scrapes call every few seconds: their request lines are
``DEBUG`` unless the request fails or is refused (status 400 or more), so that a quiet
server stays quiet and a wrong token is seen (BG-74)."""

_REQUEST_ID: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{7,63}")
"""A well-formed request id: 8 to 64 of letters, digits, dot, underscore and hyphen,
starting with a letter or a digit (a UUID, a ULID or a hex string all fit)."""

_UNMATCHED: Final = "unmatched"
"""The route of a request that no route of the API took."""

type IdFactory = Callable[[], str]
"""Makes a request or connection id. The delivery layer mints no id itself: the
composition root gives it a random source (``RandomIdSource.new_correlation_id``)."""


def sequential_ids() -> IdFactory:
    """Return a factory of ids that count: 16 hexadecimal digits, for tests and tools.

    >>> new_id = sequential_ids()
    >>> new_id(), new_id()
    ('0000000000000001', '0000000000000002')
    """
    counter = itertools.count(1)
    return lambda: f"{next(counter):016x}"


def accepted_request_id(value: str | None, new_id: IdFactory) -> str:
    r"""Return the request id to use: the client's if well formed, else a new one.

    :param value: The ``X-Request-ID`` header's value, if the request has one.
    :param new_id: Makes the id used when the header is missing or malformed.

    >>> new_id = sequential_ids()
    >>> accepted_request_id("0b1c7d2e-1111-4222-8333-444455556666", new_id)
    '0b1c7d2e-1111-4222-8333-444455556666'
    >>> accepted_request_id("no spaces allowed, nor newlines\\n", new_id)
    '0000000000000001'
    """
    if value is not None and _REQUEST_ID.fullmatch(value) is not None:
        return value
    return new_id()


def _route_of(scope: Scope) -> str:
    """Return the template of the route that took the request, or ``unmatched``."""
    route = scope.get("route")
    path = getattr(route, "path", None)
    return path if isinstance(path, str) else _UNMATCHED


class RequestLog:
    """Gives each request and socket its ids, and logs the request once.

    :param app: The ASGI app it wraps.
    :param new_id: Makes request and connection ids.
    :param metrics: Counts and times each request by method, route and status (BG-74).
    """

    __slots__ = ("_app", "_metrics", "_new_id")

    def __init__(
        self, app: ASGIApp, *, new_id: IdFactory, metrics: Metrics = NO_METRICS
    ) -> None:
        """Keep the app, the id factory and the metrics."""
        self._app = app
        self._new_id = new_id
        self._metrics = metrics

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Run the app inside the correlation of its request or socket."""
        if scope["type"] == "http":
            await self._http(scope, receive, send)
        elif scope["type"] == "websocket":
            await self._websocket(scope, receive, send)
        else:
            await self._app(scope, receive, send)

    async def _http(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Run an HTTP request, then write its line."""
        request_id = accepted_request_id(
            Headers(scope=scope).get(REQUEST_ID_HEADER), self._new_id
        )
        status = 0
        started = time.perf_counter()

        async def send_with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = int(message["status"])
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        failure: Exception | None = None
        with bind(request_id=request_id):
            try:
                await self._app(scope, receive, send_with_id)
            except Exception as error:  # the boundary: logged here, once
                failure = error
                route = _route_of(scope)
                _LOGGER.error(
                    "%s %s failed with %s",
                    scope["method"],
                    route,
                    type(error).__name__,
                    exc_info=error,
                    extra=event("http.failed", method=scope["method"], route=route),
                )
            self._log_request(scope, status, time.perf_counter() - started)
        if failure is not None and status == 0:
            raise failure  # nothing was answered: let the server answer

    def _log_request(self, scope: Scope, status: int, seconds: float) -> None:
        """Write the request's line: ``DEBUG`` for a probe, ``WARNING`` if 5xx."""
        method, route = str(scope["method"]), _route_of(scope)
        milliseconds = round(seconds * 1000, 1)
        code = scope.get("state", {}).get(ERROR_CODE_STATE_KEY)
        fields = event(
            "http.request",
            method=method,
            route=route,
            status=status,
            duration_ms=milliseconds,
            error_code=code if isinstance(code, str) else None,
        )
        self._metrics.request(
            method=method, route=route, status=status, seconds=seconds
        )
        failed = status >= 500 or status == 0  # noqa: PLR2004 (HTTP's server errors)
        if failed:
            level = logging.WARNING
        elif route in QUIET_ROUTES and status < 400:  # noqa: PLR2004 (a refusal)
            level = logging.DEBUG
        else:
            level = logging.INFO
        _LOGGER.log(
            level,
            "%s %s %d in %.1f ms",
            method,
            route,
            status,
            milliseconds,
            extra=fields,
        )

    async def _websocket(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Run a socket inside its connection id; log what nothing handled."""
        closed = False

        async def watch_close(message: Message) -> None:
            nonlocal closed
            if message["type"] in {"websocket.close", "websocket.http.response.start"}:
                closed = True
            await send(message)

        with bind(connection_id=self._new_id()):
            try:
                await self._app(scope, receive, watch_close)
            except Exception as error:  # the boundary: logged here, once
                _LOGGER.error(
                    "a socket failed with %s",
                    type(error).__name__,
                    exc_info=error,
                    extra=event("socket.failed", route=_route_of(scope)),
                )
                if not closed:
                    with contextlib.suppress(Exception):
                        await send({"type": "websocket.close", "code": 1011})
