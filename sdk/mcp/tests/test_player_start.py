"""``start_match``: a model starts a match against a built-in bot (BG-62).

The Player sends one request to ``POST /api/v1/bot/matches``, then reads the new match,
so that the model is shown it and may act on it at once, and so that its answer holds
the id the other tools take. A refusal says what the platform said, which names the
built-in bots when the opponent is not one.
"""

import pytest
from mcp_builders import MATCH, detail
from mcp_fakes import NEW_MATCH
from mcp_world import world

from backgammon_bot import (
    CommandRefusedError,
    ConnectionLostError,
    TooManyCallsError,
)
from backgammon_mcp.errors import ToolRefusal
from backgammon_protocol import BotMatchRequest, MatchToPoints, MoneySession

pytestmark = pytest.mark.anyio


async def test_it_starts_a_match_against_a_built_in_bot_and_describes_it() -> None:
    w = world()

    started = await w.player.start_match("bot-random", "match", 3, jacoby=False)

    assert w.gateway.started == [
        BotMatchRequest(
            opponent="bot-random", format=MatchToPoints(type="match", length=3)
        )
    ]
    assert started.match_id == NEW_MATCH
    assert started.state.match_id == NEW_MATCH
    assert started.state.opponent == "Random"
    assert started.state.owed is not None
    assert started.state.owed.kind == "turn"


@pytest.mark.parametrize("jacoby", [False, True])
async def test_it_starts_a_money_session_with_or_without_the_jacoby_rule(
    jacoby: bool,
) -> None:
    w = world()

    await w.player.start_match("bot-random", "money", 1, jacoby=jacoby)

    assert w.gateway.started == [
        BotMatchRequest(
            opponent="bot-random", format=MoneySession(type="money", jacoby=jacoby)
        )
    ]


async def test_the_model_may_act_on_the_new_match_without_reading_it_again() -> None:
    w = world()

    await w.player.start_match("bot-random", "match", 1, jacoby=False)
    done = await w.player.roll_dice(NEW_MATCH)

    assert done.action == "roll_dice"
    assert [match for match, _ in w.gateway.sent] == [NEW_MATCH]


async def test_when_the_opponent_moves_first_nothing_is_owed_yet() -> None:
    w = world()
    w.gateway.starts = [detail(None, match_id=NEW_MATCH)]

    started = await w.player.start_match("bot-random", "match", 1, jacoby=False)

    assert started.state.owed is None
    with pytest.raises(ToolRefusal, match="You owe nothing now"):
        await w.player.roll_dice(NEW_MATCH)
    assert w.gateway.sent == []


async def test_an_opponent_that_is_not_built_in_is_refused_with_the_names() -> None:
    w = world()

    with pytest.raises(ToolRefusal) as refusal:
        await w.player.start_match("bot-nobody", "match", 1, jacoby=False)

    words = str(refusal.value)
    assert words.startswith("Nothing was started:")
    assert "no built-in bot has id bot-nobody" in words
    assert "the built-in bots are: bot-random" in words
    assert w.gateway.started == []
    assert w.gateway.reads == []


async def test_a_bot_that_plays_as_many_matches_as_it_may_is_told_to_finish_one() -> (
    None
):
    w = world()
    w.gateway.fail(
        "start",
        CommandRefusedError(
            "LIMIT_REACHED", "already plays 10 matches: finish one first"
        ),
    )

    with pytest.raises(ToolRefusal) as refusal:
        await w.player.start_match("bot-random", "match", 1, jacoby=False)

    words = str(refusal.value)
    assert "already plays 10 matches" in words
    assert "list_matches" in words
    assert "finish" in words


@pytest.mark.parametrize(
    ("opponent", "points"),
    [("Random bot", 1), ("bot/random", 1), ("bot-random", 0), ("bot-random", 65)],
)
async def test_a_request_the_platform_could_not_read_is_refused_before_it_is_sent(
    opponent: str, points: int
) -> None:
    w = world()

    with pytest.raises(ToolRefusal, match=r"Nothing was started.*1 to 64 points"):
        await w.player.start_match(opponent, "match", points, jacoby=False)

    assert w.gateway.started == []


@pytest.mark.parametrize(
    ("error", "words"),
    [
        (TooManyCallsError("slow down", retry_after=7), "Wait 7 seconds"),
        (ConnectionLostError("no answer"), "did not answer"),
        (CommandRefusedError("FORBIDDEN", "may not play"), "started: may not play"),
    ],
)
async def test_other_failures_of_the_start_are_told_as_the_other_tools_tell_them(
    error: Exception, words: str
) -> None:
    w = world()
    w.gateway.fail("start", error)

    with pytest.raises(ToolRefusal, match=words):
        await w.player.start_match("bot-random", "match", 1, jacoby=False)

    assert w.gateway.started == []


async def test_a_match_that_started_but_could_not_be_read_is_named_in_the_refusal() -> (
    None
):
    w = world(detail("turn", match_id=MATCH))
    w.gateway.fail("detail", TooManyCallsError("slow down", retry_after=2))

    with pytest.raises(ToolRefusal) as refusal:
        await w.player.start_match("bot-random", "match", 1, jacoby=False)

    words = str(refusal.value)
    assert f"The match {NEW_MATCH} was started" in words
    assert "Wait 2 seconds" in words
    assert "get_match_state" in words
