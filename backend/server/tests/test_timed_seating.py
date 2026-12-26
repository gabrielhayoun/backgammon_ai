"""The timed agents of the metrics (spec BG-74, U004, Q007).

A :class:`~backgammon_server.infrastructure.timed.TimedSeating` wraps each agent a
seating builds: it times the decision of the agent itself, without an exhibition's pace,
and says whether a fallback decided, without hiding it from the match session.
"""

import time
from typing import Final, override

import pytest
from ai_test_matches import awaiting_play
from ai_test_policies import ScriptedPolicy
from server_arena import RANDOM
from server_builders import run_async
from server_metrics import RecordingMetrics
from server_sessions import InstantAgent

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import Action, Decision, DecisionRequest, pending_decision
from backgammon_ai.fallbacks import report_fallback, watching_fallbacks
from backgammon_server.application import FixedSeating, SeatOptions, UserId
from backgammon_server.infrastructure.arena import PacedAgent
from backgammon_server.infrastructure.timed import TimedAgent, TimedSeating

PLAY: Final[DecisionRequest] = pending_decision(awaiting_play())  # type: ignore[assignment]
LAST_PLAY: Final = ScriptedPolicy(play=-1, cube=Action.DOUBLE, response=Action.DROP)


class FallingBack(Agent):
    """An agent that says its fallback decided, for ``reasons``, then decides."""

    def __init__(self, *reasons: str) -> None:
        self.reasons = reasons
        self.inner = InstantAgent(LAST_PLAY)

    @override
    async def decide(self, request: DecisionRequest) -> Decision:
        for reason in self.reasons:
            report_fallback(reason)
        return await self.inner.decide(request)


class Failing(Agent):
    """An agent that raises."""

    @override
    async def decide(self, request: DecisionRequest) -> Decision:
        msg = "the policy blew up"
        raise RuntimeError(msg)


class Steps:
    """A clock that moves by ``step`` seconds each time it is read."""

    def __init__(self, step: float) -> None:
        self.now = 0.0
        self.step = step

    def __call__(self) -> float:
        self.now += self.step
        return self.now


@run_async
async def test_a_decision_is_timed_and_recorded_for_its_bot() -> None:
    metrics = RecordingMetrics()
    agent = TimedAgent(
        InstantAgent(LAST_PLAY), bot_id="bot-td", metrics=metrics, clock=Steps(2.5)
    )

    decision = await agent.decide(PLAY)

    assert decision == await InstantAgent(LAST_PLAY).decide(PLAY)
    assert metrics.decision_seconds == [2.5]


@run_async
async def test_a_decision_without_a_fallback_says_none() -> None:
    metrics = RecordingMetrics()
    agent = TimedAgent(InstantAgent(LAST_PLAY), bot_id="bot-td", metrics=metrics)

    await agent.decide(PLAY)

    assert metrics.of("bot_decided") == [("bot-td", None)]


@run_async
async def test_a_fallback_is_recorded_with_its_reason_and_still_reported_outward() -> (
    None
):
    metrics = RecordingMetrics()
    agent = TimedAgent(
        FallingBack("deadline", "worker_lost"), bot_id="bot-td", metrics=metrics
    )

    with watching_fallbacks() as outer:
        await agent.decide(PLAY)

    assert metrics.of("bot_decided") == [("bot-td", "deadline")]
    assert outer == ["deadline", "worker_lost"]


@run_async
async def test_a_decision_that_fails_records_nothing_and_the_error_goes_on() -> None:
    metrics = RecordingMetrics()
    agent = TimedAgent(Failing(), bot_id="bot-td", metrics=metrics)

    with pytest.raises(RuntimeError, match="blew up"):
        await agent.decide(PLAY)

    assert metrics.of("bot_decided") == []


@run_async
async def test_an_exhibitions_pace_is_not_part_of_the_time_recorded() -> None:
    metrics = RecordingMetrics()
    paced = PacedAgent(
        TimedAgent(InstantAgent(LAST_PLAY), bot_id="bot-td", metrics=metrics),
        pace=0.15,
    )
    started = time.perf_counter()

    await paced.decide(PLAY)

    assert time.perf_counter() - started >= 0.15
    assert metrics.decision_seconds[0] < 0.1


def test_a_seating_wraps_the_agents_of_the_bots_it_builds() -> None:
    inner = FixedSeating({UserId("bot-td"): InstantAgent(LAST_PLAY)})
    seating = TimedSeating(inner, metrics=RecordingMetrics())

    agent = seating.agent(UserId("bot-td"), SeatOptions())

    assert seating.bot_ids() == (UserId("bot-td"),)
    assert isinstance(agent, TimedAgent)


def test_a_bot_without_an_agent_stays_without_one() -> None:
    seating = TimedSeating(FixedSeating({}), metrics=RecordingMetrics())

    assert seating.agent(RANDOM.id, SeatOptions()) is None


@run_async
async def test_the_wrapped_agent_records_under_the_bot_of_its_seat() -> None:
    metrics = RecordingMetrics()
    seating = TimedSeating(
        FixedSeating({UserId("bot-td"): InstantAgent(LAST_PLAY)}), metrics=metrics
    )
    agent = seating.agent(UserId("bot-td"), SeatOptions())
    assert agent is not None

    await agent.decide(PLAY)

    assert metrics.of("bot_decided") == [("bot-td", None)]
