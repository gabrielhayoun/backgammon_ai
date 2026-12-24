"""The reference rules for one checker move: what a side may do with one die.

Positions are built from the mover's point of view with ``builders.position``: every
checker that is not placed is borne off, and opposing checkers are placed on the
mover's point numbers.
"""

from collections.abc import Mapping

import pytest
from builders import move, notation, position

from backgammon_engine.board import Board, starting_board
from backgammon_engine.dice import DieFace
from backgammon_engine.errors import IllegalMoveError
from backgammon_engine.movegen import apply_move, apply_play, legal_moves
from backgammon_engine.play import CheckerMove, Play
from backgammon_engine.points import BAR, OFF
from backgammon_engine.side import Side

# --------------------------------------------------------------------- legal moves


@pytest.mark.parametrize(
    ("die", "expected"),
    [
        pytest.param(1, "24/23 8/7 6/5", id="1: Black holds White's 12-point"),
        pytest.param(2, "24/22 13/11 8/6 6/4", id="2"),
        pytest.param(3, "24/21 13/10 8/5 6/3", id="3"),
        pytest.param(4, "24/20 13/9 8/4 6/2", id="4"),
        pytest.param(5, "13/8 8/3", id="5: Black holds White's 19 and 1 points"),
        pytest.param(6, "24/18 13/7 8/2", id="6: no bearing off from the start"),
    ],
)
def test_the_opening_moves_of_each_die(die: DieFace, expected: str) -> None:
    assert notation(legal_moves(starting_board(), Side.WHITE, die)) == expected


@pytest.mark.parametrize(
    ("die", "expected"),
    [
        pytest.param(3, "", id="two opposing checkers close the point"),
        pytest.param(2, "10/8*", id="a single opposing checker is hit"),
        pytest.param(4, "10/6", id="an empty point is open"),
    ],
)
def test_closed_points_and_blots(die: DieFace, expected: str) -> None:
    board = position({10: 1, 1: 3}, {7: 2, 8: 1})

    assert notation(legal_moves(board, Side.WHITE, die)) == expected


@pytest.mark.parametrize(
    ("die", "expected"),
    [
        pytest.param(5, "", id="the entry point is closed: nothing moves"),
        pytest.param(3, "bar/22*", id="entering can hit"),
        pytest.param(6, "bar/19", id="only the checker on the bar moves"),
    ],
)
def test_a_checker_on_the_bar_enters_before_anything_else(
    die: DieFace, expected: str
) -> None:
    board = position({BAR: 1, 13: 2}, {20: 2, 22: 1})

    assert notation(legal_moves(board, Side.WHITE, die)) == expected


@pytest.mark.parametrize(
    ("mine", "die", "expected"),
    [
        pytest.param({6: 1, 3: 1}, 6, "6/off", id="the exact die"),
        pytest.param({6: 1, 3: 1}, 3, "6/3 3/off", id="exact, or inside the board"),
        pytest.param(
            {6: 1, 3: 1}, 5, "6/1", id="a higher die cannot bear off a lower checker"
        ),
        pytest.param(
            {4: 1, 2: 1}, 6, "4/off(6)", id="a higher die from the highest point"
        ),
        pytest.param({4: 1, 2: 1}, 3, "4/1", id="the 2 is not the highest point"),
        pytest.param({4: 1, 2: 1}, 2, "4/2 2/off", id="the 2 bears off exactly"),
        pytest.param({7: 1, 3: 1}, 3, "7/4", id="not while a checker is outside"),
        pytest.param({7: 1, 3: 1}, 4, "7/3", id="not even with a higher die"),
        pytest.param(
            {BAR: 1, 3: 1}, 3, "bar/22", id="not while a checker is on the bar"
        ),
    ],
)
def test_bearing_off(mine: Mapping[int, int], die: DieFace, expected: str) -> None:
    board = position(mine)

    assert notation(legal_moves(board, Side.WHITE, die)) == expected


