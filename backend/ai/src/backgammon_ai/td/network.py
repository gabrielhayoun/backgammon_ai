"""The network: 196 inputs, a hidden layer of sigmoid units, and 5 sigmoid outputs.

:class:`TDNetwork` holds the four parameter arrays of a TD-Gammon network and runs
its forward pass on a batch of inputs (spec BG-53, Q003; ADR-013)::

    hidden = logistic(inputs @ hidden_weights + hidden_biases)
    outputs = logistic(hidden @ output_weights + output_biases)

with ``logistic(z) = 1 / (1 + exp(-z))``, the sigmoid, computed as
``0.5 + 0.5 tanh(z / 2)``, which equals it and never overflows. The arrays are
oriented inputs by outputs: ``hidden_weights`` is ``(196, H)``, ``hidden_biases``
``(H,)``, ``output_weights`` ``(H, 5)`` and ``output_biases`` ``(5,)``, with ``H``
hidden units, :data:`HIDDEN_UNITS` for a new network.

The arithmetic is float64, whatever precision the weights were stored in. A batch
is one matrix product per layer, and BLAS may sum a lone row in another order than a
row of a batch, so a position's outputs can differ between batches by rounding: near
1e-16, far inside the search's tolerance of 1e-12 (spec BG-48, Q004).

The forward pass returns the raw outputs, which a learner differentiates; readers of
chances clamp them first (:mod:`~backgammon_ai.td.outputs`). :func:`random_network`
draws a new network's weights: a learner's starting point, and the seeded stand-in
for the champion in tests and benchmarks.
"""

import math
from dataclasses import dataclass
from typing import Final

import numpy as np

from backgammon_ai.td.encoding import INPUTS, FloatArray
from backgammon_ai.td.errors import InvalidNetworkError
from backgammon_ai.td.outputs import OUTPUTS

__all__ = ["HIDDEN_UNITS", "INITIAL_SCALE", "TDNetwork", "random_network"]

HIDDEN_UNITS: Final = 80
"""Hidden units of a new network, as in Tesauro's TD-Gammon 1.0."""

INITIAL_SCALE: Final = 0.1
"""A new network's weights are drawn uniformly between minus this and this."""

_MATRIX: Final = 2
"""The dimensions of a weight matrix."""

type _Parameters = tuple[FloatArray, FloatArray, FloatArray, FloatArray]


@dataclass(frozen=True, slots=True, eq=False)
class TDNetwork:
    """A TD-Gammon network's parameters: read-only float64 arrays.

    The network keeps copies of the arrays it is given, converted to float64 and made
    read-only, so its values never change behind an evaluator's back. A pickled
    network is rebuilt through its constructor, read-only too.

    :param hidden_weights: The weights from the inputs to the hidden units:
        ``(196, H)``, with ``H`` at least 1.
    :param hidden_biases: The hidden units' biases: ``(H,)``.
    :param output_weights: The weights from the hidden units to the outputs:
        ``(H, 5)``.
    :param output_biases: The outputs' biases: ``(5,)``.
    :raises InvalidNetworkError: If the shapes make no 196-H-5 network, or a
        parameter is not a finite number.

    >>> network = random_network(seed=1, hidden_units=3)
    >>> network.hidden_units, network.hidden_weights.shape
    (3, (196, 3))
    >>> network.forward(np.zeros((2, 196))).shape
    (2, 5)
    """

    hidden_weights: FloatArray
    hidden_biases: FloatArray
    output_weights: FloatArray
    output_biases: FloatArray

    def __post_init__(self) -> None:
        """Check the shapes and the values, and keep read-only float64 copies."""
        hidden_weights = _frozen("hidden_weights", self.hidden_weights)
        if (
            hidden_weights.ndim != _MATRIX
            or hidden_weights.shape[0] != INPUTS
            or hidden_weights.shape[1] < 1
        ):
            msg = (
                f"hidden_weights: a ({INPUTS}, H) array with H at least 1, not an "
                f"array of shape {hidden_weights.shape}"
            )
            raise InvalidNetworkError(msg)
        hidden = hidden_weights.shape[1]
        expected = {
            "hidden_biases": (hidden,),
            "output_weights": (hidden, OUTPUTS),
            "output_biases": (OUTPUTS,),
        }
        object.__setattr__(self, "hidden_weights", hidden_weights)
        for name, shape in expected.items():
            array = _frozen(name, getattr(self, name))
            if array.shape != shape:
                msg = f"{name}: a {shape} array, not an array of shape {array.shape}"
                raise InvalidNetworkError(msg)
            object.__setattr__(self, name, array)

    def __reduce__(self) -> tuple[type["TDNetwork"], _Parameters]:
        """Rebuild a pickled network through its constructor, so it is read-only."""
        return (
            TDNetwork,
            (
                self.hidden_weights,
                self.hidden_biases,
                self.output_weights,
                self.output_biases,
            ),
        )

    @property
    def hidden_units(self) -> int:
        """How many hidden units the network has."""
        return int(self.hidden_biases.shape[0])

    def hidden_layer(self, inputs: FloatArray) -> FloatArray:
        """Return the hidden units' activations for each row of inputs.

        :param inputs: One row of 196 inputs, or a batch of shape ``(n, 196)``.
        :return: Activations between 0 and 1: ``(H,)``, or ``(n, H)``.
        """
        return _logistic(inputs @ self.hidden_weights + self.hidden_biases)

    def output_layer(self, hidden: FloatArray) -> FloatArray:
        """Return the raw outputs for each row of hidden activations.

        :param hidden: The hidden units' activations: ``(H,)``, or ``(n, H)``.
        :return: Outputs between 0 and 1, not clamped: ``(5,)``, or ``(n, 5)``.
        """
        return _logistic(hidden @ self.output_weights + self.output_biases)

    def forward(self, inputs: FloatArray) -> FloatArray:
        """Return the raw outputs for each row of inputs: both layers in turn.

        :param inputs: One row of 196 inputs, or a batch of shape ``(n, 196)``.
        :return: The five outputs of each row, between 0 and 1, not clamped:
            ``(5,)``, or ``(n, 5)``.
        """
        return self.output_layer(self.hidden_layer(inputs))


