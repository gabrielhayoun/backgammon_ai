"""The health check: whether the server is up, for Docker Compose and load balancers."""

from typing import Final

from fastapi import APIRouter, Response

from backgammon_protocol import HealthResponse
from backgammon_server.api.paths import API_PREFIX
from backgammon_server.api.views import wire_response

__all__ = ["health_router"]

_HEALTHY: Final = HealthResponse(status="ok")
"""The only answer: a server that is down does not answer at all."""


def health_router() -> APIRouter:
    """Build the router of the health check, ``GET /api/v1/health``."""
    router = APIRouter(prefix=API_PREFIX, tags=["health"])

    @router.get(
        "/health",
        operation_id="check_health",
        response_model=HealthResponse,
        response_description="The server is up.",
        summary="Check that the server is up",
        description=(
            'Answers `{"status": "ok"}` while the server runs. It needs no session.'
        ),
    )
    async def check_health() -> Response:
        """Answer that the server is up."""
        return wire_response(_HEALTHY)

    return router
