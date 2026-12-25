"""The fast search (BG-48): its table, its batches, its budget, and the bot on it.

The fast search must give the reference search's values; the properties check that
on drawn positions (``test_fast_search_properties``). The tests here check what only
the fast search does: the bounded transposition table and its eviction, one evaluator
call per chance node, no position evaluated twice in a decision, iterative deepening
within a time budget read from an injected clock, and the search bot's budget, in
the process pool too. Positions are written from White's side, each side's checkers
in its own numbering (``ai_test_matches.board``).
"""

import asyncio
import io
import math
import pickle
import random
import re
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Final, override

import pytest
from ai_test_matches import MONEY, board, game_on, hand_built
from ai_test_search import (
    TickingClock,
    first_best,
    position_of,
    seeded_decisions,
)

from backgammon_ai.arena import REGISTRY, PolicyBot, main
from backgammon_ai.decisions import DecisionRequest, pending_decision
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.evaluators import HeuristicEvaluator
from backgammon_ai.policies import RandomPolicy
from backgammon_ai.policy_agent import PolicyAgent
from backgammon_ai.pool import PolicyPool
from backgammon_ai.search import (
    DEFAULT_TABLE_SIZE,
    MAX_PLIES,
    Deepening,
    Evaluator,
    Expectiminimax,
    FastExpectiminimax,
    Position,
    SearchPolicy,
    TranspositionTable,
    points_won,
    table_key,
)
from backgammon_engine import (
    Board,
    Dice,
    Phase,
    Side,
    Variant,
    VariantName,
    counts_from,
    legal_plays,
    starting_board,
)

WHITE: Final = Side.WHITE
START: Final = position_of(starting_board(), WHITE)
OPENING_31: Final = legal_plays(starting_board(), WHITE, Dice(3, 1))
"""The opening 3-1: 16 plays, none of which ends the game."""


class CountingEvaluator(Evaluator):
    """The heuristic evaluator, recording every batch it is given, in order.

    It refuses a finished game, which the search must score itself.
    """

    __slots__ = ("batches", "inner")

    def __init__(self) -> None:
        """Start with no batch."""
        self.inner = HeuristicEvaluator()
        self.batches: list[list[Position]] = []

    @override
    def evaluate(self, positions: Sequence[Position]) -> list[float]:
        """Record the batch, check that no game in it is over, and value it."""
        assert not any(points_won(position) for position in positions)
        self.batches.append(list(positions))
        return self.inner.evaluate(positions)


# ------------------------------------------------------------------ the table


def key(number: int) -> bytes:
    """Return a distinct key for each number, as the table stores them."""
    return number.to_bytes(4)


def test_a_table_never_holds_more_than_its_capacity() -> None:
    table = TranspositionTable(8)

    for number in range(1000):
        table.put(key(number), float(number))
        assert len(table) <= 8


def test_the_oldest_generation_is_evicted_first() -> None:
    table = TranspositionTable(4)  # two generations of two entries

    for number in range(5):
        table.put(key(number), float(number))

    assert [table.get(key(number)) for number in range(5)] == [
        None,
        None,
        2.0,
        3.0,
        4.0,
    ]


def test_an_entry_found_in_the_old_generation_is_kept() -> None:
    table = TranspositionTable(4)
    for number in range(3):  # 0 and 1 are now the old generation
        table.put(key(number), float(number))

    assert table.get(key(0)) == 0.0  # found, so copied into the new generation
    table.put(key(3), 3.0)  # the generations turn over: 1 is evicted, 0 is not

    assert table.get(key(0)) == 0.0
    assert table.get(key(1)) is None


def test_it_counts_its_lookups_and_hits() -> None:
    table = TranspositionTable()
    table.put(key(1), -0.5)

    found = [table.get(key(1)), table.get(key(2)), table.get(key(1))]

    assert found == [-0.5, None, -0.5]
    assert (table.lookups, table.hits) == (3, 2)
    assert table.hit_rate == pytest.approx(2 / 3)
    assert TranspositionTable().hit_rate == 0.0
    assert TranspositionTable().capacity == DEFAULT_TABLE_SIZE


@pytest.mark.parametrize("capacity", [0, 1, -4, 2.5, True])
def test_a_table_needs_room_for_two_generations(capacity: int) -> None:
    with pytest.raises(InvalidConfigurationError, match="capacity"):
        TranspositionTable(capacity)


def test_a_key_tells_the_plies_and_the_side_on_roll_apart() -> None:
    after = Position(on_roll=START.on_roll, opponent=counts_from({0: 15}))
    swapped = Position(on_roll=after.opponent, opponent=after.on_roll)

    keys = {table_key(after, 0), table_key(after, 1), table_key(swapped, 0)}

    assert len(keys) == 3
    assert table_key(after, 0) == table_key(Position(*after), 0)


