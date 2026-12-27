"""The network's inputs: Tesauro's encoding of a position, from the side on roll.

A :class:`~backgammon_ai.search.Position` becomes 196 numbers, :data:`ENCODING_ID`
(spec BG-53, Q002; ADR-013). The side on roll comes first, then its opponent; each
has 98 inputs, :data:`SIDE_INPUTS`, in that side's own numbering:

- for each point ``p`` from 1 to 24, four units, at inputs ``4 (p - 1)`` to
  ``4 (p - 1) + 3`` of the side: the first is on (1) when the point holds at least
  one checker, the second at least two, the third at least three, and the fourth
  holds the checkers above three, halved, so a point of 7 gives ``1, 1, 1, 2``;
- input 96 (:data:`BAR_INPUT`): the side's checkers on the bar, halved;
- input 97 (:data:`OFF_INPUT`): its checkers borne off, over 15.

Input ``98 s + i`` is input ``i`` of side ``s``: 0 for the side on roll, 1 for its
opponent. Tesauro's network (1992) had two more units, for the side to move; here
the perspective is always the side on roll, so one network plays both colours, and
with the other side on roll the inputs are the same two halves, swapped.

A count may be anything from 0 to 255, the search's limit, so positions of smaller
variants encode by the same rule; a network trained on standard games values only
standard positions well.
"""

from collections.abc import Sequence
from typing import Final

import numpy as np
import numpy.typing as npt

from backgammon_ai.search.evaluator import Position
from backgammon_ai.td.errors import InvalidNetworkError
from backgammon_engine import BAR, OFF, POINTS, SLOTS

__all__ = [
    "BAR_INPUT",
    "BAR_SCALE",
    "ENCODING_ID",
    "EXCESS_SCALE",
    "INPUTS",
    "MAX_COUNT",
    "OFF_INPUT",
    "OFF_SCALE",
    "SIDE_INPUTS",
    "UNITS_PER_POINT",
    "FloatArray",
    "encode",
    "encode_batch",
    "position_counts",
    "raw_inputs",
]

type FloatArray = npt.NDArray[np.float64]
"""An array of float64 numbers: inputs, weights, activations or outputs."""

ENCODING_ID: Final = "tesauro-196-v1"
"""The encoding's name in a model's manifest: a network learns one encoding, and
reading it with another would play nonsense, so a new encoding gets a new name."""

UNITS_PER_POINT: Final = 4
"""Inputs for each point: three that count up to three checkers, and the excess."""

BAR_INPUT: Final = len(POINTS) * UNITS_PER_POINT
"""The input of a side's checkers on the bar, after its 24 points: 96."""

OFF_INPUT: Final = BAR_INPUT + 1
"""The input of a side's checkers borne off: 97."""

SIDE_INPUTS: Final = OFF_INPUT + 1
"""Inputs for each side: 98."""

INPUTS: Final = 2 * SIDE_INPUTS
"""Inputs for a position: 196, the side on roll's then its opponent's."""

EXCESS_SCALE: Final = 2
"""The fourth unit of a point holds the checkers above three over this: halved."""

BAR_SCALE: Final = 2
"""The bar's input holds the checkers on it over this: halved."""

OFF_SCALE: Final = 15
"""The tray's input holds the checkers borne off over this: a side's 15 checkers."""

MAX_COUNT: Final = 255
"""The most checkers a slot may hold: the search's limit, one byte."""

_COUNTED: Final = 3
"""The checkers a point's first units count: one unit each for the first three."""

_SIDES: Final = 2
"""A position's sides: the side on roll and its opponent."""


