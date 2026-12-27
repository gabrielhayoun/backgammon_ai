"""``TDEvaluator``: the network behind the search's evaluator contract (BG-53).

The evaluator values each position for its side on roll, as the cubeless equity of
the network's clamped outputs, and exposes those outputs as probabilities. The search
takes it unchanged: the fast search on the network gives the reference search's
values, and a search bot on it plays legal games, in-process and in a spawned worker
(spec Q006).
"""

import asyncio
import math
import pickle
import random
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Final, override

import pytest
from ai_test_matches import new_match, run
from ai_test_search import first_best, seeded_decisions
from ai_test_td import (
    SEEDED_PROVENANCE,
    TOLERANCE,
    drawn_positions,
    seeded_network,
    write_seeded_model,
)
from hypothesis import given
from hypothesis import strategies as st

from backgammon_ai.arena import PolicySeat, dice_roller, play_game
from backgammon_ai.decisions import Decision, DecisionRequest, pending_decision
from backgammon_ai.policies import RandomPolicy
from backgammon_ai.policy import policy_decision
from backgammon_ai.pool import PolicyPool
from backgammon_ai.search import (
    Evaluator,
    Expectiminimax,
    FastExpectiminimax,
    Position,
    SearchPolicy,
)
from backgammon_ai.td import (
    EXPERT_INPUTS,
    InvalidNetworkError,
    Model,
    Probabilities,
    TDEvaluator,
    clamp_outputs,
    encode_batch,
    encode_expert_batch,
    load_model,
    random_network,
    save_model,
)
from backgammon_engine import STANDARD, Dice, Side, StartGame

SEEDED: Final = seeded_network()
EVALUATOR: Final = TDEvaluator(SEEDED)
START: Final = Position(STANDARD.start_layout, STANDARD.start_layout)


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """Return a folder that holds the seeded model."""
    return write_seeded_model(tmp_path / "model")


# ------------------------------------------------------------ the contract


def test_it_is_an_evaluator_that_keeps_only_its_network() -> None:
    evaluator: Evaluator = EVALUATOR  # the type checker checks the protocol here

    assert isinstance(evaluator, TDEvaluator)
    assert EVALUATOR.network is SEEDED
    assert not hasattr(EVALUATOR, "__dict__")


@given(positions=st.lists(drawn_positions(), max_size=10))
def test_each_value_is_a_float_equity_from_minus_3_to_plus_3(
    positions: list[Position],
) -> None:
    values = EVALUATOR.evaluate(positions)

    assert len(values) == len(positions)
    assert all(type(value) is float for value in values)
    assert all(-3 <= value <= 3 and math.isfinite(value) for value in values)


def test_no_positions_have_no_values_and_no_probabilities() -> None:
    assert EVALUATOR.evaluate([]) == []
    assert EVALUATOR.probabilities([]) == []


@given(positions=st.lists(drawn_positions(), min_size=1, max_size=10))
def test_the_probabilities_are_the_networks_clamped_outputs(
    positions: list[Position],
) -> None:
    expected = clamp_outputs(SEEDED.forward(encode_batch(positions))).tolist()

    probabilities = EVALUATOR.probabilities(positions)

    assert probabilities == [Probabilities(*row) for row in expected]


@given(positions=st.lists(drawn_positions(), min_size=1, max_size=10))
def test_each_value_is_its_probabilities_equity_to_the_last_bit(
    positions: list[Position],
) -> None:
    values = EVALUATOR.evaluate(positions)

    assert values == [p.equity for p in EVALUATOR.probabilities(positions)]


@given(
    positions=st.lists(drawn_positions(), min_size=1, max_size=40),
    seed=st.integers(min_value=0, max_value=2**16),
)
def test_a_position_has_the_same_value_in_any_batch(
    positions: list[Position], seed: int
) -> None:
    batch = EVALUATOR.evaluate(positions)
    shuffled = list(range(len(positions)))
    random.Random(seed).shuffle(shuffled)  # noqa: S311 - not a secret
    again = EVALUATOR.evaluate([positions[index] for index in shuffled])

    for index, position in enumerate(positions):
        (alone,) = EVALUATOR.evaluate([position])
        assert abs(batch[index] - alone) <= TOLERANCE
    for place, index in enumerate(shuffled):
        assert abs(again[place] - batch[index]) <= TOLERANCE


def test_it_keeps_no_state_between_calls() -> None:
    positions = [START, *(Position(START.on_roll, START.on_roll) for _ in range(3))]

    first = EVALUATOR.evaluate(positions)
    EVALUATOR.evaluate([START] * 300)

    assert EVALUATOR.evaluate(positions) == first


# ------------------------------------------------- loading and pickling


