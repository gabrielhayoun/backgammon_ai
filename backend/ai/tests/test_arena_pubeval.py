"""The measure against PubEval: tasks cut from the seed, pooled in order."""

import pytest
from ai_test_arena import InlineAgent

from backgammon_ai.arena.errors import UnknownBotError
from backgammon_ai.arena.pubeval import (
    CHUNK_GAMES,
    DEFAULT_GAMES,
    PUBEVAL,
    chunk_seed,
    measure_pubeval,
    play_task,
    tasks_for,
)
from backgammon_ai.arena.pubeval import (
    _play_in_worker as play_in_worker,
)
from backgammon_ai.arena.registry import REGISTRY, AgentBot, PolicyBot, Registry
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.policies import RandomPolicy


def test_the_games_of_each_bot_are_cut_into_tasks_of_whole_pairs() -> None:
    tasks = tasks_for(("random", "heuristic"), 250, seed=1)

    assert [(task.bot, task.chunk, task.series.games) for task in tasks] == [
        ("random", 0, 100),
        ("random", 1, 100),
        ("random", 2, 50),
        ("heuristic", 0, 100),
        ("heuristic", 1, 100),
        ("heuristic", 2, 50),
    ]
    assert all(task.series.duplicate for task in tasks)
    assert len({task.series.seed for task in tasks}) == len(tasks)
    assert CHUNK_GAMES % 2 == 0
    assert DEFAULT_GAMES % 2 == 0


def test_a_tasks_seed_depends_on_the_seed_the_bot_and_the_number_alone() -> None:
    assert chunk_seed(1, "random", 0) == chunk_seed(1, "random", 0)
    others = {
        chunk_seed(2, "random", 0),
        chunk_seed(1, "heuristic", 0),
        chunk_seed(1, "random", 1),
    }
    assert chunk_seed(1, "random", 0) not in others
    assert len(others) == 3
    assert 0 <= chunk_seed(1, "random", 0) < 2**31


def test_adding_a_bot_changes_no_other_bots_tasks() -> None:
    alone = tasks_for(("heuristic",), 200, seed=5)
    together = tasks_for(("random", "heuristic"), 200, seed=5)

    assert [task for task in together if task.bot == "heuristic"] == list(alone)


@pytest.mark.parametrize("games", [0, 2, 5, 101])
def test_the_games_come_in_pairs_four_at_least(games: int) -> None:
    with pytest.raises(InvalidConfigurationError, match="in pairs"):
        tasks_for(("random",), games, seed=1)


def test_pubeval_is_the_measure_and_a_bot_is_measured_once() -> None:
    with pytest.raises(InvalidConfigurationError, match="measured once"):
        tasks_for(("random", PUBEVAL), 4, seed=1)
    with pytest.raises(InvalidConfigurationError, match="measured once"):
        tasks_for(("random", "random"), 4, seed=1)


def test_a_task_plays_the_same_games_every_time() -> None:
    task = tasks_for(("heuristic",), 6, seed=1)[0]

    first = play_task(task, REGISTRY)

    assert len(first) == 6
    assert play_task(task, REGISTRY) == first


def test_a_worker_plays_a_task_with_the_built_in_bots() -> None:
    (task, *_) = tasks_for(("random",), 4, seed=1)

    assert play_in_worker(task) == play_task(task, REGISTRY)


def test_the_measure_reads_points_per_game_with_an_interval_over_the_pairs() -> None:
    results = measure_pubeval(("random", "heuristic"), 8, seed=1)

    assert list(results) == ["random", "heuristic"]
    for result in results.values():
        assert (result.games, result.seed) == (8, 1)
        assert 0 <= result.wins <= 8
        assert result.interval.low <= result.points_per_game <= result.interval.high
        assert result.points_per_game == round(result.points_per_game, 3)
    assert results["random"].points_per_game < results["heuristic"].points_per_game


def test_the_measure_is_the_same_whatever_the_number_of_workers() -> None:
    bots = ("random", "heuristic")

    one = measure_pubeval(bots, 8, seed=2, workers=1)
    two = measure_pubeval(bots, 8, seed=2, workers=2)

    assert one == two


def test_the_games_of_a_bot_are_pooled_over_its_tasks_in_order() -> None:
    games = CHUNK_GAMES + 4

    result = measure_pubeval(("random",), games, seed=3)["random"]

    assert result.games == games
    tasks = tasks_for(("random",), games, seed=3)
    assert len(tasks) == 2
    won = sum(
        record.first_won for task in tasks for record in play_task(task, REGISTRY)
    )
    assert result.wins == won


def test_workers_know_the_built_in_bots_only() -> None:
    registry = Registry(
        (
            PolicyBot(name="random", summary="Random.", build=RandomPolicy),
            PolicyBot(name="dull", summary="Random too.", build=RandomPolicy),
            PolicyBot(name="pubeval", summary="Random as well.", build=RandomPolicy),
        )
    )

    with pytest.raises(InvalidConfigurationError, match="built-in bots only"):
        measure_pubeval(("random", "dull"), 4, seed=1, registry=registry, workers=2)
    one = measure_pubeval(("random", "dull"), 4, seed=1, registry=registry, workers=1)
    assert one["random"].games == one["dull"].games == 4


def test_an_unknown_bot_and_an_agent_are_refused() -> None:
    with pytest.raises(UnknownBotError, match="ghost"):
        measure_pubeval(("ghost",), 4, seed=1)
    agent = AgentBot(
        name="oracle",
        summary="An agent.",
        build=lambda source: InlineAgent(RandomPolicy(source)),
    )
    with pytest.raises(InvalidConfigurationError, match="cannot repeat"):
        measure_pubeval(("oracle",), 4, seed=1, registry=REGISTRY.with_bot(agent))


def test_no_worker_is_not_a_number_of_workers() -> None:
    with pytest.raises(InvalidConfigurationError, match="at least one worker"):
        measure_pubeval(("random",), 4, seed=1, workers=0)
