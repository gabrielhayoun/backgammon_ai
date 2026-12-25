"""The finite-difference test of the backward pass (spec BG-54, Q001, S002).

The learner's traces, after one position, hold the analytic gradient of each of the five
outputs with respect to every parameter. Central differences on float64 copies of the
weights must agree with it, for random weights and random inputs, within ``rtol`` 1e-6
and ``atol`` 1e-8 (ATOL and RTOL of the test helpers); the step is 1e-6, and the largest
disagreement measured is a few 1e-11.
"""

import numpy as np
import pytest
import training_test_support as support
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.extra import numpy as hnp

from backgammon_ai.search import Position
from backgammon_ai.td import INPUTS, OUTPUTS, FloatArray, encode
from backgammon_engine import STANDARD, counts_from
from backgammon_training.learner import TDLearner
from backgammon_training.targets import flip_rows
from backgammon_training.weights import Weights


def analytic_jacobian(
    weights: Weights, inputs: FloatArray, *, flipped: bool
) -> FloatArray:
    """Return the learner's gradient of the five outputs, as one ``(5, P)`` matrix."""
    learner = TDLearner(weights, trace_decay=0.7)
    hidden, outputs = weights.forward(inputs)
    learner.accumulate(inputs, hidden, outputs, flipped=flipped)
    traces = learner.traces
    units = weights.hidden_units
    return np.concatenate(
        [
            traces.hidden_weights.reshape(OUTPUTS, INPUTS * units),
            traces.hidden_biases,
            traces.output_weights.reshape(OUTPUTS, units * OUTPUTS),
            traces.output_biases,
        ],
        axis=1,
    )


def check(weights: Weights, inputs: FloatArray) -> None:
    """Assert the analytic gradient equals the numeric one, in both points of view."""
    numeric = support.numeric_jacobian(
        support.flatten(weights), weights.hidden_units, inputs
    )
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
