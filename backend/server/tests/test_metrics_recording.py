"""What the use cases and the sessions record to the metrics port (spec BG-74, U004).

Each test runs a use case over the in-memory harness with a fake of the port, and reads
what was recorded: the commands, the exhibitions, the paid calls.
"""

import random

import pytest
from server_arena import (
    HAIKU,
    HEURISTIC,
    OPUS,
    RANDOM,
    ArenaRig,
    between,
    guest,
)
from server_builders import ALICE, NOW, ONE_POINT, principal, run_async
from server_fakes import ManualClock, ScriptedDice
from server_harness import Harness
from server_metrics import RecordingMetrics, a_call
from server_sessions import GatedAgent, InstantAgent

from backgammon_ai.policies import RandomPolicy
from backgammon_engine import DieFace
from backgammon_server.application import (
    DailyBudget,
    StaleTurnError,
    StartNextGame,
    UsageRecorder,
)
from backgammon_server.infrastructure.dice import SeededDiceSource
from backgammon_server.infrastructure.memory import InMemoryLlmUsageStore

WHITE_OPENS: tuple[DieFace, DieFace] = (3, 1)


def instant(seed: int) -> InstantAgent:
    """Return an agent that plays the Random bot's policy, seeded."""
    return InstantAgent(RandomPolicy(random.Random(seed)))  # noqa: S311 - game play


# ------------------------------------------------------------------ commands


@run_async
async def test_a_command_carried_out_is_counted_by_its_action() -> None:
    metrics = RecordingMetrics()
    harness = Harness(dice=ScriptedDice(WHITE_OPENS), metrics=metrics)
    match_id = await harness.hot_seat()

    await harness.act(principal(ALICE), match_id, StartNextGame(), cmd_id="open")

    assert metrics.of("command_applied") == [("StartNextGame", False)]


@run_async
async def test_a_command_the_match_already_recorded_is_counted_as_a_repeat() -> None:
    metrics = RecordingMetrics()
    harness = Harness(dice=ScriptedDice(WHITE_OPENS), metrics=metrics)
    match_id = await harness.hot_seat()
    who = principal(ALICE)

    first = await harness.act(who, match_id, StartNextGame(), cmd_id="open")
    await harness.act(who, match_id, StartNextGame(), cmd_id="open", turn_id=0)

    assert not first.duplicate
    assert metrics.of("command_applied") == [
        ("StartNextGame", False),
        ("StartNextGame", True),
    ]


@run_async
async def test_a_command_the_use_case_refuses_is_not_counted_as_carried_out() -> None:
    metrics = RecordingMetrics()
    harness = Harness(dice=ScriptedDice(WHITE_OPENS), metrics=metrics)
    match_id = await harness.hot_seat()

    with pytest.raises(StaleTurnError):
        await harness.act(principal(ALICE), match_id, StartNextGame(), turn_id=99)

    assert metrics.of("command_applied") == []


# ---------------------------------------------------------------- exhibitions


@run_async
async def test_an_exhibition_is_counted_started_and_once_finished() -> None:
    metrics = RecordingMetrics()
    rig = await ArenaRig(
        agents={RANDOM.id: instant(1), HEURISTIC.id: instant(2)},
        metrics=metrics,
        dice=SeededDiceSource(5),
    ).seed()

    exhibition = await rig.start.execute(
        guest(ALICE), between(RANDOM.id, HEURISTIC.id, settings=ONE_POINT)
    )
    await rig.until_over(exhibition.entry.match_id)

    assert metrics.of("exhibition_started") == [(False,)]
    assert metrics.of("exhibition_finished") == [()]


@run_async
async def test_an_exhibition_with_a_paid_model_is_counted_as_paid() -> None:
    metrics = RecordingMetrics()
    rig = await ArenaRig(
        agents={bot: GatedAgent() for bot in (RANDOM.id, OPUS.id, HAIKU.id)},
        metrics=metrics,
    ).seed()

    await rig.start.execute(guest(ALICE), between(RANDOM.id, OPUS.id))

    assert metrics.of("exhibition_started") == [(True,)]
    assert metrics.of("exhibition_finished") == []


@run_async
async def test_the_exhibitions_running_are_those_live_and_not_over() -> None:
    rig = await ArenaRig(
        agents={bot: instant(3) for bot in (RANDOM.id, HEURISTIC.id)},
        dice=SeededDiceSource(7),
    ).seed()
    assert rig.sessions.exhibitions_running == 0

    exhibition = await rig.start.execute(
        guest(ALICE), between(RANDOM.id, HEURISTIC.id, settings=ONE_POINT)
    )
    match_id = exhibition.entry.match_id

    await rig.until_over(match_id)
    assert rig.sessions.exhibitions_running == 0


@run_async
async def test_a_waiting_exhibition_is_running_until_it_ends() -> None:
    rig = await ArenaRig(
        agents={bot: GatedAgent() for bot in (RANDOM.id, HEURISTIC.id)}
    ).seed()

    await rig.start.execute(guest(ALICE), between(RANDOM.id, HEURISTIC.id))

    assert rig.sessions.exhibitions_running == 1


@run_async
async def test_a_match_that_is_no_exhibition_is_never_counted_as_one() -> None:
    rig = await ArenaRig().seed()
    match_id = await rig.harness.hot_seat()

    await rig.sessions.session(match_id)

    assert match_id in rig.sessions.active
    assert rig.sessions.exhibitions_running == 0


@run_async
async def test_a_finished_exhibition_met_after_a_restart_is_not_counted_again() -> None:
    metrics = RecordingMetrics()
    agents = {RANDOM.id: instant(1), HEURISTIC.id: instant(2)}
    rig = await ArenaRig(
        agents=agents, metrics=metrics, dice=SeededDiceSource(5)
    ).seed()
    exhibition = await rig.start.execute(
        guest(ALICE), between(RANDOM.id, HEURISTIC.id, settings=ONE_POINT)
    )
    match_id = exhibition.entry.match_id
    await rig.until_over(match_id)
    await rig.sessions.close()

    restarted = rig.new_sessions(agents)
    await restarted.session(match_id)

    assert metrics.of("exhibition_finished") == [()]
    assert restarted.exhibitions_running == 0
    await restarted.close()


# ------------------------------------------------------------------ paid calls


@run_async
async def test_a_paid_call_is_recorded_to_the_metrics_with_its_whole_record() -> None:
    metrics = RecordingMetrics()
    usage = InMemoryLlmUsageStore()
    budget = DailyBudget(usage=usage, clock=ManualClock(NOW), limit_usd=10.0)
    recorder = UsageRecorder(usage=usage, budget=budget, metrics=metrics)
    call = a_call(cost=0.25)

    recorder.record(call)
    await recorder.close()

    assert metrics.of("llm_call") == [(call,)]
    assert await budget.spent_today() == pytest.approx(0.25)
