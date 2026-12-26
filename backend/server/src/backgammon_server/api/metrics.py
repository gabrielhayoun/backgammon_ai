"""``GET /metrics``: the server's numbers, in Prometheus's text format (BG-74).

The route is the one place where the server shows its internals, so it is off unless
the composition root gives it metrics (``BG_METRICS_ENABLED``), outside ``/api/v1``
(Prometheus scrapes a path of its own), and outside the OpenAPI document. Who may read
it:

- with no token configured (development only: the settings refuse that anywhere else),
  anyone;
- with one, only a request that sends ``Authorization: Bearer <BG_METRICS_TOKEN>``,
  compared in constant time. Everyone else gets 401 with the API's own error and a
  ``WWW-Authenticate: Bearer`` challenge, the same for no token, a wrong token, another
  scheme and a cookie: a cookie is never read, and neither is a query string, which ends
  up in logs. The token is never repeated in an answer.

A refusal leaves its code on the request, so the request line says
``NOT_AUTHENTICATED`` (BG-73); the line of a scrape that succeeds is ``DEBUG``, since a
scrape every few seconds would drown a quiet server
(:data:`~backgammon_server.api.request_log.QUIET_ROUTES`).
"""

import hashlib
import hmac
from http import HTTPStatus
from typing import Final

from fastapi import APIRouter, Request, Response

from backgammon_protocol import ErrorResponse
from backgammon_server.api.bearer import bearer_secret
from backgammon_server.api.request_log import ERROR_CODE_STATE_KEY
from backgammon_server.api.views import wire_response
from backgammon_server.application.metrics import MetricsExposition

__all__ = ["METRICS_PATH", "metrics_router"]

METRICS_PATH: Final = "/metrics"
"""Where the metrics are served: Prometheus's default, outside the API's prefix."""

_REFUSED: Final = ErrorResponse(
    code="NOT_AUTHENTICATED",
    message=(
        "the metrics need the token the operator set: send it as "
        "Authorization: Bearer <BG_METRICS_TOKEN>"
    ),
)
"""The one answer to any request the token does not admit: it says nothing of why."""

_CHALLENGE: Final = 'Bearer realm="metrics"'


def _digest(value: str) -> bytes:
    """Return a fixed-length digest of ``value``: a comparison then hides its length."""
    return hashlib.sha256(value.encode()).digest()


def _admitted(request: Request, token: str | None) -> bool:
    """Tell whether the request may read the metrics: none is asked, or it brings it."""
    if token is None:
        return True
    presented = bearer_secret(request.headers.get("authorization"))
    if presented is None:
        return False
    return hmac.compare_digest(_digest(presented), _digest(token))


def metrics_router(
    exposition: MetricsExposition, *, token: str | None = None
) -> APIRouter:
    """Build the router of ``GET /metrics``.

    :param exposition: Renders the metrics.
    :param token: The Bearer token a request must present; none lets anyone read, which
        the settings allow in development only.
    """
    router = APIRouter()

    @router.get(METRICS_PATH, include_in_schema=False)
    async def read_metrics(request: Request) -> Response:
        """Serve the metrics to a request the token admits."""
        if not _admitted(request, token):
            setattr(request.state, ERROR_CODE_STATE_KEY, _REFUSED.code)
            return wire_response(
                _REFUSED,
                status_code=HTTPStatus.UNAUTHORIZED,
                headers={"WWW-Authenticate": _CHALLENGE},
            )
        return Response(
            content=await exposition.render(), media_type=exposition.content_type
        )

    return router
