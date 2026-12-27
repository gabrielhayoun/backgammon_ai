"""The encodings a TD network may read, by name (spec BG-87, Q001; ADR-019).

A model's manifest names its encoding, and a network trained on one reads nothing
else, so every place that turns positions into inputs goes through this registry:

- ``tesauro-196-v1`` (:data:`~backgammon_ai.td.encoding.ENCODING_ID`): Tesauro's 196
  raw inputs, the champion's;
- ``expert-v1`` (:data:`~backgammon_ai.td.expert.EXPERT_ID`): the same 196, then 33
  hand-crafted inputs, 229 in all.

A new encoding is a new name here and a new module; the old names never change what
they compute.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final

from backgammon_ai.search.evaluator import Position
from backgammon_ai.td.encoding import ENCODING_ID, INPUTS, FloatArray, encode_batch
from backgammon_ai.td.errors import InvalidNetworkError
from backgammon_ai.td.expert import EXPERT_ID, EXPERT_INPUTS, encode_expert_batch

__all__ = ["ENCODINGS", "ENCODING_IDS", "Encoding", "get_encoding"]


@dataclass(frozen=True, slots=True)
class Encoding:
    """An encoding: its name, how many inputs it makes, and how it makes them.

    :param id: The name a manifest records.
    :param inputs: How many inputs a position becomes.
    :param encode_batch: Turns a batch of positions into a ``(n, inputs)`` array.
    """

    id: str
    inputs: int
    encode_batch: Callable[[Sequence[Position]], FloatArray]


ENCODINGS: Final = {
    ENCODING_ID: Encoding(ENCODING_ID, INPUTS, encode_batch),
    EXPERT_ID: Encoding(EXPERT_ID, EXPERT_INPUTS, encode_expert_batch),
}
"""The known encodings, by name."""

ENCODING_IDS: Final = tuple(ENCODINGS)
"""The names of the known encodings, Tesauro's first."""


def get_encoding(encoding_id: str) -> Encoding:
    """Return the encoding called ``encoding_id``.

    :param encoding_id: A name from :data:`ENCODING_IDS`.
    :raises InvalidNetworkError: If no encoding has that name.

    >>> get_encoding("expert-v1").inputs
    229
    """
    try:
        return ENCODINGS[encoding_id]
    except KeyError:
        known = ", ".join(ENCODING_IDS)
        msg = f"no encoding is named {encoding_id!r}: choose from {known}"
        raise InvalidNetworkError(msg) from None
