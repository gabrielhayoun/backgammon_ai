"""A stand-in for a language model, for the end-to-end tests (BG-61, BG-62).

The tests import this module as ``mcp_model``. A :class:`Model` plays a match through an
MCP client session by reading what each tool returns and calling the next tool, as the
tools' texts tell a model to: it waits for its turn, rolls, lists the legal plays and
makes one, answers a double or a resignation, and stops when the match is over. It
chooses the first legal play, by its id on some turns and by its notation on others,
and it reads every result as the views the tools publish, so a result that does not
match them fails the test.
"""

from typing import Final, Self

from mcp import Client

from backgammon_mcp.views import (
    LegalPlays,
    MatchList,
    MatchStarted,
    MatchState,
    Owed,
    TurnWait,
)

WAIT: Final = 10
"""Seconds each ``wait_for_turn`` of the model waits."""


class Model:
    """A model that plays one match through an MCP session.

    :param client: The MCP client session.
    :param match_id: The match it plays.
    :param double_first: Whether it offers a double the first time it may.
    """

    def __init__(
        self, client: Client, match_id: str, *, double_first: bool = False
    ) -> None:
        self.client = client
        self.match_id = match_id
        self.double_first = double_first
        self.called: list[str] = []
        """The tools it called, in order."""
        self._plays = 0

    @classmethod
    async def start(
        cls, client: Client, *, double_first: bool = False, **arguments: object
    ) -> Self:
        """Start a match with the ``start_match`` tool; return the model that plays it.

        :param client: The MCP client session.
        :param double_first: Whether it offers a double the first time it may.
        :param arguments: What it passes to ``start_match``; its defaults if none.
        """
        result = await client.call_tool("start_match", arguments)
        assert not result.is_error, result.content
        assert result.structured_content is not None
        started = MatchStarted.model_validate(result.structured_content)
        model = cls(client, started.match_id, double_first=double_first)
        model.called.append("start_match")
        return model

    async def call(self, tool: str, **arguments: object) -> dict[str, object]:
        """Call a tool of this match; fail unless it succeeds; return its structure."""
        return await self._invoke(tool, {"match_id": self.match_id, **arguments})

    async def _invoke(
        self, tool: str, arguments: dict[str, object]
    ) -> dict[str, object]:
        """Call a tool, fail unless it succeeds, and return its structured content."""
        result = await self.client.call_tool(tool, arguments)
        self.called.append(tool)
        assert not result.is_error, result.content
        structure: dict[str, object] | None = result.structured_content
        assert structure is not None
        return structure

    async def listing(self) -> MatchList:
        """List the bot's matches."""
        return MatchList.model_validate(await self._invoke("list_matches", {}))

    async def play_out(self) -> MatchState:
        """Play until the match is over, and return its final state."""
        while True:
            waited = TurnWait.model_validate(
                await self.call("wait_for_turn", timeout_seconds=WAIT)
            )
            if waited.outcome == "match_over":
                return waited.state
            if waited.outcome == "your_turn":
                assert waited.state.owed is not None
                await self.answer(waited.state.owed)

    async def until_owed(self, kind: str) -> MatchState:
        """Wait, answering what is owed, until the model owes a decision of ``kind``."""
        while True:
            waited = TurnWait.model_validate(
                await self.call("wait_for_turn", timeout_seconds=WAIT)
            )
            owed = waited.state.owed
            if owed is not None and owed.kind == kind:
                return waited.state
            if owed is not None:
                await self.answer(owed)

    async def until_a_play_is_owed(self) -> MatchState:
        """Wait, and roll when a turn is owed, until the model owes a play."""
        return await self.until_owed("play")

    async def answer(self, owed: Owed) -> None:
        """Do what the decision owed asks, with the tool that answers it."""
        match owed.kind:
            case "turn":
                if self.double_first and "offer_double" in owed.tools:
                    self.double_first = False
                    await self.call("offer_double")
                else:
                    await self.call("roll_dice")
            case "play":
                listed = LegalPlays.model_validate(await self.call("list_legal_plays"))
                first = listed.plays[0]
                self._plays += 1
                named = first.id if self._plays % 2 else first.notation
                await self.call("make_play", play=named)
            case "double":
                await self.call("respond_to_double", response="take")
            case "resignation":
                await self.call("respond_to_resignation", accept=True)
            case _:
                await self.call("ready_for_next_game")

    async def state(self) -> MatchState:
        """Read the match."""
        return MatchState.model_validate(await self.call("get_match_state"))
