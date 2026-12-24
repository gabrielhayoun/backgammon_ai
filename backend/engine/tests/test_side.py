"""The two sides of a game."""

import pytest

from backgammon_engine.side import Side


def test_there_are_exactly_two_sides() -> None:
    assert list(Side) == [Side.WHITE, Side.BLACK]


@pytest.mark.parametrize(
    ("side", "opponent"), [(Side.WHITE, Side.BLACK), (Side.BLACK, Side.WHITE)]
)
def test_each_side_plays_against_the_other(side: Side, opponent: Side) -> None:
    assert side.opponent is opponent


@pytest.mark.parametrize("side", list(Side))
def test_the_opponent_of_the_opponent_is_the_side_itself(side: Side) -> None:
    assert side.opponent.opponent is side


@pytest.mark.parametrize(
    ("value", "side"), [("white", Side.WHITE), ("black", Side.BLACK)]
)
def test_a_side_parses_from_its_value(value: str, side: Side) -> None:
    assert Side(value) is side