def test_black_moves_in_its_own_numbering() -> None:
    board = starting_board()

    assert legal_moves(board, Side.BLACK, 6) == legal_moves(board, Side.WHITE, 6)


# --------------------------------------------------------------------- applying moves


@pytest.mark.parametrize(
    ("before", "checker_move", "after"),
    [
        pytest.param(
            position({13: 2, 1: 13}),
            move(13, 7, 6),
            position({13: 1, 7: 1, 1: 13}),
            id="an ordinary move",
        ),
        pytest.param(
            position({10: 1, 1: 14}, {8: 1}),
            move(10, 8, 2, hit=True),
            position({8: 1, 1: 14}, their_bar=1),
            id="a hit sends the blot to its bar",
        ),
        pytest.param(
            position({6: 1}),
            move(6, OFF, 6),
            position({}),
            id="bearing off",
        ),
        pytest.param(
            position({BAR: 1, 1: 14}),
            move(BAR, 22, 3),
            position({22: 1, 1: 14}),
            id="entering from the bar",
        ),
    ],
)
def test_applying_a_legal_move(
    before: Board, checker_move: CheckerMove, after: Board
) -> None:
    assert apply_move(before, Side.WHITE, checker_move) == after


def test_black_applies_moves_in_its_own_numbering() -> None:
    board = starting_board()

    moved = apply_move(board, Side.BLACK, move(13, 7, 6))

    assert moved.counts(Side.BLACK)[7] == 1
    assert moved.counts(Side.WHITE) == board.counts(Side.WHITE)


@pytest.mark.parametrize(
    ("board", "checker_move", "message"),
    [
        pytest.param(
            starting_board(),
            move(11, 5, 6),
            "White cannot play 11/5 with a 6 here; with a 6 it may play: "
            "24/18, 13/7, 8/2",
            id="no checker on the starting point",
        ),
        pytest.param(
            starting_board(),
            move(24, 19, 5),
            "cannot play 24/19 with a 5 here; with a 5 it may play: 13/8, 8/3",
            id="the landing point is closed",
        ),
        pytest.param(
            position({10: 1, 1: 14}, {8: 1}),
            move(10, 8, 2),
            "may play: 10/8[*]$",
            id="a hit not marked as one",
        ),
        pytest.param(
            starting_board(),
            move(13, 7, 6, hit=True),
            "cannot play 13/7[*] with a 6",
            id="a hit on an empty point",
        ),
        pytest.param(
            position({7: 1, 3: 1}),
            move(3, OFF, 3),
            "cannot play 3/off with a 3 here; with a 3 it may play: 7/4",
            id="bearing off with a checker outside",
        ),
        pytest.param(
            position({BAR: 1, 13: 2}, {19: 2}),
            move(13, 7, 6),
            "with a 6 it may play: nothing",
            id="another checker moves while one is on the bar",
        ),
    ],
)
def test_an_illegal_move_is_refused_with_the_legal_ones(
    board: Board, checker_move: CheckerMove, message: str
) -> None:
    with pytest.raises(IllegalMoveError, match=message):
        apply_move(board, Side.WHITE, checker_move)


def test_a_play_applies_its_moves_in_order() -> None:
    play = Play((move(13, 7, 6), move(7, 6, 1)))

    played = apply_play(starting_board(), Side.WHITE, play)

    assert played == apply_move(
        apply_move(starting_board(), Side.WHITE, move(13, 7, 6)),
        Side.WHITE,
        move(7, 6, 1),
    )


def test_the_empty_play_changes_nothing() -> None:
    assert apply_play(starting_board(), Side.WHITE, Play()) == starting_board()


def test_a_play_with_an_illegal_move_is_refused() -> None:
    # 13/7 is legal, but Black holds White's 1-point, so 7/1 is not.
    play = Play((move(13, 7, 6), move(7, 1, 6)))

    with pytest.raises(IllegalMoveError, match="cannot play 7/1 with a 6"):
        apply_play(starting_board(), Side.WHITE, play)
