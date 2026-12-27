"""The finite-difference test of the backward pass (spec BG-54, Q001, S002).

The learner's traces, after one position, hold the analytic gradient of each of the five
outputs with respect to every parameter. Central differences on float64 copies of the
weights must agree with it, for random weights and random inputs, within ``rtol`` 1e-6
and ``atol`` 1e-8 (ATOL and RTOL of the test helpers); the step is 1e-6, and the largest
disagreement measured is a few 1e-11.

The same test covers networks of two hidden layers (BG-87, Q004) and the expert
encoding's 229 inputs: finite differences on every parameter, W1, b1, W2, b2, W3 and b3.
"""

import numpy as np
import pytest
import training_test_support as support
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.extra import numpy as hnp

from backgammon_ai.search import Position
from backgammon_ai.td import (
    EXPERT_INPUTS,
    INPUTS,
    OUTPUTS,
    FloatArray,
    encode,
    encode_expert_batch,
)
from backgammon_engine import STANDARD, counts_from
from backgammon_training.errors import TrainingError
from backgammon_training.learner import TDLearner
from backgammon_training.targets import flip_rows
from backgammon_training.weights import Weights


def analytic_jacobian(
    weights: Weights, inputs: FloatArray, *, flipped: bool
) -> FloatArray:
    """Return the learner's gradient of the five outputs, as one ``(5, P)`` matrix."""
    learner = TDLearner(weights, trace_decay=0.7)
    first, hidden, outputs = weights.forward_layers(inputs)
    if weights.second_weights is None:
        learner.accumulate(inputs, hidden, outputs, flipped=flipped)
    else:
        learner.accumulate_deep(inputs, first, hidden, outputs, flipped=flipped)
    traces = learner.traces
    columns = [
        traces.hidden_weights.reshape(OUTPUTS, -1),
        traces.hidden_biases,
    ]
    if traces.second_weights is not None and traces.second_biases is not None:
        columns += [traces.second_weights.reshape(OUTPUTS, -1), traces.second_biases]
    columns += [traces.output_weights.reshape(OUTPUTS, -1), traces.output_biases]
    return np.concatenate(columns, axis=1)


def check(weights: Weights, inputs: FloatArray) -> None:
    """Assert the analytic gradient equals the numeric one, in both points of view."""
    numeric = support.numeric_jacobian(support.flatten(weights), weights.layers, inputs)
    np.testing.assert_allclose(
        analytic_jacobian(weights, inputs, flipped=False),
        numeric,
        rtol=support.RTOL,
        atol=support.ATOL,
    )
    # The other side's chances: the win is 1 - win, and the gammons swap.
    np.testing.assert_allclose(
        analytic_jacobian(weights, inputs, flipped=True),
        flip_rows(numeric),
        rtol=support.RTOL,
        atol=support.ATOL,
    )


@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("hidden_units", [1, 2, 5])
def test_gradient_of_random_weights_and_inputs(seed: int, hidden_units: int) -> None:
    generator = np.random.default_rng(seed)
    weights = Weights.random(seed, hidden_units=hidden_units, scale=1.0)
    inputs = generator.uniform(0.0, 2.0, INPUTS)
    check(weights, inputs)


def test_gradient_of_the_full_network_on_a_real_position() -> None:
    weights = Weights.random(2026, hidden_units=80, scale=0.3)
    position = Position(counts_from({1: 2, 6: 5, 8: 3, 13: 5}), STANDARD.start_layout)
    check(weights, encode(position))


def test_gradient_where_the_units_saturate() -> None:
    weights = Weights.random(7, hidden_units=3, scale=4.0)
    check(weights, np.linspace(0.0, 1.5, INPUTS))


def test_gradient_of_an_input_of_zeros_reaches_the_biases_only() -> None:
    weights = Weights.random(8, hidden_units=2, scale=1.0)
    check(weights, np.zeros(INPUTS))


@settings(max_examples=25, deadline=None)
@given(
    data=st.data(),
    hidden_units=st.integers(1, 4),
    scale=st.floats(0.05, 2.5),
)
def test_gradient_property(
    data: st.DataObject, hidden_units: int, scale: float
) -> None:
    seed = data.draw(st.integers(0, 2**32 - 1))
    inputs = data.draw(
        hnp.arrays(
            np.float64,
            INPUTS,
            elements=st.floats(0.0, 3.0, allow_nan=False, allow_infinity=False),
        )
    )
    check(Weights.random(seed, hidden_units=hidden_units, scale=scale), inputs)


# ------------------------------------------- two hidden layers, and the expert inputs

LAYERS = [(1, 1), (2, 3), (4, 2), (3, 5)]


@pytest.mark.parametrize("seed", range(4))
@pytest.mark.parametrize("layers", LAYERS, ids=str)
def test_gradient_of_two_layers_of_random_weights_and_inputs(
    seed: int, layers: tuple[int, int]
) -> None:
    generator = np.random.default_rng(seed)
    weights = Weights.random(seed, hidden_layers=layers, scale=1.0)
    check(weights, generator.uniform(0.0, 2.0, INPUTS))


@pytest.mark.parametrize("layers", [(5,), (3, 2)], ids=str)
def test_gradient_on_the_expert_encodings_229_inputs(layers: tuple[int, ...]) -> None:
    generator = np.random.default_rng(229)
    weights = Weights.random(229, hidden_layers=layers, inputs=EXPERT_INPUTS, scale=0.8)
    inputs = generator.uniform(0.0, 1.5, EXPERT_INPUTS)

    check(weights, inputs)
    assert weights.inputs == EXPERT_INPUTS


def test_gradient_of_two_layers_on_a_real_position() -> None:
    weights = Weights.random(
        2026, hidden_layers=(16, 8), inputs=EXPERT_INPUTS, scale=0.3
    )
    position = Position(counts_from({1: 2, 6: 5, 8: 3, 13: 5}), STANDARD.start_layout)

    check(weights, encode_expert_batch([position])[0])


def test_gradient_of_two_layers_where_the_units_saturate() -> None:
    weights = Weights.random(7, hidden_layers=(3, 3), scale=4.0)
    check(weights, np.linspace(0.0, 1.5, INPUTS))


def test_gradient_of_two_layers_of_an_input_of_zeros_reaches_the_biases_only() -> None:
    weights = Weights.random(8, hidden_layers=(2, 2), scale=1.0)
    check(weights, np.zeros(INPUTS))


@settings(max_examples=20, deadline=None)
@given(
    data=st.data(),
    layers=st.tuples(st.integers(1, 4), st.integers(1, 4)),
    scale=st.floats(0.05, 2.5),
)
def test_gradient_of_two_layers_property(
    data: st.DataObject, layers: tuple[int, int], scale: float
) -> None:
    seed = data.draw(st.integers(0, 2**32 - 1))
    inputs = data.draw(
        hnp.arrays(
            np.float64,
            INPUTS,
            elements=st.floats(0.0, 3.0, allow_nan=False, allow_infinity=False),
        )
    )
    check(Weights.random(seed, hidden_layers=layers, scale=scale), inputs)


def test_the_deep_accumulation_refuses_weights_of_one_layer() -> None:
    weights = Weights.random(1, hidden_units=3, scale=0.5)
    learner = TDLearner(weights, trace_decay=0.7)

    with pytest.raises(TrainingError, match="one hidden layer"):
        learner.accumulate_deep(
            np.zeros(INPUTS),
            np.zeros(3),
            np.zeros(3),
            np.full(OUTPUTS, 0.5),
            flipped=False,
        )
