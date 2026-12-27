"""TD(lambda) with eligibility traces, and the hand-written backward pass it needs.

The learner replays a finished self-play game (:class:`~backgammon_training.selfplay.
Trajectory`) one move at a time and, after each move, changes the weights (spec BG-54,
Q001 to Q004; ADR-013 decision 6). It is the textbook semi-gradient TD(lambda), with no
discount, for a network of five outputs. At the move ``t``, with ``w`` the weights now
and ``V(x)`` the network's raw outputs for the position ``x`` of the side on roll::

    delta_t = target_t - V(x_t)                      the TD error, five numbers
    z_t     = lambda * z_{t-1} + dV(x_t)/dw          one trace for each output
    w       = w + rate * sum_k delta_t[k] * z_t[k]

``target_t`` is what the mover's position ``x_t`` should have said: the flip of the
network's outputs for the next position ``x_{t+1}``, which the opponent has on roll
(:func:`~backgammon_training.targets.flip_outputs`), or, after the game's last move,
the actual result (:func:`~backgammon_training.targets.result_vector`).

**One perspective for the traces.** The sides alternate, and a position's outputs are
those of its side on roll, so the traces keep the chances of the side that opened the
game. A move of the other side adds the flipped gradient to them (the gradient of
``1 - win`` is minus the gradient of the win, and the gammons swap), and its TD error
is flipped the same way. The flip's linear part is its own inverse and transpose, so
the update is the same whichever side is taken as the first.

**The backward pass** is written by hand. For the outputs ``o = s(z2)``, with
``z2 = h W2 + b2`` and ``h = s(x W1 + b1)``, and ``s'(z) = s(1 - s)``:

- ``do_k/db2_m = o_k (1 - o_k)`` if ``k = m``, else 0, and ``do_k/dW2[j, m] = h_j``
  times that;
- ``do_k/db1_j = W2[j, k] o_k (1 - o_k) h_j (1 - h_j)``, and ``do_k/dW1[i, j] = x_i``
  times that.

The hidden weights' gradient of each output is an outer product, so a trace keeps only
the factors that the inputs multiply. A finite-difference test checks the whole pass
(``test_gradient``).

**Two hidden layers** (BG-87, Q004). With ``h1 = s(x W1 + b1)``, ``h2 = s(h1 W2 + b2)``
and ``o = s(h2 W3 + b3)``, the signal that reaches the second layer is
``S2[k, j] = W3[j, k] o_k (1 - o_k) h2_j (1 - h2_j)``, the one the first layer got in
the network of one; and the signal that reaches the first is ``S1[k, i] = (sum_j
S2[k, j] W2[i, j]) h1_i (1 - h1_i)``. Then ``do_k/db2 = S2[k]``, ``do_k/dW2[i, j] = h1_i
S2[k, j]``, ``do_k/db1 = S1[k]`` and ``do_k/dW1[a, i] = x_a S1[k, i]``. The traces keep
each of them with the same flip for the other side's moves, and the update is the same
sum; the finite-difference test covers every parameter of both shapes.
"""

import numpy as np

from backgammon_ai.td import INPUTS, OUTPUTS, FloatArray
from backgammon_training.errors import TrainingError
from backgammon_training.selfplay import Trajectory
from backgammon_training.targets import flip_outputs, flip_rows, result_vector
from backgammon_training.weights import Weights

__all__ = ["TDLearner", "Traces"]


