"""How the API refuses a request: every error to a status, a stable code and a message.

The use cases raise the application's errors, and the engine its refusals; neither
knows HTTP. :func:`refusal_for` maps them, the most specific row first:

=====================================================  ======  =====================
Error                                                  Status  Code
=====================================================  ======  =====================
``InvalidBotTokenError``, ``RevokedBotTokenError``:    401     ``NOT_AUTHENTICATED``
no valid bot token, with ``WWW-Authenticate: Bearer``
``AuthenticationError``: no cookie, or an unknown or   401     ``NOT_AUTHENTICATED``
expired session
``PermissionDeniedError``: no role, no seat, or a      403     ``FORBIDDEN``
page that is not on ``BG_ALLOWED_ORIGINS``
``BotNotFoundError``: the body names no bot            422     ``NOT_FOUND``
``UserNotFoundError``: only corrupt data causes it     500     ``INTERNAL_ERROR``
``NotFoundError``: no such match                       404     ``NOT_FOUND``
``StaleTurnError``                                     409     ``STALE_TURN``
``RateLimitedError``: too many calls, guests or        429     ``LIMIT_REACHED``
matches, with ``Retry-After``
``TooManyMatchesError``: too many matches in progress  409     ``LIMIT_REACHED``
``BotUnavailableError``: a catalogue bot cannot play   409     ``BOT_UNAVAILABLE``
``MatchSessionClosedError``: the server is stopping    503     ``INTERNAL_ERROR``
an engine refusal: the wrong phase or side, or no      409     its own code
cube
an unknown play                                        422     ``UNKNOWN_PLAY``
anything else, conflicts included                      500     ``INTERNAL_ERROR``
=====================================================  ======  =====================

Expected refusals carry the error's own message, which the application writes for its
callers; a failure (500) carries :data:`INTERNAL_ERROR_MESSAGE` only, and is logged. A
refusal may carry headers too (:attr:`Refusal.headers`): the Bot API's 401 challenges
for a Bearer token (RFC 6750), and a rate's 429 says when to call again (BG-50).
The engine's codes come from the protocol's :func:`~backgammon_protocol.error_code`, so
the socket (BG-24) and REST give the same code to the same error.

:func:`add_error_handlers` makes every refusal of an app an ``ErrorResponse``: the
errors above, an invalid request (422 ``INVALID_MESSAGE``), and what the framework
refuses by itself, such as an unknown path (404) or a method a route does not accept
(405).
"""

import logging
import math
from collections.abc import Mapping
from dataclasses import dataclass, replace
from http import HTTPStatus
from types import MappingProxyType
from typing import Final

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

import backgammon_engine as engine
from backgammon_protocol import ErrorCode, ErrorResponse, error_code
from backgammon_server.api.views import wire_response
from backgammon_server.application import (
    ApplicationError,
    AuthenticationError,
    BotNotFoundError,
    BotUnavailableError,
    InvalidBotTokenError,
    MatchSessionClosedError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitedError,
    RevokedBotTokenError,
    StaleTurnError,
    TooManyMatchesError,
    UserNotFoundError,
)
from backgammon_server.application.logs import event

__all__ = [
    "BEARER_CHALLENGE",
    "CROSS_SITE",
    "INTERNAL_ERROR_MESSAGE",
    "NO_SESSION",
    "TOO_MANY_REQUESTS",
    "Refusal",
    "add_error_handlers",
    "code_for_status",
    "documented_refusal",
    "refusal_for",
    "retry_after_seconds",
]

BEARER_CHALLENGE: Final = 'Bearer realm="bot"'
"""The ``WWW-Authenticate`` value of the Bot API's 401: it asks for a Bearer token
(RFC 6750)."""

_LOGGER: Final = logging.getLogger(__name__)

INTERNAL_ERROR_MESSAGE: Final = (
    "the server failed to handle this request; the failure has been logged"
)
"""The message of every failure: it reveals nothing of what went wrong inside."""

NO_SESSION: Final = (
    "`NOT_AUTHENTICATED`: the request has no session cookie, or its session is unknown "
    "or has expired."
)
"""How the OpenAPI document describes a 401."""

TOO_MANY_REQUESTS: Final = (
    "`LIMIT_REACHED`: too many calls lately from this guest, or too many guests "
    "created, or matches started, from this address or by this guest; `Retry-After` "
    "says how many seconds to wait."
)
"""How the OpenAPI document describes a 429 of the cookie routes."""

