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


type Layers = int | tuple[int, ...]
"""The hidden units of a network: one number, or one for each of two hidden layers."""


def flatten(weights: Weights) -> FloatArray:
    """Return the weights' parameters as one vector: W1, b1, [W2, b2,] W3, b3."""
    parts = [weights.hidden_weights.ravel(), weights.hidden_biases]
    if weights.second_weights is not None and weights.second_biases is not None:
        parts += [weights.second_weights.ravel(), weights.second_biases]
    parts += [weights.output_weights.ravel(), weights.output_biases]
    return np.concatenate(parts)


def unflatten(vector: FloatArray, layers: Layers, inputs: int = INPUTS) -> Weights:
    """Return the weights that :func:`flatten` made ``vector`` of."""
    units = (layers,) if isinstance(layers, int) else layers
    shapes = [(inputs, units[0]), (units[0],)]
    if len(units) == 2:
        shapes += [(units[0], units[1]), (units[1],)]
    shapes += [(units[-1], OUTPUTS), (OUTPUTS,)]
    arrays: list[FloatArray] = []
    start = 0
    for shape in shapes:
        size = int(np.prod(shape))
        arrays.append(vector[start : start + size].reshape(shape))
        start += size
    if len(units) == 2:
        first_weights, first_biases, second_weights, second_biases = arrays[:4]
        return Weights(
            first_weights,
            first_biases,
            arrays[4],
            arrays[5],
            second_weights,
            second_biases,
        )
    return Weights(arrays[0], arrays[1], arrays[2], arrays[3])


def numeric_jacobian(
    vector: FloatArray, layers: Layers, inputs: FloatArray
) -> FloatArray:
    """Return the outputs' derivatives by central differences: shape ``(5, P)``.

    :param vector: The parameters, as :func:`flatten` writes them.
    :param layers: The network's hidden units: one number, or two.
    :param inputs: One position's inputs.
    """
    jacobian = np.empty((OUTPUTS, vector.size))
    for index in range(vector.size):
        step = np.zeros(vector.size)
        step[index] = EPSILON
        _, above = unflatten(vector + step, layers, inputs.size).forward(inputs)
        _, below = unflatten(vector - step, layers, inputs.size).forward(inputs)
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
    :param inputs: The inputs of the position before each move, ``(T, I)``.
    :param points: What the last mover won: 1, 2 or 3.
    :param trace_decay: Lambda.
    :param rate: The learning rate.
    """
    layers = weights.layers
    width = weights.inputs
    vector = flatten(weights)
    trace = np.zeros((OUTPUTS, vector.size))
    last = len(inputs) - 1
    for move in range(last + 1):
        _, outputs = unflatten(vector, layers, width).forward(inputs[move])
        if move < last:
            _, following = unflatten(vector, layers, width).forward(inputs[move + 1])
            target = _ROTATION @ following + _OFFSET
        else:
            target = np.array([1.0, float(points >= 2), float(points == 3), 0.0, 0.0])
        gradient = numeric_jacobian(vector, layers, inputs[move])
        trace = trace_decay * (_ROTATION @ trace) + gradient
        vector = vector + rate * ((target - outputs) @ trace)
    return unflatten(vector, layers, width)
