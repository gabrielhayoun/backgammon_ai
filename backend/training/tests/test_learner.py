"""TD(lambda) with eligibility traces: a worked example and an independent one."""

import math

import numpy as np
import pytest
import training_test_support as support
from hypothesis import given, settings
from hypothesis import strategies as st

from backgammon_ai.td import EXPERT_INPUTS, INPUTS, OUTPUTS
from backgammon_training.learner import TDLearner, Traces
from backgammon_training.selfplay import Trajectory
from backgammon_training.weights import Weights

ALL_EQUAL = 0.5
"""What a network of zero weights says of everything: every output is a coin toss."""


def zero_weights(hidden_units: int = 2) -> Weights:
    return Weights(
        np.zeros((INPUTS, hidden_units)),
        np.zeros(hidden_units),
        np.zeros((hidden_units, OUTPUTS)),
        np.zeros(OUTPUTS),
    )


def test_a_worked_three_move_game_of_zero_weights() -> None:
    """Three moves, lambda 0.7, rate 0.1, a gammon for the side that moves last.

    With zero weights every output is 0.5 and every slope 0.25, and the hidden units
    give 0.5; the hidden weights get no gradient, since the output weights are zero.

    - Moves 0 and 1: the target is the flip of 0.5 everywhere, 0.5: no TD error.
    - Move 2: the mover, the side that opened the game, wins a gammon, so the target is
      [1, 1, 0, 0, 0] and the error [0.5, 0.5, -0.5, -0.5, -0.5].
    - The bias trace, in the opener's point of view, with A the flip's linear part
      (win negated, gammons swapped): 0.25 I, then 0.7 * 0.25 I + 0.25 A, then
      0.7 * (0.7 * 0.25 I + 0.25 A) + 0.25 I = 0.3725 I + 0.175 A.
    - Its sum with the error: 0.3725 * delta + 0.175 * A delta, with A delta =
      [-0.5, -0.5, -0.5, 0.5, -0.5]: [0.09875, 0.09875, -0.27375, -0.09875, -0.27375].
    - Times the rate: the output biases' change. The output weights' is half of it, for
      each hidden unit (the hidden activation is 0.5).
    """
    weights = zero_weights()
    learner = TDLearner(weights, trace_decay=0.7)
    game = Trajectory(np.full((3, INPUTS), 0.25), points=2)

    learner.learn_game(game, rate=0.1)

    change = np.array([0.009875, 0.009875, -0.027375, -0.009875, -0.027375])
    np.testing.assert_allclose(weights.output_biases, change, rtol=1e-12)
    np.testing.assert_allclose(
        weights.output_weights, np.tile(change / 2, (2, 1)), rtol=1e-12
    )
    assert not weights.hidden_weights.any()
    assert not weights.hidden_biases.any()


def test_a_game_of_one_move_moves_the_winner_toward_its_result() -> None:
    weights = zero_weights(1)
    learner = TDLearner(weights, trace_decay=0.7)

    learner.learn_game(Trajectory(np.zeros((1, INPUTS)), points=3), rate=1.0)

    # delta = [0.5, 0.5, 0.5, -0.5, -0.5] and the trace is 0.25 I (no earlier move).
    np.testing.assert_allclose(
        weights.output_biases, [0.125, 0.125, 0.125, -0.125, -0.125], rtol=1e-12
    )


def test_the_second_mover_learns_in_its_own_point_of_view() -> None:
    """Two moves: the second mover wins a single game.

    Move 0 has no error: the flip of 0.5 is 0.5. Move 1, the second side's, has the
    error [0.5, -0.5, -0.5, -0.5, -0.5] toward [1, 0, 0, 0, 0], and the slope 0.25 of
    its own gradient: the same update as for a first mover, whichever side opened.
    """
    weights = zero_weights(1)
    learner = TDLearner(weights, trace_decay=0.0)

    learner.learn_game(Trajectory(np.zeros((2, INPUTS)), points=1), rate=1.0)

    np.testing.assert_allclose(
        weights.output_biases, [0.125, -0.125, -0.125, -0.125, -0.125], rtol=1e-12
    )