def test_it_reads_the_encoding_its_model_was_trained_on(tmp_path: Path) -> None:
    network = random_network(7, hidden_layers=(6, 3), inputs=EXPERT_INPUTS, scale=0.5)
    save_model(
        Model(network, SEEDED_PROVENANCE, "float64", None, "expert-v1"), tmp_path
    )

    evaluator = TDEvaluator.from_folder(tmp_path)

    assert evaluator.encoding == "expert-v1"
    outputs = clamp_outputs(network.forward(encode_expert_batch([START])))
    assert evaluator.probabilities([START]) == [Probabilities(*outputs[0].tolist())]
    assert TDEvaluator(SEEDED).encoding == "tesauro-196-v1"


def test_an_encoding_that_does_not_fit_the_network_is_refused() -> None:
    with pytest.raises(InvalidNetworkError, match="makes 229 inputs, but the network"):
        TDEvaluator(SEEDED, "expert-v1")
    with pytest.raises(InvalidNetworkError, match="no encoding is named"):
        TDEvaluator(SEEDED, "nope")


def test_it_loads_its_model_once_from_a_folder(folder: Path) -> None:
    expected = TDEvaluator(load_model(folder).network).evaluate([START])

    evaluator = TDEvaluator.from_folder(folder)
    shutil.rmtree(folder)

    assert evaluator.evaluate([START]) == expected


def test_a_pickled_evaluator_values_every_position_as_the_original() -> None:
    positions = [START, Position(START.on_roll, (15, *[0] * 25))]

    copy = pickle.loads(pickle.dumps(EVALUATOR))  # noqa: S301 - bytes this test made

    assert copy.evaluate(positions) == EVALUATOR.evaluate(positions)
    assert copy.probabilities(positions) == EVALUATOR.probabilities(positions)


# --------------------------------------------------------------- the search


def test_the_fast_search_on_the_network_gives_the_reference_values() -> None:
    decisions = seeded_decisions(games=1, seed=53)[::3]
    reference = Expectiminimax(EVALUATOR)
    fast = FastExpectiminimax(EVALUATOR)

    for position, plays in decisions:
        expected = reference.play_values(position, plays, plies=1)
        found = fast.play_values(position, plays, plies=1)

        assert [value is None for value in found] == [v is None for v in expected]
        for value, exact in zip(found, expected, strict=True):
            if value is not None and exact is not None:
                assert value == pytest.approx(exact, abs=TOLERANCE, rel=TOLERANCE)
        best = first_best(expected)
        runners_up = [
            value
            for play_id, value in enumerate(expected)
            if value is not None and play_id != best
        ]
        best_value = expected[best]
        assert best_value is not None
        if all(best_value - value > TOLERANCE for value in runners_up):
            assert first_best(found) == best


class CheckingSeat(PolicySeat):
    """A seat that checks every decision its policy makes against its request."""

    __slots__ = ("decisions",)

    def __init__(self, policy: SearchPolicy) -> None:
        """Keep the policy; no decision yet."""
        super().__init__(policy)
        self.decisions = 0

    @override
    def decide(self, request: DecisionRequest) -> Decision:
        """Decide, and check that the request allows the decision."""
        decision = super().decide(request)
        assert request.allows(decision)
        self.decisions += 1
        return decision


def test_a_search_bot_on_the_network_plays_a_whole_game_against_random(
    folder: Path,
) -> None:
    bot = CheckingSeat(SearchPolicy(TDEvaluator.from_folder(folder), plies=1))
    opponent = PolicySeat(RandomPolicy(random.Random(1)))  # noqa: S311 - not a secret

    won = play_game(bot, opponent, roll=dice_roller(random.Random(53)))  # noqa: S311

    assert won.winner in {Side.WHITE, Side.BLACK}
    assert bot.decisions > 0


GENEROUS: Final = 60.0
"""Seconds: a deadline no healthy decision comes near, even on a cold pool."""


@pytest.fixture(scope="module")
def pool() -> Iterator[PolicyPool]:
    """Return a one-worker pool shared by the module's tests."""
    with PolicyPool(workers=1) as one:
        yield one


def test_a_spawned_worker_decides_as_the_policy_does_in_process(
    pool: PolicyPool,
) -> None:
    policy = SearchPolicy(EVALUATOR, plies=1)
    requests = []
    for dice in (Dice(6, 1), Dice(4, 3), Dice(5, 2)):
        request = pending_decision(run([StartGame(opening=dice)], new_match()))
        assert request is not None
        requests.append(request)

    async def in_the_pool() -> list[Decision]:
        return [
            await pool.decide(policy, request, deadline=GENEROUS)
            for request in requests
        ]

    assert asyncio.run(in_the_pool()) == [
        policy_decision(policy, request) for request in requests
    ]
