"""The ladder benchmark: BG-56's positions, and the decisions through a real pool."""

import asyncio

import pytest

from backgammon_ai.decisions import DecisionKind
from backgammon_ai.pool import PolicyPool
from backgammon_ai.td import warm_champion
from backgammon_server.infrastructure.catalogue import BotTuning, ladder_entries
from bench_ladder import POSITIONS, RungResult, measure_ladder, measure_rung, warm_pool


def test_the_positions_are_the_five_fixed_ones_of_the_search_benchmark() -> None:
    assert [name for name, _ in POSITIONS] == [
        "opening 6-1",
        "opening 4-3",
        "opening 5-3",
        "middle game 6-4",
        "heavy position 5-2",
    ]
    assert all(request.kind is DecisionKind.PLAY for _, request in POSITIONS)


def test_every_position_offers_a_choice_and_the_heaviest_gives_white_forty_plays() -> (
    None
):
    plays = {name: len(request.plays) for name, request in POSITIONS}

    assert plays["heavy position 5-2"] == max(plays.values()) == 40
    assert all(count > 1 for count in plays.values())


def test_the_cheap_rungs_decide_in_a_real_pool_with_no_fallback() -> None:
    results = asyncio.run(
        measure_ladder(
            workers=1,
            repetitions=2,
            concurrencies=[1, 3],
            bots=["bot-random", "bot-heuristic"],
        )
    )

    assert [(r.bot_id, r.concurrency) for r in results] == [
        ("bot-random", 1),
        ("bot-random", 3),
        ("bot-heuristic", 1),
        ("bot-heuristic", 3),
    ]
    for result in results:
        assert result.decisions == 2 * len(POSITIONS)
        assert result.fallbacks == 0
        assert result.late == 0
        assert result.deadline == 5.0
        assert 0 < result.summary.maximum < result.deadline


def test_a_decision_that_misses_its_deadline_is_counted_as_a_fallback_and_late() -> (
    None
):
    entry = next(entry for entry in ladder_entries() if entry.id == "bot-td-1ply")
    tuning = BotTuning(deadline=0.001, budget=0.001)

    async def measure() -> RungResult:
        with PolicyPool(workers=1, initializer=warm_champion) as pool:
            await warm_pool(pool, 1)
            return await measure_rung(entry, pool, tuning, repetitions=1, concurrency=1)

    result = asyncio.run(measure())

    assert result.decisions == len(POSITIONS)
    assert result.fallbacks == len(POSITIONS)
    assert result.late == len(POSITIONS)


@pytest.mark.parametrize("workers", [1])
def test_warming_starts_every_worker_with_the_champion_loaded(workers: int) -> None:
    async def warm() -> int:
        with PolicyPool(workers=workers, initializer=warm_champion) as pool:
            await warm_pool(pool, workers)
            return pool.load().workers

    assert asyncio.run(warm()) == workers