def test_each_game_starts_with_zero_traces() -> None:
    learner = TDLearner(zero_weights(), trace_decay=0.7)
    learner.learn_game(Trajectory(np.zeros((3, INPUTS)), points=1), rate=0.0)
    assert learner.traces.output_biases.any()

    learner.learn_game(Trajectory(np.zeros((1, INPUTS)), points=1), rate=0.0)

    # The last game had one move: its trace is that move's gradient alone.
    np.testing.assert_allclose(learner.traces.output_biases, np.eye(OUTPUTS) * 0.25)


def test_a_rate_of_zero_changes_nothing() -> None:
    weights = Weights.random(1, hidden_units=3, scale=0.5)
    before = weights.copy()
    learner = TDLearner(weights, trace_decay=0.7)

    learner.learn_game(Trajectory(np.full((4, INPUTS), 0.5), points=1), rate=0.0)

    for name in ("hidden_weights", "hidden_biases", "output_weights", "output_biases"):
        np.testing.assert_array_equal(getattr(weights, name), getattr(before, name))


def test_traces_reset_to_zero() -> None:
    traces = Traces(hidden_units=2)
    traces.hidden_weights += 1.0
    traces.hidden_biases += 1.0
    traces.output_weights += 1.0
    traces.output_biases += 1.0

    traces.reset()

    for array in (
        traces.hidden_weights,
        traces.hidden_biases,
        traces.output_weights,
        traces.output_biases,
    ):
        assert not array.any()


@pytest.mark.parametrize("moves", [1, 2, 3, 6])
@pytest.mark.parametrize("points", [1, 2, 3])
@pytest.mark.parametrize("trace_decay", [0.0, 0.7, 1.0])
def test_learning_matches_the_reference(
    moves: int, points: int, trace_decay: float
) -> None:
    generator = np.random.default_rng(moves * 10 + points)
    weights = Weights.random(moves, hidden_units=2, scale=0.8)
    inputs = generator.uniform(0.0, 1.5, (moves, INPUTS))
    expected = support.reference_learn_game(
        weights, inputs, points, trace_decay=trace_decay, rate=0.3
    )

    TDLearner(weights, trace_decay=trace_decay).learn_game(
        Trajectory(inputs, points), rate=0.3
    )

    np.testing.assert_allclose(
        support.flatten(weights), support.flatten(expected), rtol=1e-6, atol=1e-8
    )


@settings(max_examples=15, deadline=None)
@given(
    seed=st.integers(0, 2**32 - 1),
    moves=st.integers(1, 7),
    points=st.integers(1, 3),
    trace_decay=st.floats(0.0, 1.0),
    rate=st.floats(0.001, 0.5),
)
def test_learning_matches_the_reference_property(
    seed: int, moves: int, points: int, trace_decay: float, rate: float
) -> None:
    generator = np.random.default_rng(seed)
    weights = Weights.random(seed, hidden_units=2, scale=1.0)
    inputs = generator.uniform(0.0, 2.0, (moves, INPUTS))
    expected = support.reference_learn_game(
        weights, inputs, points, trace_decay=trace_decay, rate=rate
    )

    TDLearner(weights, trace_decay=trace_decay).learn_game(
        Trajectory(inputs, points), rate=rate
    )

    np.testing.assert_allclose(
        support.flatten(weights), support.flatten(expected), rtol=1e-6, atol=1e-8
    )


