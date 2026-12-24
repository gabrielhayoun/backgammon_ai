"""GNU Backgammon's Match ID: the bit fields of a match state (spec BG-11).

The vectors were worked out by hand from the field table of GNU Backgammon's manual
(spec BG-11, M003) before the codec ran on them. The table is restated below as
:data:`LAYOUT`, independently of the codec, to read and write single fields: bit ``i``
is bit ``i % 8`` of byte ``i // 8``, and 9 bytes are 12 base64 characters. White is
player 0 and Black player 1 (spec BG-11, Q003).
"""

import base64
from dataclasses import replace
from typing import Final

import pytest
from match_builders import (
    BLACK,
    FIVE_POINTS,
    JACOBY,
    MONEY,
    ONE_POINT,
    WHITE,
    black_to_roll,
    create,
    game_on,
    opened,
    position_id_of,
    run,
    through_the_ids,
    with_cube,
)

from backgammon_engine.board import Board, starting_board
from backgammon_engine.codecs import decode_match_id, encode_match_id
from backgammon_engine.cube import Cube
from backgammon_engine.dice import Dice
from backgammon_engine.errors import (
    InvalidMatchIdError,
    InvalidPositionIdError,
    InvalidStateError,
)
from backgammon_engine.match.commands import (
    Forfeit,
    OfferDouble,
    OfferResignation,
    Roll,
    TakeDouble,
)
from backgammon_engine.points import counts_from
from backgammon_engine.state import (
    CrawfordStatus,
    GameState,
    MatchSettings,
    MatchState,
    Phase,
    Score,
    WinLevel,
)
from backgammon_engine.variants import STANDARD

LAYOUT: Final = {
    "cube": (0, 4),
    "owner": (4, 2),
    "on_roll": (6, 1),
    "crawford": (7, 1),
    "game_state": (8, 3),
    "turn": (11, 1),
    "double": (12, 1),
    "resignation": (13, 2),
    "first_die": (15, 3),
    "second_die": (18, 3),
    "length": (21, 15),
    "score_0": (36, 15),
    "score_1": (51, 15),
    "no_jacoby": (66, 1),
    "unused": (67, 5),
}
"""Each field's first bit and width, from GNU Backgammon's manual (bits from 0)."""


def fields(match_id: str) -> dict[str, int]:
    """Read every field of a Match ID, with the test's own layout."""
    value = int.from_bytes(base64.b64decode(match_id), "little")
    return {
        name: value >> offset & ((1 << width) - 1)
        for name, (offset, width) in LAYOUT.items()
    }


def pack(**values: int) -> str:
    """Write a Match ID from field values; the fields not given are zero."""
    value = 0
    for name, number in values.items():
        offset, width = LAYOUT[name]
        assert 0 <= number < 1 << width, (name, number)
        value |= number << offset
    return base64.b64encode(value.to_bytes(9, "little")).decode("ascii")


NINE_POINTS = MatchSettings(length=9, crawford=True, jacoby=False)
START = starting_board()

DOCUMENTED = MatchState(
    settings=NINE_POINTS,
    phase=Phase.AWAITING_PLAY,
    score=Score(white=2, black=4),
    game=GameState(
        board=START, turn=BLACK, cube=Cube(value=2, owner=WHITE), dice=Dice(5, 2)
    ),
    game_number=1,
)
"""The manual's example: a 9-point match at 2-4, player 0 (White) owns a 2-cube, and
player 1 (Black) has rolled 5-2."""

WHITE_GAMMONED_BLACK = Board(white=counts_from({0: 15}), black=STANDARD.start_layout)
"""White has borne off every checker; Black has borne none off."""

