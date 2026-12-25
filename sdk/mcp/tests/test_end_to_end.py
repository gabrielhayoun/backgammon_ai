"""A model plays real matches through the tools, against the real platform (BG-61).

Nothing of the Bot API is faked here. The platform is the composition root's app, with
the Random bot in its process pool, over an in-memory database, served by uvicorn on a
local port inside this test's event loop, as the SDK's own end-to-end tests do (its
``sdk_server`` helper). The SDK's real client reaches it over real sockets, an MCP
client session is connected in memory to the server over that client, and a stand-in
model plays through the tools alone. The token is issued by the operator's use cases,
as ``backgammon-bots issue`` does.

Matches are to 1 point, which Random finishes in a few hundred decisions; what matters
is that a whole match is played, not who wins it. Most matches are started with the
SDK's client; two are started by the model, with the ``start_match`` tool (BG-62).
"""

from collections import Counter
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Final

import anyio
import pytest
from mcp import Client
from mcp_model import Model
from sdk_server import LiveServer, LossyProxy, serving

from backgammon_bot import BotClient, uuid7
from backgammon_mcp.player import Player
from backgammon_mcp.server import build_server
from backgammon_mcp.views import ActionResult, MatchState
from backgammon_protocol import (
    BotAckMessage,
    BotMatchRequest,
    CommandMessage,
    MatchToPoints,
    SubmitPlayMessage,
)

pytestmark = pytest.mark.anyio

DEADLINE: Final = 120.0
"""Seconds a whole scenario may take; a hang fails the test instead of the run."""

ONE_POINT: Final = BotMatchRequest(
    opponent="bot-random", format=MatchToPoints(type="match", length=1)
)


@pytest.fixture(autouse=True)
def _no_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep a developer's proxy settings out of calls to this machine."""
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")


@dataclass
class Table:
    """A match on the real platform, and the hands that reach it."""

    live: LiveServer
    bot: BotClient
    client: Client
    model: Model
    match_id: str


@asynccontextmanager
async def table(
    *, via: str | None = None, double_first: bool = False
) -> AsyncIterator[Table]:
    """Serve the platform, issue a token, start a 1-point match and connect a model.

    :param via: Where the SDK's client connects: the platform's own address, or a
        proxy's, which a test may arm to lose an answer.
    """
    async with serving(seed=7) as live:
        issued = await live.issue()
        async with BotClient(via or live.url, issued.token) as bot:
            match_id = (await bot.start_match(ONE_POINT)).match_id
            async with Client(build_server(Player(bot))) as client:
                model = Model(client, match_id, double_first=double_first)
                yield Table(live, bot, client, model, match_id)


async def test_a_model_plays_a_whole_match_through_the_tools_alone() -> None:
    with anyio.fail_after(DEADLINE):
        async with table() as t:
            final = await t.model.play_out()
            listed = await t.model.listing()
            snapshot = await t.bot.match(t.match_id)

    assert final.status == "finished"
    assert final.result in ("won", "lost")
    assert final.phase == "match_over"
    assert final.owed is None
    assert snapshot.state.phase == "match_over"
    assert snapshot.state.winner is not None
    assert [(line.match_id, line.status) for line in listed.matches] == [
        (t.match_id, "finished")
    ]
    assert {"wait_for_turn", "roll_dice", "list_legal_plays", "make_play"} <= set(
        t.model.called
    )


async def test_a_model_starts_a_match_with_the_tool_and_plays_it_to_the_end() -> None:
    with anyio.fail_after(DEADLINE):
        async with serving(seed=7) as live:
            issued = await live.issue()
            async with (
                BotClient(live.url, issued.token) as bot,
                Client(build_server(Player(bot))) as client,
            ):
                model = await Model.start(client)
                final = await model.play_out()
                listed = await model.listing()
                snapshot = await bot.match(model.match_id)

    assert model.called[0] == "start_match"
    assert final.status == "finished"
    assert final.match_id == model.match_id
    assert final.format == "match to 1 point (Crawford rule)"
    assert snapshot.state.phase == "match_over"
    assert [line.match_id for line in listed.matches] == [model.match_id]


async def test_a_money_session_is_started_by_the_tool_with_the_rule_asked_for() -> None:
    with anyio.fail_after(DEADLINE):
        async with serving(seed=7) as live:
            issued = await live.issue()
            async with (
                BotClient(live.url, issued.token) as bot,
                Client(build_server(Player(bot))) as client,
            ):
                model = await Model.start(client, format="money", jacoby=True)
                state = await model.state()

    assert state.format == "money session (Jacoby rule)"