def test_a_won_game_raises_the_values_of_its_winning_positions() -> None:
    """The ticket's smoke test in miniature: weights change, and the values move toward
    the result, for the winner's positions and, flipped, the loser's."""
    weights = Weights.random(5, hidden_units=4, scale=0.1)
    inputs = np.zeros((5, INPUTS))
    for move in range(5):  # five positions that share no input
        inputs[move, 10 * move : 10 * move + 10] = 1.0
    before = weights.forward(inputs)[1]
    learner = TDLearner(weights, trace_decay=0.7)

    for _ in range(300):
        learner.learn_game(Trajectory(inputs, points=1), rate=0.2)

    after = weights.forward(inputs)[1]
    # Moves 0, 2 and 4 are the side's that won: its win chance rises; the other's falls.
    assert all(after[move, 0] > before[move, 0] for move in (0, 2, 4))
    assert all(after[move, 0] < before[move, 0] for move in (1, 3))
    assert after[4, 0] > 0.9  # the last mover has won a single game, for certain
    assert after[3, 0] < 0.2  # the side that just lost has little left


# ------------------------------------------------------- two hidden layers (BG-87)


def zero_deep_weights(first: int = 2, second: int = 3, inputs: int = INPUTS) -> Weights:
    return Weights(
        np.zeros((inputs, first)),
        np.zeros(first),
        np.zeros((second, OUTPUTS)),
        np.zeros(OUTPUTS),
        np.zeros((first, second)),
        np.zeros(second),
    )


def test_the_worked_three_move_game_with_two_hidden_layers() -> None:
    """The same three moves and numbers as the worked game of one layer.

    With zero weights every unit gives 0.5, and the output weights are zero, so no
    signal reaches the two hidden layers: only the output layer learns, by the same
    changes as before (the last hidden layer's activation is 0.5 too).
    """
    weights = zero_deep_weights()
    learner = TDLearner(weights, trace_decay=0.7)

    learner.learn_game(Trajectory(np.full((3, INPUTS), 0.25), points=2), rate=0.1)

    change = np.array([0.009875, 0.009875, -0.027375, -0.009875, -0.027375])
    np.testing.assert_allclose(weights.output_biases, change, rtol=1e-12)
    np.testing.assert_allclose(
        weights.output_weights, np.tile(change / 2, (3, 1)), rtol=1e-12
    )
    for untouched in (
        weights.hidden_weights,
        weights.hidden_biases,
        weights.second_weights,
        weights.second_biases,
    ):
        assert untouched is not None
        assert not untouched.any()


def test_a_second_layer_learns_once_the_output_weights_are_not_zero() -> None:
    """One move, a single game won, lambda 0, rate 1: the second layer's bias, by hand.

    The hidden units give 0.5 and every output weight is 0.4, so each output is
    o = logistic(0.2) and its slope o (1 - o); the target is [1, 0, 0, 0, 0]. The signal
    to the second layer's unit is the sum over the outputs of delta_k * slope * 0.4 *
    0.25 (the unit's own slope), the bias moves by it, and the first layer, whose
    weights from the second are zero, gets none.
    """
    weights = zero_deep_weights(1, 1)
    weights.output_weights[:] = 0.4
    learner = TDLearner(weights, trace_decay=0.0)
    output = 1 / (1 + math.exp(-0.2))
    slope = output * (1 - output)
    total_error = (1 - output) - 4 * output

    learner.learn_game(Trajectory(np.zeros((1, INPUTS)), points=1), rate=1.0)

    assert weights.second_biases is not None
    assert weights.second_biases[0] == pytest.approx(
        slope * 0.4 * 0.25 * total_error, rel=1e-12
    )
    assert weights.hidden_biases[0] == pytest.approx(0.0, abs=1e-18)  # W2 is zero


def test_traces_of_two_layers_reset_to_zero() -> None:
    traces = Traces(hidden_units=2, second_units=3)
    for array in (
        traces.hidden_weights,
        traces.hidden_biases,
        traces.second_weights,
        traces.second_biases,
        traces.output_weights,
        traces.output_biases,
    ):
        assert array is not None
        array.fill(1.0)

    traces.reset()

    assert traces.second_weights is not None
    assert traces.second_weights.shape == (OUTPUTS, 2, 3)
    assert traces.output_weights.shape == (OUTPUTS, 3, OUTPUTS)
    for array in (
        traces.hidden_weights,
        traces.second_weights,
        traces.second_biases,
        traces.output_weights,
    ):
        assert array is not None
        assert not array.any()