VECTORS = [
    # The manual's example, bit 0 first: cube 1000 (log2 of 2), owner 00 (player 0),
    # on roll 1, Crawford 0, game state 100 (playing), turn 1, double 0, resignation
    # 00, dice 101 and 010 (5 and 2), length 100100000000000 (9), scores
    # 010000000000000 (2) and 001000000000000 (4). Bytes 41 89 2a 01 20 00 20 00 00;
    # 41 89 2a is 010000 011000 100100 101010: Q Y k q.
    pytest.param(DOCUMENTED, "QYkqASAAIAAA", id="the manual's example"),
    # Black to roll after White's 3-1 in a 5-point match: owner 3 (bits 4 and 5), on
    # roll 1 (bit 6): 0x70; playing (bit 8) and turn 1 (bit 11): 0x09; length 5 (bits
    # 21 and 23): 0xa0. 70 09 a0 is 011100 000000 100110 100000: c A m g.
    pytest.param(black_to_roll(), "cAmgAAAAAAAA", id="Black to roll"),
    # A money session, Black to roll: the same, with length 0. 70 09 00 is c A k A.
    pytest.param(
        game_on(START, turn=BLACK, settings=JACOBY),
        "cAkAAAAAAAAA",
        id="money with the Jacoby rule",
    ),
    # Without the Jacoby rule, bit 66 (byte 8, 0x04) is set: 00 00 04 is A A A E.
    pytest.param(
        game_on(START, turn=BLACK, settings=MONEY),
        "cAkAAAAAAAAE",
        id="money without the Jacoby rule",
    ),
    # White doubles: owner 3: 0x30; playing, turn 1 (Black answers), double (bit 12):
    # 0x19; length 5: 0xa0. 30 19 a0 is 001100 000001 100110 100000: M B m g.
    pytest.param(
        run(game_on(START), OfferDouble(side=WHITE)), "MBmgAAAAAAAA", id="White doubles"
    ),
    # White offers a gammon after rolling 3-1: 0x30; playing, turn 1, resignation 2
    # (bit 14), first die 3 (bits 15 and 16): 0xc9, then bit 16 (0x01), second die 1
    # (bit 18, 0x04) and length 5 (0xa0): 0xa5. 30 c9 a5 is 001100 001100 100110
    # 100101: M M m l.
    pytest.param(
        run(opened(), OfferResignation(side=WHITE, level=WinLevel.GAMMON)),
        "MMmlAAAAAAAA",
        id="White resigns a gammon after rolling",
    ),
    # The Crawford game at 4-2, Black to roll: owner, on roll and Crawford (bit 7):
    # 0xf0; 0x09; 0xa0; White's 4 is bit 38 (byte 4, 0x40) and Black's 2 bit 52 (byte
    # 6, 0x10). f0 09 a0 is 8 A m g; 00 40 00 is A E A A; 10 00 00 is E A A A.
    pytest.param(
        replace(
            game_on(START, turn=BLACK),
            score=Score(white=4, black=2),
            crawford=CrawfordStatus.CRAWFORD,
        ),
        "8AmgAEAAEAAA",
        id="the Crawford game",
    ),
    # A new 5-point match: no game (game state 0), a centred cube, player 0: 0x30;
    # 0x00; 0xa0. 30 00 a0 is 001100 000000 000010 100000: M A C g.
    pytest.param(create(), "MACgAAAAAAAA", id="a new match"),
    # White has won a gammon (2-0) and Black would be on roll: 0x70; game over (bit 9)
    # and turn 1: 0x0a; 0xa0; White's 2 is bit 37 (byte 4, 0x20). 70 0a a0 is c A q g;
    # 00 20 00 is A C A A.
    pytest.param(
        MatchState(
            settings=FIVE_POINTS,
            phase=Phase.GAME_OVER,
            score=Score(white=2),
            game=GameState(board=WHITE_GAMMONED_BLACK, turn=BLACK),
            game_number=1,
        ),
        "cAqgACAAAAAA",
        id="a finished game",
    ),
]


@pytest.mark.parametrize(("state", "match_id"), VECTORS)
def test_a_match_state_encodes_to_its_hand_derived_match_id(
    state: MatchState, match_id: str
) -> None:
    assert encode_match_id(state) == match_id


# --------------------------------------------------------------------- the fields

