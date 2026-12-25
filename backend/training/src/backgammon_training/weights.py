"""The learner's weights: the network's four arrays, writable.

:class:`~backgammon_ai.td.TDNetwork` is read-only and keeps copies of what it is given,
so the learner keeps its own float64 arrays and changes them in place: :class:`Weights`.
Its forward pass is the network's, operation for operation, so the two agree to the
last bit; a :class:`~backgammon_ai.td.TDNetwork` built from it (:meth:`Weights.network`)
plays and is saved (spec BG-54, Q001).
"""

import numpy as np

from backgammon_ai.td import FloatArray, TDNetwork, random_network

__all__ = ["Weights"]


class Weights:
    """The four parameter arrays of a 196-H-5 network, in float64, changed in place.

    The arrays are oriented as the network's are: ``hidden_weights`` is ``(196, H)``,
    ``hidden_biases`` ``(H,)``, ``output_weights`` ``(H, 5)`` and ``output_biases``
    ``(5,)``. A new :class:`Weights` keeps copies of the arrays it is given.

    :param hidden_weights: The weights from the inputs to the hidden units.
    :param hidden_biases: The hidden units' biases.
    :param output_weights: The weights from the hidden units to the outputs.
    :param output_biases: The outputs' biases.

    >>> weights = Weights.random(seed=1, hidden_units=3, scale=0.1)
    >>> weights.hidden_units, weights.hidden_weights.shape
    (3, (196, 3))
    >>> weights.network().hidden_units
    3
    """

    __slots__ = (
        "hidden_biases",
        "hidden_weights",
        "output_biases",
        "output_weights",
    )

    def __init__(
        self,
        hidden_weights: FloatArray,
        hidden_biases: FloatArray,
        output_weights: FloatArray,
        output_biases: FloatArray,
    ) -> None:
        """Keep float64 copies of the arrays."""
        self.hidden_weights = np.array(hidden_weights, dtype=np.float64)
        self.hidden_biases = np.array(hidden_biases, dtype=np.float64)
        self.output_weights = np.array(output_weights, dtype=np.float64)
        self.output_biases = np.array(output_biases, dtype=np.float64)

    @classmethod
    def from_network(cls, network: TDNetwork) -> "Weights":
        """Return writable copies of a network's parameters."""
        return cls(
            network.hidden_weights,
            network.hidden_biases,
            network.output_weights,
            network.output_biases,
        )

    @classmethod
    def random(cls, seed: int, *, hidden_units: int, scale: float) -> "Weights":
        """Return the weights of :func:`~backgammon_ai.td.random_network`.

        :param seed: The seed: 0 or more.
        :param hidden_units: How many hidden units: 1 or more.
        :param scale: Each weight is drawn uniformly between minus this and this.
        """
        return cls.from_network(
            random_network(seed, hidden_units=hidden_units, scale=scale)
        )

    @property
    def hidden_units(self) -> int:
        """How many hidden units the weights have."""
        return int(self.hidden_biases.shape[0])

    def network(self) -> TDNetwork:
        """Return a read-only network on copies of these weights, as they are now."""
        return TDNetwork(
            self.hidden_weights,
            self.hidden_biases,
            self.output_weights,
            self.output_biases,
        )

    def copy(self) -> "Weights":
        """Return weights of the same values, that change apart from these."""
        return Weights(
            self.hidden_weights,
            self.hidden_biases,
            self.output_weights,
            self.output_biases,
        )

    def forward(self, inputs: FloatArray) -> tuple[FloatArray, FloatArray]:
        """Return the hidden activations and the raw outputs for each row of inputs.

        The arithmetic is :meth:`~backgammon_ai.td.TDNetwork.forward`'s, so the outputs
        are the network's to the last bit.

        :param inputs: One row of 196 inputs, or a batch of shape ``(n, 196)``.
        :return: The hidden units' activations (``(H,)`` or ``(n, H)``) and the five
            outputs, between 0 and 1, not clamped (``(5,)`` or ``(n, 5)``).
        """
        hidden = _logistic(inputs @ self.hidden_weights + self.hidden_biases)
        outputs = _logistic(hidden @ self.output_weights + self.output_biases)
        return hidden, outputs


def _logistic(value: FloatArray) -> FloatArray:
    """Return ``1 / (1 + exp(-value))`` as the network does: it never overflows."""
    activations: FloatArray = 0.5 + 0.5 * np.tanh(0.5 * value)
    return activations
