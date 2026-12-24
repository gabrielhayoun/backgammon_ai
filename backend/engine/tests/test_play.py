"""Checker moves and plays: what is possible whatever the position."""

import pytest

from backgammon_engine.dice import DieFace
from backgammon_engine.errors import InvalidMoveError
from backgammon_engine.play import MAX_MOVES_PER_PLAY, CheckerMove, Play
from backgammon_engine.points import Point


def move(
    from_point: int, to_point: int, die: DieFace, *, hit: bool = False
) -> CheckerMove:
    return CheckerMove(
        from_point=Point(from_point), to_point=Point(to_point), die=die, hit=hit
    )


@pytest.mark.parametrize(
    ("from_point", "to_point", "die", "hit"),
    [
        pytest.param(13, 7, 6, False, id="an ordinary move"),
        pytest.param(25, 20, 5, False, id="entering from the bar"),
        pytest.param(25, 19, 6, True, id="entering with a hit"),
        pytest.param(8, 7, 1, True, id="hitting a blot"),
        pytest.param(6, 0, 6, False, id="bearing off with the exact number"),
        pytest.param(3, 0, 5, False, id="bearing off with a higher number"),
    ],
)
def test_moves_that_some_board_allows_are_accepted(
    from_point: int, to_point: int, die: DieFace, *, hit: bool
) -> None:
    checker_move = move(from_point, to_point, die, hit=hit)

    assert checker_move.from_point == from_point
    assert checker_move.to_point == to_point
    assert checker_move.die == die
    assert checker_move.hit is hit


def test_a_move_does_not_hit_unless_it_says_so() -> None:
    assert move(13, 7, 6).hit is False


@pytest.mark.parametrize(
    ("from_point", "to_point", "die", "hit", "message"),
    [
        pytest.param(0, 0, 1, False, "not from 0", id="from the borne-off tray"),
        pytest.param(26, 20, 6, False, "not from 26", id="from beyond the bar"),
        pytest.param(25, 25, 1, False, "not to 25", id="onto the bar"),
        pytest.param(5, -1, 6, False, "not to -1", id="beyond the borne-off tray"),
        pytest.param(7, 7, 1, False, "from 7 to 7", id="staying put"),
        pytest.param(7, 9, 2, False, "from 7 to 9", id="moving backwards"),
        pytest.param(13, 8, 6, False, "covers 5 pips", id="a distance unlike the die"),
        pytest.param(6, 0, 5, False, "at least 6", id="bearing off too far back"),
        pytest.param(4, 0, 4, True, "cannot hit", id="bearing off with a hit"),
    ],
)
def test_moves_that_no_board_allows_are_refused(
    from_point: int, to_point: int, die: DieFace, *, hit: bool, message: str
) -> None:
    with pytest.raises(InvalidMoveError, match=message):
        move(from_point, to_point, die, hit=hit)


def test_a_roll_with_no_legal_move_gives_the_empty_play() -> None:
    assert Play().moves == ()


@pytest.mark.parametrize(
    "moves",
    [
        pytest.param((move(13, 7, 6),), id="one move"),
        pytest.param((move(13, 7, 6), move(8, 7, 1)), id="one move per die"),
        pytest.param((move(13, 7, 6), move(7, 6, 1)), id="one checker, both dice"),
        pytest.param((move(13, 9, 4),) * 2, id="half a double"),
        pytest.param((move(24, 20, 4),) * 3, id="three quarters of a double"),
        pytest.param(
            (move(24, 20, 4), move(24, 20, 4), move(13, 9, 4), move(13, 9, 4)),
            id="a whole double",
        ),
    ],
)
def test_plays_of_up_to_four_moves_are_accepted(moves: tuple[CheckerMove, ...]) -> None:
    assert Play(moves).moves == moves


def test_a_play_has_at_most_four_moves() -> None:
    too_many = (move(24, 22, 2),) * (MAX_MOVES_PER_PLAY + 1)

    with pytest.raises(InvalidMoveError, match="at most 4 checker moves, not 5"):
        Play(too_many)


def test_only_a_double_gives_more_than_two_moves() -> None:
    mixed = (move(13, 7, 6), move(8, 7, 1), move(6, 5, 1))

    with pytest.raises(InvalidMoveError, match=r"uses \[1, 6\]"):
        Play(mixed)