BASE: Final = {
    "owner": 3,
    "on_roll": 1,
    "game_state": 1,
    "turn": 1,
    "length": 5,
}
"""The fields of :func:`black_to_roll`: Black on roll before rolling, 0-0 in a 5-point
match, the cube centred at 1."""


FIELD_CASES = [
    pytest.param(black_to_roll(), {}, id="the base: Black to roll"),
    pytest.param(
        run(black_to_roll(), Roll(side=BLACK, dice=Dice(6, 5))),
        {"first_die": 6, "second_die": 5},
        id="dice as rolled",
    ),
    pytest.param(
        run(black_to_roll(), Roll(side=BLACK, dice=Dice(5, 6))),
        {"first_die": 5, "second_die": 6},
        id="dice in the other order",
    ),
    pytest.param(
        opened(),
        {"on_roll": 0, "turn": 0, "first_die": 3, "second_die": 1},
        id="White is player 0",
    ),
    pytest.param(
        run(black_to_roll(), OfferDouble(side=BLACK)),
        {"double": 1, "turn": 0},
        id="Black doubles, White answers",
    ),
    pytest.param(
        run(black_to_roll(), OfferDouble(side=BLACK), TakeDouble(side=WHITE)),
        {"cube": 1, "owner": 0},
        id="White took: a 2-cube owned by player 0",
    ),
    pytest.param(
        run(
            black_to_roll(),
            OfferResignation(side=BLACK, level=WinLevel.BACKGAMMON),
        ),
        {"resignation": 3, "turn": 0},
        id="Black resigns a backgammon before rolling",
    ),
    pytest.param(
        run(black_to_roll(), OfferResignation(side=BLACK, level=WinLevel.SINGLE)),
        {"resignation": 1, "turn": 0},
        id="Black resigns a single game",
    ),
    pytest.param(
        with_cube(black_to_roll(), Cube(value=2)),
        {"cube": 1},
        id="a centred cube at 2",
    ),
    pytest.param(
        with_cube(black_to_roll(), Cube(value=64, owner=BLACK)),
        {"cube": 6, "owner": 1},
        id="a 64-cube owned by player 1",
    ),
    pytest.param(
        replace(black_to_roll(), score=Score(white=3, black=1)),
        {"score_0": 3, "score_1": 1},
        id="the scores, White's first",
    ),
    pytest.param(
        replace(
            black_to_roll(),
            settings=MatchSettings(length=7, crawford=False, jacoby=False),
        ),
        {"length": 7},
        id="the length",
    ),
    pytest.param(
        replace(black_to_roll(), settings=JACOBY),
        {"length": 0},
        id="a money session",
    ),
    pytest.param(
        replace(black_to_roll(), settings=MONEY),
        {"length": 0, "no_jacoby": 1},
        id="a money session without the Jacoby rule",
    ),
    pytest.param(
        replace(black_to_roll(), phase=Phase.GAME_OVER, score=Score(white=1)),
        {"game_state": 2, "score_0": 1},
        id="a finished game",
    ),
    pytest.param(
        replace(
            black_to_roll(),
            phase=Phase.MATCH_OVER,
            score=Score(white=6),
            winner=WHITE,
        ),
        {"game_state": 2, "score_0": 6},
        id="a finished match",
    ),
    pytest.param(
        create(),
        {"on_roll": 0, "turn": 0, "game_state": 0},
        id="no game yet",
    ),
]
"""One change at a time from the base, with the fields it sets."""


@pytest.mark.parametrize(("state", "changed"), FIELD_CASES)
def test_each_part_of_the_state_goes_to_its_field(
    state: MatchState, changed: dict[str, int]
) -> None:
    expected = dict.fromkeys(LAYOUT, 0) | BASE | changed

    assert fields(encode_match_id(state)) == expected


# --------------------------------------------------------------------- the limits

LONGEST: Final = 32767
"""The largest length or score a 15-bit field holds."""


