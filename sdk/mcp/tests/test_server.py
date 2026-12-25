"""The MCP server as a client sees it: tools, annotations, results, errors, rules.

An MCP client session is connected to the server in memory, over a Player on a fake
platform, so that these tests run without a network and without a platform.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest
from mcp import Client
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, TextContent
from mcp_builders import MATCH, detail
from mcp_fakes import NEW_MATCH
from mcp_world import World, world

from backgammon_mcp.rules import RULES, RULES_URI
from backgammon_mcp.server import INSTRUCTIONS, SERVER_NAME, build_server, serve_stdio
from backgammon_protocol import (
    BotMatchRequest,
    MatchFormat,
    MatchToPoints,
    MoneySession,
)

pytestmark = pytest.mark.anyio

READING = {"get_match_state", "list_legal_plays", "wait_for_turn", "list_matches"}
ACTING = {
    "start_match",
    "roll_dice",
    "make_play",
    "offer_double",
    "respond_to_double",
    "offer_resignation",
    "respond_to_resignation",
    "ready_for_next_game",
}


@asynccontextmanager
async def session(w: World) -> AsyncIterator[Client]:
    """Connect an MCP client to a server over the world's Player, in memory."""
    async with Client(build_server(w.player)) as client:
        yield client


def text_of(result: CallToolResult) -> str:
    """Return the text content of a result."""
    (block,) = result.content
    assert isinstance(block, TextContent)
    return block.text


async def test_the_server_announces_itself_and_how_to_play() -> None:
    async with session(world()) as client:
        assert client.server_info is not None
        assert client.server_info.name == SERVER_NAME == "backgammon"
        assert client.instructions == INSTRUCTIONS
    assert "backgammon://rules" in INSTRUCTIONS


async def test_every_tool_of_the_ticket_is_offered_and_no_other() -> None:
    async with session(world()) as client:
        tools = {tool.name for tool in (await client.list_tools()).tools}

    assert tools == READING | ACTING


async def test_the_reading_tools_are_read_only_and_the_acting_tools_are_not() -> None:
    async with session(world()) as client:
        tools = (await client.list_tools()).tools

    for tool in tools:
        assert tool.annotations is not None
        assert tool.annotations.read_only_hint is (tool.name in READING), tool.name


async def test_every_tool_has_a_short_description_a_title_and_an_output_schema() -> (
    None
):
    async with session(world()) as client:
        tools = (await client.list_tools()).tools

    for tool in tools:
        assert tool.description is not None
        assert 40 < len(tool.description) < 400, tool.name
        assert tool.title
        assert tool.output_schema is not None, tool.name


async def test_the_play_tool_takes_an_id_or_its_notation() -> None:
    async with session(world()) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}

    schema = tools["make_play"].input_schema
    kinds = {option["type"] for option in schema["properties"]["play"]["anyOf"]}
    assert kinds == {"integer", "string"}
    assert set(schema["required"]) == {"match_id", "play"}


async def test_a_reading_tool_returns_the_text_and_the_structure() -> None:
    async with session(world(detail("turn"))) as client:
        result = await client.call_tool("get_match_state", {"match_id": MATCH})

    assert not result.is_error
    assert "Position, on your numbering" in text_of(result)
    structure = result.structured_content
    assert structure is not None
    assert structure["match_id"] == MATCH
    assert structure["board"]["pips"] == {"you": 167, "opponent": 167}
    assert structure["owed"]["tools"] == [
        "roll_dice",
        "offer_double",
        "offer_resignation",
    ]


async def test_the_legal_plays_come_back_numbered() -> None:
    async with session(world(detail("play"))) as client:
        result = await client.call_tool("list_legal_plays", {"match_id": MATCH})

    assert "  1: 13/7 8/7" in text_of(result)
    assert result.structured_content is not None
    assert result.structured_content["plays"][1] == {"id": 1, "notation": "13/7 8/7"}


async def test_waiting_returns_the_decision_with_its_plays() -> None:
    async with session(world(detail("play"))) as client:
        result = await client.call_tool("wait_for_turn", {"match_id": MATCH})

    assert result.structured_content is not None
    assert result.structured_content["outcome"] == "your_turn"
    assert len(result.structured_content["legal_plays"]["plays"]) == 3


async def test_a_wait_without_a_timeout_waits_for_twenty_seconds() -> None:
    w = world(detail(None))
    async with session(w) as client:
        result = await client.call_tool("wait_for_turn", {"match_id": MATCH})

    assert result.structured_content is not None
    assert result.structured_content["outcome"] == "keep_waiting"
    assert sum(w.gateway.polls) == 20


