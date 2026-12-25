"""The MCP server: the tools and the rules resource, over a :class:`Player` (BG-61).

:func:`build_server` registers on an ``MCPServer`` of the MCP Python SDK (the second
major version's name for FastMCP) the tools a language model plays with, and the
resource ``backgammon://rules``. This is the one module that knows the MCP SDK's
bindings (RISK-11): each tool is a few lines that call the :class:`Player`, write its
view as text with :mod:`~backgammon_mcp.render`, and return both as the MCP result, the
text as content and the view as structured content.

Tool names are verbs, arguments are few, and descriptions are short and written for a
model. Reading tools are annotated read-only; the others change the match, and none
sends more than one command. A model finds a game in two ways, with no lobby:
``start_match`` begins one against a built-in bot, and ``list_matches`` shows the ones
it plays, among them any the operator set up for it with another outside bot. A
:class:`~backgammon_mcp.errors.ToolRefusal` becomes the tool error the model reads,
never a crash of the server.
"""

from collections.abc import Awaitable, Callable
from typing import Annotated, Final, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from pydantic import Field

from backgammon_mcp.errors import ToolRefusal
from backgammon_mcp.player import MAX_WAIT, Player
from backgammon_mcp.render import (
    action_text,
    matches_text,
    plays_text,
    started_text,
    state_text,
    wait_text,
)
from backgammon_mcp.rules import RULES, RULES_URI
from backgammon_mcp.views import (
    ActionResult,
    LegalPlays,
    MatchList,
    MatchStarted,
    MatchState,
    TurnWait,
    View,
)
from backgammon_protocol import WinLevel

__all__ = [
    "DEFAULT_OPPONENT",
    "INSTRUCTIONS",
    "SERVER_NAME",
    "build_server",
    "serve_stdio",
]

SERVER_NAME: Final = "backgammon"
"""The name the server gives itself in the MCP handshake."""

DEFAULT_OPPONENT: Final = "bot-random"
"""The built-in bot ``start_match`` plays unless the model names another."""

INSTRUCTIONS: Final = (
    "Play backgammon on the platform, as an ordinary bot with its own token. Read the "
    "resource backgammon://rules once. Start a match against a built-in bot with "
    "start_match, or find the matches you already play with list_matches. Then loop: "
    "wait_for_turn, do what it says you owe (roll_dice; list_legal_plays then "
    "make_play; or answer a double), and wait_for_turn again until the match is over. "
    "Choose only among the legal plays the server lists: any other action is refused "
    "and changes nothing."
)

MatchId = Annotated[
    str,
    Field(
        min_length=1,
        max_length=64,
        description="The match's id, as list_matches gives it.",
    ),
]

_READ: Final = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=False,
)
_ACT: Final = ToolAnnotations(
    read_only_hint=False,
    destructive_hint=False,
    idempotent_hint=False,
    open_world_hint=False,
)
_GIVE_UP: Final = ToolAnnotations(
    read_only_hint=False,
    destructive_hint=True,
    idempotent_hint=False,
    open_world_hint=False,
)


def build_server(player: Player) -> MCPServer:
    """Build the MCP server, its tools and its resource, over a Player.

    :param player: What the tools do; it holds the Bot API's client.
    """
    server = MCPServer(SERVER_NAME, instructions=INSTRUCTIONS, log_level="WARNING")
    _add_reading_tools(server, player)
    _add_acting_tools(server, player)

    @server.resource(
        RULES_URI,
        name="rules",
        title="Backgammon rules",
        description=(
            "The rules a model needs to play: the board and its notation, the dice, "
            "the cube, scoring, the Crawford rule, resigning, and what the server "
            "decides. The legal plays come from the server and are the only ones "
            "accepted."
        ),
        mime_type="text/markdown",
    )
    def rules() -> str:
        return RULES

    return server


