"""The process pool, with real spawned workers.

Success paths use a generous deadline, which costs nothing: a decision returns as
soon as it is ready. Failure paths use deadlines a fraction of a second long against
policies that would take a minute, so timing never decides an outcome.
"""

import asyncio
import multiprocessing
import random
from collections.abc import Iterator
from typing import Final

import pytest
from ai_test_matches import awaiting_play, cube_offered, turn_start
from ai_test_policies import (
    BadAnswerPolicy,
    CrashingPolicy,
    FailingPolicy,
    PolicyBugError,
    ScriptedPolicy,
    SlowPolicy,
    StartsSeenPolicy,
    mark_worker_started,
)

from backgammon_ai.decisions import (
    Action,
    Decision,
    DecisionRequest,
    pending_decision,
)
from backgammon_ai.errors import (
    DeadlineExceededError,
    InvalidConfigurationError,
    PolicyFailedError,
    PoolClosedError,
    WorkerLostError,
)
from backgammon_ai.policies import RandomPolicy
from backgammon_ai.policy import Policy, policy_decision
from backgammon_ai.pool import PolicyPool, PoolLoad
from backgammon_engine import MatchState, PlayId

GENEROUS: Final = 60.0
"""Seconds: a deadline no healthy decision comes near, even on a cold pool."""

SHORT: Final = 0.25
"""Seconds: a deadline the slow policies below always miss."""

FOREVER: Final = 60.0
"""Seconds: how long a stuck policy would think if nothing stopped it."""

STARTED: Final = 2.0
"""Seconds: a deadline by which a warm worker has surely started its decision."""

LAST_PLAY: Final = ScriptedPolicy(play=-1, cube=Action.DOUBLE, response=Action.DROP)
"""A quick policy whose answers are easy to recognise."""


def request_for(state: MatchState) -> DecisionRequest:
    """Return the request ``state`` awaits, which the test knows exists."""
    request = pending_decision(state)
    assert request is not None
    return request


PLAY: Final = request_for(awaiting_play())
"""White's request to play its opening 6-1: ten plays."""


def decide(
    pool: PolicyPool,
    policy: Policy,
    request: DecisionRequest = PLAY,
    deadline: float = GENEROUS,
) -> Decision:
    """Run one decision in ``pool``, from a fresh event loop."""
    return asyncio.run(pool.decide(policy, request, deadline=deadline))


def children() -> set[int]:
    """Return the process ids of this process's live children."""
    return {child.pid for child in multiprocessing.active_children() if child.pid}


def warm(pool: PolicyPool, workers: int) -> None:
    """Start ``workers`` workers, by giving them decisions at the same time.

    An executor starts a worker for each decision submitted while none is idle, up to
    its size, so decisions submitted together start them all; their answers show the
    workers are up.
    """

    async def together() -> None:
        slow = SlowPolicy(0.1, LAST_PLAY)
        await asyncio.gather(
            *(pool.decide(slow, PLAY, deadline=GENEROUS) for _ in range(workers))
        )

    asyncio.run(together())


@pytest.fixture(scope="module")
def pool() -> Iterator[PolicyPool]:
    """Return a two-worker pool shared by the module, and leave no worker behind."""
    with PolicyPool(workers=2) as shared:
        yield shared
    assert not children(), "a closed pool leaves no worker behind"


# ------------------------------------------------------------- decisions


@pytest.mark.parametrize(
    ("policy", "state"),
    [
        pytest.param(LAST_PLAY, awaiting_play(), id="play"),
        pytest.param(LAST_PLAY, turn_start(), id="double"),
        pytest.param(LAST_PLAY, cube_offered(), id="drop"),
        pytest.param(RandomPolicy(random.Random(4)), awaiting_play(), id="random"),  # noqa: S311
    ],
)
def test_a_worker_decides_exactly_as_the_policy_would_in_process(
    pool: PolicyPool, policy: Policy, state: MatchState
) -> None:
    request = request_for(state)

    assert decide(pool, policy, request) == policy_decision(policy, request)