# ------------------------------------------------------------ the fast search


def test_a_1_ply_decision_makes_one_call_for_the_root_and_one_per_searched_play() -> (
    None
):
    evaluator = CountingEvaluator()
    search = FastExpectiminimax(evaluator)

    search.play_values(START, OPENING_31, plies=1)

    sizes = [len(batch) for batch in evaluator.batches]
    assert len(sizes) == 1 + 8  # the root, then one chance node per kept play
    assert sizes[0] == len(OPENING_31)
    assert min(sizes[1:]) > 100  # every roll's replies at once, not one roll's


def test_no_position_is_evaluated_twice_in_a_decision() -> None:
    evaluator = CountingEvaluator()
    reference = CountingEvaluator()

    found = FastExpectiminimax(evaluator, top_k=2).play_values(
        START, OPENING_31, plies=2
    )
    expected = Expectiminimax(reference, top_k=2).play_values(
        START, OPENING_31, plies=2
    )

    evaluated = Counter(position for batch in evaluator.batches for position in batch)
    asked = sum(len(batch) for batch in reference.batches)
    assert found == expected
    assert max(evaluated.values()) == 1
    assert sum(evaluated.values()) < asked * 0.9  # the table and the batches dedupe


def test_a_table_given_to_the_search_is_filled_and_read() -> None:
    table = TranspositionTable()
    search = FastExpectiminimax(HeuristicEvaluator(), top_k=2)

    first = search.play_values(START, OPENING_31, plies=2, table=table)
    lookups, hits = table.lookups, table.hits
    again = search.play_values(START, OPENING_31, plies=2, table=table)

    assert first == again
    assert len(table) > 0
    assert table.hits - hits == table.lookups - lookups  # all found the second time


RACING: Final = board({0: 13, 1: 1, 2: 1}, {0: 14, 6: 1})
"""White bears off its last two checkers with most rolls; Black needs one more roll."""


@pytest.mark.parametrize("plies", [0, 1, 2])
def test_finished_plays_score_exactly_and_never_reach_the_evaluator(plies: int) -> None:
    position = position_of(RACING, WHITE)
    plays = legal_plays(RACING, WHITE, Dice(2, 1))
    search = FastExpectiminimax(CountingEvaluator())

    values = search.play_values(position, plays, plies=plies)

    assert values == Expectiminimax(HeuristicEvaluator()).play_values(
        position, plays, plies=plies
    )
    assert 1.0 in values  # bearing both checkers off wins a single game


def test_a_finished_game_is_worth_minus_the_points_lost_at_any_depth() -> None:
    lost = Position(
        on_roll=position_of(RACING, WHITE).on_roll, opponent=counts_from({0: 15})
    )

    for plies in (0, 1, 2):
        assert (
            FastExpectiminimax(CountingEvaluator()).position_value(lost, plies=plies)
            == -1.0
        )


def test_on_seeded_game_positions_the_fast_search_is_the_reference() -> None:
    decisions = seeded_decisions(games=1, seed=48)
    evaluator = HeuristicEvaluator()
    fast = FastExpectiminimax(evaluator)
    reference = Expectiminimax(evaluator)

    for position, plays in decisions:
        found = fast.play_values(position, plays, plies=1)
        assert found == reference.play_values(position, plays, plies=1)
    for position, plays in decisions[::20]:
        found = FastExpectiminimax(evaluator, top_k=2).play_values(
            position, plays, plies=2
        )
        expected = Expectiminimax(evaluator, top_k=2).play_values(
            position, plays, plies=2
        )
        assert found == expected
        assert first_best(found) == first_best(expected)
    assert len(decisions) > 30


def test_position_values_at_0_plies_are_the_evaluators() -> None:
    evaluator = HeuristicEvaluator()

    value = FastExpectiminimax(evaluator).position_value(START, plies=0)

    assert value == evaluator.evaluate([START])[0]


HUGE: Final = Variant(
    name=VariantName("huge"),
    start_layout=counts_from({6: 256}),
    checkers_per_side=256,
)


def test_the_fast_search_refuses_a_filter_below_one() -> None:
    with pytest.raises(InvalidConfigurationError, match="top_k"):
        FastExpectiminimax(HeuristicEvaluator(), top_k=0)


def test_the_fast_search_refuses_a_variant_its_keys_cannot_hold() -> None:
    with pytest.raises(InvalidConfigurationError, match="256 checkers"):
        FastExpectiminimax(HeuristicEvaluator(), variant=HUGE)


