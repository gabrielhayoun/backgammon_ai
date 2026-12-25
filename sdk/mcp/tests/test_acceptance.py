"""The acceptance test of M4's MCP criterion: a model plays a whole match (BG-62).

Everything runs as an operator would run it, in separate processes that meet over the
network, a database and standard input and output:

- PostgreSQL 17 in a testcontainer, migrated (``server_postgres``);
- the real server, ``uvicorn backgammon_server.main:create_app``, over it;
- the operator's ``backgammon-bots create`` and ``issue``, which print the bot's token;
- ``backgammon-mcp`` started for that bot with the environment an MCP client gives it,
  and driven over stdio by the MCP SDK's own client through the tools alone.

A stand-in model (``mcp_model.Model``) reads what each tool says and calls the next, as
the tools' texts tell a model to. Claude Code is the real model, and its run is the
owner's step (``.knowledge/03-ai/13-mcp-server.md``): this test is the evidence until
then. Like the server's other PostgreSQL tests it is skipped locally when Docker is not
there, with the reason, and fails in CI (``CI`` set), where it always runs.

Matches are to 1 point, which the Random bot finishes in a few hundred decisions; what
matters is that a whole match is played, not who wins it.
"""

from pathlib import Path
from typing import Final

import anyio
import pytest
from mcp import Client
from mcp_model import Model
from mcp_stack import NO_PROXY, running

from backgammon_bot import BotClient, uuid7
from backgammon_mcp.views import MatchList
from backgammon_protocol import RollMessage

pytestmark = pytest.mark.anyio

DEADLINE: Final = 300.0
"""Seconds a whole scenario may take; a hang fails the test instead of the run."""

TOOLS: Final = {
    "start_match",
    "wait_for_turn",
    "get_match_state",
    "list_legal_plays",
    "roll_dice",
    "make_play",
    "offer_double",
    "list_matches",
}


@pytest.fixture(autouse=True)
def _no_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep a developer's proxy settings out of calls to this machine."""
    for name, value in NO_PROXY.items():
        monkeypatch.setenv(name, value)


async def test_a_model_starts_a_match_and_plays_it_to_its_end_over_stdio(
    database_url: str, tmp_path: Path
) -> None:
    with anyio.fail_after(DEADLINE):
        async with (
            running(database_url, tmp_path / "server.log") as platform,
            Client(platform.mcp_command()) as client,
        ):
            offered = {tool.name for tool in (await client.list_tools()).tools}
            model = await Model.start(client)
            final = await model.play_out()
            listed = await model.listing()
            async with BotClient(platform.url, platform.token) as bot:
                snapshot = await bot.match(model.match_id)

    assert offered >= TOOLS
    assert final.status == "finished"
    assert final.result in ("won", "lost")
    assert final.owed is None
    assert [(line.match_id, line.status) for line in listed.matches] == [
        (model.match_id, "finished")
    ]
    assert snapshot.state.phase == "match_over"  # the server agrees
    assert snapshot.state.winner is not None
    assert {"start_match", "wait_for_turn", "roll_dice", "make_play"} <= set(
        model.called
    )
    assert "list_legal_plays" in model.called


async def test_a_model_that_offers_the_cube_still_finishes_the_match(
    database_url: str, tmp_path: Path
) -> None:
    with anyio.fail_after(DEADLINE):
        async with (
            running(database_url, tmp_path / "server.log") as platform,
            Client(platform.mcp_command()) as client,
        ):
            model = await Model.start(client, double_first=True)
            final = await model.play_out()

    assert "offer_double" in model.called
    assert final.status == "finished"


async def test_a_match_the_operator_sets_up_is_found_with_list_matches(
    database_url: str, tmp_path: Path
) -> None:
    with anyio.fail_after(DEADLINE):
        async with (
            running(database_url, tmp_path / "server.log") as platform,
            Client(platform.mcp_command()) as client,
        ):
            said = await platform.operator(
                "match", platform.bot_id, "bot-random", "--length", "1"
            )
            found = MatchList.model_validate(
                (await client.call_tool("list_matches", {})).structured_content
            )
            (line,) = found.matches
            model = Model(client, line.match_id)
            final = await model.play_out()

    assert f"Set up match {line.match_id}" in said
    assert line.status == "in_progress"
    assert line.opponent == "Random"
    assert final.match_id == line.match_id
    assert final.status == "finished"


async def test_a_models_mistakes_leave_the_match_as_it_was_and_it_plays_on(
    database_url: str, tmp_path: Path
) -> None:
    with anyio.fail_after(DEADLINE):
        async with (
            running(database_url, tmp_path / "server.log") as platform,
            Client(platform.mcp_command()) as client,
            BotClient(platform.url, platform.token) as other,
        ):
            model = await Model.start(client)
            match_id = model.match_id
            owed = (await model.until_owed("play")).owed
            assert owed is not None
            before = await model.state()
            seq = (await other.match_detail(match_id)).seq

            illegal = await client.call_tool(
                "make_play", {"match_id": match_id, "play": 9_999}
            )
            garbled = await client.call_tool(
                "make_play", {"match_id": match_id, "play": "1/99 7/2"}
            )
            out_of_turn = await client.call_tool("roll_dice", {"match_id": match_id})
            unknown = await client.call_tool("start_match", {"opponent": "bot-nobody"})
            unchanged = await model.state()
            seq_unchanged = (await other.match_detail(match_id)).seq
            only_match = await model.listing()

            await model.answer(owed)  # the play, now rightly
            turn = (await model.until_owed("turn")).owed
            assert turn is not None
            # Another client of the bot rolls first: the model's decision is stale.
            await other.send(
                match_id, RollMessage(type="roll", cmd_id=uuid7(), turn_id=turn.turn_id)
            )
            seq_after_other = (await other.match_detail(match_id)).seq
            stale = await client.call_tool("roll_dice", {"match_id": match_id})
            seq_after_stale = (await other.match_detail(match_id)).seq
            recovered = await model.state()

            final = await model.play_out()

    for refused in (illegal, garbled, out_of_turn, unknown):
        assert refused.is_error
    assert "9999" in str(illegal.content)
    assert "the built-in bots are: bot-random" in str(unknown.content)
    assert unchanged == before
    assert seq_unchanged == seq
    assert [line.match_id for line in only_match.matches] == [match_id]
    assert stale.is_error
    assert "moved on" in str(stale.content)
    assert seq_after_stale == seq_after_other  # the stale roll was applied by no one
    assert recovered.owed is not None
    assert recovered.owed.kind == "play"  # the other client's roll, once
    assert final.status == "finished"