def encode(position: Position) -> FloatArray:
    """Return the network's 196 inputs for ``position``.

    :param position: A position, seen by its side on roll.
    :return: An array of shape ``(196,)``.
    :raises InvalidNetworkError: If a count lies outside 0 to 255.

    >>> from backgammon_engine import STANDARD
    >>> start = encode(Position(STANDARD.start_layout, STANDARD.start_layout))
    >>> start.shape
    (196,)
    >>> for point in (6, 8, 13, 24):  # 5, 3, 5 and 2 checkers
    ...     print(point, start[4 * (point - 1) : 4 * point].tolist())
    6 [1.0, 1.0, 1.0, 1.0]
    8 [1.0, 1.0, 1.0, 0.0]
    13 [1.0, 1.0, 1.0, 1.0]
    24 [1.0, 1.0, 0.0, 0.0]
    >>> float(start[BAR_INPUT]), float(start[OFF_INPUT])
    (0.0, 0.0)
    >>> start[:98].tolist() == start[98:].tolist()  # both sides alike
    True
    """
    inputs: FloatArray = encode_batch([position])[0]
    return inputs


def encode_batch(positions: Sequence[Position]) -> FloatArray:
    """Return the network's inputs for each position: one row each, in order.

    The counts are read as bytes into one array, and every unit of every position is
    computed at once.

    :param positions: Positions, each seen by its side on roll; any number of them.
    :return: An array of shape ``(len(positions), 196)``.
    :raises InvalidNetworkError: If a count lies outside 0 to 255.

    >>> from backgammon_engine import STANDARD, counts_from
    >>> start = Position(STANDARD.start_layout, STANDARD.start_layout)
    >>> race = Position(counts_from({0: 13, 1: 2}), counts_from({0: 8, 2: 7}))
    >>> inputs = encode_batch([start, race])
    >>> inputs.shape
    (2, 196)
    >>> float(inputs[1, OFF_INPUT]), inputs[1, 98 + 4 : 98 + 8].tolist()
    (0.8666666666666667, [1.0, 1.0, 1.0, 2.0])
    """
    return raw_inputs(position_counts(positions))


def position_counts(positions: Sequence[Position]) -> npt.NDArray[np.uint8]:
    """Return the checkers of each position as one array of bytes.

    :param positions: Positions, each seen by its side on roll; any number of them.
    :return: An array of shape ``(len(positions), 2, 26)``: for each position, the
        side on roll's 26 counts, then its opponent's.
    :raises InvalidNetworkError: If a count lies outside 0 to 255.

    >>> from backgammon_engine import STANDARD
    >>> start = Position(STANDARD.start_layout, STANDARD.start_layout)
    >>> position_counts([start]).shape
    (1, 2, 26)
    """
    try:
        raw = b"".join(
            [bytes(position.on_roll + position.opponent) for position in positions]
        )
    except ValueError as error:
        msg = f"a position's counts must lie between 0 and {MAX_COUNT}: {error}"
        raise InvalidNetworkError(msg) from error
    counts: npt.NDArray[np.uint8] = np.frombuffer(raw, dtype=np.uint8).reshape(
        len(positions), _SIDES, SLOTS
    )
    return counts


def raw_inputs(counts: npt.NDArray[np.uint8]) -> FloatArray:
    """Return the 196 inputs of each position, from :func:`position_counts`'s array.

    Every unit of every position is computed at once.

    :param counts: An array of shape ``(n, 2, 26)``.
    :return: An array of shape ``(n, 196)``.
    """
    count = counts.shape[0]
    points = counts[:, :, POINTS[0] : POINTS[-1] + 1]
    units = np.empty((count, _SIDES, len(POINTS), UNITS_PER_POINT))
    for unit in range(_COUNTED):
        units[..., unit] = points > unit
    units[..., _COUNTED] = (np.maximum(points, _COUNTED) - _COUNTED) / EXCESS_SCALE
    inputs = np.empty((count, _SIDES, SIDE_INPUTS))
    inputs[:, :, :BAR_INPUT] = units.reshape(count, _SIDES, BAR_INPUT)
    inputs[:, :, BAR_INPUT] = counts[:, :, BAR] / BAR_SCALE
    inputs[:, :, OFF_INPUT] = counts[:, :, OFF] / OFF_SCALE
    return inputs.reshape(count, INPUTS)