CROSS_SITE: Final = (
    "`FORBIDDEN`: the request changes something and comes from a page whose `Origin` "
    "is not on the server's allowed origins (`BG_ALLOWED_ORIGINS`)."
)
"""How the OpenAPI document describes the 403 of an unsafe request from another page."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Refusal:
    """How the API refuses a request.

    :param status: The HTTP status of the answer.
    :param error: Its body: the stable code and a message.
    :param retry_after: For a rate's ``LIMIT_REACHED``, the whole seconds to wait before
        calling again; ``None`` otherwise.
    :param challenge: For the Bot API's 401, the ``WWW-Authenticate`` value; ``None``
        otherwise.
    """

    status: HTTPStatus
    error: ErrorResponse
    retry_after: int | None = None
    challenge: str | None = None

    @property
    def is_failure(self) -> bool:
        """Whether the server failed (a 500), rather than refused a request it got."""
        return self.status == HTTPStatus.INTERNAL_SERVER_ERROR

    @property
    def headers(self) -> dict[str, str]:
        """The answer's headers: ``Retry-After``, ``WWW-Authenticate``, or none."""
        headers: dict[str, str] = {}
        if self.retry_after is not None:
            headers["Retry-After"] = str(self.retry_after)
        if self.challenge is not None:
            headers["WWW-Authenticate"] = self.challenge
        return headers


_FAILURE: Final = Refusal(
    status=HTTPStatus.INTERNAL_SERVER_ERROR,
    error=ErrorResponse(code="INTERNAL_ERROR", message=INTERNAL_ERROR_MESSAGE),
)

_APPLICATION_REFUSALS: Final[
    tuple[tuple[type[ApplicationError], HTTPStatus, ErrorCode], ...]
] = (
    (InvalidBotTokenError, HTTPStatus.UNAUTHORIZED, "NOT_AUTHENTICATED"),
    (RevokedBotTokenError, HTTPStatus.UNAUTHORIZED, "NOT_AUTHENTICATED"),
    (AuthenticationError, HTTPStatus.UNAUTHORIZED, "NOT_AUTHENTICATED"),
    (PermissionDeniedError, HTTPStatus.FORBIDDEN, "FORBIDDEN"),
    (BotNotFoundError, HTTPStatus.UNPROCESSABLE_CONTENT, "NOT_FOUND"),
    (UserNotFoundError, HTTPStatus.INTERNAL_SERVER_ERROR, "INTERNAL_ERROR"),
    (NotFoundError, HTTPStatus.NOT_FOUND, "NOT_FOUND"),
    (StaleTurnError, HTTPStatus.CONFLICT, "STALE_TURN"),
    (RateLimitedError, HTTPStatus.TOO_MANY_REQUESTS, "LIMIT_REACHED"),
    (TooManyMatchesError, HTTPStatus.CONFLICT, "LIMIT_REACHED"),
    (BotUnavailableError, HTTPStatus.CONFLICT, "BOT_UNAVAILABLE"),
    (MatchSessionClosedError, HTTPStatus.SERVICE_UNAVAILABLE, "INTERNAL_ERROR"),
)
"""The application's errors the API expects, most specific first; any other
application error, the conflicts included, is a failure."""

_ENGINE_STATUSES: Final[Mapping[ErrorCode, HTTPStatus]] = MappingProxyType(
    {
        "WRONG_PHASE": HTTPStatus.CONFLICT,
        "WRONG_SIDE": HTTPStatus.CONFLICT,
        "CUBE_UNAVAILABLE": HTTPStatus.CONFLICT,
        "UNKNOWN_PLAY": HTTPStatus.UNPROCESSABLE_CONTENT,
    }
)
"""The status of each code the engine's refusals have: 409 when the match's state
refuses the command, 422 when the command names a play the turn does not have."""

_STATUS_CODES: Final[Mapping[int, ErrorCode]] = MappingProxyType(
    {
        HTTPStatus.UNAUTHORIZED: "NOT_AUTHENTICATED",
        HTTPStatus.FORBIDDEN: "FORBIDDEN",
        HTTPStatus.NOT_FOUND: "NOT_FOUND",
    }
)
"""The code of each framework status that has a meaning of its own."""


def refusal_for(error: Exception) -> Refusal:
    """Return how the API refuses a request that raised ``error``.

    :param error: What a use case, the engine or anything else raised.
    :return: The status, the code and the message of the answer.

    >>> from backgammon_server.application import MatchNotFoundError
    >>> refusal = refusal_for(MatchNotFoundError("no match has id m-9"))
    >>> refusal.status.value, refusal.error.code, refusal.error.message
    (404, 'NOT_FOUND', 'no match has id m-9')
    >>> refusal_for(RuntimeError("boom")).error.message == INTERNAL_ERROR_MESSAGE
    True
    """
    if isinstance(error, ApplicationError):
        for kind, status, code in _APPLICATION_REFUSALS:
            if isinstance(error, kind):
                return _with_headers(_refusal(status, code, error), error)
    elif isinstance(error, engine.EngineError):
        code = error_code(error)
        engine_status = _ENGINE_STATUSES.get(code)
        if engine_status is not None:
            return _refusal(engine_status, code, error)
    return _FAILURE