@pytest.mark.parametrize("plies", [-1, MAX_PLIES + 1, True, 1.0])
def test_it_refuses_a_depth_it_cannot_reach(plies: int) -> None:
    search = FastExpectiminimax(HeuristicEvaluator())

    with pytest.raises(InvalidConfigurationError, match="plies"):
        search.play_values(START, OPENING_31, plies=plies)
    with pytest.raises(InvalidConfigurationError, match="plies"):
        search.position_value(START, plies=plies)
    with pytest.raises(InvalidConfigurationError, match="plies"):
        search.deepen(START, OPENING_31, plies=plies, budget=1.0)


@pytest.mark.parametrize("budget", [0, -1.0, math.nan, math.inf, True, "1"])
def test_it_refuses_a_budget_that_is_not_a_positive_number_of_seconds(
    budget: float,
) -> None:
    search = FastExpectiminimax(HeuristicEvaluator())

    with pytest.raises(InvalidConfigurationError, match="budget"):
        search.deepen(START, OPENING_31, plies=1, budget=budget)
    with pytest.raises(InvalidConfigurationError, match="budget"):
        SearchPolicy(HeuristicEvaluator(), budget=budget)


# ---------------------------------------------------------------- the budget


def deepen(plies: int, budget: float) -> tuple[Deepening, TickingClock]:
    """Deepen on the opening 3-1 with a clock that ticks a second a reading."""
    clock = TickingClock()
    search = FastExpectiminimax(HeuristicEvaluator(), clock=clock)
    return search.deepen(START, OPENING_31, plies=plies, budget=budget), clock


def reference_values(plies: int) -> tuple[float | None, ...]:
    """Return the reference's values of the opening 3-1, ``plies`` deep."""
    return Expectiminimax(HeuristicEvaluator()).play_values(
        START, OPENING_31, plies=plies
    )


def test_with_time_to_spare_it_searches_as_deep_as_asked() -> None:
    found, _ = deepen(plies=1, budget=1000.0)

    assert found == Deepening(plies=1, values=reference_values(1))


def test_when_the_budget_runs_out_it_answers_with_the_deepest_completed_search() -> (
    None
):
    # The start reads the clock once, and the 1-ply search once at each of its 8
    # chance nodes: a budget of 8 seconds lets it finish, and the 2-ply search stops
    # at its first chance node.
    found, clock = deepen(plies=2, budget=8.0)

    assert found == Deepening(plies=1, values=reference_values(1))
    assert clock.readings == 1 + 8 + 1


def test_when_even_1_ply_runs_out_it_answers_with_0_plies() -> None:
    found, _ = deepen(plies=2, budget=0.5)

    assert found == Deepening(plies=0, values=reference_values(0))


def test_0_plies_never_waits_for_the_clock() -> None:
    found, clock = deepen(plies=0, budget=0.5)

    assert found == Deepening(plies=0, values=reference_values(0))
    assert clock.readings == 1


# ------------------------------------------------------------- the search bot


def to_play(position: Board, dice: Dice) -> DecisionRequest:
    """Return White's request to play ``dice`` in a money game on ``position``."""
    request = pending_decision(
        hand_built(Phase.AWAITING_PLAY, game_on(position, dice=dice), settings=MONEY)
    )
    assert request is not None
    return request


OPENING_REQUEST: Final = to_play(starting_board(), Dice(3, 1))


def test_without_a_budget_the_bot_searches_its_fixed_depth_on_the_real_clock() -> None:
    policy = SearchPolicy(HeuristicEvaluator(), plies=1)
    expected = first_best(reference_values(1))

    assert (policy.budget, policy.clock) == (None, time.perf_counter)
    assert policy.choose_play(OPENING_REQUEST) == expected


def test_with_a_budget_the_bot_plays_the_deepest_completed_search() -> None:
    policy = SearchPolicy(
        HeuristicEvaluator(), plies=2, budget=8.0, clock=TickingClock()
    )

    assert policy.choose_play(OPENING_REQUEST) == first_best(reference_values(1))


def test_a_bot_with_a_budget_pickles_with_its_settings() -> None:
    policy = SearchPolicy(HeuristicEvaluator(), plies=2, top_k=4, budget=30.0)

    copy = pickle.loads(pickle.dumps(policy))  # noqa: S301 - bytes this test made

    assert (copy.plies, copy.top_k, copy.budget, copy.clock) == (
        2,
        4,
        30.0,
        time.perf_counter,
    )
    assert not hasattr(policy, "__dict__")


HEAVY: Final = board(
    {4: 2, 5: 2, 6: 2, 7: 3, 8: 2, 11: 1, 13: 2, 22: 1},
    {2: 2, 6: 4, 8: 3, 13: 5, 22: 1},
)
"""A middle game where 5-2 gives White 40 plays: a 2-ply search with the top-8 filter
took 21 s before BG-48 and takes seconds after it (spec BG-48, N002)."""

DEADLINE: Final = 2.0
"""Seconds: the agent's deadline in the test, far below the heavy position's 2-ply
time and far above the budget."""

