"""The entry point: ``backgammon-mcp`` serves MCP over stdin and stdout (BG-61).

An MCP client starts it as a subprocess (``claude mcp add --env BG_BOT_TOKEN=...
backgammon -- uv run backgammon-mcp``) and speaks MCP with it over its standard input
and output. It reads ``BG_BOT_TOKEN`` and ``BG_SERVER_URL``, checks the token with
``GET /api/v1/bot/me`` before it serves anything, and when something is wrong, the
token missing, refused or revoked, the platform not answering, it says so in one line
on standard error and exits with status 1. Standard output carries nothing but MCP
frames; the MCP SDK's logging and everything this package says go to standard error,
and none of it holds the token.
"""

import asyncio
import os
import sys
from collections.abc import Awaitable, Callable, Mapping
from typing import Final, TextIO

from backgammon_bot import BotClient, BotSdkError, ConnectionLostError
from backgammon_mcp.errors import McpServerError
from backgammon_mcp.player import Player
from backgammon_mcp.server import serve_stdio
from backgammon_mcp.settings import Settings, read_settings

__all__ = ["main", "run"]

type Serve = Callable[[Player], Awaitable[None]]
"""Serves the tools of a Player: over standard input and output, or a stand-in."""

type ClientFactory = Callable[[Settings], BotClient]
"""Makes the Bot API's client from the settings."""

_PROGRAM: Final = "backgammon-mcp"


def main() -> None:
    """Run the server with the process's environment, and exit with its status."""
    sys.exit(run(os.environ, sys.stderr))


def run(
    environ: Mapping[str, str],
    stderr: TextIO,
    serve: Serve = serve_stdio,
    client_factory: ClientFactory | None = None,
) -> int:
    """Check the token, serve until the MCP client closes the connection, and return.

    :param environ: The variables ``BG_BOT_TOKEN`` and ``BG_SERVER_URL`` are read from.
    :param stderr: Where a problem is said, in one line.
    :param serve: Serves the tools; standard input and output by default.
    :param client_factory: Makes the Bot API's client; the SDK's by default.
    :return: The exit status: 0 when the client closed the connection, 1 on a problem.
    """
    make = client_factory or _client
    try:
        asyncio.run(_serve(make(read_settings(environ)), serve))
    except McpServerError as error:
        return _say(stderr, str(error))
    except ConnectionLostError as error:
        return _say(
            stderr,
            f"the platform did not answer ({error}): is it running, and is "
            "BG_SERVER_URL right?",
        )
    except BotSdkError as error:
        return _say(stderr, str(error))
    return 0


async def _serve(client: BotClient, serve: Serve) -> None:
    """Check the token, then serve the tools over the client."""
    async with client:
        await client.me()
        await serve(Player(client))


def _client(settings: Settings) -> BotClient:
    """Make the SDK's client for the settings."""
    return BotClient(settings.server_url, settings.token)


def _say(stderr: TextIO, message: str) -> int:
    """Say what is wrong, on one line of standard error, and return the status 1."""
    print(f"{_PROGRAM}: {message}", file=stderr)
    return 1