def code_for_status(status: int) -> ErrorCode:
    """Return the code of a status the web framework answers by itself.

    Routing answers 404 for an unknown path and 405 for a method a route does not
    accept; neither comes from a use case.

    :param status: The HTTP status.
    :return: ``NOT_AUTHENTICATED``, ``FORBIDDEN`` or ``NOT_FOUND`` for 401, 403 and
        404; ``INTERNAL_ERROR`` for a 5xx; ``INVALID_MESSAGE`` for any other status.
    """
    if status >= HTTPStatus.INTERNAL_SERVER_ERROR:
        return "INTERNAL_ERROR"
    return _STATUS_CODES.get(status, "INVALID_MESSAGE")


def documented_refusal(description: str) -> dict[str, object]:
    """Describe a refusal in the OpenAPI document: an ``ErrorResponse`` body.

    :param description: When the refusal happens, starting with its code.
    :return: A new entry of a route's ``responses``.
    """
    return {"model": ErrorResponse, "description": description}


def add_error_handlers(app: FastAPI) -> None:
    """Make every refusal of ``app`` an ``ErrorResponse`` with a stable code.

    :param app: The app; its own handlers of invalid requests and HTTP errors are
        replaced.
    """
    app.exception_handler(ApplicationError)(_refuse)
    app.exception_handler(engine.EngineError)(_refuse)
    app.exception_handler(RequestValidationError)(_refuse_invalid_request)
    app.exception_handler(StarletteHTTPException)(_refuse_http_error)
    app.exception_handler(Exception)(_fail)


def retry_after_seconds(error: RateLimitedError) -> int:
    """Return how long a refused caller waits, in whole seconds, rounded up, from 1.

    :param error: The refusal, with its exact wait.

    >>> from datetime import timedelta
    >>> busy = RateLimitedError("busy", retry_after=timedelta(seconds=2.1))
    >>> retry_after_seconds(busy)
    3
    """
    return max(1, math.ceil(error.retry_after.total_seconds()))


def _refusal(status: HTTPStatus, code: ErrorCode, error: Exception) -> Refusal:
    """Return the refusal of an expected error, or the failure for a 500."""
    if status == HTTPStatus.INTERNAL_SERVER_ERROR:
        return _FAILURE
    message = str(error) or f"the request was refused: {type(error).__name__}"
    return Refusal(status=status, error=ErrorResponse(code=code, message=message))


def _with_headers(refusal: Refusal, error: ApplicationError) -> Refusal:
    """Add what a client needs besides the body: a wait, or a Bearer challenge."""
    if isinstance(error, RateLimitedError):
        return replace(refusal, retry_after=retry_after_seconds(error))
    if isinstance(error, InvalidBotTokenError | RevokedBotTokenError):
        return replace(refusal, challenge=BEARER_CHALLENGE)
    return refusal


def _answer(refusal: Refusal) -> Response:
    """Return the response of a refusal, with its headers."""
    return wire_response(
        refusal.error, status_code=refusal.status, headers=refusal.headers or None
    )


def _remember(request: Request, refusal: Refusal | ErrorCode) -> None:
    """Leave the code of the answer on the request, for the request line (BG-73)."""
    code = refusal if isinstance(refusal, str) else refusal.error.code
    request.state.error_code = code


async def _refuse(request: Request, error: Exception) -> Response:
    """Answer an application or engine error; log it if it is a failure (PY510)."""
    refusal = refusal_for(error)
    _remember(request, refusal)
    if refusal.is_failure:
        route = getattr(request.scope.get("route"), "path", "unmatched")
        _LOGGER.error(
            "%s %s failed with %s",
            request.method,
            route,
            type(error).__name__,
            exc_info=error,
            extra=event("http.failed", method=request.method, route=route),
        )
    return _answer(refusal)


async def _refuse_invalid_request(
    request: Request, error: RequestValidationError
) -> Response:
    """Answer a request whose body or parameters are not valid: 422, naming each."""
    _remember(request, "INVALID_MESSAGE")
    message = "; ".join(
        f"{'.'.join(str(part) for part in detail['loc'])}: {detail['msg']}"
        for detail in error.errors()
    )
    body = ErrorResponse(
        code="INVALID_MESSAGE", message=message or "the request is not valid"
    )
    return wire_response(body, status_code=HTTPStatus.UNPROCESSABLE_CONTENT)


async def _refuse_http_error(
    request: Request, error: StarletteHTTPException
) -> Response:
    """Answer what the framework refuses by itself, keeping headers such as Allow."""
    code = code_for_status(error.status_code)
    _remember(request, code)
    body = ErrorResponse(
        code=code,
        message=f"{request.method} {request.url.path}: {error.detail}",
    )
    return wire_response(body, status_code=error.status_code, headers=error.headers)


async def _fail(request: Request, error: Exception) -> Response:
    """Answer an exception nobody expected: 500, revealing nothing.

    Starlette raises the exception again once this answer is sent, and the request log
    around the app (:class:`~backgammon_server.api.request_log.RequestLog`) logs it,
    once, with the request's ids.
    """
    refusal = refusal_for(error)
    _remember(request, refusal)
    return _answer(refusal)
