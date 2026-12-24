"""The doubling cube."""

import pytest

from backgammon_engine.cube import DEFAULT_MAX_CUBE, Cube, is_valid_cube_value
from backgammon_engine.errors import InvalidCubeError
from backgammon_engine.side import Side


def test_a_game_starts_with_the_cube_centred_at_one() -> None:
    cube = Cube()

    assert cube.value == 1
    assert cube.owner is None
    assert cube.is_centred


@pytest.mark.parametrize(
    ("value", "owner"),
    [(2, Side.WHITE), (4, Side.BLACK), (64, Side.WHITE), (1024, Side.BLACK)],
)
def test_a_doubled_cube_belongs_to_the_side_that_took_it(
    value: int, owner: Side
) -> None:
    cube = Cube(value=value, owner=owner)

    assert cube.value == value
    assert cube.owner is owner
    assert not cube.is_centred


def test_a_centred_cube_above_one_is_accepted() -> None:
    assert Cube(value=2).is_centred


@pytest.mark.parametrize("value", [0, -1, -2, 3, 6, 12, 48])
def test_the_cube_only_shows_powers_of_two(value: int) -> None:
    with pytest.raises(InvalidCubeError, match=f"not {value}$"):
        Cube(value=value)


@pytest.mark.parametrize(
    ("value", "valid"),
    [
        (1, True),
        (2, True),
        (64, True),
        (2**15, True),
        (0, False),
        (-4, False),
        (3, False),
        (96, False),
    ],
)
def test_cube_values_are_powers_of_two_from_one(value: int, *, valid: bool) -> None:
    assert is_valid_cube_value(value) is valid


def test_the_default_maximum_is_the_highest_face_of_a_doubling_cube() -> None:
    # PRD OQ-13, decided in spec BG-12 Q007.
    assert DEFAULT_MAX_CUBE == 64
    assert is_valid_cube_value(DEFAULT_MAX_CUBE)
