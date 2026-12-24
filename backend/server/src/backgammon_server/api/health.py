"""The health check: whether the server is up, for Docker Compose and load balancers.

The server is healthy while its database answers (BG-36): the composition root hands the
route a probe of the database, which the route asks on each request, giving it
:data:`DATABASE_TIMEOUT` seconds. A server over the in-memory store has no probe, and is
healthy while it runs. The status code carries the answer, as Compose reads it: 200 with
a ``HealthResponse``, or 503 with an ``ErrorResponse``.
"""

import asyncio
from collections.abc import Awaitable, Callable
from http import HTTPStatus
from typing import Final

from fastapi import APIRouter, Response

from backgammon_protocol import ErrorResponse, HealthResponse
from backgammon_server.api.errors import documented_refusal
from backgammon_server.api.paths import API_PREFIX
from backgammon_server.api.views import wire_response

__all__ = ["DATABASE_TIMEOUT", "DatabaseProbe", "health_router"]

type DatabaseProbe = Callable[[], Awaitable[bool]]
"""Tells whether the server's database answers: ``True`` if it does."""

DATABASE_TIMEOUT: Final = 3.0
"""Seconds the health check waits for the database before it reports it down."""

_HEALTHY: Final = HealthResponse(status="ok")
"""The answer of a server that is up, with its database."""

_DATABASE_DOWN: Final = ErrorResponse(
    code="INTERNAL_ERROR",
    message="the server is up, but its database does not answer",
)
"""The answer of a server whose database does not answer: it cannot serve."""


def health_router(
    database_probe: DatabaseProbe | None = None, *, timeout: float = DATABASE_TIMEOUT
) -> APIRouter:
    """Build the router of the health check, ``GET /api/v1/health``.

    :param database_probe: Tells whether the database answers; none when the server
        keeps its data in memory.
    :param timeout: Seconds the probe has to answer, after which the database counts
        as down.
    """
    router = APIRouter(prefix=API_PREFIX, tags=["health"])

    @router.get(
        "/health",
        operation_id="check_health",
        response_model=HealthResponse,
        response_description="The server is up, and so is its database.",
        responses={
            HTTPStatus.SERVICE_UNAVAILABLE: documented_refusal(
                "`INTERNAL_ERROR`: the server is up, but its database does not answer."
            )
        },
        summary="Check that the server and its database are up",
        description=(
            'Answers `{"status": "ok"}` while the server runs and its database '
            "answers, and 503 when the database does not answer within a few seconds. "
            "It needs no session."
        ),
    )
    async def check_health() -> Response:
        """Answer that the server is up, unless its database does not answer."""
        if database_probe is not None and not await _answers(database_probe, timeout):
            return wire_response(
                _DATABASE_DOWN, status_code=HTTPStatus.SERVICE_UNAVAILABLE
            )
        return wire_response(_HEALTHY)

    return router


async def _answers(database_probe: DatabaseProbe, within: float) -> bool:
    """Ask the probe, giving it ``within`` seconds; a probe too slow says no."""
    try:
        async with asyncio.timeout(within):
            return await database_probe()
    except TimeoutError:
        return False