@pytest.mark.parametrize("layers", [(2, 2), (3, 2), (1, 4)], ids=str)
@pytest.mark.parametrize("moves", [1, 2, 3, 6])
@pytest.mark.parametrize("points", [1, 3])
@pytest.mark.parametrize("trace_decay", [0.0, 0.7, 1.0])
def test_learning_two_layers_matches_the_reference(
    layers: tuple[int, int], moves: int, points: int, trace_decay: float
) -> None:
    generator = np.random.default_rng(moves * 10 + points)
    weights = Weights.random(moves, hidden_layers=layers, scale=0.8)
    inputs = generator.uniform(0.0, 1.5, (moves, INPUTS))
    expected = support.reference_learn_game(
        weights, inputs, points, trace_decay=trace_decay, rate=0.3
    )

    TDLearner(weights, trace_decay=trace_decay).learn_game(
        Trajectory(inputs, points), rate=0.3
    )

    np.testing.assert_allclose(
        support.flatten(weights), support.flatten(expected), rtol=1e-6, atol=1e-8
    )


@pytest.mark.parametrize("layers", [(3,), (3, 2)], ids=str)
def test_learning_on_the_expert_inputs_matches_the_reference(
    layers: tuple[int, ...],
) -> None:
    generator = np.random.default_rng(5)
    weights = Weights.random(5, hidden_layers=layers, inputs=EXPERT_INPUTS, scale=0.6)
    inputs = generator.uniform(0.0, 1.5, (4, EXPERT_INPUTS))
    expected = support.reference_learn_game(
        weights, inputs, 2, trace_decay=0.7, rate=0.2
    )

    TDLearner(weights, trace_decay=0.7).learn_game(Trajectory(inputs, 2), rate=0.2)

    np.testing.assert_allclose(
        support.flatten(weights), support.flatten(expected), rtol=1e-6, atol=1e-8
    )
    assert weights.inputs == EXPERT_INPUTS


@settings(max_examples=12, deadline=None)
@given(
    seed=st.integers(0, 2**32 - 1),
    layers=st.tuples(st.integers(1, 3), st.integers(1, 3)),
    moves=st.integers(1, 6),
    points=st.integers(1, 3),
    trace_decay=st.floats(0.0, 1.0),
    rate=st.floats(0.001, 0.5),
)
def test_learning_two_layers_matches_the_reference_property(  # noqa: PLR0913, PLR0917
    seed: int,
    layers: tuple[int, int],
    moves: int,
    points: int,
    trace_decay: float,
    rate: float,
) -> None:
    generator = np.random.default_rng(seed)
    weights = Weights.random(seed, hidden_layers=layers, scale=1.0)
    inputs = generator.uniform(0.0, 2.0, (moves, INPUTS))
    expected = support.reference_learn_game(
        weights, inputs, points, trace_decay=trace_decay, rate=rate
    )

    TDLearner(weights, trace_decay=trace_decay).learn_game(
        Trajectory(inputs, points), rate=rate
    )

    np.testing.assert_allclose(
        support.flatten(weights), support.flatten(expected), rtol=1e-6, atol=1e-8
    )


def test_two_layers_learn_who_won_the_game() -> None:
    """Five positions that share no input: after many games the side that won, on
    moves 0, 2 and 4, is valued above the side that lost, on moves 1 and 3."""
    weights = Weights.random(5, hidden_layers=(6, 4), scale=1.0)
    inputs = np.zeros((5, INPUTS))
    for move in range(5):
        inputs[move, 10 * move : 10 * move + 10] = 1.0
    before = weights.forward(inputs)[1][:, 0].copy()
    learner = TDLearner(weights, trace_decay=0.7)

    for _ in range(400):
        learner.learn_game(Trajectory(inputs, points=1), rate=0.2)

    after = weights.forward(inputs)[1][:, 0]
    assert after[[0, 2, 4]].min() > after[[1, 3]].max()
    assert all(after[move] < before[move] for move in (1, 3))