class Traces:
    """The eligibility traces: the decayed sum of the outputs' gradients so far.

    There is one trace for each of the five outputs of the side that opened the game,
    and each has the shape of a parameter array, so the arrays carry a leading axis of
    five.

    :param hidden_units: The network's first hidden units.
    :param inputs: The network's inputs: 196 for Tesauro's encoding.
    :param second_units: The second hidden layer's units, or ``None`` for a network of
        one hidden layer.

    >>> Traces(hidden_units=3).hidden_weights.shape
    (5, 196, 3)
    >>> Traces(hidden_units=3, second_units=2).second_weights.shape
    (5, 3, 2)
    """

    __slots__ = (
        "hidden_biases",
        "hidden_weights",
        "output_biases",
        "output_weights",
        "second_biases",
        "second_weights",
    )

    def __init__(
        self,
        hidden_units: int,
        *,
        inputs: int = INPUTS,
        second_units: int | None = None,
    ) -> None:
        """Start with every trace zero."""
        last = hidden_units if second_units is None else second_units
        self.hidden_weights = np.zeros((OUTPUTS, inputs, hidden_units))
        self.hidden_biases = np.zeros((OUTPUTS, hidden_units))
        self.output_weights = np.zeros((OUTPUTS, last, OUTPUTS))
        self.output_biases = np.zeros((OUTPUTS, OUTPUTS))
        self.second_weights: FloatArray | None = None
        self.second_biases: FloatArray | None = None
        if second_units is not None:
            self.second_weights = np.zeros((OUTPUTS, hidden_units, second_units))
            self.second_biases = np.zeros((OUTPUTS, second_units))

    def reset(self) -> None:
        """Set every trace to zero, as at the start of a game."""
        self.hidden_weights.fill(0.0)
        self.hidden_biases.fill(0.0)
        self.output_weights.fill(0.0)
        self.output_biases.fill(0.0)
        if self.second_weights is not None and self.second_biases is not None:
            self.second_weights.fill(0.0)
            self.second_biases.fill(0.0)