def random_network(
    seed: int, *, hidden_units: int = HIDDEN_UNITS, scale: float = INITIAL_SCALE
) -> TDNetwork:
    """Return a network whose parameters are drawn uniformly in ``[-scale, scale]``.

    The draws come from numpy's ``default_rng(seed)``, for the hidden weights, the
    hidden biases, the output weights and the output biases, in that order, so the
    same arguments always give the same network with the same numpy.

    :param seed: The seed: a whole number, 0 or more.
    :param hidden_units: How many hidden units: a whole number, 1 or more.
    :param scale: The largest a parameter may be, in absolute value: a positive,
        finite number.
    :return: The network.
    :raises InvalidNetworkError: If a setting is out of range or of the wrong type;
        ``True`` and ``False`` are refused too.

    >>> random_network(seed=7).hidden_units
    80
    >>> float(abs(random_network(seed=7).output_biases).max()) <= INITIAL_SCALE
    True
    """
    if type(seed) is not int or seed < 0:
        msg = f"seed: a whole number, 0 or more, not {seed!r}"
        raise InvalidNetworkError(msg)
    if type(hidden_units) is not int or hidden_units < 1:
        msg = f"hidden_units: a whole number, 1 or more, not {hidden_units!r}"
        raise InvalidNetworkError(msg)
    if type(scale) not in {int, float} or not math.isfinite(scale) or not scale > 0:
        msg = f"scale: a positive, finite number, not {scale!r}"
        raise InvalidNetworkError(msg)
    generator = np.random.default_rng(seed)
    hidden_weights = generator.uniform(-scale, scale, (INPUTS, hidden_units))
    hidden_biases = generator.uniform(-scale, scale, hidden_units)
    output_weights = generator.uniform(-scale, scale, (hidden_units, OUTPUTS))
    output_biases = generator.uniform(-scale, scale, OUTPUTS)
    return TDNetwork(hidden_weights, hidden_biases, output_weights, output_biases)


def _frozen(name: str, value: FloatArray) -> FloatArray:
    """Return a read-only float64 copy of ``value``, refusing what is not finite."""
    array = np.array(value, dtype=np.float64)
    if not np.isfinite(array).all():
        msg = f"{name}: finite numbers only"
        raise InvalidNetworkError(msg)
    array.flags.writeable = False
    return array


def _logistic(value: FloatArray) -> FloatArray:
    """Return ``1 / (1 + exp(-value))``, element by element, without overflowing."""
    activations: FloatArray = 0.5 + 0.5 * np.tanh(0.5 * value)
    return activations