def test_the_largest_length_scores_and_cube_fit() -> None:
    settings = MatchSettings(
        length=LONGEST, crawford=False, jacoby=False, max_cube=32768
    )
    state = replace(
        with_cube(game_on(START, settings=settings), Cube(value=32768, owner=WHITE)),
        score=Score(white=LONGEST, black=LONGEST),
    )

    read = fields(encode_match_id(state))

    assert (read["cube"], read["length"], read["score_0"], read["score_1"]) == (
        15,
        LONGEST,
        LONGEST,
        LONGEST,
    )


@pytest.mark.parametrize(
    ("state", "message"),
    [
        pytest.param(
            game_on(
                START,
                settings=MatchSettings(
                    length=LONGEST + 1, crawford=False, jacoby=False
                ),
            ),
            "a Match ID holds a match length up to 32767 points, not 32768",
            id="a longer match",
        ),
        pytest.param(
            replace(black_to_roll(), score=Score(black=LONGEST + 1)),
            "a Match ID holds scores up to 32767 points, and Black has 32768",
            id="a higher score",
        ),
        pytest.param(
            with_cube(
                game_on(
                    START,
                    settings=MatchSettings(
                        length=None, crawford=False, jacoby=False, max_cube=65536
                    ),
                ),
                Cube(value=65536, owner=BLACK),
            ),
            r"a Match ID holds a cube up to 32768 \(2 to the 15th\), not 65536",
            id="a larger cube",
        ),
    ],
)
def test_a_value_outside_the_fields_has_no_match_id(
    state: MatchState, message: str
) -> None:
    with pytest.raises(InvalidMatchIdError, match=message):
        encode_match_id(state)


# --------------------------------------------------------------------- decoding


@pytest.mark.parametrize(("state", "match_id"), VECTORS)
def test_a_hand_derived_match_id_decodes_to_its_state(
    state: MatchState, match_id: str
) -> None:
    decoded = decode_match_id(
        match_id,
        position_id_of(state),
        settings=state.settings,
        game_number=state.game_number,
    )

    assert decoded == state


def test_the_manuals_example_decodes_with_the_default_settings() -> None:
    decoded = decode_match_id("QYkqASAAIAAA", "4HPwATDgc/ABMA")

    assert decoded == DOCUMENTED
    assert decoded.settings == MatchSettings(length=9, crawford=True, jacoby=False)


@pytest.mark.parametrize(
    "state", [pytest.param(case.values[0], id=case.id) for case in FIELD_CASES]
)
def test_each_field_decodes_back_to_the_state(state: MatchState) -> None:
    assert through_the_ids(state) == state


# --------------------------------------------------------------------- refusals

BLACK_TO_ROLL: Final = "sGfwATDgc/ABMA"
"""The Position ID of :func:`black_to_roll`, with Black on roll."""

PLAYING_FIVE: Final = BASE
NOT_YET: Final = {"owner": 3, "length": 5}
"""No game yet in a 5-point match: the only valid fields of game state 0."""
FINISHED: Final = BASE | {"game_state": 2}
"""A finished game in a 5-point match, Black on roll."""