def test_concurrent_decisions_queue_up_and_are_all_answered(pool: PolicyPool) -> None:
    slow = SlowPolicy(0.1, LAST_PLAY)

    async def eight() -> list[Decision]:
        return await asyncio.gather(
            *(pool.decide(slow, PLAY, deadline=GENEROUS) for _ in range(8))
        )

    decisions = asyncio.run(eight())

    assert decisions == [Decision(action=Action.PLAY, play_id=PlayId(9))] * 8


# ------------------------------------------------------------- failures


def test_a_policy_slower_than_the_deadline_misses_it(pool: PolicyPool) -> None:
    with pytest.raises(DeadlineExceededError, match=f"within its deadline of {SHORT}"):
        decide(pool, SlowPolicy(FOREVER, LAST_PLAY), deadline=SHORT)

    assert decide(pool, LAST_PLAY) == policy_decision(LAST_PLAY, PLAY)


def test_a_crashed_worker_is_reported_and_replaced(pool: PolicyPool) -> None:
    with pytest.raises(WorkerLostError, match="a worker process died"):
        decide(pool, CrashingPolicy())

    assert decide(pool, LAST_PLAY) == policy_decision(LAST_PLAY, PLAY)


def unpicklable() -> Policy:
    """Return a policy whose class cannot be imported by name, so not pickled."""

    class Local(ScriptedPolicy):
        """A class defined in a function: pickle cannot find it by name."""

    return Local()


@pytest.mark.parametrize(
    ("policy", "message"),
    [
        pytest.param(FailingPolicy(), "PolicyBugError", id="raises"),
        pytest.param(FailingPolicy(TimeoutError), "TimeoutError", id="raises-timeout"),
        pytest.param(BadAnswerPolicy(), "names no play", id="answers-out-of-range"),
        pytest.param(unpicklable(), "get local object", id="unpicklable"),
    ],
)
def test_a_failing_policy_is_reported_and_its_worker_kept(
    pool: PolicyPool, policy: Policy, message: str
) -> None:
    warm(pool, 2)
    workers = children()

    with pytest.raises(PolicyFailedError, match=message):
        decide(pool, policy)

    assert children() == workers
    assert decide(pool, LAST_PLAY) == policy_decision(LAST_PLAY, PLAY)


def test_the_policys_own_error_is_chained(pool: PolicyPool) -> None:
    with pytest.raises(PolicyFailedError) as raised:
        decide(pool, FailingPolicy())

    assert isinstance(raised.value.__cause__, PolicyBugError)


def test_a_stuck_worker_is_stopped() -> None:
    before = children()
    with PolicyPool(workers=1) as alone:
        warm(alone, 1)
        (worker,) = children() - before  # the pool's only worker runs the decision

        with pytest.raises(DeadlineExceededError):
            decide(alone, SlowPolicy(FOREVER, LAST_PLAY), deadline=STARTED)

        assert worker not in children()
        assert decide(alone, LAST_PLAY) == policy_decision(LAST_PLAY, PLAY)


def test_a_decision_that_misses_its_deadline_in_the_queue_spares_the_others() -> None:
    with PolicyPool(workers=1) as alone:
        warm(alone, 1)

        async def queued() -> list[Decision | BaseException]:
            ahead = [
                alone.decide(SlowPolicy(2.0, LAST_PLAY), PLAY, deadline=GENEROUS),
                *(alone.decide(LAST_PLAY, PLAY, deadline=GENEROUS) for _ in range(3)),
            ]
            behind = alone.decide(LAST_PLAY, PLAY, deadline=0.1)
            return await asyncio.gather(*ahead, behind, return_exceptions=True)

        *answered, late = asyncio.run(queued())

    assert answered == [policy_decision(LAST_PLAY, PLAY)] * 4
    assert isinstance(late, DeadlineExceededError)


