"""The two dice of a roll."""

import itertools
from typing import cast

import pytest

from backgammon_engine.dice import DIE_FACES, Dice, DieFace
from backgammon_engine.errors import InvalidDiceError

IMPOSSIBLE_FACES = [0, 7, -1]


def impossible(face: int) -> DieFace:
    """Pass a face that typed code cannot produce, to test the run-time check."""
    return cast("DieFace", face)


def test_a_die_shows_one_to_six() -> None:
    assert DIE_FACES == (1, 2, 3, 4, 5, 6)


@pytest.mark.parametrize(
    ("first", "second"), list(itertools.product(DIE_FACES, repeat=2))
)
def test_every_pair_of_faces_is_a_roll(first: DieFace, second: DieFace) -> None:
    dice = Dice(first, second)

    assert (dice.first, dice.second) == (first, second)


def test_the_dice_keep_the_order_they_were_rolled_in() -> None:
    assert Dice(3, 5) != Dice(5, 3)


@pytest.mark.parametrize("face", IMPOSSIBLE_FACES)
def test_the_first_die_must_show_one_to_six(face: int) -> None:
    with pytest.raises(InvalidDiceError, match=f"not {face}$"):
        Dice(impossible(face), 3)


@pytest.mark.parametrize("face", IMPOSSIBLE_FACES)
def test_the_second_die_must_show_one_to_six(face: int) -> None:
    with pytest.raises(InvalidDiceError, match=f"not {face}$"):
        Dice(3, impossible(face))


@pytest.mark.parametrize(
    ("first", "second", "double"),
    [(1, 1, True), (6, 6, True), (6, 1, False), (2, 3, False)],
)
def test_a_double_shows_the_same_face_twice(
    first: DieFace, second: DieFace, *, double: bool
) -> None:
    assert Dice(first, second).is_double is double