@pytest.mark.parametrize(
    ("match_id", "message"),
    [
        pytest.param(
            "cAmgAAAAAAA",
            "a Match ID has 12 characters, not 11: 'cAmgAAAAAAA'",
            id="11 characters",
        ),
        pytest.param(
            "cAmgAAAAAAAAA", "a Match ID has 12 characters, not 13", id="13 characters"
        ),
        pytest.param(
            "cAmgAAAAAAA=",
            "'cAmgAAAAAAA=' is not a Match ID: '=', character 12, is not a base64 "
            "character",
            id="padding",
        ),
        pytest.param(
            pack(**PLAYING_FIVE, unused=1),
            "its last five bits, 67 to 71, are unused and must be zero",
            id="an unused bit",
        ),
        pytest.param(
            pack(**PLAYING_FIVE | {"owner": 2}),
            r"the cube's owner is 2: a Match ID gives 0 \(player 0, White\), 1 "
            r"\(player 1, Black\) or 3 \(centred\)",
            id="no owner 2",
        ),
        pytest.param(
            pack(**FINISHED | {"game_state": 3}),
            r"it records a game ended by a resignation \(game state 3\); a match "
            "state does not record how a game ended, so only game states 0, 1 and 2 "
            "are read",
            id="a resigned game",
        ),
        pytest.param(
            pack(**FINISHED | {"game_state": 4}),
            r"a game ended by a dropped double \(game state 4\)",
            id="a dropped double",
        ),
        pytest.param(
            pack(**FINISHED | {"game_state": 5}),
            "game state 5 is not one of GNU Backgammon's: 0, no game; 1, playing; 2, "
            "game over; 3, resigned; 4, dropped",
            id="no game state 5",
        ),
        pytest.param(
            pack(**PLAYING_FIVE, first_die=7, second_die=1),
            "a die shows 1 to 6, or 0 before the roll, not 7",
            id="a die of 7",
        ),
        pytest.param(
            pack(**PLAYING_FIVE, first_die=3),
            "one die is rolled and the other is not: 3 and 0",
            id="one die",
        ),
        pytest.param(
            pack(**NOT_YET, first_die=3, second_die=1),
            r"with no game \(game state 0\), the cube is centred at 1, player 0 is on "
            "roll and to act, and nothing is offered or rolled",
            id="no game, with dice",
        ),
        pytest.param(
            pack(**NOT_YET, double=1),
            r"with no game \(game state 0\)",
            id="no game, with a double",
        ),
        pytest.param(
            pack(**NOT_YET | {"owner": 0}),
            r"with no game \(game state 0\)",
            id="no game, with an owned cube",
        ),
        pytest.param(
            pack(**NOT_YET, cube=1),
            r"with no game \(game state 0\)",
            id="no game, with a 2-cube",
        ),
        pytest.param(
            pack(**NOT_YET, on_roll=1, turn=1),
            r"with no game \(game state 0\)",
            id="no game, with player 1 on roll",
        ),
        pytest.param(
            pack(**PLAYING_FIVE | {"turn": 0}, double=1, resignation=1),
            "a double and a resignation are offered at once",
            id="two offers",
        ),
        pytest.param(
            pack(**PLAYING_FIVE | {"turn": 0}, double=1, first_die=3, second_die=1),
            "a double is offered before rolling, so there are no dice, not 3 and 1",
            id="a double with dice",
        ),
        pytest.param(
            pack(**PLAYING_FIVE, double=1),
            "player 1, on roll, has made an offer, so player 0 must act to answer it, "
            "not player 1",
            id="the offer answered by its maker",
        ),
        pytest.param(
            pack(**PLAYING_FIVE | {"turn": 0}),
            "with nothing offered, player 1, on roll, must act, not player 0",
            id="the turn of the side not on roll",
        ),
        pytest.param(
            pack(**FINISHED, first_die=3, second_die=1),
            r"a finished game \(game state 2\) has nothing offered or rolled, and the "
            "player on roll acts",
            id="a finished game with dice",
        ),
        pytest.param(
            pack(**FINISHED, resignation=1),
            r"a finished game \(game state 2\)",
            id="a finished game with an offer",
        ),
        pytest.param(
            pack(**FINISHED | {"turn": 0}),
            r"a finished game \(game state 2\)",
            id="a finished game, the other player to act",
        ),
        pytest.param(
            pack(**PLAYING_FIVE, no_jacoby=1),
            r"its Jacoby flag \(bit 66\) is set, but the Jacoby rule only applies to "
            "money sessions, and this is a 5-point match",
            id="the Jacoby flag in a match",
        ),
        pytest.param(
            pack(**FINISHED, score_0=5, score_1=6),
            "both sides have reached the match's 5 points: White has 5 and Black 6",
            id="two winners",
        ),
    ],
)
def test_an_invalid_match_id_is_refused_with_a_clear_message(
    match_id: str, message: str
) -> None:
    with pytest.raises(InvalidMatchIdError, match=message):
        decode_match_id(match_id, BLACK_TO_ROLL)


