"""The fast generator: make and unmake, its plays, and its agreement with the oracle.

The round trips reach into the private search on purpose (spec BG-9, Q008): the
ticket asks for make and unmake to be tested, and a bookkeeping error shows up here
directly, instead of as a wrong play in the differential property. They use only the
search's constructor, ``make``, ``unmake`` and its two count lists.

The plays of the purpose-built positions below were worked out by hand. Both
generators must find them, written in canonical form and in canonical order, so a
mistake in a hand derivation fails against the oracle too.
"""

from collections.abc import Callable

import pytest
from builders import move, notation, position
from goldens import Golden, load_golden_file
from hypothesis import event, given
from hypothesis import strategies as st
from strategies import dice_rolls, double_rolls, one_die_positions, with_rolls

from backgammon_engine.board import Board, starting_board
from backgammon_engine.dice import Dice
from backgammon_engine.movegen import apply_move, apply_play, reference_plays
from backgammon_engine.movegen.fast import _Search, legal_plays
from backgammon_engine.play import CheckerMove, Play
from backgammon_engine.points import BAR, Counts
from backgammon_engine.side import Side

type Generator = Callable[[Board, Side, Dice], tuple[Play, ...]]
type Scenario = tuple[Board, Side, Dice]

GOLDENS = load_golden_file().goldens

GENERATORS = [
    pytest.param(reference_plays, id="reference"),
    pytest.param(legal_plays, id="fast"),
]
"""The generators that must find the hand-derived plays."""


def golden_id(golden: Golden) -> str:
    """Name a parametrised case after its golden."""
    return golden.id


def counts_of(board: Board, side: Side) -> tuple[Counts, Counts]:
    """Return the counts of ``side`` and of its opponent, as the search holds them."""
    return board.counts(side), board.counts(side.opponent)


def scratch(search: _Search) -> tuple[Counts, Counts]:
    """Return a snapshot of the search's scratch counts."""
    return tuple(search.mine), tuple(search.theirs)


# ------------------------------------------------------------------ make and unmake


@pytest.mark.parametrize(
    ("board", "side", "checker_move"),
    [
        pytest.param(
            position({13: 1, 1: 14}, {7: 1}),
            Side.WHITE,
            move(13, 7, 6, hit=True),
            id="a hit: the blot goes to the bar, then back to its point",
        ),
        pytest.param(
            position({BAR: 1, 1: 14}, {20: 1}),
            Side.WHITE,
            move(BAR, 20, 5, hit=True),
            id="an entry that hits",
        ),
        pytest.param(
            position({5: 1, 2: 1}),
            Side.WHITE,
            move(5, 0, 6),
            id="a bear-off with a higher die",
        ),
        pytest.param(
            position({13: 1, 1: 14}, {8: 1}, side=Side.BLACK),
            Side.BLACK,
            move(13, 8, 5, hit=True),
            id="black hits",
        ),
    ],
)
def test_make_gives_the_board_after_the_move_and_unmake_restores_it(
    board: Board, side: Side, checker_move: CheckerMove
) -> None:
    search = _Search(board, side)

    search.make(checker_move)
    assert scratch(search) == counts_of(apply_move(board, side, checker_move), side)

    search.unmake(checker_move)
    assert scratch(search) == counts_of(board, side)


@pytest.mark.parametrize("golden", GOLDENS, ids=golden_id)
def test_making_a_play_gives_its_board_and_unmaking_it_restores_the_start(
    golden: Golden,
) -> None:
    board, side = golden.board, golden.side
    for play in reference_plays(board, side, golden.dice):
        search = _Search(board, side)

        for checker_move in play.moves:
            search.make(checker_move)
        assert scratch(search) == counts_of(apply_play(board, side, play), side)

        for checker_move in reversed(play.moves):
            search.unmake(checker_move)
        assert scratch(search) == counts_of(board, side)


# ------------------------------------------------------------------ hand-derived plays

