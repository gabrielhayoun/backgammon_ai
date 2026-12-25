"""The arena's pace and its routing of seats (spec BG-67, U004, F003, F004)."""

import asyncio
import random
from collections.abc import Awaitable

import pytest
from server_arena import Sleeper
from server_builders import awaiting_play, run_async
from server_sessions import GatedAgent, InstantAgent

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import Action, Decision, DecisionRequest, pending_decision
from backgammon_ai.policies import RandomPolicy
from backgammon_server.application import FixedSeating, SeatOptions, UserId
from backgammon_server.infrastructure.arena import (
    DEFAULT_PACE,
    ArenaSeating,
    PacedAgent,
    PacedSeating,
)

BOT = UserId("bot-random")
OTHER = UserId("bot-heuristic")


def a_request() -> DecisionRequest:
    request = pending_decision(awaiting_play())
    assert request is not None
    return request


class Quick(Agent):
    """Decides at once, and writes down that it did."""

    def __init__(self, journal: list[str]) -> None:
        self.journal = journal

    async def decide(self, request: DecisionRequest) -> Decision:
        del request
        self.journal.append("decided")
        return Decision(action=Action.ROLL)


class Broken(Agent):
    """Thinks for a moment, then fails."""

    async def decide(self, request: DecisionRequest) -> Decision:
        del request
        await asyncio.sleep(0)
        msg = "the agent failed"
        raise RuntimeError(msg)


def a_random_agent(seed: int) -> InstantAgent:
    """Return an agent that plays the Random bot's policy, seeded."""
    return InstantAgent(RandomPolicy(random.Random(seed)))  # noqa: S311 - game play


async def steps() -> None:
    """Let the event loop run what is ready."""
    for _ in range(5):
        await asyncio.sleep(0)


# --------------------------------------------------------------------- the pace


@run_async
async def test_a_decision_waits_for_the_pace_when_the_agent_is_quicker() -> None:
    journal: list[str] = []
    sleeper = Sleeper(held=True)
    paced = PacedAgent(Quick(journal), pace=1.5, sleep=sleeper)

    decision: Awaitable[Decision] = asyncio.ensure_future(paced.decide(a_request()))
    await steps()

    assert journal == ["decided"]
    assert sleeper.waits == [1.5]
    assert not decision.done()  # type: ignore[attr-defined]

    sleeper.release.set()
    assert await decision == Decision(action=Action.ROLL)


@run_async
async def test_a_slow_decision_is_not_delayed_by_the_pace() -> None:
    gated = GatedAgent()
    sleeper = Sleeper()
    paced = PacedAgent(gated, pace=1.5, sleep=sleeper)

    decision = asyncio.ensure_future(paced.decide(a_request()))
    await steps()
    assert not decision.done()
    assert sleeper.waits == [1.5]  # the pace ran beside the decision

    gated.answer(Decision(action=Action.ROLL))
    assert await decision == Decision(action=Action.ROLL)


@run_async
async def test_a_pace_of_zero_is_the_agent_itself() -> None:
    sleeper = Sleeper()
    paced = PacedAgent(Quick([]), pace=0, sleep=sleeper)

    assert await paced.decide(a_request()) == Decision(action=Action.ROLL)
    assert sleeper.waits == []


@run_async
async def test_a_failing_agent_fails_the_seat_and_drops_the_pace() -> None:
    sleeper = Sleeper(held=True)
    paced = PacedAgent(Broken(), pace=1.5, sleep=sleeper)

    with pytest.raises(RuntimeError, match="the agent failed"):
        await paced.decide(a_request())
    await steps()

    assert sleeper.cancelled


@run_async
async def test_a_cancelled_seat_drops_the_pace_with_its_decision() -> None:
    sleeper = Sleeper(held=True)
    paced = PacedAgent(GatedAgent(), pace=1.5, sleep=sleeper)

    task = asyncio.ensure_future(paced.decide(a_request()))
    await steps()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await steps()

    assert sleeper.cancelled


@run_async
async def test_the_real_sleep_is_the_default() -> None:
    paced = PacedAgent(Quick([]), pace=0.001)

    assert await paced.decide(a_request()) == Decision(action=Action.ROLL)


@pytest.mark.parametrize("pace", [-1.0, float("nan")])
def test_a_pace_is_a_number_of_seconds_from_zero(pace: float) -> None:
    with pytest.raises(ValueError, match="a pace is a number of seconds from 0"):
        PacedAgent(Quick([]), pace=pace)
    with pytest.raises(ValueError, match="a pace is a number of seconds from 0"):
        PacedSeating(FixedSeating({}), pace=pace)


def test_the_default_pace_lets_a_person_follow() -> None:
    assert 1.0 <= DEFAULT_PACE <= 2.0


# --------------------------------------------------------------------- the seatings


def test_a_paced_seating_paces_every_agent_it_builds_and_knows_the_same_bots() -> None:
    inner = FixedSeating({BOT: a_random_agent(1)})
    paced = PacedSeating(inner, pace=1.5)

    agent = paced.agent(BOT, SeatOptions())

    assert paced.bot_ids() == (BOT,)
    assert isinstance(agent, PacedAgent)
    assert paced.agent(OTHER, SeatOptions()) is None


def test_the_arena_builds_an_exhibitions_seats_and_the_guests_builds_the_others() -> (
    None
):
    guests_agent = a_random_agent(1)
    arena_agent = a_random_agent(2)
    seating = ArenaSeating(
        guests=FixedSeating({BOT: guests_agent}),
        arena=FixedSeating({BOT: arena_agent, OTHER: arena_agent}),
    )

    assert seating.agent(BOT, SeatOptions()) is guests_agent
    assert seating.agent(BOT, SeatOptions(exhibition=True)) is arena_agent
    assert seating.agent(OTHER, SeatOptions()) is None
    assert seating.agent(OTHER, SeatOptions(exhibition=True)) is arena_agent
    assert seating.bot_ids() == (BOT, OTHER)
