"""Backgammon notation: writing plays, and finding the legal play a text names.

Positions are built with the engine tests' ``builders.position``, from the point of
view of the side to move, and the properties draw them with the engine tests'
``strategies``; both are on pytest's ``pythonpath``.
"""

import builders
import pytest
from builders import move, position
from hypothesis import given
from hypothesis import strategies as st
from strategies import dice_rolls, with_rolls

from backgammon_ai.errors import NotationError
from backgammon_ai.notation import find_play, play_notation
from backgammon_engine import (
    Board,
    Dice,
    Play,
    PlayId,
    Side,
    legal_plays,
    starting_board,
)

WHITE = Side.WHITE


def plays_of(board: Board, dice: Dice, side: Side = WHITE) -> tuple[Play, ...]:
    """Return the legal plays of ``side`` for ``dice`` on ``board``."""
    return legal_plays(board, side, dice)


def written(plays: tuple[Play, ...]) -> list[str]:
    """Return every play in notation, in the order of the legal plays."""
    return [play_notation(play) for play in plays]


OPENING_6_1 = plays_of(starting_board(), Dice(6, 1))
"""White's ten plays of 6-1 from the start."""

POINT_ON_SEVEN = written(OPENING_6_1).index("13/7 8/7")
"""The id of the usual 6-1 opening: making the 7-point."""

RUNNER_6_5 = plays_of(position({24: 1}, {18: 1}), Dice(6, 5))
"""A lone runner on 24 plays 6-5 past a blot on 18: it hits on the way, or not."""


@pytest.mark.parametrize(
    ("play", "expected"),
    [
        (Play((move(13, 7, 6), move(8, 7, 1))), "13/7 8/7"),
        (Play((move(25, 22, 3, hit=True),)), "bar/22*"),
        (Play((move(2, 0, 6),)), "2/off(6)"),
        (Play((move(6, 0, 6), move(5, 0, 5))), "6/off 5/off"),
        (
            Play((move(13, 7, 6), move(13, 7, 6), move(8, 2, 6), move(8, 2, 6))),
            "13/7 13/7 8/2 8/2",
        ),
        (Play(), ""),
    ],
    ids=["two-dice", "entry-that-hits", "higher-die", "bear-offs", "double", "none"],
)
def test_a_play_is_written_one_move_per_die(play: Play, expected: str) -> None:
    assert play_notation(play) == expected


@pytest.mark.parametrize(
    "text",
    ["13/7 8/7", "8/7 13/7", "13/7, 8/7", "  13/7   8/7 ", "13/7* 8/7", "13/7 8/7(1)"],
)
def test_a_play_is_found_whatever_the_order_spacing_and_marks(text: str) -> None:
    assert find_play(text, OPENING_6_1) == POINT_ON_SEVEN


def test_points_may_be_written_in_capitals() -> None:
    plays = plays_of(position({25: 1, 6: 14}), Dice(3, 1))

    assert play_notation(plays[find_play("BAR/22 6/5", plays)]) == "bar/22 6/5"


def test_a_hit_need_not_be_marked() -> None:
    plays = plays_of(position({13: 2, 8: 2}, {7: 1}), Dice(6, 1))

    assert find_play("13/7 8/7", plays) == find_play("13/7* 8/7", plays)
    assert play_notation(plays[find_play("13/7 8/7", plays)]) == "13/7* 8/7"


def test_one_checkers_moves_may_be_chained() -> None:
    assert written(RUNNER_6_5) == ["24/18* 18/13", "24/19 19/13"]

    assert find_play("24/18/13", RUNNER_6_5) == PlayId(0)
    assert find_play("24/19/13", RUNNER_6_5) == PlayId(1)
    assert find_play("24/18*/13", RUNNER_6_5) == PlayId(0)


def test_one_checkers_moves_may_be_joined_when_that_names_one_play() -> None:
    plays = plays_of(position({24: 1}), Dice(6, 5))

    assert find_play("24/13", plays) == find_play("24/18 18/13", plays)


def test_joined_moves_that_name_several_plays_are_refused_with_the_choices() -> None:
    with pytest.raises(NotationError, match=r"24/18\* 18/13 or 24/19 19/13"):
        find_play("24/13", RUNNER_6_5)


def test_moves_that_no_legal_play_makes_are_refused() -> None:
    with pytest.raises(NotationError, match="no legal play moves 13/7 13/7"):
        find_play("13/7 13/7", OPENING_6_1)


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("", "write its moves"),
        ("   ", "write its moves"),
        ("13-7", "bar, off or a number"),
        ("13", "join its start and end"),
        ("13/", "bar, off or a number"),
        ("13/7 x", "bar, off or a number"),
        ("25/3", "1 to 24"),
        ("13/0", "1 to 24"),
        ("off/3", "off only ends"),
        ("3/bar", "bar only starts"),
        ("7/13", "higher point to a lower one"),
        ("13/13", "higher point to a lower one"),
    ],
)
def test_text_that_is_not_notation_is_refused_with_the_reason(
    text: str, reason: str
) -> None:
    with pytest.raises(NotationError, match=reason):
        find_play(text, OPENING_6_1)


positions_with_plays = with_rolls(dice_rolls).filter(
    lambda drawn: legal_plays(*drawn) != (Play(),)
)
"""Drawn positions and rolls that allow at least one move."""


@given(positions_with_plays, st.data())
def test_every_play_is_found_from_its_own_notation(
    drawn: tuple[Board, Side, Dice], data: st.DataObject
) -> None:
    plays = legal_plays(*drawn)
    index = data.draw(st.integers(min_value=0, max_value=len(plays) - 1))
    text = play_notation(plays[index])

    assert find_play(text, plays) == index
    assert find_play(" ".join(reversed(text.split())), plays) == index


@given(with_rolls(dice_rolls))
def test_plays_are_written_as_the_engine_tests_write_them(
    drawn: tuple[Board, Side, Dice],
) -> None:
    for play in legal_plays(*drawn):
        assert play_notation(play) == builders.notation(play.moves)