HAND_DERIVED = [
    pytest.param(
        starting_board(),
        Side.WHITE,
        Dice(6, 5),
        [
            "24/18 18/13",
            "24/18 13/8",
            "24/18 8/3",
            "13/7 13/8",
            "13/7 8/3",
            "13/7 7/2",
            "8/2 8/3",
        ],
        id="the 6-5 opening: 13/2 is written 13/7 7/2",
    ),
    pytest.param(
        position({13: 1, 12: 1, 1: 13}),
        Side.WHITE,
        Dice(2, 2),
        [
            "13/11 12/10 11/9 10/8",
            "13/11 12/10 11/9 9/7",
            "13/11 12/10 10/8 8/6",
            "13/11 11/9 9/7 7/5",
            "12/10 10/8 8/6 6/4",
        ],
        id="doubles: two checkers share four moves in many orders, one play each",
    ),
    pytest.param(
        position({13: 1, 12: 1, 1: 13}, side=Side.BLACK),
        Side.BLACK,
        Dice(2, 2),
        [
            "13/11 12/10 11/9 10/8",
            "13/11 12/10 11/9 9/7",
            "13/11 12/10 10/8 8/6",
            "13/11 11/9 9/7 7/5",
            "12/10 10/8 8/6 6/4",
        ],
        id="doubles: black, in its own numbering",
    ),
    pytest.param(
        position({BAR: 1, 13: 1, 1: 13}),
        Side.WHITE,
        Dice(3, 3),
        [
            "bar/22 22/19 19/16 16/13",
            "bar/22 22/19 19/16 13/10",
            "bar/22 22/19 13/10 10/7",
            "bar/22 13/10 10/7 7/4",
        ],
        id="doubles: enter first, then share three moves",
    ),
    pytest.param(
        position({13: 1, 10: 1, 1: 13}, {4: 2}),
        Side.WHITE,
        Dice(3, 3),
        ["13/10 10/7 10/7"],
        id="doubles: the 4-point is closed, so only three moves",
    ),
    pytest.param(
        position({6: 1, 4: 1}),
        Side.WHITE,
        Dice(6, 5),
        ["6/off 4/off(5)", "6/1 4/off(6)"],
        id="bear-off: once the 6 is off, the 4 is the highest point",
    ),
    pytest.param(
        position({7: 1, 5: 1}),
        Side.WHITE,
        Dice(5, 1),
        ["7/2 5/4", "7/2 2/1", "7/6 5/off"],
        id="bear-off: 7/6 brings the last checker home, then 5/off",
    ),
    pytest.param(
        position({5: 1}),
        Side.WHITE,
        Dice(6, 1),
        ["5/off(6)"],
        id="bear-off: the last checker goes off with the 6, the 1 is not needed",
    ),
    pytest.param(
        position({BAR: 1, 2: 1, 1: 1}),
        Side.WHITE,
        Dice(6, 5),
        ["bar/19 19/14"],
        id="bear-off: a hit checker must enter and come home first",
    ),
    pytest.param(
        position({13: 1, 9: 1, 1: 13}, {2: 2, 4: 2}),
        Side.WHITE,
        Dice(6, 5),
        ["13/8 9/3"],
        id="maximum dice: 13/7 leaves no 5, found before 13/8 9/3",
    ),
    pytest.param(
        position({13: 1, 10: 1, 1: 13}, {4: 2}),
        Side.WHITE,
        Dice(6, 3),
        ["13/7 10/7", "10/7 7/1"],
        id="maximum dice: 13/10 leaves no 6, found after 13/7 10/7",
    ),
    pytest.param(
        position({24: 1, 1: 14}, {13: 2}),
        Side.WHITE,
        Dice(6, 5),
        ["24/18"],
        id="higher die: either die but not both",
    ),
    pytest.param(
        position({24: 1, 1: 14}, {13: 2, 18: 2}),
        Side.WHITE,
        Dice(6, 5),
        ["24/19"],
        id="higher die: only the lower one can move",
    ),
    pytest.param(
        position({BAR: 1, 13: 2}, {19: 2, 21: 2}),
        Side.WHITE,
        Dice(6, 4),
        [""],
        id="no move: a dance",
    ),
    pytest.param(
        position({}), Side.WHITE, Dice(6, 5), [""], id="no move: every checker off"
    ),
    pytest.param(
        position({13: 1, 1: 14}, {10: 1, 5: 1}),
        Side.WHITE,
        Dice(5, 3),
        ["13/8 8/5*", "13/10* 10/5*"],
        id="hits: the same points, different blots hit",
    ),
    pytest.param(
        position({13: 1, 8: 1, 1: 13}, {7: 1}),
        Side.WHITE,
        Dice(6, 1),
        [
            "13/7* 8/7",
            "13/7* 7/6",
            "13/12 12/6",
            "13/12 8/2",
            "8/2 2/1",
            "8/7* 7/1",
        ],
        id="hits: the first checker to land on the blot hits it",
    ),
]


@pytest.mark.parametrize("generator", GENERATORS)
@pytest.mark.parametrize(("board", "side", "dice", "expected"), HAND_DERIVED)
def test_the_generators_find_the_hand_derived_plays_in_canonical_order(
    generator: Generator, board: Board, side: Side, dice: Dice, expected: list[str]
) -> None:
    plays = generator(board, side, dice)

    assert [notation(play.moves) for play in plays] == expected


# ------------------------------------------------------------------ the differential


@given(st.one_of(with_rolls(dice_rolls), with_rolls(double_rolls), one_die_positions()))
def test_differential_the_fast_generator_returns_exactly_the_reference_plays(
    scenario: Scenario,
) -> None:
    # The same plays, written with the same moves, in the same order (spec BG-9, Q010).
    board, side, dice = scenario
    event("a double" if dice.is_double else "not a double")

    assert legal_plays(board, side, dice) == reference_plays(board, side, dice)