@pytest.mark.parametrize("seconds", [-1, 31])
async def test_a_wait_outside_zero_to_thirty_seconds_is_refused_before_any_call(
    seconds: int,
) -> None:
    w = world(detail(None))
    async with session(w) as client:
        result = await client.call_tool(
            "wait_for_turn", {"match_id": MATCH, "timeout_seconds": seconds}
        )

    assert result.is_error
    assert w.gateway.reads == []


async def test_the_matches_are_listed() -> None:
    async with session(world()) as client:
        result = await client.call_tool("list_matches", {"limit": 5})

    assert "Your matches, newest first:" in text_of(result)


async def test_a_match_is_started_with_its_id_its_state_and_the_next_call() -> None:
    w = world(detail("turn"))
    async with session(w) as client:
        result = await client.call_tool("start_match", {})
        acted = await client.call_tool("roll_dice", {"match_id": NEW_MATCH})

    assert not result.is_error
    assert text_of(result).startswith("Started a new match.\nMatch m-new00001: ")
    assert text_of(result).endswith(
        "(roll_dice rolls; offer_double turns the cube before you roll)."
    )
    structure = result.structured_content
    assert structure is not None
    assert structure["match_id"] == NEW_MATCH
    assert structure["state"]["owed"]["kind"] == "turn"
    assert w.gateway.started == [
        BotMatchRequest(
            opponent="bot-random", format=MatchToPoints(type="match", length=1)
        )
    ]
    assert not acted.is_error  # the model was shown the match by starting it


@pytest.mark.parametrize(
    ("arguments", "format_sent"),
    [
        ({"points": 5}, MatchToPoints(type="match", length=5)),
        (
            {"format": "money"},
            MoneySession(type="money", jacoby=False),
        ),
        (
            {"format": "money", "jacoby": True},
            MoneySession(type="money", jacoby=True),
        ),
    ],
)
async def test_the_format_of_the_match_is_the_models_choice(
    arguments: dict[str, object], format_sent: MatchFormat
) -> None:
    w = world()
    async with session(w) as client:
        result = await client.call_tool(
            "start_match", {"opponent": "bot-random", **arguments}
        )

    assert not result.is_error
    assert [request.format for request in w.gateway.started] == [format_sent]


async def test_the_start_tool_describes_its_arguments_and_changes_a_match() -> None:
    async with session(world()) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}

    tool = tools["start_match"]
    properties = tool.input_schema["properties"]
    assert properties["opponent"]["default"] == "bot-random"
    assert properties["format"]["enum"] == ["match", "money"]
    assert (properties["points"]["minimum"], properties["points"]["maximum"]) == (1, 64)
    assert tool.input_schema.get("required", []) == []
    assert tool.annotations is not None
    assert tool.annotations.read_only_hint is False
    assert tool.annotations.destructive_hint is False
    assert tool.annotations.open_world_hint is False


@pytest.mark.parametrize(
    "arguments",
    [{"points": 0}, {"points": 65}, {"format": "chess"}, {"opponent": ""}],
)
async def test_arguments_the_schema_refuses_start_nothing(
    arguments: dict[str, object],
) -> None:
    w = world()
    async with session(w) as client:
        result = await client.call_tool("start_match", arguments)

    assert result.is_error
    assert w.gateway.started == []


async def test_an_unknown_opponent_is_a_tool_error_that_names_the_built_in_bots() -> (
    None
):
    async with session(world()) as client:
        result = await client.call_tool("start_match", {"opponent": "bot-nobody"})

    assert result.is_error
    assert "the built-in bots are: bot-random" in text_of(result)


async def test_an_action_returns_what_it_did_and_what_to_do_next() -> None:
    w = world(detail("turn"))
    async with session(w) as client:
        await client.call_tool("get_match_state", {"match_id": MATCH})
        result = await client.call_tool("roll_dice", {"match_id": MATCH})

    assert not result.is_error
    assert text_of(result).startswith("You rolled the dice. Call list_legal_plays")
    assert result.structured_content is not None
    assert result.structured_content["action"] == "roll_dice"
    assert len(w.gateway.applied) == 1


