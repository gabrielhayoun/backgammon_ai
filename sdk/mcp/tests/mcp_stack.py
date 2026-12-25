"""The platform as an operator runs it, for the acceptance tests (BG-62).

The tests import this module as ``mcp_stack``. :func:`running` starts the real server as
a separate process over a PostgreSQL database (``uvicorn backgammon_server.main:
create_app``, with the settings in its environment), and the operator's commands are the
real ones: ``backgammon-bots create`` and ``issue`` register a bot and print its token,
and ``backgammon-bots match`` sets up a match. :func:`mcp_command` says how an MCP
client starts ``backgammon-mcp`` for that bot, as Claude Code would.

Nothing here runs in the test's own process, so nothing here is faked: the server, the
operator's tool and the MCP server are the commands a person types, and they meet only
over the network, the database and standard input and output. The database comes from
``server_postgres`` (a testcontainer, as the server's own PostgreSQL tests use).
"""

import os
import re
import socket
import subprocess
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import anyio
import httpx2
from anyio.abc import Process
from mcp import StdioServerParameters

SCRIPTS: Final = Path(sys.executable).parent
"""Where the console scripts of the environment are, beside its interpreter."""

HOST: Final = "127.0.0.1"
START_TIMEOUT: Final = 90.0
"""Seconds the server may take to answer its health check."""

STOP_TIMEOUT: Final = 30.0
"""Seconds the server may take to stop when asked, before it is killed."""

NO_PROXY: Final = {"NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost"}
"""Keeps a developer's proxy settings out of calls to this machine."""

_BOT_ID: Final = re.compile(r"with id (\S+)\.")


@dataclass(frozen=True, slots=True)
class Platform:
    """The running server, and the bot the operator registered for it.

    :param url: The server's base URL.
    :param environment: The environment the operator's commands run in.
    :param bot_id: The bot's user id.
    :param token: The bot's Bearer token, kept out of the ``repr``.
    """

    url: str
    environment: dict[str, str]
    bot_id: str
    token: str = field(repr=False)

    async def operator(self, *arguments: str) -> str:
        """Run ``backgammon-bots`` with these arguments; return its standard output.

        :raises AssertionError: If it exits with a status but 0, with its error.
        """
        return await _run(self.environment, SCRIPTS / "backgammon-bots", *arguments)

    def mcp_command(self) -> StdioServerParameters:
        """Return how an MCP client starts ``backgammon-mcp`` for the bot."""
        return StdioServerParameters(
            command=str(SCRIPTS / "backgammon-mcp"),
            args=[],
            env={
                **NO_PROXY,
                "BG_BOT_TOKEN": self.token,
                "BG_SERVER_URL": self.url,
            },
        )


@asynccontextmanager
async def running(database_url: str, log: Path) -> AsyncIterator[Platform]:
    """Start the server over a database, register a bot, and stop the server at the end.

    :param database_url: A migrated PostgreSQL database that nothing else uses.
    :param log: Where the server's output goes, for the failure that needs it.
    """
    environment = {
        **NO_PROXY,
        "PATH": os.environ.get("PATH", ""),
        "BG_ENV": "development",
        "BG_COOKIE_SECURE": "false",
        "BG_DATABASE_URL": database_url,
    }
    created = await _run(environment, SCRIPTS / "backgammon-bots", "create", "Claude")
    match = _BOT_ID.search(created)
    assert match is not None, created
    bot_id = match.group(1)
    token = (
        await _run(environment, SCRIPTS / "backgammon-bots", "issue", bot_id)
    ).strip()
    port = _free_port()
    url = f"http://{HOST}:{port}"
    with log.open("wb") as output:
        async with await anyio.open_process(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "backgammon_server.main:create_app",
                "--factory",
                "--host",
                HOST,
                "--port",
                str(port),
                "--log-level",
                "warning",
            ],
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=output,
        ) as server:
            try:
                await _until_healthy(url, server, log)
                yield Platform(url, environment, bot_id, token)
            finally:
                await _stop(server)


async def _run(environment: dict[str, str], script: Path, *arguments: str) -> str:
    """Run a console script to its end; return its standard output."""
    result = await anyio.run_process(
        [str(script), *arguments], env=environment, check=False
    )
    assert result.returncode == 0, result.stderr.decode()
    return result.stdout.decode()


def _free_port() -> int:
    """Return a port nothing listens on now."""
    with socket.socket() as listener:
        listener.bind((HOST, 0))
        return int(listener.getsockname()[1])


async def _until_healthy(url: str, server: Process, log: Path) -> None:
    """Wait for the server's health check to answer, or fail with what it said."""
    async with httpx2.AsyncClient() as client:
        with anyio.fail_after(START_TIMEOUT):
            while True:
                assert server.returncode is None, await anyio.Path(log).read_text()
                try:
                    if (await client.get(f"{url}/api/v1/health")).is_success:
                        return
                except httpx2.TransportError:
                    pass  # not listening yet
                await anyio.sleep(0.2)


async def _stop(server: Process) -> None:
    """Ask the server to stop, and kill it if it does not."""
    if server.returncode is None:
        server.terminate()
        with anyio.move_on_after(STOP_TIMEOUT) as waited:
            await server.wait()
        if waited.cancelled_caught:
            server.kill()
            await server.wait()
