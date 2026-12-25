"""What the model is told when the platform fails or refuses, and the resends."""

import pytest
from mcp_builders import MATCH, detail
from mcp_world import World, world

from backgammon_bot import (
    BotSdkError,
    CommandRefusedError,
    ConnectionLostError,
    ProtocolViolationError,
    TokenRejectedError,
    TooManyCallsError,
)
from backgammon_mcp.errors import ToolRefusal
from backgammon_mcp.player import RESEND_ATTEMPTS, RESEND_PAUSE
from backgammon_protocol import BotMatchDetail, ErrorCode

pytestmark = pytest.mark.anyio


async def shown(match: BotMatchDetail | None = None) -> World:
    """Return a world where the model has looked at the match, owing a turn."""
    w = world(match or detail("turn"))
    await w.player.get_match_state(MATCH)
    return w


def dropped() -> ConnectionLostError:
    return ConnectionLostError("the server did not answer POST (ReadTimeout)")


# ---------------------------------------------------------------------------- resends


async def test_a_command_that_got_no_answer_is_sent_again_with_the_same_id() -> None:
    w = await shown()
    w.gateway.fail("send", dropped(), dropped())

    result = await w.player.roll_dice(MATCH)

    commands = [command for _, command in w.gateway.sent]
    assert len(commands) == 3
    assert commands[0] is commands[1] is commands[2]  # one command, sent three times
    assert len(w.ids) == 1
    assert len(w.gateway.applied) == 1
    assert result.duplicate is False
    assert w.clock.sleeps == [RESEND_PAUSE, 2 * RESEND_PAUSE]


async def test_a_command_applied_before_the_answer_was_lost_is_applied_once() -> None:
    w = await shown()
    w.gateway.lose_answers = 1

    result = await w.player.roll_dice(MATCH)

    assert len(w.gateway.sent) == 2
    assert len(w.gateway.applied) == 1
    assert result.duplicate is True
    assert w.gateway.sent[0][1].cmd_id == w.gateway.sent[1][1].cmd_id


async def test_a_command_that_never_gets_an_answer_leaves_the_outcome_open() -> None:
    w = await shown()
    w.gateway.fail("send", *(dropped() for _ in range(RESEND_ATTEMPTS)))

    with pytest.raises(ToolRefusal) as refusal:
        await w.player.roll_dice(MATCH)

    assert "may or may not have been applied" in str(refusal.value)
    assert "get_match_state" in str(refusal.value)
    assert len(w.gateway.sent) == RESEND_ATTEMPTS
    assert len({command.cmd_id for _, command in w.gateway.sent}) == 1
    assert len(w.clock.sleeps) == RESEND_ATTEMPTS - 1  # no pause after the last try


async def test_the_decision_stays_shown_when_the_outcome_is_open() -> None:
    w = await shown()
    w.gateway.fail("send", *(dropped() for _ in range(RESEND_ATTEMPTS)))
    with pytest.raises(ToolRefusal):
        await w.player.roll_dice(MATCH)

    await w.player.roll_dice(MATCH)  # not applied before: it is applied now

    assert len(w.gateway.applied) == 1


async def test_a_roll_that_had_gone_through_is_a_stale_turn_when_tried_again() -> None:
    w = await shown()
    w.gateway.fail("send", *(dropped() for _ in range(RESEND_ATTEMPTS)))
    with pytest.raises(ToolRefusal):
        await w.player.roll_dice(MATCH)
    w.gateway.put(detail("play", turn_id=2))  # in fact the roll had gone through

    with pytest.raises(ToolRefusal, match="moved on"):
        await w.player.roll_dice(MATCH)

    assert w.gateway.applied == []


# -------------------------------------------------------------------------- the limit


@pytest.mark.parametrize(
    ("wait", "words"),
    [(2.5, "Wait 3 seconds"), (30.0, "Wait 30 seconds"), (None, "Wait a little while")],
)
async def test_a_limit_is_told_with_the_wait_and_never_retried(
    wait: float | None, words: str
) -> None:
    w = await shown()
    w.gateway.fail("send", TooManyCallsError("slow down", retry_after=wait))

    with pytest.raises(ToolRefusal, match=words):
        await w.player.roll_dice(MATCH)

    assert len(w.gateway.sent) == 1
    assert w.clock.sleeps == []


async def test_a_limit_on_a_listing_is_told_too() -> None:
    w = world()
    w.gateway.fail("list", TooManyCallsError("slow down", retry_after=4))

    with pytest.raises(ToolRefusal, match="too many calls"):
        await w.player.list_matches(20, None)


# ------------------------------------------------------------------------ refusals


@pytest.mark.parametrize(
    ("code", "words"),
    [
        ("WRONG_PHASE", r"refused it \(WRONG_PHASE: not now\).*your turn to start"),
        ("WRONG_SIDE", r"refused it \(WRONG_SIDE"),
        ("CUBE_UNAVAILABLE", r"refused it \(CUBE_UNAVAILABLE"),
        ("INVALID_MESSAGE", r"refused it \(INVALID_MESSAGE"),
        ("UNKNOWN_PLAY", r"no legal play with that id.*list_legal_plays"),
        ("NOT_FOUND", r"no match with that id.*list_matches"),
        ("FORBIDDEN", r"no match with that id.*list_matches"),
    ],
)
async def test_a_refusal_of_the_platform_is_explained_by_its_code(
    code: ErrorCode, words: str
) -> None:
    w = await shown()
    w.gateway.fail("send", CommandRefusedError(code, "not now"))

    with pytest.raises(ToolRefusal, match=words):
        await w.player.roll_dice(MATCH)

    assert w.gateway.applied == []
    assert len(w.gateway.sent) == 1


async def test_a_revoked_token_tells_the_model_to_ask_the_operator() -> None:
    w = await shown()
    w.gateway.fail("send", TokenRejectedError())

    with pytest.raises(ToolRefusal, match="no longer accepts this bot's token"):
        await w.player.roll_dice(MATCH)


async def test_a_reply_the_sdk_does_not_understand_is_told_without_its_content() -> (
    None
):
    w = await shown()
    w.gateway.fail("detail", ProtocolViolationError("not what this SDK reads"))

    with pytest.raises(
        ToolRefusal, match=r"could not be used \(ProtocolViolationError\)"
    ):
        await w.player.get_match_state(MATCH)


async def test_any_other_error_of_the_sdk_is_told_by_its_kind_alone() -> None:
    w = await shown()
    w.gateway.fail("detail", BotSdkError("secret detail"))

    with pytest.raises(ToolRefusal) as refusal:
        await w.player.get_match_state(MATCH)

    assert "BotSdkError" in str(refusal.value)
    assert "secret detail" not in str(refusal.value)


async def test_a_refusal_in_a_read_names_the_match_it_could_not_find() -> None:
    w = world()
    w.gateway.fail("detail", CommandRefusedError("NOT_FOUND", "no such match"))

    with pytest.raises(ToolRefusal, match="no match with that id"):
        await w.player.list_legal_plays(MATCH)
