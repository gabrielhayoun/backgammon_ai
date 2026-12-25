"""The bots' feed of decisions, and its long-poll (spec BG-50, F007, U004, L001, Q005).

The feed runs inside a :class:`~server_bot_api.BotApiRig`, wired as the composition
root wires it, without its app: the decision bus rings the feed, as it does in the
server. The Random bot decides through a gated agent, so a test chooses when the bot's
turn comes.
"""

import asyncio
from datetime import timedelta
from typing import Final

import pytest
from server_bot_api import BotApiRig, bot_match
from server_builders import ALICE, RANDOM, created, run_async
from server_fakes import ScriptedDice
from server_sessions import GatedAgent, assert_no_tasks_left, eventually

from backgammon_ai.decisions import Action, Decision
from backgammon_engine import DieFace, PlayId, Side
from backgammon_server.application import (
    AuthenticatedBot,
    MatchId,
    PendingDecision,
    RateLimitedError,
    TurnId,
)

BLACK_OPENS: Final[tuple[DieFace, DieFace]] = (1, 3)
"""An opening roll that Black, the Random bot, wins."""


async def a_bot_playing(
    rig: BotApiRig,
) -> tuple[AuthenticatedBot, MatchId]:
    """Register a bot, verify its token, and start its match against the Random bot."""
    issued = await rig.issue()
    caller = await rig.verify_bot_token.execute(issued.token)
    snapshot = await rig.start_bot_match.execute(caller.principal, bot_match())
    return caller, snapshot.match_id


async def settle() -> None:
    """Let the tasks that can run, run: a poll reaches its wait."""
    for _ in range(20):
        await asyncio.sleep(0)


@run_async
async def test_a_poll_answers_with_what_the_bot_owes() -> None:
    rig = BotApiRig(dice=ScriptedDice((3, 1)))
    caller, match = await a_bot_playing(rig)

    (decision,) = await rig.bots.feed.wait(caller, seconds=10)

    assert (decision.match_id, decision.side) == (match, Side.WHITE)
    assert rig.bots.feed.waiting == frozenset()
    await rig.match_sessions.close()


@run_async
async def test_a_poll_wakes_when_the_bot_s_turn_comes() -> None:
    gated = GatedAgent()
    rig = BotApiRig(dice=ScriptedDice(BLACK_OPENS, (5, 2)), agents={RANDOM.id: gated})
    caller, match = await a_bot_playing(rig)
    await eventually(lambda: gated.waiting is not None)
    poll = asyncio.create_task(rig.bots.feed.wait(caller, seconds=10))
    await eventually(lambda: caller.token_id in rig.bots.feed.waiting)
    await settle()
    assert not poll.done()

    gated.answer(Decision(action=Action.PLAY, play_id=PlayId(0)))
    (decision,) = await poll

    assert (decision.match_id, decision.side) == (match, Side.WHITE)
    assert rig.bots.feed.followed(caller.principal.user_id) == 0
    await rig.match_sessions.close()


@run_async
async def test_a_poll_that_waits_in_vain_answers_nothing() -> None:
    gated = GatedAgent()
    rig = BotApiRig(dice=ScriptedDice(BLACK_OPENS), agents={RANDOM.id: gated})
    caller, _ = await a_bot_playing(rig)
    await eventually(lambda: gated.waiting is not None)

    assert await rig.bots.feed.wait(caller, seconds=0.05) == ()
    assert await rig.bots.feed.wait(caller, seconds=0) == ()
    assert rig.bots.feed.waiting == frozenset()
    await rig.match_sessions.close()


