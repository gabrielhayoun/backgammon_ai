"""The Bot API's credential: a Bearer token, and the bot behind it (BG-50, ADR-010).

An outside bot proves who it is with the token the operator issued (BG-49), in one
header, ``Authorization: Bearer <token>``, on every REST request and on its socket's
upgrade request. Nothing else is read: never a query string, which ends up in logs,
and never a cookie, so that a browser's session can never act as a bot. The cookie
routes read no ``Authorization`` header either (:mod:`~backgammon_server.api.sessions`).

:func:`authenticate_bot` turns the header's token into an
:class:`~backgammon_server.application.AuthenticatedBot` with the application's
:class:`~backgammon_server.application.VerifyBotToken`; a missing token, a malformed,
unknown or revoked one, and one whose bot is gone all raise an
:class:`~backgammon_server.application.AuthenticationError`, which the API answers 401
with ``WWW-Authenticate: Bearer``. No refusal repeats the token. :func:`count_call` then
counts the call against the token's rate (Q009), and :func:`bot_dependency` builds the
dependency of the Bot API's routes, which does both.
"""

import math
from collections.abc import Awaitable, Callable
from typing import Annotated, Final

from fastapi import Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.security.utils import get_authorization_scheme_param

from backgammon_server.application import (
    AuthenticatedBot,
    InvalidBotTokenError,
    RateLimitedError,
    RateLimiter,
    VerifyBotToken,
)

__all__ = [
    "BOT_SCHEME",
    "authenticate_bot",
    "bearer_secret",
    "bot_dependency",
    "count_call",
]

BOT_SCHEME: Final = HTTPBearer(
    scheme_name="BotToken",
    bearerFormat="bgb_ and 43 URL-safe characters",
    description=(
        "A bot token that the operator issued with `backgammon-bots issue`, sent as "
        "`Authorization: Bearer <token>`; never in a URL. The Bot API ignores cookies."
    ),
    auto_error=False,
)
"""Reads the Bearer token for a route, and describes it in the OpenAPI document.

It never refuses a request itself: :func:`authenticate_bot` does, with an error the API
answers as every other refusal."""

_NO_BEARER: Final = (
    "the request carries no bot token: send the token the operator issued as "
    "Authorization: Bearer <token>"
)


def bearer_secret(authorization: str | None) -> str | None:
    """Return the token of an ``Authorization`` header, if it is a Bearer one.

    :param authorization: The header's value; ``None`` without one.
    :return: The token, or ``None`` for no header, another scheme or no token.

    >>> bearer_secret("Bearer bgb_abc"), bearer_secret("bearer bgb_abc")
    ('bgb_abc', 'bgb_abc')
    >>> bearer_secret("Basic dXNlcg=="), bearer_secret("Bearer"), bearer_secret(None)
    (None, None, None)
    """
    scheme, token = get_authorization_scheme_param(authorization)
    if scheme.lower() != "bearer" or not token:
        return None
    return token


async def authenticate_bot(
    verify: VerifyBotToken, presented: str | None
) -> AuthenticatedBot:
    """Return the bot behind a presented token, and the token's id.

    :param verify: The use case that verifies a token.
    :param presented: The Bearer token; ``None`` when the request carries none.
    :raises InvalidBotTokenError: If there is no token, or no bot stands behind it.
    :raises RevokedBotTokenError: If the operator revoked it.
    """
    if not presented:
        raise InvalidBotTokenError(_NO_BEARER)
    return await verify.execute(presented)


def count_call(calls: RateLimiter, caller: AuthenticatedBot) -> None:
    """Count one call of the token against its rate.

    :param calls: The limiter of the bots' calls, keyed by token.
    :param caller: The bot and its token.
    :raises RateLimitedError: If the token made all the calls its rate allows lately;
        the call is not counted.
    """
    wait = calls.acquire(caller.token_id)
    if wait is not None:
        seconds = max(1, math.ceil(wait.total_seconds()))
        msg = f"too many calls with this bot token: call again in {seconds} s"
        raise RateLimitedError(msg, retry_after=wait)


def bot_dependency(
    verify: VerifyBotToken, calls: RateLimiter
) -> Callable[[HTTPAuthorizationCredentials | None], Awaitable[AuthenticatedBot]]:
    """Build the dependency of the Bot API's routes: who calls, and one more call.

    :param verify: The use case that verifies a token.
    :param calls: The limiter of the bots' calls, keyed by token.
    :return: A FastAPI dependency that reads the Bearer token, returns the bot behind
        it and counts the call, or raises as :func:`authenticate_bot` and
        :func:`count_call` do.
    """

    async def current_bot(
        credentials: Annotated[
            HTTPAuthorizationCredentials | None, Security(BOT_SCHEME)
        ],
    ) -> AuthenticatedBot:
        """Return the bot behind the request's Bearer token, counting the call."""
        presented = None if credentials is None else credentials.credentials
        caller = await authenticate_bot(verify, presented)
        count_call(calls, caller)
        return caller

    return current_bot