async def test_the_platform_refuses_an_unknown_opponent_and_names_the_ones_it_has() -> (
    None
):
    with anyio.fail_after(DEADLINE):
        async with serving(seed=7) as live:
            issued = await live.issue()
            async with (
                BotClient(live.url, issued.token) as bot,
                Client(build_server(Player(bot))) as client,
            ):
                refused = await client.call_tool(
                    "start_match", {"opponent": "bot-nobody"}
                )
                listed = await Model(client, "unused").listing()

    assert refused.is_error
    assert "no built-in bot has id bot-nobody" in str(refused.content)
    assert "the built-in bots are: bot-random" in str(refused.content)
    assert listed.matches == ()  # nothing was started


async def test_a_model_that_doubles_once_still_finishes_the_match() -> None:
    with anyio.fail_after(DEADLINE):
        async with table(double_first=True) as t:
            final = await t.model.play_out()

    assert final.status == "finished"
    assert "offer_double" in t.model.called


async def test_a_resignation_the_opponent_accepts_ends_the_match() -> None:
    with anyio.fail_after(DEADLINE):
        async with table() as t:
            waited = await t.model.call("wait_for_turn", timeout_seconds=10)
            assert waited["outcome"] == "your_turn"
            result = ActionResult.model_validate(
                await t.model.call("offer_resignation", level="backgammon")
            )
            final = MatchState.model_validate(
                (await t.model.call("wait_for_turn", timeout_seconds=10))["state"]
            )

    assert result.duplicate is False
    assert (final.status, final.result) == ("finished", "lost")


async def test_an_illegal_play_is_a_tool_error_that_changes_nothing() -> None:
    with anyio.fail_after(DEADLINE):
        async with table() as t:
            await t.model.until_a_play_is_owed()
            before = await t.model.state()

            refused = await t.client.call_tool(
                "make_play", {"match_id": t.match_id, "play": 9_999}
            )
            garbled = await t.client.call_tool(
                "make_play", {"match_id": t.match_id, "play": "1/99 7/2"}
            )
            out_of_turn = await t.client.call_tool(
                "roll_dice", {"match_id": t.match_id}
            )
            after = await t.model.state()

    assert refused.is_error
    assert garbled.is_error
    assert out_of_turn.is_error
    assert after == before
    assert after.owed is not None
    assert after.owed.kind == "play"


async def test_a_play_from_a_stale_turn_is_refused_by_the_platform() -> None:
    with anyio.fail_after(DEADLINE):
        async with table() as t:
            seen = await t.model.until_a_play_is_owed()
            assert seen.owed is not None
            # Another client of the same bot answers the decision the model was shown.
            command = SubmitPlayMessage(
                type="submit_play", cmd_id=uuid7(), turn_id=seen.owed.turn_id, play_id=0
            )
            await t.bot.send(t.match_id, command)

            stale = await t.client.call_tool(
                "make_play", {"match_id": t.match_id, "play": 1}
            )
            applied = await t.live.commands_applied(t.match_id)

    assert stale.is_error
    assert "moved on" in str(stale.content)
    assert applied[str(command.cmd_id)] == 1  # the other client's play, once


class RecordingGateway(BotClient):
    """The SDK's client, recording how many times each command was sent."""

    def __init__(self, base_url: str, token: str) -> None:
        super().__init__(base_url, token)
        self.attempts: Counter[str] = Counter()

    async def send(self, match_id: str, command: CommandMessage) -> BotAckMessage:
        self.attempts[str(command.cmd_id)] += 1
        return await super().send(match_id, command)


async def test_a_command_whose_answer_is_lost_is_applied_once() -> None:
    with anyio.fail_after(DEADLINE):
        async with serving(seed=7) as live, LossyProxy(live.port) as proxy:
            issued = await live.issue()
            async with RecordingGateway(proxy.url, issued.token) as bot:
                match_id = (await bot.start_match(ONE_POINT)).match_id
                async with Client(build_server(Player(bot))) as client:
                    model = Model(client, match_id)
                    await model.until_a_play_is_owed()
                    proxy.lose_next_answer()

                    played = ActionResult.model_validate(
                        await model.call("make_play", play=0)
                    )
                    applied = await live.commands_applied(match_id)

    assert proxy.cuts == 1
    assert played.duplicate is True  # the platform had applied it before the cut
    (resent,) = (cmd for cmd, tries in bot.attempts.items() if tries > 1)
    assert bot.attempts[resent] == 2  # sent, the answer lost, sent again
    assert applied[resent] == 1  # and applied once: a play is one event