@run_async
async def test_a_second_waiting_poll_of_a_token_is_refused_with_the_time_left() -> None:
    gated = GatedAgent()
    rig = BotApiRig(dice=ScriptedDice(BLACK_OPENS), agents={RANDOM.id: gated})
    caller, _ = await a_bot_playing(rig)
    await eventually(lambda: gated.waiting is not None)
    first = asyncio.create_task(rig.bots.feed.wait(caller, seconds=10))
    await eventually(lambda: caller.token_id in rig.bots.feed.waiting)

    with pytest.raises(RateLimitedError, match="already has a poll waiting") as refused:
        await rig.bots.feed.wait(caller, seconds=10)
    at_once = await rig.bots.feed.wait(caller, seconds=0)

    assert timedelta(0) < refused.value.retry_after <= timedelta(seconds=10)
    assert at_once == ()
    first.cancel()
    await asyncio.wait([first])
    assert rig.bots.feed.waiting == frozenset()
    await rig.match_sessions.close()


@run_async
async def test_two_tokens_of_one_bot_may_each_have_a_poll_waiting() -> None:
    gated = GatedAgent()
    rig = BotApiRig(dice=ScriptedDice(BLACK_OPENS), agents={RANDOM.id: gated})
    caller, _ = await a_bot_playing(rig)
    second = await rig.issue_bot_token.execute(caller.principal.user_id)
    other = await rig.verify_bot_token.execute(second.secret)
    await eventually(lambda: gated.waiting is not None)

    polls = [
        asyncio.create_task(rig.bots.feed.wait(who, seconds=10))
        for who in (caller, other)
    ]
    await eventually(lambda: len(rig.bots.feed.waiting) == 2)

    for poll in polls:
        poll.cancel()
    await asyncio.wait(polls)
    await rig.match_sessions.close()


@run_async
async def test_a_poll_whose_client_left_leaves_nothing_behind() -> None:
    gated = GatedAgent()
    rig = BotApiRig(dice=ScriptedDice(BLACK_OPENS), agents={RANDOM.id: gated})
    caller, _ = await a_bot_playing(rig)
    await eventually(lambda: gated.waiting is not None)
    poll = asyncio.create_task(rig.bots.feed.wait(caller, seconds=10))
    await eventually(lambda: caller.token_id in rig.bots.feed.waiting)

    poll.cancel()
    await asyncio.wait([poll])

    assert rig.bots.feed.waiting == frozenset()
    assert rig.bots.feed.followed(caller.principal.user_id) == 0
    await rig.match_sessions.close()
    assert_no_tasks_left()


@run_async
async def test_closing_the_feed_ends_every_waiting_poll_at_once() -> None:
    gated = GatedAgent()
    rig = BotApiRig(dice=ScriptedDice(BLACK_OPENS), agents={RANDOM.id: gated})
    caller, _ = await a_bot_playing(rig)
    await eventually(lambda: gated.waiting is not None)
    poll = asyncio.create_task(rig.bots.feed.wait(caller, seconds=10))
    await eventually(lambda: caller.token_id in rig.bots.feed.waiting)
    await settle()

    rig.bots.feed.close()

    assert await asyncio.wait_for(poll, timeout=5) == ()
    assert rig.bots.feed.closed
    assert await rig.bots.feed.wait(caller, seconds=10) == ()
    await rig.match_sessions.close()


@run_async
async def test_a_decision_of_a_seat_nobody_follows_is_ignored() -> None:
    rig = BotApiRig()
    decision = PendingDecision(
        match_id=MatchId("m-1"),
        user_id=ALICE.id,
        side=Side.WHITE,
        turn_id=TurnId(1),
        state=created(),
    )

    await rig.bots.on_decision(decision)

    assert rig.bots.feed.followed(ALICE.id) == 0


def test_unsubscribing_a_stranger_changes_nothing() -> None:
    rig = BotApiRig()

    class Listener:
        def notify(self, decision: PendingDecision) -> None:
            raise AssertionError(decision)

    listener = Listener()
    rig.bots.feed.unsubscribe(ALICE.id, listener)
    rig.bots.feed.subscribe(ALICE.id, Listener())
    rig.bots.feed.unsubscribe(ALICE.id, listener)

    assert rig.bots.feed.followed(ALICE.id) == 1