def test_a_match_id_with_a_game_needs_its_position_id() -> None:
    with pytest.raises(
        InvalidMatchIdError,
        match="'cAmgAAAAAAAA' records a game, whose board comes from its Position ID: "
        "pass position_id",
    ):
        decode_match_id("cAmgAAAAAAAA")


def test_the_position_ids_own_error_comes_through() -> None:
    with pytest.raises(InvalidPositionIdError, match="has 14 characters"):
        decode_match_id("cAmgAAAAAAAA", "sGfw")


# --------------------------------------------------------------------- settings


def test_the_default_settings_of_a_match() -> None:
    decoded = decode_match_id("cAmgAAAAAAAA", BLACK_TO_ROLL)

    assert decoded.settings == MatchSettings(length=5, crawford=True, jacoby=False)
    assert decoded.game_number == 1
    assert decoded == black_to_roll()


@pytest.mark.parametrize(
    ("match_id", "jacoby"),
    [
        pytest.param("cAkAAAAAAAAA", True, id="with the Jacoby rule"),
        pytest.param("cAkAAAAAAAAE", False, id="without it"),
    ],
)
def test_the_default_settings_of_a_money_session(match_id: str, jacoby: bool) -> None:
    decoded = decode_match_id(match_id, "4HPwATDgc/ABMA")

    assert decoded.settings == MatchSettings(length=None, crawford=False, jacoby=jacoby)


def test_no_game_means_game_number_0_by_default() -> None:
    assert decode_match_id("MACgAAAAAAAA").game_number == 0


def test_given_settings_supply_what_the_match_id_lacks() -> None:
    settings = MatchSettings(length=5, crawford=False, jacoby=False, max_cube=8)

    decoded = decode_match_id(
        "cAmgAAAAAAAA", BLACK_TO_ROLL, settings=settings, game_number=7
    )

    assert decoded.settings is settings
    assert decoded.game_number == 7


@pytest.mark.parametrize(
    ("match_id", "settings", "message"),
    [
        pytest.param(
            "cAmgAAAAAAAA",
            MatchSettings(length=7, crawford=True, jacoby=False),
            "'cAmgAAAAAAAA' describes a 5-point match, but the settings describe a "
            "7-point match",
            id="another length",
        ),
        pytest.param(
            "cAkAAAAAAAAA",
            FIVE_POINTS,
            "describes a money session, but the settings describe a 5-point match",
            id="a money session read as a match",
        ),
        pytest.param(
            "cAmgAAAAAAAA",
            JACOBY,
            "describes a 5-point match, but the settings describe a money session",
            id="a match read as a money session",
        ),
        pytest.param(
            "cAkAAAAAAAAA",
            MONEY,
            "uses the Jacoby rule, but the settings do not",
            id="the Jacoby rule, not in the settings",
        ),
        pytest.param(
            "cAkAAAAAAAAE",
            JACOBY,
            "does not use the Jacoby rule, but the settings do",
            id="the settings' Jacoby rule, not in the ID",
        ),
    ],
)
def test_settings_that_disagree_with_the_match_id_are_refused(
    match_id: str, settings: MatchSettings, message: str
) -> None:
    with pytest.raises(InvalidMatchIdError, match=message):
        decode_match_id(match_id, BLACK_TO_ROLL, settings=settings)


@pytest.mark.parametrize(
    ("match_id", "settings", "message"),
    [
        pytest.param(
            pack(**BASE, crawford=1),
            MatchSettings(length=5, crawford=False, jacoby=False),
            "CRAWFORD needs a match with the Crawford rule",
            id="the Crawford flag without the rule",
        ),
        pytest.param(
            pack(**BASE | {"length": 0}, crawford=1),
            None,
            "CRAWFORD needs a match with the Crawford rule",
            id="the Crawford flag in a money session",
        ),
        pytest.param(
            pack(**BASE | {"owner": 0}, crawford=1, cube=1),
            None,
            "nobody doubles in the Crawford game",
            id="a cube in the Crawford game",
        ),
        pytest.param(
            pack(**BASE | {"owner": 0}, cube=7),
            None,
            "the cube is at 128, above the maximum of 64",
            id="a cube above the maximum",
        ),
    ],
)
def test_a_match_id_that_breaks_the_states_rules_is_refused(
    match_id: str, settings: MatchSettings | None, message: str
) -> None:
    with pytest.raises(InvalidMatchIdError, match=message) as caught:
        decode_match_id(match_id, BLACK_TO_ROLL, settings=settings)

    assert isinstance(caught.value.__cause__, InvalidStateError)
    assert "does not decode to a valid match state with these settings" in str(
        caught.value
    )


