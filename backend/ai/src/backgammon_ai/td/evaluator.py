"""``TDEvaluator``: the network behind the search's evaluator contract.

:class:`TDEvaluator` implements BG-47's :class:`~backgammon_ai.search.Evaluator`, so
the search plays on the network unchanged (spec BG-53, Q006). For a batch of
positions it encodes every position (:mod:`~backgammon_ai.td.encoding`), runs the
network once (:mod:`~backgammon_ai.td.network`) and clamps its outputs
(:mod:`~backgammon_ai.td.outputs`); then:

- :meth:`TDEvaluator.evaluate` gives each position's cubeless equity for its side on
  roll, from -3 to +3, the search's scale;
- :meth:`TDEvaluator.probabilities` gives each position's chances of each result,
  which the cube strategy (BG-58) and the replays' analysis (BG-64) read.

A position's equity is its probabilities' equity, to the last bit. Its value in a
batch may differ from its value alone by BLAS's rounding, near 1e-16, far inside the
search's tolerance of 1e-12 (spec BG-48, Q004).
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Self, override

from backgammon_ai.search.evaluator import Evaluator, Position
from backgammon_ai.td.encoding import ENCODING_ID, FloatArray
from backgammon_ai.td.encodings import get_encoding
from backgammon_ai.td.errors import InvalidNetworkError
from backgammon_ai.td.model import load_model
from backgammon_ai.td.network import TDNetwork
from backgammon_ai.td.outputs import Probabilities, clamp_outputs, equities

__all__ = ["TDEvaluator"]


class TDEvaluator(Evaluator):
    """Values positions for their side on roll with a TD network.

    It holds only its network, which is read-only, so it keeps no state between
    calls, and a pickled copy, which carries the network's arrays, values every
    position exactly as the original (ADR-012).

    :param network: The network that values the positions.
    :param encoding: The name of the encoding the network reads
        (:mod:`~backgammon_ai.td.encodings`): Tesauro's by default.
    :raises InvalidNetworkError: If the encoding is unknown, or makes another number of
        inputs than the network reads.

    >>> from backgammon_ai.td import random_network
    >>> from backgammon_engine import STANDARD
    >>> evaluator = TDEvaluator(random_network(seed=1))
    >>> start = Position(STANDARD.start_layout, STANDARD.start_layout)
    >>> [value] = evaluator.evaluate([start])
    >>> [chances] = evaluator.probabilities([start])
    >>> value == chances.equity, -3 <= value <= 3
    (True, True)
    """

    __slots__ = ("encoding", "network")

    def __init__(self, network: TDNetwork, encoding: str = ENCODING_ID) -> None:
        """Keep the network and the name of its encoding, checking that they fit."""
        inputs = get_encoding(encoding).inputs
        if network.inputs != inputs:
            msg = (
                f"encoding {encoding!r} makes {inputs} inputs, but the network "
                f"reads {network.inputs}"
            )
            raise InvalidNetworkError(msg)
        self.network = network
        self.encoding = encoding

    @classmethod
    def from_folder(cls, folder: Path) -> Self:
        """Return an evaluator on the model in ``folder``, loaded once, now.

        :param folder: A model's folder (:func:`~backgammon_ai.td.model.load_model`).
        :return: The evaluator, which never reads the folder again.
        :raises ModelFileError: If the folder does not hold a model this code reads.
        """
        model = load_model(folder)
        return cls(model.network, model.encoding)

    @override
    def evaluate(self, positions: Sequence[Position]) -> list[float]:
        """Return the side on roll's cubeless equity in each position, in order."""
        values: list[float] = equities(self._outputs(positions)).tolist()
        return values

    def probabilities(self, positions: Sequence[Position]) -> list[Probabilities]:
        """Return the side on roll's chances of each result in each position.

        :param positions: Positions of games in progress, any number of them.
        :return: The network's clamped outputs as probabilities, in order.
        """
        return [Probabilities(*row) for row in self._outputs(positions).tolist()]

    def _outputs(self, positions: Sequence[Position]) -> FloatArray:
        """Return the network's clamped outputs for each position: one batch."""
        inputs = get_encoding(self.encoding).encode_batch(positions)
        return clamp_outputs(self.network.forward(inputs))
