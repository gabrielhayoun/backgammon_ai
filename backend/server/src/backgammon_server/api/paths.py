"""Where the API lives: its prefix, its documents, the paths it points to, its sockets.

Everything the REST API serves is under ``/api/v1``, and the live channels are under
``/ws`` (ADR-005); the frontend's development proxy forwards both to the server, which
leaves the rest of the site to the single-page app.

>>> match_path("0b7a9a5e-4c8e-4ab0-9d39-2f5f0b9e8a10")
'/api/v1/matches/0b7a9a5e-4c8e-4ab0-9d39-2f5f0b9e8a10'
>>> match_channel_path("0b7a9a5e-4c8e-4ab0-9d39-2f5f0b9e8a10")
'/ws/matches/0b7a9a5e-4c8e-4ab0-9d39-2f5f0b9e8a10'
>>> bot_match_path("0b7a9a5e-4c8e-4ab0-9d39-2f5f0b9e8a10")
'/api/v1/bot/matches/0b7a9a5e-4c8e-4ab0-9d39-2f5f0b9e8a10'
"""

from typing import Final

__all__ = [
    "API_PREFIX",
    "BOT_CHANNEL_PATH",
    "BOT_PREFIX",
    "DOCS_URL",
    "GUEST_SESSIONS_PATH",
    "MATCH_CHANNEL_PATH",
    "OPENAPI_URL",
    "bot_match_path",
    "match_channel_path",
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

MATCH_CHANNEL_PATH: Final = "/ws/matches/{match_id}"
"""Where a participant opens the live channel of a match: a WebSocket (BG-24)."""


def match_path(match_id: str) -> str:
    """Return the path that loads a match, as a ``Location`` header names it.

    :param match_id: The match.
    """
    return f"{API_PREFIX}/matches/{match_id}"


def match_channel_path(match_id: str) -> str:
    """Return the path of a match's live channel, the WebSocket its players open.

    :param match_id: The match.
    """
    return MATCH_CHANNEL_PATH.format(match_id=match_id)


BOT_PREFIX: Final = f"{API_PREFIX}/bot"
"""The prefix of the Bot API's REST routes, which outside bots call with a Bearer token
(BG-50)."""

BOT_CHANNEL_PATH: Final = "/ws/bot"
"""Where an outside bot opens its socket, for all its matches (BG-50)."""


def bot_match_path(match_id: str) -> str:
    """Return the path where a bot reads one of its matches, as ``Location`` names it.

    :param match_id: The match.
    """
    return f"{BOT_PREFIX}/matches/{match_id}"