def test_a_crash_also_fails_the_decision_running_beside_it(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with PolicyPool(workers=2) as pair:
        warm(pair, 2)

        async def side_by_side() -> list[Decision | BaseException]:
            beside = pair.decide(
                SlowPolicy(FOREVER, LAST_PLAY), PLAY, deadline=GENEROUS
            )
            crash = pair.decide(CrashingPolicy(), PLAY, deadline=GENEROUS)
            return list(await asyncio.gather(beside, crash, return_exceptions=True))

        with caplog.at_level("WARNING", logger="backgammon_ai.pool"):
            outcomes = asyncio.run(side_by_side())

        assert [type(outcome) for outcome in outcomes] == [WorkerLostError] * 2
        assert len(caplog.records) == 1, "one executor is replaced, once"
        assert decide(pair, LAST_PLAY) == policy_decision(LAST_PLAY, PLAY)


# ------------------------------------------------------------- initializer


def test_a_worker_runs_the_initializer_once_before_all_its_decisions() -> None:
    with PolicyPool(workers=1, initializer=mark_worker_started) as one:
        answers = [decide(one, StartsSeenPolicy()) for _ in range(3)]

    assert answers == [Decision(action=Action.PLAY, play_id=PlayId(1))] * 3


def test_a_pool_without_an_initializer_runs_none() -> None:
    with PolicyPool(workers=1) as one:
        answer = decide(one, StartsSeenPolicy())

    assert answer == Decision(action=Action.PLAY, play_id=PlayId(0))


def test_the_workers_of_a_replacement_executor_run_the_initializer_too() -> None:
    with PolicyPool(workers=1, initializer=mark_worker_started) as one:
        with pytest.raises(WorkerLostError):
            decide(one, CrashingPolicy())

        answer = decide(one, StartsSeenPolicy())

    assert answer == Decision(action=Action.PLAY, play_id=PlayId(1))


# ------------------------------------------------------------- lifecycle


def test_closing_stops_every_worker_and_refuses_decisions() -> None:
    before = children()
    shut = PolicyPool(workers=2)
    warm(shut, 2)
    workers = children() - before
    assert len(workers) == 2

    shut.close()

    assert not workers & children()
    with pytest.raises(PoolClosedError, match="the pool is closed"):
        decide(shut, LAST_PLAY)
    shut.close()  # closing twice does nothing


def test_closing_fails_the_decisions_still_running() -> None:
    shut = PolicyPool(workers=1)
    warm(shut, 1)

    async def interrupted() -> None:
        thinking = asyncio.create_task(
            shut.decide(SlowPolicy(FOREVER, LAST_PLAY), PLAY, deadline=GENEROUS)
        )
        await asyncio.sleep(0.2)
        shut.close()
        with pytest.raises(WorkerLostError):
            await thinking

    asyncio.run(interrupted())


def test_closing_an_unused_pool_starts_nothing() -> None:
    before = children()

    PolicyPool().close()

    assert children() == before


@pytest.mark.parametrize("workers", [0, -1])
def test_a_pool_needs_a_worker(workers: int) -> None:
    with pytest.raises(InvalidConfigurationError, match=f"not {workers}"):
        PolicyPool(workers=workers)


# ------------------------------------------------------------- load


def test_an_idle_pool_has_all_its_workers_free() -> None:
    with PolicyPool(workers=2) as idle:
        assert idle.load() == PoolLoad(workers=2, busy=0, queued=0)


def test_a_pool_of_the_default_size_counts_the_processors_it_may_use() -> None:
    with PolicyPool() as default:
        assert default.load().workers >= 1
        assert default.load().busy == 0


def test_decisions_beyond_the_workers_are_queued_and_the_load_empties_after() -> None:
    with PolicyPool(workers=1) as alone:
        warm(alone, 1)

        async def crowded() -> list[PoolLoad]:
            slow = SlowPolicy(0.6, LAST_PLAY)
            decisions = [
                asyncio.ensure_future(alone.decide(slow, PLAY, deadline=GENEROUS))
                for _ in range(3)
            ]
            await asyncio.sleep(0.2)
            during = alone.load()
            await asyncio.gather(*decisions)
            return [during, alone.load()]

        during, after = asyncio.run(crowded())

    assert during == PoolLoad(workers=1, busy=1, queued=2)
    assert after == PoolLoad(workers=1, busy=0, queued=0)


def test_a_decision_that_fails_or_misses_its_deadline_leaves_the_load() -> None:
    with PolicyPool(workers=1) as alone:
        warm(alone, 1)

        with pytest.raises(PolicyFailedError):
            decide(alone, FailingPolicy())
        with pytest.raises(DeadlineExceededError):
            decide(alone, SlowPolicy(FOREVER, LAST_PLAY), deadline=STARTED)

        assert alone.load().busy == 0
        assert alone.load().queued == 0
