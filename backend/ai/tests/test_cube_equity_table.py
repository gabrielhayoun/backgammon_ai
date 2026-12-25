"""The match equity table: the chance of winning a match from each score.

The committed table is Kazaross-XG2 (spec BG-58, Q004). The tests check its structure
rather than its numbers, which are a published source's: that a score and its mirror add
up to one, that the diagonal is even, that being nearer the match is never worse, and
one cross-check between two of its columns that catches a mistyped value.
"""

from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from backgammon_ai.cube import KAZAROSS_XG2, MatchEquityTable
from backgammon_ai.errors import InvalidConfigurationError

SIZE: Final = KAZAROSS_XG2.size
AWAYS: Final = st.integers(1, SIZE)


def test_the_table_runs_to_fifteen_away() -> None:
    assert SIZE == 15


@given(AWAYS, AWAYS)
def test_a_score_and_its_mirror_add_up_to_one(away: int, other: int) -> None:
    assert KAZAROSS_XG2.equity(away, other) + KAZAROSS_XG2.equity(
        other, away
    ) == pytest.approx(1.0, abs=1e-12)


@given(AWAYS)
def test_an_even_score_is_an_even_match(away: int) -> None:
    assert KAZAROSS_XG2.equity(away, away) == 0.5


@given(AWAYS, AWAYS)
def test_needing_fewer_points_never_hurts(away: int, other: int) -> None:
    table = KAZAROSS_XG2

    assert table.equity(away, other) >= table.equity(away + 1, other)
    assert table.equity(away, other) <= table.equity(away, other + 1)


def test_a_known_entry_of_the_published_table() -> None:
    # 5-away against 4-away: Kazaross-XG2 gives 42.3%.
    assert KAZAROSS_XG2.equity(5, 4) == pytest.approx(0.423, abs=1e-3)
    assert KAZAROSS_XG2.equity(1, 2) == pytest.approx(0.677, abs=1e-3)


def test_a_match_already_won_or_lost_is_worth_one_or_nothing() -> None:
    assert KAZAROSS_XG2.equity(0, 3) == 1.0
    assert KAZAROSS_XG2.equity(-2, 3) == 1.0
    assert KAZAROSS_XG2.equity(3, 0) == 0.0


def test_the_post_crawford_game_has_its_own_chances_for_the_trailer() -> None:
    table = KAZAROSS_XG2

    # The trailer two away is nearly even after the Crawford game, since it doubles at
    # once, where in the Crawford game itself it has a third of the match.
    assert table.equity(2, 1, post_crawford=True) == pytest.approx(0.488, abs=1e-3)
    assert table.equity(2, 1) == pytest.approx(0.323, abs=1e-3)
    assert table.equity(1, 2, post_crawford=True) == pytest.approx(0.512, abs=1e-3)
    assert table.equity(1, 1, post_crawford=True) == 0.5


def test_post_crawford_three_away_is_crawford_two_away() -> None:
    # Both are worth 32.3%: a mistyped column would not agree with the other.
    assert KAZAROSS_XG2.equity(3, 1, post_crawford=True) == pytest.approx(
        KAZAROSS_XG2.equity(2, 1), abs=1e-3
    )


@given(AWAYS, AWAYS)
def test_post_crawford_values_only_differ_when_a_side_is_one_away(
    away: int, other: int
) -> None:
    if min(away, other) > 1:
        assert KAZAROSS_XG2.equity(away, other, post_crawford=True) == (
            KAZAROSS_XG2.equity(away, other)
        )


@given(st.integers(2, SIZE))
def test_the_post_crawford_trailer_has_fewer_chances_the_further_it_is(
    away: int,
) -> None:
    table = KAZAROSS_XG2

    assert table.equity(away, 1, post_crawford=True) <= table.equity(
        away - 1, 1, post_crawford=True
    )


def test_scores_beyond_the_table_are_cut_at_its_edge() -> None:
    table = KAZAROSS_XG2

    assert table.equity(21, 18) == table.equity(SIZE, SIZE)
    assert table.equity(30, 2) == table.equity(SIZE, 2)
    assert table.equity(2, 30, post_crawford=False) == table.equity(2, SIZE)
    assert table.equity(30, 1, post_crawford=True) == table.equity(
        SIZE, 1, post_crawford=True
    )


# ------------------------------------------------------------------ building tables


def test_a_table_is_built_from_percentages_and_made_complementary() -> None:
    table = MatchEquityTable(
        rows=((50.0, 70.1), (29.9, 50.0)), post_crawford=(50.0, 45.0)
    )

    assert table.size == 2
    assert table.equity(1, 2) == pytest.approx(0.701)
    assert table.equity(2, 1) == pytest.approx(0.299)
    # The two readings of one entry, 70.1 and 100 - 29.9 = 70.1, agree; a rounded table
    # that does not is averaged.
    rounded = MatchEquityTable(
        rows=((50.0, 70.0), (29.8, 50.0)), post_crawford=(50.0, 45.0)
    )
    assert rounded.equity(1, 2) == pytest.approx(0.701)
    assert rounded.equity(1, 2) + rounded.equity(2, 1) == pytest.approx(1.0)


@pytest.mark.parametrize(
    ("rows", "post", "message"),
    [
        ((), (50.0,), "at least"),
        (((50.0, 60.0),), (50.0,), "square"),
        (((50.0, 60.0), (40.0, 50.0)), (50.0,), "post-Crawford"),
        (((50.0, 120.0), (-20.0, 50.0)), (50.0, 45.0), "percent"),
        (((50.0, 60.0), (30.0, 50.0)), (50.0, 45.0), "complement"),
        (((40.0, 60.0), (40.0, 50.0)), (50.0, 45.0), "even"),
    ],
)
def test_a_table_that_is_not_a_match_equity_table_is_refused(
    rows: tuple[tuple[float, ...], ...], post: tuple[float, ...], message: str
) -> None:
    with pytest.raises(InvalidConfigurationError, match=message):
        MatchEquityTable(rows=rows, post_crawford=post)