def test_a_negative_game_number_is_refused() -> None:
    with pytest.raises(InvalidMatchIdError, match="counts the games started"):
        decode_match_id("cAmgAAAAAAAA", BLACK_TO_ROLL, game_number=-1)


def test_a_position_id_given_with_no_game_is_checked_but_not_kept() -> None:
    assert decode_match_id("MACgAAAAAAAA", "4HPwATDgc/ABMA") == create()
    with pytest.raises(InvalidPositionIdError):
        decode_match_id("MACgAAAAAAAA", "4HPwATDgc/ABMB")


def test_the_largest_values_decode_back() -> None:
    settings = MatchSettings(
        length=LONGEST, crawford=False, jacoby=False, max_cube=32768
    )
    state = replace(
        with_cube(game_on(START, settings=settings), Cube(value=32768, owner=WHITE)),
        score=Score(white=LONGEST, black=LONGEST),
    )

    assert through_the_ids(state) == state


# --------------------------------------------------------------------- what is lost


def test_a_forfeit_is_not_in_the_match_id() -> None:
    # Both decode as GAME_OVER: the format has no forfeit (spec BG-11 Q009).
    for state in (
        run(black_to_roll(), Forfeit(side=BLACK)),
        run(create(), Forfeit(side=WHITE)),
    ):
        assert state.phase is Phase.MATCH_OVER

        assert through_the_ids(state) == replace(
            state, phase=Phase.GAME_OVER, winner=None
        )


def test_the_game_over_before_the_crawford_game_reads_as_post_crawford() -> None:
    # White's last game brought it to 4 points of 5: the next game will be the
    # Crawford game, and the state's status is still NONE. GNU Backgammon reads a
    # side at length - 1 without the Crawford flag as post-Crawford (spec BG-11 Q008).
    state = replace(black_to_roll(), phase=Phase.GAME_OVER, score=Score(white=4))

    assert through_the_ids(state) == replace(
        state, crawford=CrawfordStatus.POST_CRAWFORD
    )


def test_a_match_won_after_the_crawford_game_may_lose_its_status() -> None:
    # The leader won a post-Crawford game from 4-2: no side is left at 4 points.
    state = replace(
        black_to_roll(),
        phase=Phase.MATCH_OVER,
        score=Score(white=5, black=2),
        crawford=CrawfordStatus.POST_CRAWFORD,
        winner=WHITE,
    )

    assert through_the_ids(state) == replace(state, crawford=CrawfordStatus.NONE)


@pytest.mark.parametrize(
    "state",
    [
        pytest.param(
            replace(
                black_to_roll(),
                score=Score(white=4, black=3),
                crawford=CrawfordStatus.POST_CRAWFORD,
            ),
            id="a post-Crawford game",
        ),
        pytest.param(
            replace(
                black_to_roll(),
                phase=Phase.MATCH_OVER,
                score=Score(white=4, black=5),
                crawford=CrawfordStatus.POST_CRAWFORD,
                winner=BLACK,
            ),
            id="a post-Crawford match won by the trailer",
        ),
        pytest.param(
            replace(black_to_roll(), settings=ONE_POINT),
            id="a one-point match, both sides at length - 1",
        ),
        pytest.param(
            replace(
                black_to_roll(),
                settings=MatchSettings(length=5, crawford=False, jacoby=False),
                score=Score(white=4),
            ),
            id="no Crawford rule",
        ),
    ],
)
def test_the_crawford_status_of_a_game_in_play_round_trips(
    state: MatchState,
) -> None:
    assert through_the_ids(state) == state
