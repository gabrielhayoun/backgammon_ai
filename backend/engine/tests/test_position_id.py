"""GNU Backgammon's Position ID: the position key, in base64 (spec BG-11).

Every vector below was worked out by hand before the codec ran on it. The key writes
the side not on roll, then the side on roll: for each of its points 1 to 24 and then
its bar, one ``1`` bit per checker and a ``0`` bit to close the slot. The bits are
packed from the lowest bit of the first byte, padded with zero bytes to 10 bytes, and
written six bits at a time in base64, without the final ``==``.
"""

import base64

import pytest

from backgammon_engine.board import Board, starting_board
from backgammon_engine.codecs import decode_position_id, encode_position_id
from backgammon_engine.errors import InvalidPositionIdError, SharedPointError
from backgammon_engine.keys import position_key
from backgammon_engine.points import BAR, OFF, counts_from
from backgammon_engine.side import Side
from backgammon_engine.variants import STANDARD, Variant, VariantName

WHITE = Side.WHITE
BLACK = Side.BLACK

START = starting_board()

AFTER_THREE_ONE = Board(
    white=counts_from({24: 2, 13: 5, 8: 2, 6: 4, 5: 2}), black=STANDARD.start_layout
)
"""White has opened 3-1 as 8/5 6/5; Black has not moved yet."""

ALL_OFF = Board(white=counts_from({OFF: 15}), black=counts_from({OFF: 15}))

WHITE_ON_THE_BAR = Board(
    white=counts_from({BAR: 1, OFF: 14}), black=counts_from({OFF: 15})
)
"""One White checker on the bar; every other checker is borne off."""

ONE_CHECKER = Variant(
    name=VariantName("one"), start_layout=counts_from({24: 1}), checkers_per_side=1
)
ONE_CHECKER_START = starting_board(ONE_CHECKER)

SIXTEEN = Variant(
    name=VariantName("sixteen"),
    start_layout=counts_from({24: 2, 13: 5, 8: 3, 6: 6}),
    checkers_per_side=16,
)

VECTORS = [
    # Each side, from point 1: 00000 111110 0 1110 0000 111110 0000000000 110 0, that
    # is bits 5-9, 12-14, 20-24, 36 and 37 set: e0 73 f0 01 30. Both halves together,
    # in groups of six bits: 4HPw ATDg c/AB MA. GNU Backgammon's documented start.
    pytest.param(START, WHITE, "4HPwATDgc/ABMA", id="the start, White on roll"),
    pytest.param(START, BLACK, "4HPwATDgc/ABMA", id="the start, Black on roll"),
    # White first (not on roll): 0000 110 11110 0 110 0000 111110 0000000000 110 0,
    # bits 4, 5, 7-10, 13, 14, 20-24, 36 and 37: b0 67 f0 01 30; then Black's start,
    # e0 73 f0 01 30. b0 67 f0 is 101100 000110 011111 110000: s G f w.
    pytest.param(
        AFTER_THREE_ONE, BLACK, "sGfwATDgc/ABMA", id="after 3-1, Black on roll"
    ),
    # Black first this time: e0 73 f0 01 30 b0 67 f0 01 30. 01 30 b0 is 000000 010011
    # 000010 110000 (A T C w), and 67 f0 01 is 011001 111111 000000 000001 (Z / A B).
    pytest.param(
        AFTER_THREE_ONE, WHITE, "4HPwATCwZ/ABMA", id="after 3-1, White on roll"
    ),
    # No checker on the board: 50 zero bits, then zero padding.
    pytest.param(ALL_OFF, WHITE, "AAAAAAAAAAAAAA", id="every checker off"),
    # White on roll: Black's 25 empty slots (bits 0-24), White's 24 empty points (bits
    # 25-48), then White's bar: bit 49, the second bit of byte 6. 02 00 00 is 000000
    # 100000 000000 000000: A g A A.
    pytest.param(WHITE_ON_THE_BAR, WHITE, "AAAAAAAAAgAAAA", id="on the bar, on roll"),
    # Black on roll: White's bar is bit 24, the first bit of byte 3. 01 00 00 is
    # 000000 010000 000000 000000: A Q A A.
    pytest.param(
        WHITE_ON_THE_BAR, BLACK, "AAAAAQAAAAAAAA", id="on the bar, not on roll"
    ),
    # One checker a side on its 24-point: bit 23 (byte 2, 0x80) for the side not on
    # roll and bit 49 (byte 6, 0x02) for the side on roll; a 7-byte key, padded to 10.
    # 00 00 80 is A A C A.
    pytest.param(
        ONE_CHECKER_START, WHITE, "AACAAAAAAgAAAA", id="a one-checker variant"
    ),
]


@pytest.mark.parametrize(("board", "side", "position_id"), VECTORS)
def test_a_position_encodes_to_its_hand_derived_position_id(
    board: Board, side: Side, position_id: str
) -> None:
    assert encode_position_id(board, side) == position_id


def test_the_side_not_on_roll_comes_first_as_in_gnu_backgammon() -> None:
    # The asymmetric check of spec BG-11 Q002. Black, on roll, has not moved, so the
    # ID ends with the starting layout's half (...ATDgc/ABMA), as the IDs quoted for
    # replies to an opening move do; the other order would start with it instead.
    assert encode_position_id(AFTER_THREE_ONE, BLACK) == "sGfwATDgc/ABMA"
    assert encode_position_id(AFTER_THREE_ONE, WHITE) == "4HPwATCwZ/ABMA"