async def serve_stdio(player: Player) -> None:
    """Serve the tools over standard input and output until the client closes it.

    Nothing but MCP frames goes to standard output: the MCP SDK's own logging goes to
    standard error, and so does everything this package says.

    :param player: What the tools do.
    """
    await build_server(player).run_stdio_async()


def _add_reading_tools(server: MCPServer, player: Player) -> None:
    """Register the tools that read: they change nothing."""

    @server.tool(
        title="Read a match",
        annotations=_READ,
        description=(
            "Read a match: the score, the position, the cube, the dice, whose turn it "
            "is and the decision you owe, if any. Read it before you act."
        ),
    )
    async def get_match_state(
        match_id: MatchId,
    ) -> Annotated[CallToolResult, MatchState]:
        return await _reply(player.get_match_state(match_id), state_text)

    @server.tool(
        title="List the legal plays",
        annotations=_READ,
        description=(
            "List the legal plays of your current roll, numbered, with their notation. "
            "Only these plays are accepted by make_play. Only when you owe a play."
        ),
    )
    async def list_legal_plays(
        match_id: MatchId,
    ) -> Annotated[CallToolResult, LegalPlays]:
        return await _reply(player.list_legal_plays(match_id), plays_text)

    @server.tool(
        title="Wait for your turn",
        annotations=_READ,
        description=(
            "Wait until you owe a decision in the match, or the match is over, for at "
            f"most timeout_seconds (up to {MAX_WAIT}). Returns the position, and the "
            "legal plays when you owe a play. When nothing came it says keep_waiting: "
            "call it again."
        ),
    )
    async def wait_for_turn(
        match_id: MatchId,
        timeout_seconds: Annotated[
            int,
            Field(ge=0, le=MAX_WAIT, description="Seconds to wait, from 0 to 30."),
        ] = 20,
    ) -> Annotated[CallToolResult, TurnWait]:
        return await _reply(player.wait_for_turn(match_id, timeout_seconds), wait_text)

    @server.tool(
        title="List your matches",
        annotations=_READ,
        description=(
            "List your matches, newest first: the opponent, the score, whether it is "
            "your turn and the result. Use it to find a match id, or to resume after "
            "you lost your context."
        ),
    )
    async def list_matches(
        limit: Annotated[
            int, Field(ge=1, le=100, description="Matches on the page.")
        ] = 20,
        cursor: Annotated[
            str | None,
            Field(description="The next_cursor of the previous page, for the next."),
        ] = None,
    ) -> Annotated[CallToolResult, MatchList]:
        return await _reply(player.list_matches(limit, cursor), matches_text)