LOGGER: Final = "backgammon_ai.policy_agent"


@pytest.fixture(scope="module")
def pool() -> Iterator[PolicyPool]:
    """Return a one-worker pool shared by the module's tests, its worker started.

    A worker's start-up counts against a decision's deadline, and on a busy machine
    it alone can outlast the deadline the budget test measures, so the fixture makes
    one untimed decision first.
    """
    with PolicyPool(workers=1) as one:
        warm_up = RandomPolicy(random.Random(0))  # noqa: S311 - not a secret
        asyncio.run(one.decide(warm_up, to_play(HEAVY, Dice(5, 2)), deadline=60.0))
        yield one


def test_a_budget_meets_the_agents_deadline_without_the_fallback(
    pool: PolicyPool, caplog: pytest.LogCaptureFixture
) -> None:
    request = to_play(HEAVY, Dice(5, 2))
    policy = SearchPolicy(HeuristicEvaluator(), plies=2, budget=0.25)
    fallback = RandomPolicy(random.Random(48))  # noqa: S311 - not a secret
    agent = PolicyAgent(policy, pool=pool, fallback=fallback, deadline=DEADLINE)
    choices = {
        first_best(
            Expectiminimax(HeuristicEvaluator()).play_values(
                position_of(HEAVY, WHITE), request.plays, plies=plies
            )
        )
        for plies in (0, 1)
    }

    with caplog.at_level("WARNING", logger=LOGGER):
        decision = asyncio.run(agent.decide(request))

    # The 2-ply search takes seconds here, so the budget stops it: the bot answers
    # with its 1-ply search, or its 0-ply one on a very busy machine.
    assert not [record for record in caplog.records if record.name == LOGGER]
    assert decision.play_id in choices


# ------------------------------------------------------------- the arena


def test_the_2_ply_bot_is_registered_with_a_top_4_filter_and_no_budget() -> None:
    bot = REGISTRY.get("heuristic-2ply")
    assert isinstance(bot, PolicyBot)
    policy = bot.build(random.Random(0))  # noqa: S311 - not a secret

    assert isinstance(policy, SearchPolicy)
    assert isinstance(policy.evaluator, HeuristicEvaluator)
    assert (policy.plies, policy.top_k, policy.budget) == (2, 4, None)
    assert REGISTRY.names.index("heuristic-2ply") == (
        REGISTRY.names.index("heuristic-1ply") + 1
    )


def test_the_help_lists_the_2_ply_bot() -> None:
    stdout = io.StringIO()

    status = main(["--help"], stdin=io.StringIO(), stdout=stdout, stderr=io.StringIO())

    assert status == 0
    assert re.search(
        r"^  heuristic-2ply +Looks two rolls ahead", stdout.getvalue(), re.M
    )


# ----------------------------------------------------------- the benchmark


BENCHMARK: Final = Path(__file__).parents[1] / "benchmarks" / "search_benchmark.py"


def test_a_short_benchmark_run_checks_the_searches_and_prints_its_tables() -> None:
    finished = subprocess.run(  # noqa: S603 - this interpreter, a file of the repo
        [sys.executable, str(BENCHMARK), "--games", "1", "--every", "0"],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )

    assert finished.returncode == 0, finished.stderr
    assert "reference" in finished.stdout
    assert "fast" in finished.stdout
    assert "hit rate" in finished.stdout
    assert "positions/s" in finished.stdout
    for evaluator, batch in (("heuristic", 300), ("td", 1), ("td", 300)):
        assert re.search(rf"^{evaluator} +{batch} ", finished.stdout, re.M)


def test_the_benchmark_times_the_champions_search_beside_the_heuristics() -> None:
    finished = subprocess.run(  # noqa: S603 - this interpreter, a file of the repo
        [sys.executable, str(BENCHMARK), "--games", "1", "--every", "1000"],
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )

    assert finished.returncode == 0, finished.stderr
    assert "committed champion" in finished.stdout
    for evaluator, search, plies, top_k in (
        ("heuristic", "fast", 0, 8),
        ("heuristic", "reference", 1, 8),
        ("heuristic", "fast", 1, 8),
        ("heuristic", "fast", 2, 4),
        ("td", "fast", 0, 8),
        ("td", "reference", 1, 8),
        ("td", "fast", 1, 8),
        ("td", "fast", 2, 8),
        ("td", "fast", 2, 4),
        ("td-single", "fast", 1, 8),
        ("td-single", "fast", 2, 4),
    ):
        row = rf"^{evaluator} +{search} +{plies} +{top_k} "
        assert re.search(row, finished.stdout, re.M), row
    assert re.search(
        r"^Batching gain of the champion's search: \d+\.\d+ times at 1 ply, "
        r"\d+\.\d+ times at 2 plies",
        finished.stdout,
        re.M,
    )
