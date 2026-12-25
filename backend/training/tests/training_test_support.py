"""Helpers of the training tests: finite differences, and an independent TD(lambda).

Nothing here uses the learner's own backward pass, its traces or its flip:

- :func:`numeric_jacobian` differentiates the network's outputs by central differences;
- :func:`reference_learn_game` replays a game with plain loops and those numeric
  gradients, keeping the trace from the point of view of the side that has just moved
  and rotating it at every move, where the learner keeps one fixed point of view. The
  two must end on the same weights.
"""

from typing import Final

import numpy as np

from backgammon_ai.td import INPUTS, OUTPUTS, FloatArray
from backgammon_training.weights import Weights

EPSILON: Final = 1e-6
"""The step of the central differences."""

ATOL: Final = 1e-8
"""The absolute tolerance between an analytic gradient and its finite difference."""

RTOL: Final = 1e-6
"""The relative tolerance between an analytic gradient and its finite difference."""

_ROTATION: Final = np.array(
    [
        [-1.0, 0.0, 0.0, 0.0, 0.0],
        [0.0, 0.0, 0.0, 1.0, 0.0],
        [0.0, 0.0, 0.0, 0.0, 1.0],
        [0.0, 1.0, 0.0, 0.0, 0.0],
        [0.0, 0.0, 1.0, 0.0, 0.0],
    ]
)
"""The flip's linear part as a matrix: the win negated, the gammons swapped."""

_OFFSET: Final = np.array([1.0, 0.0, 0.0, 0.0, 0.0])
"""What the flip adds: the 1 of ``1 - win``."""


def flatten(weights: Weights) -> FloatArray:
    """Return the weights' parameters as one vector: W1, b1, W2, b2."""
    return np.concatenate(
        [
            weights.hidden_weights.ravel(),
            weights.hidden_biases,
            weights.output_weights.ravel(),
            weights.output_biases,
        ]
    )


def unflatten(vector: FloatArray, hidden_units: int) -> Weights:
    """Return the weights that :func:`flatten` made ``vector`` of."""
    first = INPUTS * hidden_units
    second = first + hidden_units
    third = second + hidden_units * OUTPUTS
    return Weights(
        vector[:first].reshape(INPUTS, hidden_units),
        vector[first:second],
        vector[second:third].reshape(hidden_units, OUTPUTS),
        vector[third:],
    )


def numeric_jacobian(
    vector: FloatArray, hidden_units: int, inputs: FloatArray
) -> FloatArray:
    """Return the outputs' derivatives by central differences: shape ``(5, P)``.

    :param vector: The parameters, as :func:`flatten` writes them.
    :param hidden_units: The network's hidden units.
    :param inputs: One position's 196 inputs.
    """
    jacobian = np.empty((OUTPUTS, vector.size))
    for index in range(vector.size):
        step = np.zeros(vector.size)
        step[index] = EPSILON
        _, above = unflatten(vector + step, hidden_units).forward(inputs)
        _, below = unflatten(vector - step, hidden_units).forward(inputs)
        jacobian[:, index] = (above - below) / (2 * EPSILON)
    return jacobian


def reference_learn_game(
    weights: Weights,
    inputs: FloatArray,
    points: int,
    *,
    trace_decay: float,
    rate: float,
) -> Weights:
    """Return the weights after TD(lambda) on a game, learned the plain way.

    The trace is the one of the side on roll, so each move rotates it into the next
    side's point of view before adding that side's gradient.

    :param weights: The weights before the game; not changed.
    :param inputs: The inputs of the position before each move, ``(T, 196)``.
    :param points: What the last mover won: 1, 2 or 3.
    :param trace_decay: Lambda.
    :param rate: The learning rate.
    """
    hidden_units = weights.hidden_units
    vector = flatten(weights)
    trace = np.zeros((OUTPUTS, vector.size))
    last = len(inputs) - 1
    for move in range(last + 1):
        _, outputs = unflatten(vector, hidden_units).forward(inputs[move])
        if move < last:
            _, following = unflatten(vector, hidden_units).forward(inputs[move + 1])
            target = _ROTATION @ following + _OFFSET
        else:
            target = np.array([1.0, float(points >= 2), float(points == 3), 0.0, 0.0])
        gradient = numeric_jacobian(vector, hidden_units, inputs[move])
        trace = trace_decay * (_ROTATION @ trace) + gradient
        vector = vector + rate * ((target - outputs) @ trace)
    return unflatten(vector, hidden_units)
