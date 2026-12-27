"""The learner's weights: the network's parameter arrays, writable.

:class:`~backgammon_ai.td.TDNetwork` is read-only and keeps copies of what it is given,
so the learner keeps its own float64 arrays and changes them in place: :class:`Weights`.
Its forward pass is the network's, operation for operation, so the two agree to the
last bit; a :class:`~backgammon_ai.td.TDNetwork` built from it (:meth:`Weights.network`)
plays and is saved (spec BG-54, Q001).
"""

import numpy as np

from backgammon_ai.td import (
    HIDDEN_UNITS,
    INPUTS,
    FloatArray,
    TDNetwork,
    random_network,
)

__all__ = ["Weights"]


class Weights:
    """The parameter arrays of an I-H-5 or I-H-H2-5 network: float64, changed in place.

    The arrays are oriented as the network's are: ``hidden_weights`` is ``(I, H)``,
    ``hidden_biases`` ``(H,)``, ``output_weights`` ``(H, 5)`` and ``output_biases``
    ``(5,)``; a network with a second hidden layer (BG-87) also has ``second_weights``
    ``(H, H2)`` and ``second_biases`` ``(H2,)``, and its ``output_weights`` are
    ``(H2, 5)``. A new :class:`Weights` keeps copies of the arrays it is given.

    :param hidden_weights: The weights from the inputs to the hidden units.
    :param hidden_biases: The hidden units' biases.
    :param output_weights: The weights from the last hidden units to the outputs.
    :param output_biases: The outputs' biases.
    :param second_weights: The weights from the first to the second hidden units, or
        ``None`` for one hidden layer.
    :param second_biases: The second hidden units' biases, or ``None``.

    >>> weights = Weights.random(seed=1, hidden_units=3, scale=0.1)
    >>> weights.hidden_units, weights.hidden_weights.shape
    (3, (196, 3))
    >>> weights.network().hidden_units
    3
    >>> Weights.random(seed=1, hidden_layers=(4, 2), scale=0.1).layers
    (4, 2)
    """

    __slots__ = (
        "hidden_biases",
        "hidden_weights",
        "output_biases",
        "output_weights",
        "second_biases",
        "second_weights",
    )

    def __init__(  # noqa: PLR0913, PLR0917 - the network's six arrays
        self,
        hidden_weights: FloatArray,
        hidden_biases: FloatArray,
        output_weights: FloatArray,
        output_biases: FloatArray,
        second_weights: FloatArray | None = None,
        second_biases: FloatArray | None = None,
    ) -> None:
        """Keep float64 copies of the arrays."""
        self.hidden_weights = np.array(hidden_weights, dtype=np.float64)
        self.hidden_biases = np.array(hidden_biases, dtype=np.float64)
        self.output_weights = np.array(output_weights, dtype=np.float64)
        self.output_biases = np.array(output_biases, dtype=np.float64)
        self.second_weights = (
            None if second_weights is None else np.array(second_weights, np.float64)
        )
        self.second_biases = (
            None if second_biases is None else np.array(second_biases, np.float64)
        )

    @classmethod
    def from_network(cls, network: TDNetwork) -> "Weights":
        """Return writable copies of a network's parameters."""
        return cls(
            network.hidden_weights,
            network.hidden_biases,
            network.output_weights,
            network.output_biases,
            network.second_weights,
            network.second_biases,
        )

    @classmethod
    def random(
        cls,
        seed: int,
        *,
        scale: float,
        hidden_units: int = HIDDEN_UNITS,
        hidden_layers: tuple[int, ...] | None = None,
        inputs: int = INPUTS,
    ) -> "Weights":
        """Return the weights of :func:`~backgammon_ai.td.random_network`.

        :param seed: The seed: 0 or more.
        :param scale: Each weight is drawn uniformly between minus this and this.
        :param hidden_units: How many hidden units, for one hidden layer: 1 or more.
        :param hidden_layers: The units of each hidden layer (one or two); replaces
            ``hidden_units`` when given.
        :param inputs: How many inputs: 196 for Tesauro's encoding.
        """
        return cls.from_network(
            random_network(
                seed,
                hidden_units=hidden_units,
                hidden_layers=hidden_layers,
                inputs=inputs,
                scale=scale,
            )
        )

    @property
    def inputs(self) -> int:
        """How many inputs the weights read."""
        return int(self.hidden_weights.shape[0])

    @property
    def hidden_units(self) -> int:
        """How many units the first hidden layer has."""
        return int(self.hidden_biases.shape[0])

    @property
    def second_units(self) -> int | None:
        """How many units the second hidden layer has, or ``None`` without one."""
        return None if self.second_biases is None else int(self.second_biases.shape[0])

    @property
    def layers(self) -> tuple[int, ...]:
        """The units of each hidden layer: one number, or two with a second layer."""
        second = self.second_units
        return (self.hidden_units,) if second is None else (self.hidden_units, second)

    def network(self) -> TDNetwork:
        """Return a read-only network on copies of these weights, as they are now."""
        return TDNetwork(
            self.hidden_weights,
            self.hidden_biases,
            self.output_weights,
            self.output_biases,
            self.second_weights,
            self.second_biases,
        )

    def copy(self) -> "Weights":
        """Return weights of the same values, that change apart from these."""
        return Weights(
            self.hidden_weights,
            self.hidden_biases,
            self.output_weights,
            self.output_biases,
            self.second_weights,
            self.second_biases,
        )

    def forward(self, inputs: FloatArray) -> tuple[FloatArray, FloatArray]:
        """Return the last hidden layer's activations and the raw outputs of each row.

        The arithmetic is :meth:`~backgammon_ai.td.TDNetwork.forward`'s, so the outputs
        are the network's to the last bit.

        :param inputs: One row of inputs, or a batch of shape ``(n, I)``.
        :return: The activations of the last hidden layer (``(H,)`` or ``(n, H)``) and
            the five outputs, between 0 and 1, not clamped (``(5,)`` or ``(n, 5)``).
        """
        _, hidden, outputs = self.forward_layers(inputs)
        return hidden, outputs

    def forward_layers(
        self, inputs: FloatArray
    ) -> tuple[FloatArray, FloatArray, FloatArray]:
        """Return the first and the last hidden layers' activations and the outputs.

        For one hidden layer the first and the last are the same array.

        :param inputs: One row of inputs, or a batch of shape ``(n, I)``.
        """
        first = _logistic(inputs @ self.hidden_weights + self.hidden_biases)
        last = first
        if self.second_weights is not None and self.second_biases is not None:
            last = _logistic(first @ self.second_weights + self.second_biases)
        outputs = _logistic(last @ self.output_weights + self.output_biases)
        return first, last, outputs


def _logistic(value: FloatArray) -> FloatArray:
    """Return ``1 / (1 + exp(-value))`` as the network does: it never overflows."""
    activations: FloatArray = 0.5 + 0.5 * np.tanh(0.5 * value)
    return activations
