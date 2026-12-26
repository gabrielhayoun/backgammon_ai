"""``PolicyAgent``: a policy as a seat, in real spawned workers, within a deadline.

Success paths use a generous deadline, answered as soon as the decision is ready;
failure paths use short deadlines against policies that would take a minute.
"""

import asyncio
import math
import random
import time
from collections.abc import Callable, Coroutine, Iterator
from typing import Final, override

import pytest
from ai_test_matches import (
    BLACK,
    ONE_POINT,
    WHITE,
    SeededDice,
    awaiting_play,
    cube_offered,
    new_match,
    resign_offered,
    run,
    single_play,
    turn_start,
    turn_start_with,
)
from ai_test_policies import (
    BadAnswerPolicy,
    CrashingPolicy,
    FailingPolicy,
    ScriptedPolicy,
    SlowPolicy,
)

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import (
    Action,
    Decision,
    DecisionRequest,
    pending_decision,
    to_command,
)
from backgammon_ai.errors import InvalidConfigurationError, PolicyPoolError
from backgammon_ai.fallbacks import watching_fallbacks
from backgammon_ai.policies import RandomPolicy
from backgammon_ai.policy import Policy, policy_decision
from backgammon_ai.policy_agent import PolicyAgent
from backgammon_ai.pool import PolicyPool
from backgammon_engine import Cube, MatchState, Phase, PlayId, StartGame

GENEROUS: Final = 60.0
"""Seconds: a deadline no healthy decision comes near, even on a cold pool."""

SHORT: Final = 0.25
"""Seconds: a deadline the slow policies below always miss."""

FOREVER: Final = 60.0
"""Seconds: how long a stuck policy would think if nothing stopped it."""

MAIN: Final = ScriptedPolicy(play=-1, cube=Action.DOUBLE, response=Action.DROP)
"""The agents' quick policy: the last play, a double, a drop."""

FALLBACK: Final = ScriptedPolicy(play=0, cube=Action.ROLL, response=Action.TAKE)
"""The agents' fallback, whose answers differ from :data:`MAIN`'s."""

LOGGER: Final = "backgammon_ai.policy_agent"


def fallbacks(caplog: pytest.LogCaptureFixture) -> list[str]:
    """Return the agent's warnings: one per decision that fell back."""
    return [record.getMessage() for record in caplog.records if record.name == LOGGER]


def request_for(state: MatchState) -> DecisionRequest:
    """Return the request ``state`` awaits, which the test knows exists."""
    request = pending_decision(state)
    assert request is not None
    return request


PLAY: Final = request_for(awaiting_play())
"""White's request to play its opening 6-1: ten plays."""


@pytest.fixture(scope="module")
def pool() -> Iterator[PolicyPool]:
    """Return a two-worker pool shared by the module."""
    with PolicyPool(workers=2) as shared:
        yield shared


def agent(
    pool: PolicyPool,
    policy: Policy = MAIN,
    *,
    fallback: Policy = FALLBACK,
    deadline: float = GENEROUS,
) -> PolicyAgent:
    """Return an agent on ``pool``, with the test's usual fallback and deadline."""
    return PolicyAgent(policy, pool=pool, fallback=fallback, deadline=deadline)


def decide(an_agent: Agent, request: DecisionRequest = PLAY) -> Decision:
    """Ask ``an_agent`` for one decision, from a fresh event loop."""
    return asyncio.run(an_agent.decide(request))


def test_it_subclasses_the_agent_protocol_explicitly(pool: PolicyPool) -> None:
    an_agent: Agent = agent(pool)  # the type checker checks the protocol here

    assert Agent in type(an_agent).__mro__


@pytest.mark.parametrize(
    "state",
    [
        pytest.param(awaiting_play(), id="play"),
        pytest.param(turn_start(), id="double"),
        pytest.param(cube_offered(), id="drop"),
    ],
)
def test_a_policy_that_answers_in_time_decides(
    pool: PolicyPool, state: MatchState, caplog: pytest.LogCaptureFixture
) -> None:
    request = request_for(state)

    with caplog.at_level("WARNING", logger=LOGGER):
        decision = decide(agent(pool), request)

    assert decision == policy_decision(MAIN, request)
    assert decision != policy_decision(FALLBACK, request)
    assert not fallbacks(caplog)


