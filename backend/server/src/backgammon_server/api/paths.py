"""Where the REST API lives: its prefix, its documents and the paths it points to.

Everything the API serves is under ``/api/v1``, which the frontend's development proxy
forwards to the server and which leaves the rest of the site to the single-page app.

>>> match_path("0b7a9a5e-4c8e-4ab0-9d39-2f5f0b9e8a10")
'/api/v1/matches/0b7a9a5e-4c8e-4ab0-9d39-2f5f0b9e8a10'
"""

from typing import Final

__all__ = [
    "API_PREFIX",
    "DOCS_URL",
    "GUEST_SESSIONS_PATH",
    "OPENAPI_URL",
    "match_path",
]

API_PREFIX: Final = "/api/v1"
"""The prefix of every path of the API's first version."""

OPENAPI_URL: Final = f"{API_PREFIX}/openapi.json"
"""Where the OpenAPI document is served."""

DOCS_URL: Final = f"{API_PREFIX}/docs"
"""Where the browsable documentation, Swagger UI, is served."""

GUEST_SESSIONS_PATH: Final = f"{API_PREFIX}/guest-sessions"
"""Where a browser starts a guest session."""


def match_path(match_id: str) -> str:
    """Return the path that loads a match, as a ``Location`` header names it.

    :param match_id: The match.
    """
    return f"{API_PREFIX}/matches/{match_id}"
