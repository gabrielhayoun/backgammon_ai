"""The position key: GNU Backgammon's compact encoding of a position."""

import base64

from hypothesis import given
from strategies import boards, sides

from backgammon_engine.board import Board, flip, starting_board
from backgammon_engine.keys import position_key
from backgammon_engine.points import BAR, OFF, POINTS, SLOTS, Counts, counts_from
from backgammon_engine.side import Side
from backgammon_engine.variants import Variant, VariantName

ALL_OFF = counts_from({OFF: 15})
ONE_CHECKER = Variant(
    name=VariantName("one"), start_layout=counts_from({24: 1}), checkers_per_side=1
)


def decode(key: bytes, checkers: int) -> tuple[Counts, Counts]:
    """Read a key back into the counts of the side not on roll, then the side on roll.

    Each slot (points 1 to 24, then the bar) is a run of ones closed by a zero; the
    checkers that are not on the board are borne off.
    """
    bits = int.from_bytes(key, "little")
    sides: list[Counts] = []
    for _ in range(2):
        counts = [0] * SLOTS
        for slot in (*POINTS, BAR):
            while bits & 1:
                counts[slot] += 1
                bits >>= 1
            bits >>= 1  # the zero that closes the slot
        counts[OFF] = checkers - sum(counts)
        sides.append(tuple(counts))
    return sides[0], sides[1]


def test_the_start_position_has_gnu_backgammons_starting_key() -> None:
    key = position_key(starting_board(), Side.WHITE)

    assert key.hex() == "e073f00130e073f00130"
    # Its base64 form, without padding, is GNU Backgammon's starting Position ID.
    assert base64.b64encode(key).decode().rstrip("=") == "4HPwATDgc/ABMA"


def test_the_side_not_on_roll_comes_first() -> None:
    # White has one checker on the bar and everything else is borne off.
    board = Board(white=counts_from({BAR: 1, OFF: 14}), black=ALL_OFF)

    # White on roll: Black's 25 empty slots (bits 0 to 24), then White's 24 empty
    # points (bits 25 to 48), then White's bar: bit 49, the second bit of byte 6.
    assert position_key(board, Side.WHITE) == bytes((0, 0, 0, 0, 0, 0, 2, 0, 0, 0))
    # Black on roll: White comes first, and its bar is bit 24, the first of byte 3.
    assert position_key(board, Side.BLACK) == bytes((0, 0, 0, 1, 0, 0, 0, 0, 0, 0))


def test_a_board_with_every_checker_off_has_an_all_zero_key() -> None:
    board = Board(white=ALL_OFF, black=ALL_OFF)

    assert position_key(board, Side.WHITE) == bytes(10)


def test_the_key_length_follows_the_variants_checker_count() -> None:
    board = Board(
        white=ONE_CHECKER.start_layout,
        black=ONE_CHECKER.start_layout,
        variant=ONE_CHECKER,
    )

    # 2 x (1 checker + 25 slot separators) = 52 bits, in 7 bytes.
    assert len(position_key(board, Side.WHITE)) == 7


@given(boards(), sides)
def test_the_key_gives_back_the_board(board: Board, side: Side) -> None:
    key = position_key(board, side)
    checkers = board.variant.checkers_per_side

    assert len(key) == (2 * (checkers + 25) + 7) // 8
    assert decode(key, checkers) == (board.counts(side.opponent), board.counts(side))


@given(boards(), sides)
def test_the_other_side_on_the_flipped_board_has_the_same_key(
    board: Board, side: Side
) -> None:
    assert position_key(flip(board), side.opponent) == position_key(board, side)
