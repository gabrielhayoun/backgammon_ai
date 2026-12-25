"""The server as a subprocess over stdio, as an MCP client starts it (BG-61).

``python -m backgammon_mcp`` is what ``backgammon-mcp`` runs. These tests start it as a
real subprocess with the environment an MCP client gives it, against the real platform
served in this test's event loop, and speak MCP to it over its standard input and
output with the MCP SDK's own stdio client, which refuses a line of stdout that is not a
JSON-RPC message. The failure of a start is checked on the process's own streams.
"""

import sys
from typing import Final

import anyio
import pytest
from mcp import Client, StdioServerParameters
from mcp_model import Model
from sdk_server import serving

from backgammon_bot import BotClient
from backgammon_protocol import BotMatchRequest, MatchToPoints

pytestmark = pytest.mark.anyio

DEADLINE: Final = 120.0
ONE_POINT: Final = BotMatchRequest(
    opponent="bot-random", format=MatchToPoints(type="match", length=1)
)
NO_PROXY: Final = {"NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost"}


def command(environment: dict[str, str]) -> StdioServerParameters:
    """Return how a client starts the server: the interpreter, the module, the env."""
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", "backgammon_mcp"],
        env={**NO_PROXY, **environment},
    )


async def test_a_model_plays_a_match_through_the_server_started_as_a_subprocess() -> (
    None
):
    with anyio.fail_after(DEADLINE):
        async with serving(seed=7) as live:
            issued = await live.issue()
            async with BotClient(live.url, issued.token) as bot:
                match_id = (await bot.start_match(ONE_POINT)).match_id
            environment = {"BG_BOT_TOKEN": issued.token, "BG_SERVER_URL": live.url}

            async with Client(command(environment)) as client:
                tools = {tool.name for tool in (await client.list_tools()).tools}
                rules = await client.read_resource("backgammon://rules")
                final = await Model(client, match_id).play_out()

    assert {"get_match_state", "wait_for_turn", "roll_dice", "make_play"} <= tools
    assert "decides what is legal" in rules.contents[0].text  # type: ignore[union-attr]
    assert final.status == "finished"
    assert issued.token not in rules.contents[0].text  # type: ignore[union-attr]


@pytest.mark.parametrize(
    ("environment", "words"),
    [
        ({}, "BG_BOT_TOKEN is not set"),
        (
            {"BG_BOT_TOKEN": "bgb_a_token_the_platform_does_not_know"},
            "refused the bot token",
        ),
    ],
)
async def test_a_server_that_cannot_start_says_why_on_stderr_and_writes_no_frame(
    environment: dict[str, str], words: str
) -> None:
    with anyio.fail_after(DEADLINE):
        async with serving(seed=7) as live:
            await live.issue()
            result = await anyio.run_process(
                [sys.executable, "-m", "backgammon_mcp"],
                env={**NO_PROXY, "BG_SERVER_URL": live.url, **environment},
                check=False,
            )

    assert result.returncode == 1
    assert result.stdout == b""
    assert words in result.stderr.decode()
    assert "bgb_" not in result.stderr.decode()
