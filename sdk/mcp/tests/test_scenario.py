"""A whole match played through the tools alone, and the secrecy of the token (BG-61).

An MCP client session is connected in memory to the server, over the SDK's real client,
which talks to an in-memory fake of the Bot API: the whole path from a tool to the wire
and back runs, with no network and no platform. The "model" here is a few lines that
read what each tool says and call the next, as the tools' texts tell a model to.
"""

import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest
from mcp import Client
from mcp.types import CallToolResult
from mcp_builders import MATCH, detail
from mcp_fakes import FakeClock, FakeGateway
from mcp_platform import TOKEN, FakePlatform

from backgammon_bot import CommandRefusedError, ConnectionLostError, TooManyCallsError
from backgammon_mcp.player import Player
from backgammon_mcp.rules import RULES_URI
from backgammon_mcp.server import build_server

pytestmark = pytest.mark.anyio


def a_match_of_two_turns() -> tuple[FakeGateway, FakeClock]:
    """Return a world where the bot plays two turns and wins, as the opponent moves."""
    clock = FakeClock()
    gateway = FakeGateway(clock)
    gateway.put(detail("turn", turn_id=1))
    gateway.then(
        MATCH,
        detail("play", turn_id=2),  # after the first roll
        detail(None, turn_id=3),  # after the first play: the opponent moves
        detail("play", turn_id=5),  # after the second roll
        detail("over", turn_id=6),  # after the second play: the match is won
    )
    gateway.on_poll.append(lambda: gateway.put(detail("turn", turn_id=4)))
    return gateway, clock


@asynccontextmanager
async def mcp_over(
    gateway: FakeGateway, clock: FakeClock, platform: FakePlatform | None = None
) -> AsyncIterator[Client]:
    """Connect an MCP client to the server, over the real SDK client and a fake API."""
    platform = platform or FakePlatform(gateway)
    async with platform.client() as bot_client:
        player = Player(bot_client, sleep=clock.sleep, now=clock.now)
        async with Client(build_server(player)) as client:
            yield client


async def call(client: Client, tool: str, **arguments: object) -> CallToolResult:
    """Call a tool, and fail the test if it is an error."""
    result = await client.call_tool(tool, dict(arguments))
    assert not result.is_error, result.content
    return result


async def model_plays(client: Client) -> list[str]:
    """Play the match out as a model does: wait, then do what the tools say is owed."""
    called: list[str] = []
    while True:
        waited = await call(client, "wait_for_turn", match_id=MATCH, timeout_seconds=5)
        called.append("wait_for_turn")
        structure = waited.structured_content
        assert structure is not None
        if structure["outcome"] == "match_over":
            return called
        if structure["outcome"] == "keep_waiting":
            continue
        owed = structure["state"]["owed"]
        if owed["kind"] == "turn":
            await call(client, "roll_dice", match_id=MATCH)
            called.append("roll_dice")
        else:
            assert owed["kind"] == "play"
            listed = await call(client, "list_legal_plays", match_id=MATCH)
            assert listed.structured_content is not None
            first = listed.structured_content["plays"][0]["id"]
            await call(client, "make_play", match_id=MATCH, play=first)
            called += ["list_legal_plays", "make_play"]


async def test_a_match_is_played_to_its_end_through_the_tools_alone() -> None:
    gateway, clock = a_match_of_two_turns()

    async with mcp_over(gateway, clock) as client:
        called = await model_plays(client)
        state = await call(client, "get_match_state", match_id=MATCH)

    assert called == [
        "wait_for_turn",
        "roll_dice",
        "wait_for_turn",
        "list_legal_plays",
        "make_play",
        "wait_for_turn",
        "roll_dice",
        "wait_for_turn",
        "list_legal_plays",
        "make_play",
        "wait_for_turn",
    ]
    assert [(c.type, c.turn_id) for c in gateway.applied] == [
        ("roll", 1),
        ("submit_play", 2),
        ("roll", 4),
        ("submit_play", 5),
    ]
    assert state.structured_content is not None
    assert state.structured_content["status"] == "finished"
    assert state.structured_content["result"] == "won"
    assert len({c.cmd_id for c in gateway.applied}) == 4


async def test_the_match_is_found_by_the_list_of_matches() -> None:
    gateway, clock = a_match_of_two_turns()

    async with mcp_over(gateway, clock) as client:
        listed = await call(client, "list_matches")

    assert listed.structured_content is not None
    assert listed.structured_content["matches"][0]["match_id"] == MATCH


async def test_the_token_reaches_no_result_log_or_error_of_any_scenario(
    caplog: pytest.LogCaptureFixture, capfd: pytest.CaptureFixture[str]
) -> None:
    caplog.set_level(logging.DEBUG)
    seen: list[str] = []

    def keep(result: CallToolResult) -> None:
        seen.append(json.dumps(result.model_dump(mode="json", by_alias=True)))

    gateway, clock = a_match_of_two_turns()
    platform = FakePlatform(gateway)
    async with mcp_over(gateway, clock, platform) as client:
        seen.append(json.dumps((await client.list_tools()).model_dump(mode="json")))
        seen.append(str((await client.read_resource(RULES_URI)).contents))
        seen.append(client.instructions or "")
        keep(await client.call_tool("get_match_state", {"match_id": MATCH}))
        keep(await client.call_tool("roll_dice", {"match_id": MATCH}))
        keep(await client.call_tool("make_play", {"match_id": MATCH, "play": "9/9"}))
        # every kind of failure of the platform, in a read and in an action
        gateway.fail("detail", TooManyCallsError("slow", retry_after=3))
        keep(await client.call_tool("get_match_state", {"match_id": MATCH}))
        gateway.fail("detail", ConnectionLostError("down"))
        keep(await client.call_tool("list_legal_plays", {"match_id": MATCH}))
        gateway.fail("detail", RuntimeError("an unexpected crash"))
        keep(await client.call_tool("get_match_state", {"match_id": MATCH}))
        platform.garbage = True
        keep(await client.call_tool("get_match_state", {"match_id": MATCH}))
        keep(await client.call_tool("get_match_state", {"match_id": "m-stranger"}))
        keep(await client.call_tool("get_match_state", {"match_id": MATCH}))
        gateway.fail("send", *(ConnectionLostError("down") for _ in range(3)))
        keep(await client.call_tool("make_play", {"match_id": MATCH, "play": 0}))
        # and in starting a match
        keep(await client.call_tool("start_match", {"opponent": "bot-nobody"}))
        gateway.fail("start", TooManyCallsError("slow", retry_after=3))
        keep(await client.call_tool("start_match", {}))
        gateway.fail("start", CommandRefusedError("LIMIT_REACHED", "too many matches"))
        keep(await client.call_tool("start_match", {}))
        keep(await client.call_tool("start_match", {"points": 3}))
        platform.token = "bgb_revoked_since"  # noqa: S105 (the next calls meet a 401)
        keep(await client.call_tool("start_match", {}))
        keep(await client.call_tool("get_match_state", {"match_id": MATCH}))
        keep(await client.call_tool("wait_for_turn", {"match_id": MATCH}))

    captured = capfd.readouterr()
    everything = "\n".join([*seen, caplog.text, captured.out, captured.err])
    assert len(seen) > 12
    assert "an unexpected crash" in caplog.text  # the scan does cover the logs
    assert TOKEN not in everything
    assert "bgb_" not in everything