@pytest.mark.parametrize(
    ("board", "side"),
    [
        pytest.param(START, WHITE, id="the start"),
        pytest.param(AFTER_THREE_ONE, BLACK, id="after 3-1"),
        pytest.param(ONE_CHECKER_START, WHITE, id="a one-checker variant"),
    ],
)
def test_the_position_id_is_the_position_key_padded_to_ten_bytes(
    board: Board, side: Side
) -> None:
    # The codec writes the key BG-8 deduplicates plays with; it does not rebuild it.
    key = position_key(board, side)

    data = base64.b64decode(encode_position_id(board, side) + "==")

    assert data == key + bytes(10 - len(key))


def test_a_variant_with_more_than_15_checkers_has_no_position_id() -> None:
    board = Board(
        white=SIXTEEN.start_layout, black=SIXTEEN.start_layout, variant=SIXTEEN
    )

    with pytest.raises(
        InvalidPositionIdError,
        match="at most 15 checkers a side, and the sixteen variant has 16",
    ):
        encode_position_id(board, WHITE)


@pytest.mark.parametrize(("board", "side", "position_id"), VECTORS)
def test_a_hand_derived_position_id_decodes_to_its_position(
    board: Board, side: Side, position_id: str
) -> None:
    assert decode_position_id(position_id, side, board.variant) == board


def test_the_side_on_roll_gets_the_second_half_of_the_id() -> None:
    assert decode_position_id("sGfwATDgc/ABMA", BLACK) == AFTER_THREE_ONE
    assert decode_position_id("4HPwATCwZ/ABMA", WHITE) == AFTER_THREE_ONE


@pytest.mark.parametrize(
    ("position_id", "message"),
    [
        pytest.param(
            "4HPwATDgc/ABM",
            "a Position ID has 14 characters, not 13: '4HPwATDgc/ABM'",
            id="13 characters",
        ),
        pytest.param(
            "4HPwATDgc/ABMAA",
            "a Position ID has 14 characters, not 15",
            id="15 characters",
        ),
        pytest.param("", "a Position ID has 14 characters, not 0", id="empty"),
        pytest.param(
            "4HPwATDgc/ABMA==",
            "a Position ID has 14 characters, not 16",
            id="base64 padding",
        ),
        pytest.param(
            "4HPwATDgc-ABMA",
            "'4HPwATDgc-ABMA' is not a Position ID: '-', character 10, is not a "
            r"base64 character \(A-Z, a-z, 0-9, \+ and /\)",
            id="the URL-safe alphabet",
        ),
        pytest.param(
            "4HPwATDgc ABMA",
            "' ', character 10, is not a base64 character",
            id="a space",
        ),
        pytest.param(
            "\u00e9HPwATDgc/ABMA",
            "'\u00e9', character 1, is not a base64 character",
            id="a letter outside ASCII",
        ),
        pytest.param(
            # The last character holds bits 78 and 79 and four padding bits, which
            # must be zero: its index in the alphabet is a multiple of 16.
            "4HPwATDgc/ABMB",
            "its last character, 'B', sets padding bits after the 80 bits of the "
            "key; a Position ID ends with A, Q, g or w",
            id="padding bits",
        ),
        pytest.param(
            # All 80 bits set ("w" is 110000: bits 78 and 79, then zero padding): the
            # side not on roll piles checkers on its 1-point.
            "/////////////w",
            "is not a Position ID of the standard variant: the side not on roll has "
            "more checkers on the board than the 15 the variant has per side",
            id="too many checkers",
        ),
        pytest.param(
            # Fifty zero bits close both sides' slots; bit 50 (byte 6, 0x04) follows.
            # 04 00 00 is 000001 000000 000000 000000: B A A A.
            "AAAAAAAABAAAAA",
            "bits are set after both sides' 25 slots, where only zero padding may "
            "follow",
            id="a bit after the slots",
        ),
        pytest.param(
            # White on roll; Black first, one checker on its 24-point (bit 23, byte 2,
            # 0x80), then White, one checker on its 1-point (bit 26, byte 3, 0x04).
            # White's point 1 is Black's point 24.
            "AACABAAAAAAAAA",
            "'AACABAAAAAAAAA' is not a valid position: White's point 1 is Black's "
            "point 24, and both sides have checkers there",
            id="a point held by both sides",
        ),
    ],
)
def test_an_invalid_position_id_is_refused_with_a_clear_message(
    position_id: str, message: str
) -> None:
    with pytest.raises(InvalidPositionIdError, match=message):
        decode_position_id(position_id, WHITE)


def test_a_position_id_is_read_for_its_variants_checker_count() -> None:
    with pytest.raises(
        InvalidPositionIdError,
        match="the side not on roll has more checkers on the board than the 1 the "
        "variant has per side",
    ):
        decode_position_id("4HPwATDgc/ABMA", WHITE, ONE_CHECKER)


def test_no_position_id_is_read_for_a_variant_with_more_than_15_checkers() -> None:
    with pytest.raises(
        InvalidPositionIdError,
        match="at most 15 checkers a side, and the sixteen variant has 16",
    ):
        decode_position_id("AAAAAAAAAAAAAA", WHITE, SIXTEEN)


def test_a_board_error_is_chained_to_the_position_id_error() -> None:
    with pytest.raises(InvalidPositionIdError) as caught:
        decode_position_id("AACABAAAAAAAAA", WHITE)

    assert isinstance(caught.value.__cause__, SharedPointError)
