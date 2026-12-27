"""The network: inputs, one or two hidden layers of sigmoid units, 5 sigmoid outputs.

:class:`TDNetwork` holds the parameter arrays of a TD-Gammon network and runs its
forward pass on a batch of inputs (spec BG-53, Q003; ADR-013; spec BG-87, Q004)::

    hidden = logistic(inputs @ hidden_weights + hidden_biases)
    outputs = logistic(hidden @ output_weights + output_biases)

with ``logistic(z) = 1 / (1 + exp(-z))``, the sigmoid, computed as
``0.5 + 0.5 tanh(z / 2)``, which equals it and never overflows. The arrays are
oriented inputs by outputs: ``hidden_weights`` is ``(I, H)``, ``hidden_biases``
``(H,)``, ``output_weights`` ``(H, 5)`` and ``output_biases`` ``(5,)``, with ``I``
inputs (196 for Tesauro's encoding, 229 for the expert one) and ``H`` hidden units,
:data:`HIDDEN_UNITS` for a new network.

A network may have a second hidden layer (BG-87), of ``H2`` units, between the first and
the outputs: ``second_weights`` is ``(H, H2)``, ``second_biases`` ``(H2,)``, and
``output_weights`` is then ``(H2, 5)``::

    hidden = logistic(inputs @ hidden_weights + hidden_biases)
    deeper = logistic(hidden @ second_weights + second_biases)
    outputs = logistic(deeper @ output_weights + output_biases)

A network without a second layer does exactly the arithmetic it always did, to the
last bit.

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

_MOST_LAYERS: Final = 2
"""The most hidden layers a network has."""

type _Parameters = tuple[
    FloatArray, FloatArray, FloatArray, FloatArray, FloatArray | None, FloatArray | None
]


@dataclass(frozen=True, slots=True, eq=False)
class TDNetwork:
    """A TD-Gammon network's parameters: read-only float64 arrays.

    The network keeps copies of the arrays it is given, converted to float64 and made
    read-only, so its values never change behind an evaluator's back. A pickled
    network is rebuilt through its constructor, read-only too.

    :param hidden_weights: The weights from the inputs to the first hidden units:
        ``(I, H)``, with ``I`` and ``H`` at least 1.
    :param hidden_biases: The first hidden units' biases: ``(H,)``.
    :param output_weights: The weights from the last hidden units to the outputs:
        ``(H, 5)``, or ``(H2, 5)`` with a second layer.
    :param output_biases: The outputs' biases: ``(5,)``.
    :param second_weights: The weights from the first to the second hidden units:
        ``(H, H2)``; ``None`` for a network of one hidden layer.
    :param second_biases: The second hidden units' biases: ``(H2,)``; given with
        ``second_weights`` or not at all.
    :raises InvalidNetworkError: If the shapes make no network of one or two hidden
        layers and 5 outputs, or a parameter is not a finite number.

    >>> network = random_network(seed=1, hidden_units=3)
    >>> network.hidden_units, network.hidden_weights.shape
    (3, (196, 3))
    >>> network.forward(np.zeros((2, 196))).shape
    (2, 5)
    >>> deep = random_network(seed=1, hidden_layers=(4, 3))
    >>> deep.layers, deep.forward(np.zeros(196)).shape
    ((4, 3), (5,))
    """

    hidden_weights: FloatArray
    hidden_biases: FloatArray
    output_weights: FloatArray
    output_biases: FloatArray
    second_weights: FloatArray | None = None
    second_biases: FloatArray | None = None

    def __post_init__(self) -> None:
        """Check the shapes and the values, and keep read-only float64 copies."""
        hidden_weights = _frozen("hidden_weights", self.hidden_weights)
        if (
            hidden_weights.ndim != _MATRIX
            or hidden_weights.shape[0] < 1
            or hidden_weights.shape[1] < 1
        ):
            msg = (
                "hidden_weights: an (I, H) array with I and H at least 1, not an "
                f"array of shape {hidden_weights.shape}"
            )
            raise InvalidNetworkError(msg)
        first = hidden_weights.shape[1]
        if (self.second_weights is None) != (self.second_biases is None):
            msg = "second_weights and second_biases come together or not at all"
            raise InvalidNetworkError(msg)
        expected: dict[str, tuple[int, ...]] = {"hidden_biases": (first,)}
        last = first
        if self.second_weights is not None:
            second_weights = _frozen("second_weights", self.second_weights)
            if (
                second_weights.ndim != _MATRIX
                or second_weights.shape[0] != first
                or second_weights.shape[1] < 1
            ):
                msg = (
                    f"second_weights: a ({first}, H2) array with H2 at least 1, not "
                    f"an array of shape {second_weights.shape}"
                )
                raise InvalidNetworkError(msg)
            last = second_weights.shape[1]
            expected["second_biases"] = (last,)
            object.__setattr__(self, "second_weights", second_weights)
        expected["output_weights"] = (last, OUTPUTS)
        expected["output_biases"] = (OUTPUTS,)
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
                self.second_weights,
                self.second_biases,
            ),
        )

    @property
    def inputs(self) -> int:
        """How many inputs the network reads."""
        return int(self.hidden_weights.shape[0])

    @property
    def hidden_units(self) -> int:
        """How many units the first hidden layer has."""
        return int(self.hidden_biases.shape[0])

    @property
    def layers(self) -> tuple[int, ...]:
        """The units of each hidden layer: one number, or two with a second layer."""
        if self.second_biases is None:
            return (self.hidden_units,)
        return (self.hidden_units, int(self.second_biases.shape[0]))

    def hidden_layer(self, inputs: FloatArray) -> FloatArray:
        """Return the first hidden units' activations for each row of inputs.

        :param inputs: One row of inputs, or a batch of shape ``(n, I)``.
        :return: Activations between 0 and 1: ``(H,)``, or ``(n, H)``.
        """
        return _logistic(inputs @ self.hidden_weights + self.hidden_biases)

    def second_layer(self, hidden: FloatArray) -> FloatArray:
        """Return the second hidden units' activations for each row of the first's.

        :param hidden: The first hidden units' activations: ``(H,)``, or ``(n, H)``.
        :return: Activations between 0 and 1: ``(H2,)``, or ``(n, H2)``.
        :raises InvalidNetworkError: If the network has no second layer.
        """
        if self.second_weights is None or self.second_biases is None:
            msg = "the network has one hidden layer: it has no second layer"
            raise InvalidNetworkError(msg)
        return _logistic(hidden @ self.second_weights + self.second_biases)

    def output_layer(self, hidden: FloatArray) -> FloatArray:
        """Return the raw outputs for each row of last hidden activations.

        :param hidden: The last hidden layer's activations: ``(H,)``, or ``(n, H)``
            (``H2`` with a second layer).
        :return: Outputs between 0 and 1, not clamped: ``(5,)``, or ``(n, 5)``.
        """
        return _logistic(hidden @ self.output_weights + self.output_biases)

    def forward(self, inputs: FloatArray) -> FloatArray:
        """Return the raw outputs for each row of inputs: every layer in turn.

        :param inputs: One row of inputs, or a batch of shape ``(n, I)``.
        :return: The five outputs of each row, between 0 and 1, not clamped:
            ``(5,)``, or ``(n, 5)``.
        """
        hidden = self.hidden_layer(inputs)
        if self.second_weights is not None:
            hidden = self.second_layer(hidden)
        return self.output_layer(hidden)


def random_network(
    seed: int,
    *,
    hidden_units: int = HIDDEN_UNITS,
    hidden_layers: tuple[int, ...] | None = None,
    inputs: int = INPUTS,
    scale: float = INITIAL_SCALE,
) -> TDNetwork:
    """Return a network whose parameters are drawn uniformly in ``[-scale, scale]``.

    The draws come from numpy's ``default_rng(seed)``, for the hidden weights, the
    hidden biases, then the second layer's weights and biases if there is one, the
    output weights and the output biases, in that order, so the same arguments always
    give the same network with the same numpy; a network of one hidden layer and 196
    inputs is the one the champion's run started from.

    :param seed: The seed: a whole number, 0 or more.
    :param hidden_units: How many hidden units, for one hidden layer: 1 or more.
    :param hidden_layers: The units of each hidden layer, one or two numbers of 1 or
        more; when given, it replaces ``hidden_units``.
    :param inputs: How many inputs: 1 or more, 196 by default.
    :param scale: The largest a parameter may be, in absolute value: a positive,
        finite number.
    :return: The network.
    :raises InvalidNetworkError: If a setting is out of range or of the wrong type;
        ``True`` and ``False`` are refused too.

    >>> random_network(seed=7).hidden_units
    80
    >>> float(abs(random_network(seed=7).output_biases).max()) <= INITIAL_SCALE
    True
    >>> random_network(seed=7, hidden_layers=(8, 4), inputs=229).layers
    (8, 4)
    """
    if type(seed) is not int or seed < 0:
        msg = f"seed: a whole number, 0 or more, not {seed!r}"
        raise InvalidNetworkError(msg)
    layers = (hidden_units,) if hidden_layers is None else tuple(hidden_layers)
    if not 1 <= len(layers) <= _MOST_LAYERS:
        msg = f"hidden_layers: one or two layers, not {layers!r}"
        raise InvalidNetworkError(msg)
    for units in layers:
        if type(units) is not int or units < 1:
            msg = f"hidden_units: a whole number, 1 or more, not {units!r}"
            raise InvalidNetworkError(msg)
    if type(inputs) is not int or inputs < 1:
        msg = f"inputs: a whole number, 1 or more, not {inputs!r}"
        raise InvalidNetworkError(msg)
    if type(scale) not in {int, float} or not math.isfinite(scale) or not scale > 0:
        msg = f"scale: a positive, finite number, not {scale!r}"
        raise InvalidNetworkError(msg)
    generator = np.random.default_rng(seed)
    hidden_weights = generator.uniform(-scale, scale, (inputs, layers[0]))
    hidden_biases = generator.uniform(-scale, scale, layers[0])
    second: tuple[FloatArray, FloatArray] | tuple[None, None] = (None, None)
    if len(layers) == _MOST_LAYERS:
        second = (
            generator.uniform(-scale, scale, (layers[0], layers[1])),
            generator.uniform(-scale, scale, layers[1]),
        )
    output_weights = generator.uniform(-scale, scale, (layers[-1], OUTPUTS))
    output_biases = generator.uniform(-scale, scale, OUTPUTS)
    return TDNetwork(
        hidden_weights, hidden_biases, output_weights, output_biases, *second
    )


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
