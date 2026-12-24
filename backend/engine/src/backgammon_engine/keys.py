"""Position keys: GNU Backgammon's compact, comparable encoding of a position.

Two plays that end in the same position are the same play, and the engine compares
positions by their key (ADR-003). The key is the bit string that GNU Backgammon's
Position ID encodes in base64, so the codecs build on it instead of repeating it.

For each side, the side not on roll first, the key walks the side's points 1 to 24
and then its bar, writing a ``1`` bit for every checker on the slot and a ``0`` bit to
close the slot. Borne-off checkers are not written: the variant's checker count
implies them. The bits are packed from the lowest bit of the first byte upwards,
which gives GNU Backgammon's 10-byte key for standard backgammon.
"""

from typing import Final, NewType

from backgammon_engine.board import Board
from backgammon_engine.points import BAR, POINTS
from backgammon_engine.side import Side

__all__ = ["PositionKey", "position_key"]

PositionKey = NewType("PositionKey", bytes)
"""GNU Backgammon's key of a position, for one side on roll.

Two boards of the same variant have equal keys for the same side on roll exactly
when they are equal.
"""

_KEY_SLOTS: Final = (*POINTS, BAR)
"""The slots the key records for each side: points 1 to 24, then the bar."""

_BITS_PER_BYTE: Final = 8


def position_key(board: Board, side: Side) -> PositionKey:
    """Return GNU Backgammon's key of ``board`` with ``side`` on roll.

    :param board: The position.
    :param side: The side on roll; the key writes its opponent's checkers first.
    :return: The key: 10 bytes for standard backgammon, and
        ``ceil((2 * checkers_per_side + 50) / 8)`` bytes for any variant.

    >>> from backgammon_engine.board import starting_board
    >>> position_key(starting_board(), Side.WHITE).hex()
    'e073f00130e073f00130'

    Encoded in base64, the key is GNU Backgammon's Position ID:

    >>> import base64
    >>> base64.b64encode(position_key(starting_board(), Side.WHITE)).decode()
    '4HPwATDgc/ABMA=='
    """
    bits: list[int] = []
    for counts in (board.counts(side.opponent), board.counts(side)):
        for slot in _KEY_SLOTS:
            bits += [1] * counts[slot] + [0]
    value = sum(bit << index for index, bit in enumerate(bits))
    longest = 2 * (board.variant.checkers_per_side + len(_KEY_SLOTS))
    size = -(-longest // _BITS_PER_BYTE)  # rounded up to whole bytes
    return PositionKey(value.to_bytes(size, "little"))