@pytest.mark.parametrize(
    ("policy", "deadline", "reason"),
    [
        pytest.param(SlowPolicy(FOREVER, MAIN), SHORT, "deadline", id="too-slow"),
        pytest.param(CrashingPolicy(), GENEROUS, "worker process died", id="crash"),
        pytest.param(FailingPolicy(), GENEROUS, "PolicyBugError", id="raises"),
        pytest.param(BadAnswerPolicy(), GENEROUS, "names no play", id="bad-answer"),
    ],
)
def test_the_fallback_decides_when_the_policy_cannot(
    pool: PolicyPool,
    policy: Policy,
    deadline: float,
    reason: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level("WARNING", logger=LOGGER):
        decision = decide(agent(pool, policy, deadline=deadline))

    assert decision == policy_decision(FALLBACK, PLAY)
    (warning,) = fallbacks(caplog)
    assert type(policy).__name__ in warning
    assert reason in warning
    assert decide(agent(pool)) == policy_decision(MAIN, PLAY), "the pool answers again"


@pytest.mark.parametrize(
    ("policy", "deadline", "reason"),
    [
        pytest.param(SlowPolicy(FOREVER, MAIN), SHORT, "deadline", id="deadline"),
        pytest.param(CrashingPolicy(), GENEROUS, "worker_lost", id="crash"),
        pytest.param(FailingPolicy(), GENEROUS, "policy_failed", id="raises"),
    ],
)
def test_a_fallback_reports_its_reason_to_whoever_watches(
    pool: PolicyPool, policy: Policy, deadline: float, reason: str
) -> None:
    with watching_fallbacks() as reasons:
        decide(agent(pool, policy, deadline=deadline))

    assert reasons == [reason]


def test_a_closed_pool_and_an_unwatched_fallback_are_reported_too() -> None:
    closed = PolicyPool(workers=1)
    closed.close()

    with watching_fallbacks() as reasons:
        decide(agent(closed))
    decide(agent(closed))  # nobody watching: nothing to keep, nothing raised

    assert reasons == ["pool_closed"]


class UnnamedPoolError(PolicyPoolError):
    """A pool failure that the agent has no word for."""


class FailingPool(PolicyPool):
    """A pool whose every decision fails with an error of no known kind."""

    @override
    async def decide(
        self, policy: Policy, request: DecisionRequest, *, deadline: float
    ) -> Decision:
        """Fail."""
        raise UnnamedPoolError


def test_a_pool_failure_of_another_kind_is_reported_as_a_pool_error() -> None:
    with FailingPool(workers=1) as broken, watching_fallbacks() as reasons:
        decide(agent(broken))

    assert reasons == ["pool_error"]


def test_a_policy_that_decides_reports_no_fallback(pool: PolicyPool) -> None:
    with watching_fallbacks() as reasons:
        decide(agent(pool))

    assert reasons == []


def test_the_random_policy_falls_back_with_its_in_process_decision(
    pool: PolicyPool,
) -> None:
    fallback = RandomPolicy(random.Random(3))  # noqa: S311 - reproducible play

    decision = decide(agent(pool, CrashingPolicy(), fallback=fallback))

    assert decision == policy_decision(fallback, PLAY)


def test_a_closed_pool_means_the_fallback(caplog: pytest.LogCaptureFixture) -> None:
    closed = PolicyPool(workers=1)
    closed.close()

    with caplog.at_level("WARNING", logger=LOGGER):
        decision = decide(agent(closed))

    assert decision == policy_decision(FALLBACK, PLAY)
    (warning,) = fallbacks(caplog)
    assert "the pool is closed" in warning


@pytest.mark.parametrize(
    ("state", "decision"),
    [
        pytest.param(
            turn_start_with(Cube(value=2, owner=BLACK)),
            Decision(action=Action.ROLL),
            id="forced-roll",
        ),
        pytest.param(
            single_play(),
            Decision(action=Action.PLAY, play_id=PlayId(0)),
            id="forced-play",
        ),
        pytest.param(resign_offered(), Decision(action=Action.REJECT), id="resign"),
    ],
)
def test_decisions_that_need_no_policy_never_reach_the_pool(
    pool: PolicyPool, state: MatchState, decision: Decision
) -> None:
    # A crash in the pool would fall back to a policy that raises.
    an_agent = agent(pool, CrashingPolicy(), fallback=FailingPolicy())

    assert decide(an_agent, request_for(state)) == decision


def ticks_while(
    thinking: Callable[[], Coroutine[object, object, Decision]],
) -> tuple[Decision, int]:
    """Return the decision ``thinking`` gives, and how often a ticker ticked meanwhile.

    The ticker sleeps 10 ms between ticks, so it ticks about 100 times a second,
    unless something blocks the event loop.
    """

    async def race() -> tuple[Decision, int]:
        ticks = 0
        task = asyncio.create_task(thinking())
        while not task.done():
            await asyncio.sleep(0.01)
            ticks += 1
        return await task, ticks

    return asyncio.run(race())


def test_the_event_loop_keeps_running_while_a_policy_thinks(pool: PolicyPool) -> None:
    an_agent = agent(pool, SlowPolicy(1.0, MAIN))

    decision, ticks = ticks_while(lambda: an_agent.decide(PLAY))

    assert decision == policy_decision(MAIN, PLAY)
    assert ticks >= 10, f"the ticker ticked {ticks} times in a second"


def test_a_policy_thinking_on_the_event_loop_would_stop_the_ticker() -> None:
    slow = SlowPolicy(0.5, MAIN)

    async def on_the_loop() -> Decision:
        return policy_decision(slow, PLAY)

    started = time.perf_counter()
    decision, ticks = ticks_while(on_the_loop)

    assert decision == policy_decision(MAIN, PLAY)
    assert time.perf_counter() - started >= 0.5
    assert ticks <= 1, "a policy run on the loop blocks it"


def test_a_cancelled_caller_is_cancelled_and_nothing_falls_back(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with PolicyPool(workers=1) as alone:
        an_agent = agent(alone, SlowPolicy(FOREVER, MAIN))

        async def cancelled() -> None:
            thinking = asyncio.create_task(an_agent.decide(PLAY))
            await asyncio.sleep(0.2)
            thinking.cancel()
            with pytest.raises(asyncio.CancelledError):
                await thinking

        with caplog.at_level("WARNING", logger=LOGGER):
            asyncio.run(cancelled())

    assert not fallbacks(caplog)


class Recording(Agent):
    """An agent that records every request it is asked and the decision it gave."""

    def __init__(self, inner: Agent) -> None:
        """Wrap ``inner``."""
        self.inner = inner
        self.answers: list[tuple[DecisionRequest, Decision]] = []

    @override
    async def decide(self, request: DecisionRequest) -> Decision:
        """Let the inner agent decide, and record its decision."""
        decision = await self.inner.decide(request)
        self.answers.append((request, decision))
        return decision


async def play_agents(white: Agent, black: Agent, dice: SeededDice) -> MatchState:
    """Play a 1-point match between two agents, as a server's session would."""
    state = new_match(ONE_POINT)
    while state.phase is not Phase.MATCH_OVER:
        request = pending_decision(state)
        if request is None:
            state = run([StartGame(opening=dice.roll())], state)
            continue
        seat = white if request.side is WHITE else black
        decision = await seat.decide(request)
        state = run([to_command(request, decision, roll=dice.roll)], state)
    return state


def test_a_match_between_two_agents_is_played_through_the_pool(
    pool: PolicyPool,
) -> None:
    policies = {
        WHITE: RandomPolicy(random.Random(1)),  # noqa: S311 - reproducible play
        BLACK: RandomPolicy(random.Random(2)),  # noqa: S311 - reproducible play
    }
    # A failure would fall back to a policy that raises.
    seats = {
        side: Recording(agent(pool, policy, fallback=FailingPolicy()))
        for side, policy in policies.items()
    }

    final = asyncio.run(play_agents(seats[WHITE], seats[BLACK], SeededDice(7)))

    assert final.phase is Phase.MATCH_OVER
    for side, seat in seats.items():
        assert seat.answers, side
        for request, decision in seat.answers:
            assert request.side is side
            assert decision == policy_decision(policies[side], request)


@pytest.mark.parametrize("deadline", [0, -1, math.nan])
def test_a_deadline_is_a_positive_number_of_seconds(deadline: float) -> None:
    with (
        PolicyPool(workers=1) as unused,
        pytest.raises(InvalidConfigurationError, match="positive number"),
    ):
        agent(unused, deadline=deadline)