class TDLearner:
    """Changes weights by TD(lambda), move by move, over finished games.

    :param weights: The weights to learn, changed in place.
    :param trace_decay: Lambda, from 0 to 1.

    >>> from backgammon_training.selfplay import Trajectory
    >>> learner = TDLearner(
    ...     Weights.random(1, hidden_units=3, scale=0.1), trace_decay=0.7
    ... )
    >>> before = learner.weights.output_biases.copy()
    >>> learner.learn_game(Trajectory(np.zeros((2, 196)), points=1), rate=0.1)
    >>> bool((learner.weights.output_biases != before).any())
    True
    """

    __slots__ = ("trace_decay", "traces", "weights")

    def __init__(self, weights: Weights, *, trace_decay: float) -> None:
        """Keep the weights, and start with zero traces."""
        self.weights = weights
        self.trace_decay = trace_decay
        self.traces = Traces(
            weights.hidden_units,
            inputs=weights.inputs,
            second_units=weights.second_units,
        )

    def learn_game(self, trajectory: Trajectory, rate: float) -> None:
        """Replay a finished game, changing the weights after each move.

        Move ``t`` is the position ``x_t`` of the trajectory, and the mover of move 0
        opened the game. Every move is valued with the weights as the moves before it
        left them: the position, and the next one that gives the target.

        :param trajectory: The game: the inputs of the position before each move, and
            the points the last mover won.
        :param rate: The learning rate of this game.
        """
        self.traces.reset()
        inputs = trajectory.inputs
        last = len(inputs) - 1
        for move in range(last + 1):
            flipped = move % 2 == 1
            if move < last:
                first, hidden, outputs = self.weights.forward_layers(
                    inputs[move : move + 2]
                )
                target = flip_outputs(outputs[1])
                first, hidden, outputs = first[0], hidden[0], outputs[0]
            else:
                first, hidden, outputs = self.weights.forward_layers(inputs[move])
                target = result_vector(trajectory.points)
            delta = target - outputs
            if self.weights.second_weights is None:
                self.accumulate(inputs[move], hidden, outputs, flipped=flipped)
            else:
                self.accumulate_deep(
                    inputs[move], first, hidden, outputs, flipped=flipped
                )
            self.update(flip_rows(delta) if flipped else delta, rate)

    def accumulate(
        self,
        inputs: FloatArray,
        hidden: FloatArray,
        outputs: FloatArray,
        *,
        flipped: bool,
    ) -> None:
        """Decay the traces by lambda, and add the gradient of one position's outputs.

        :param inputs: The position's 196 inputs.
        :param hidden: The hidden activations the weights give them.
        :param outputs: The raw outputs the weights give them.
        :param flipped: Whether the position's side on roll is the opponent of the side
            that opened the game: the gradient is then that of the flipped outputs.
        """
        slope = outputs * (1.0 - outputs)
        signal = (self.weights.output_weights.T * slope[:, None]) * (
            hidden * (1.0 - hidden)
        )
        diagonal = np.diag(slope)
        if flipped:
            signal = flip_rows(signal)
            diagonal = flip_rows(diagonal)
        decay = self.trace_decay
        traces = self.traces
        traces.hidden_weights *= decay
        traces.hidden_weights += inputs[None, :, None] * signal[:, None, :]
        traces.hidden_biases *= decay
        traces.hidden_biases += signal
        traces.output_weights *= decay
        traces.output_weights += hidden[None, :, None] * diagonal[:, None, :]
        traces.output_biases *= decay
        traces.output_biases += diagonal

    def accumulate_deep(
        self,
        inputs: FloatArray,
        first: FloatArray,
        second: FloatArray,
        outputs: FloatArray,
        *,
        flipped: bool,
    ) -> None:
        """Decay the traces, and add one position's gradient, for two hidden layers.

        :param inputs: The position's inputs.
        :param first: The first hidden layer's activations.
        :param second: The second hidden layer's activations.
        :param outputs: The raw outputs the weights give them.
        :param flipped: Whether the position's side on roll is the opponent of the side
            that opened the game: the gradient is then that of the flipped outputs.
        :raises TrainingError: If the weights have no second layer.
        """
        weights, traces = self.weights, self.traces
        if (
            weights.second_weights is None
            or traces.second_weights is None
            or traces.second_biases is None
        ):
            msg = "the weights have one hidden layer: use accumulate"
            raise TrainingError(msg)
        slope = outputs * (1.0 - outputs)
        signal_second = (weights.output_weights.T * slope[:, None]) * (
            second * (1.0 - second)
        )
        signal_first = (signal_second @ weights.second_weights.T) * (
            first * (1.0 - first)
        )
        diagonal = np.diag(slope)
        if flipped:
            signal_second = flip_rows(signal_second)
            signal_first = flip_rows(signal_first)
            diagonal = flip_rows(diagonal)
        decay = self.trace_decay
        traces.hidden_weights *= decay
        traces.hidden_weights += inputs[None, :, None] * signal_first[:, None, :]
        traces.hidden_biases *= decay
        traces.hidden_biases += signal_first
        traces.second_weights *= decay
        traces.second_weights += first[None, :, None] * signal_second[:, None, :]
        traces.second_biases *= decay
        traces.second_biases += signal_second
        traces.output_weights *= decay
        traces.output_weights += second[None, :, None] * diagonal[:, None, :]
        traces.output_biases *= decay
        traces.output_biases += diagonal

    def update(self, delta: FloatArray, rate: float) -> None:
        """Move the weights along the traces: ``w += rate * sum_k delta[k] * z[k]``.

        :param delta: The TD error of the five outputs of the side that opened the game.
        :param rate: The learning rate.
        """
        weights, traces = self.weights, self.traces
        weights.hidden_weights += rate * _combine(delta, traces.hidden_weights)
        weights.hidden_biases += rate * (delta @ traces.hidden_biases)
        weights.output_weights += rate * _combine(delta, traces.output_weights)
        weights.output_biases += rate * (delta @ traces.output_biases)
        if (
            weights.second_weights is not None
            and weights.second_biases is not None
            and traces.second_weights is not None
            and traces.second_biases is not None
        ):
            weights.second_weights += rate * _combine(delta, traces.second_weights)
            weights.second_biases += rate * (delta @ traces.second_biases)


def _combine(delta: FloatArray, trace: FloatArray) -> FloatArray:
    """Return ``sum_k delta[k] * trace[k]``: five outputs' traces, as one array."""
    combined: FloatArray = (delta @ trace.reshape(OUTPUTS, -1)).reshape(trace.shape[1:])
    return combined