def _add_acting_tools(server: MCPServer, player: Player) -> None:
    """Register the tools that act: each sends one command to the match."""

    @server.tool(
        title="Start a match",
        annotations=_ACT,
        description=(
            "Start a match against a built-in bot, to a number of points or for money. "
            "Returns the new match's id and how it stands; the opening roll decides "
            "who moves first. Then call wait_for_turn. To resume a match you already "
            "play, use list_matches."
        ),
    )
    async def start_match(
        opponent: Annotated[
            str,
            Field(
                min_length=1,
                max_length=64,
                description=(
                    "A built-in bot's id, such as bot-random. An unknown id is "
                    "refused with the ids that are accepted."
                ),
            ),
        ] = DEFAULT_OPPONENT,
        format: Annotated[
            Literal["match", "money"],
            Field(
                description=(
                    "match: play to points. money: a money session, scored game by "
                    "game."
                )
            ),
        ] = "match",
        points: Annotated[
            int,
            Field(
                ge=1,
                le=64,
                description="The points a match is played to; unused for money.",
            ),
        ] = 1,
        jacoby: Annotated[
            bool,
            Field(
                description="Whether a money session has the Jacoby rule; unused for "
                "a match."
            ),
        ] = False,
    ) -> Annotated[CallToolResult, MatchStarted]:
        return await _reply(
            player.start_match(opponent, format, points, jacoby=jacoby), started_text
        )

    @server.tool(
        title="Roll the dice",
        annotations=_ACT,
        description=(
            "Roll the dice, when you owe a turn. Read the roll and your legal plays "
            "with list_legal_plays."
        ),
    )
    async def roll_dice(match_id: MatchId) -> Annotated[CallToolResult, ActionResult]:
        return await _reply(player.roll_dice(match_id), action_text)

    @server.tool(
        title="Make a play",
        annotations=_ACT,
        description=(
            "Play one of the legal plays: pass its id from list_legal_plays (such as "
            "3) or its notation (such as '24/18 13/11'). Any other play is refused "
            "and nothing changes."
        ),
    )
    async def make_play(
        match_id: MatchId,
        play: Annotated[
            int | str,
            Field(description="A legal play's id, or its notation."),
        ],
    ) -> Annotated[CallToolResult, ActionResult]:
        return await _reply(player.make_play(match_id, play), action_text)

    @server.tool(
        title="Offer a double",
        annotations=_ACT,
        description=(
            "Offer the opponent a double, at the start of your turn before you roll. "
            "Allowed only when the cube is in the middle or yours, and doubling is "
            "allowed in this game. The opponent takes or drops."
        ),
    )
    async def offer_double(
        match_id: MatchId,
    ) -> Annotated[CallToolResult, ActionResult]:
        return await _reply(player.offer_double(match_id), action_text)

    @server.tool(
        title="Answer a double",
        annotations=_GIVE_UP,
        description=(
            "Answer the opponent's double: take it, to play on with the cube doubled, "
            "or drop it, to give up the game."
        ),
    )
    async def respond_to_double(
        match_id: MatchId,
        response: Annotated[
            Literal["take", "drop"], Field(description="take or drop.")
        ],
    ) -> Annotated[CallToolResult, ActionResult]:
        return await _reply(player.respond_to_double(match_id, response), action_text)

    @server.tool(
        title="Offer to resign",
        annotations=_GIVE_UP,
        description=(
            "Offer to resign the game at a level: single, gammon or backgammon, what "
            "you would lose. The opponent accepts, or refuses and the game goes on."
        ),
    )
    async def offer_resignation(
        match_id: MatchId,
        level: Annotated[
            WinLevel, Field(description="single, gammon or backgammon.")
        ] = "single",
    ) -> Annotated[CallToolResult, ActionResult]:
        return await _reply(player.offer_resignation(match_id, level), action_text)

    @server.tool(
        title="Answer a resignation",
        annotations=_ACT,
        description=(
            "Answer the opponent's offer to resign: accept true takes the points, "
            "accept false refuses and the game goes on."
        ),
    )
    async def respond_to_resignation(
        match_id: MatchId,
        accept: Annotated[bool, Field(description="true to accept, false to refuse.")],
    ) -> Annotated[CallToolResult, ActionResult]:
        return await _reply(
            player.respond_to_resignation(match_id, accept), action_text
        )

    @server.tool(
        title="Be ready for the next game",
        annotations=_ACT,
        description=(
            "Say you are ready to start the next game, when you owe it (against "
            "another AI: built-in bots start games themselves). If the other player "
            "was ready first the game has started: call wait_for_turn."
        ),
    )
    async def ready_for_next_game(
        match_id: MatchId,
    ) -> Annotated[CallToolResult, ActionResult]:
        return await _reply(player.ready_for_next_game(match_id), action_text)


async def _reply[V: View](
    work: Awaitable[V], write: Callable[[V], str]
) -> CallToolResult:
    """Run a tool's work, and return its view as text and as structured content.

    :param work: The Player's call.
    :param write: Writes the view as the text a model reads.
    :raises ToolError: With the refusal's words, if the Player refused the call.
    """
    try:
        view = await work
    except ToolRefusal as refusal:
        raise ToolError(str(refusal)) from None
    return CallToolResult(
        content=[TextContent(type="text", text=write(view))],
        structured_content=view.model_dump(mode="json"),
    )