@pytest.mark.parametrize(
    ("kind", "tool", "arguments", "sent"),
    [
        ("turn", "offer_double", {}, {"type": "offer_double"}),
        (
            "double",
            "respond_to_double",
            {"response": "take"},
            {"type": "respond_double", "response": "take"},
        ),
        (
            "double",
            "respond_to_double",
            {"response": "drop"},
            {"type": "respond_double", "response": "drop"},
        ),
        (
            "turn",
            "offer_resignation",
            {"level": "backgammon"},
            {"type": "offer_resign", "level": "backgammon"},
        ),
        (
            "turn",
            "offer_resignation",
            {},
            {"type": "offer_resign", "level": "single"},
        ),
        (
            "resignation",
            "respond_to_resignation",
            {"accept": False},
            {"type": "respond_resign", "accept": False},
        ),
        ("next_game", "ready_for_next_game", {}, {"type": "ready"}),
    ],
)
async def test_each_acting_tool_sends_its_command_through_the_session(
    kind: str, tool: str, arguments: dict[str, object], sent: dict[str, object]
) -> None:
    w = world(detail(kind, turn_id=6))
    async with session(w) as client:
        await client.call_tool("get_match_state", {"match_id": MATCH})
        result = await client.call_tool(tool, {"match_id": MATCH, **arguments})

    assert not result.is_error
    (command,) = w.gateway.applied
    wire = command.model_dump(mode="json")
    assert {key: wire[key] for key in sent} == sent
    assert wire["turn_id"] == 6


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("respond_to_double", {"response": "maybe"}),
        ("offer_resignation", {"level": "triple"}),
        ("respond_to_resignation", {"accept": "perhaps"}),
        ("make_play", {}),
        ("roll_dice", {}),
    ],
)
async def test_arguments_the_tool_cannot_read_are_refused_before_anything_is_sent(
    tool: str, arguments: dict[str, object]
) -> None:
    w = world(detail("turn"))
    async with session(w) as client:
        await client.call_tool("get_match_state", {"match_id": MATCH})
        result = await client.call_tool(tool, arguments if arguments else {})

    assert result.is_error
    assert w.gateway.sent == []


async def test_serving_over_stdio_runs_the_server_over_standard_input_and_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ran: list[MCPServer] = []

    async def run(self: MCPServer) -> None:
        ran.append(self)

    monkeypatch.setattr(MCPServer, "run_stdio_async", run)

    await serve_stdio(world().player)

    (server,) = ran
    assert {tool.name for tool in await server.list_tools()} == READING | ACTING


async def test_a_play_is_made_by_id_or_by_notation_through_the_tool() -> None:
    w = world(detail("play"))
    async with session(w) as client:
        await client.call_tool("get_match_state", {"match_id": MATCH})
        first = await client.call_tool("make_play", {"match_id": MATCH, "play": 1})
        assert not first.is_error

    w = world(detail("play"))
    async with session(w) as client:
        await client.call_tool("get_match_state", {"match_id": MATCH})
        second = await client.call_tool(
            "make_play", {"match_id": MATCH, "play": "13/7 8/7"}
        )
        assert not second.is_error


async def test_a_refusal_is_a_tool_error_that_says_why_and_what_is_allowed() -> None:
    w = world(detail("turn"))
    async with session(w) as client:
        await client.call_tool("get_match_state", {"match_id": MATCH})
        result = await client.call_tool("make_play", {"match_id": MATCH, "play": 0})

    assert result.is_error
    message = text_of(result)
    assert "make_play is not an action you may take now" in message
    assert "roll_dice, offer_double, offer_resignation" in message
    assert w.gateway.sent == []


async def test_a_tool_that_fails_for_a_reason_of_its_own_is_an_error_not_a_crash() -> (
    None
):
    async with session(world()) as client:
        result = await client.call_tool("get_match_state", {"match_id": "m-stranger"})

        assert result.is_error
        assert "no match with that id" in text_of(result)
        again = await client.call_tool("get_match_state", {"match_id": MATCH})
        assert not again.is_error  # the server went on


async def test_the_rules_are_a_resource_that_says_the_server_decides() -> None:
    async with session(world()) as client:
        listed = (await client.list_resources()).resources
        read = await client.read_resource(RULES_URI)

    assert [str(resource.uri) for resource in listed] == ["backgammon://rules"]
    assert listed[0].mime_type == "text/markdown"
    (block,) = read.contents
    assert block.text == RULES  # type: ignore[union-attr]


@pytest.mark.parametrize(
    "words",
    [
        "decides what is legal",
        "the only ones accepted",
        "from point 24 down to point 1",
        "bar/20",
        "Crawford",
        "gammon",
        "backgammon",
        "Jacoby",
        "offer_double",
        "offer_resignation",
        "stale",
    ],
)
def test_the_rules_cover_what_a_model_needs(words: str) -> None:
    assert words in RULES


def test_the_rules_are_concise() -> None:
    assert len(RULES.split()) < 1_000
