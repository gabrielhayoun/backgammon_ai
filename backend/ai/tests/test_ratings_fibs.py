"""The FIBS formula, and the deterministic update, against hand-worked values."""

import math

import pytest
from hypothesis import given
from hypothesis import strategies as st

from backgammon_ai.ratings import (
    RAMP_POINTS,
    START_RATING,
    InvalidRatingsError,
    MatchResult,
    Rating,
    ramp,
    rate_match,
    rate_matches,
    stake,
    win_probability,
)

SEASONED = RAMP_POINTS
"""Experience at which a bot's changes are not scaled: the factor is 1."""


def seasoned(rating: float) -> Rating:
    """Return a bot rated ``rating`` that has left the ramp."""
    return Rating(rating=rating, experience=SEASONED)


def test_equal_ratings_win_one_time_in_two_whatever_the_length() -> None:
    assert win_probability(0, 1) == 0.5
    assert win_probability(0, 25) == 0.5


def test_a_200_point_lead_in_a_9_point_match_wins_two_times_in_three() -> None:
    # 1 / (1 + 10 ** -0.3), the figure of the published FIBS tables: 66.6%.
    assert win_probability(200, 9) == pytest.approx(0.6661394245831221, abs=1e-12)
    assert win_probability(-200, 9) == pytest.approx(1 - 0.6661394245831221, abs=1e-12)


def test_a_longer_match_favours_the_stronger_bot_more() -> None:
    chances = [win_probability(100, length) for length in (1, 3, 9, 25)]

    assert chances == sorted(chances)
    assert chances[0] == pytest.approx(0.5287505638922686, abs=1e-12)


def test_a_huge_difference_neither_overflows_nor_leaves_the_unit_interval() -> None:
    assert win_probability(1e9, 1) == 1.0
    assert win_probability(-1e9, 1) == 0.0


def test_the_stake_is_four_times_the_root_of_the_length() -> None:
    assert stake(1) == 4.0
    assert stake(9) == 12.0
    assert stake(3) == pytest.approx(6.928203230275509)


@pytest.mark.parametrize("length", [0, -3])
def test_a_match_is_played_to_at_least_one_point(length: int) -> None:
    with pytest.raises(InvalidRatingsError, match="at least one point"):
        stake(length)
    with pytest.raises(InvalidRatingsError, match="at least one point"):
        win_probability(0, length)


def test_the_factor_falls_in_a_straight_line_from_five_to_one() -> None:
    assert [ramp(points) for points in (0, 100, 200, 300, 400)] == [5, 4, 3, 2, 1]
    assert ramp(1_000_000) == 1.0
    assert ramp(50) == 4.5


def test_experience_cannot_be_negative() -> None:
    with pytest.raises(InvalidRatingsError, match="match points"):
        ramp(-1)


def test_a_match_needs_two_bots_and_at_least_a_point_and_a_game() -> None:
    with pytest.raises(InvalidRatingsError, match="play itself"):
        MatchResult(winner="a", loser="a", length=1)
    with pytest.raises(InvalidRatingsError, match="at least one point"):
        MatchResult(winner="a", loser="b", length=0)
    with pytest.raises(InvalidRatingsError, match="at least one game"):
        MatchResult(winner="a", loser="b", length=1, games=0)


@pytest.mark.parametrize(
    ("length", "winner_gain"),
    [(1, 2.0), (9, 6.0)],
)
def test_equal_bots_move_half_the_stake(length: int, winner_gain: float) -> None:
    ratings = {"a": seasoned(1500.0), "b": seasoned(1500.0)}

    after, change = rate_match(
        ratings, MatchResult(winner="a", loser="b", length=length)
    )

    assert change.probability == 0.5
    assert (change.winner_change, change.loser_change) == (winner_gain, -winner_gain)
    assert after["a"].rating == 1500.0 + winner_gain
    assert after["b"].rating == 1500.0 - winner_gain


def test_the_favourite_gains_little_and_the_underdog_much() -> None:
    ratings = {"favourite": seasoned(1700.0), "underdog": seasoned(1500.0)}

    _, expected = rate_match(
        ratings, MatchResult(winner="favourite", loser="underdog", length=9)
    )
    _, upset = rate_match(
        ratings, MatchResult(winner="underdog", loser="favourite", length=9)
    )

    # The stake of a 9-point match is 12; the favourite's chance is 0.66614.
    assert expected.probability == pytest.approx(0.6661394245831221, abs=1e-12)
    assert expected.winner_change == pytest.approx(12 * (1 - 0.6661394245831221))
    assert upset.probability == pytest.approx(1 - 0.6661394245831221, abs=1e-12)
    assert upset.winner_change == pytest.approx(12 * 0.6661394245831221)
    assert upset.winner_change == pytest.approx(7.993673094997465)
    assert expected.winner_change == pytest.approx(4.006326905002535)


def test_a_one_point_match_with_a_lead_of_200_by_hand() -> None:
    ratings = {"favourite": seasoned(1700.0), "underdog": seasoned(1500.0)}

    _, change = rate_match(
        ratings, MatchResult(winner="underdog", loser="favourite", length=1)
    )

    # P(favourite) = 1 / (1 + 10 ** -0.1) = 0.55731, so the underdog gains 4 * 0.55731.
    assert change.winner_change == pytest.approx(4 * 0.5573116337622928)


def test_a_newcomer_moves_five_times_as_far_as_a_seasoned_bot() -> None:
    _, newcomer = rate_match({}, MatchResult(winner="a", loser="b", length=1))

    assert newcomer.winner_change == 10.0
    assert newcomer.loser_change == -10.0


def test_a_match_updates_the_counts_and_leaves_other_bots_alone() -> None:
    bystander = Rating(rating=1234.5, matches=7, wins=3, games=20, experience=35)
    before = {"c": bystander}

    after, _ = rate_match(before, MatchResult(winner="a", loser="b", length=5, games=4))

    assert before == {"c": bystander}
    assert after["c"] == bystander
    assert (after["a"].matches, after["a"].wins, after["a"].games) == (1, 1, 4)
    assert (after["b"].matches, after["b"].wins, after["b"].games) == (1, 0, 4)
    assert after["a"].experience == after["b"].experience == 5


def test_the_same_results_in_another_order_give_other_ratings() -> None:
    first = MatchResult(winner="a", loser="b", length=5)
    second = MatchResult(winner="b", loser="c", length=5)
    third = MatchResult(winner="a", loser="c", length=5)

    forwards = rate_matches([first, second, third]).ratings
    backwards = rate_matches([third, second, first]).ratings

    assert forwards != backwards
    assert {name: r.matches for name, r in forwards.items()} == {
        name: r.matches for name, r in backwards.items()
    }


def test_the_same_results_in_the_same_order_always_give_the_same_ratings() -> None:
    results = [
        MatchResult(winner="a", loser="b", length=5),
        MatchResult(winner="c", loser="a", length=3, games=2),
        MatchResult(winner="b", loser="c", length=7),
    ] * 4

    assert rate_matches(results) == rate_matches(list(results))


def test_a_run_continues_from_the_ratings_it_is_given() -> None:
    first = MatchResult(winner="a", loser="b", length=5)
    second = MatchResult(winner="b", loser="a", length=5)

    whole = rate_matches([first, second])
    halves = rate_matches([second], rate_matches([first]).ratings)

    assert halves.ratings == whole.ratings
    assert len(halves.changes) == 1


def test_a_run_of_no_match_changes_nothing() -> None:
    start = {"a": seasoned(1600.0)}

    outcome = rate_matches([], start)

    assert outcome.ratings == start
    assert outcome.changes == ()
    assert rate_matches([]).ratings == {}


@given(
    experience=st.integers(min_value=0, max_value=2_000),
    lengths=st.lists(st.integers(min_value=1, max_value=25), min_size=1, max_size=30),
    winners=st.lists(st.booleans(), min_size=30, max_size=30),
)
def test_two_bots_with_one_factor_trade_rating_points_one_for_one(
    experience: int, lengths: list[int], winners: list[bool]
) -> None:
    # Two bots that start with the same experience keep the same experience, so
    # whatever the results, what one wins the other loses.
    start = {
        "a": Rating(experience=experience),
        "b": Rating(experience=experience),
    }
    results = [
        MatchResult(
            winner="a" if a_wins else "b",
            loser="b" if a_wins else "a",
            length=length,
        )
        for length, a_wins in zip(lengths, winners, strict=False)
    ]

    outcome = rate_matches(results, start)

    total = sum(rating.rating for rating in outcome.ratings.values())
    assert total == pytest.approx(2 * START_RATING, abs=1e-9)
    for change in outcome.changes:
        assert change.winner_change == pytest.approx(-change.loser_change)
        assert change.winner_change >= 0.0


@given(
    difference=st.floats(min_value=-5_000, max_value=5_000),
    length=st.integers(min_value=1, max_value=25),
)
def test_the_two_chances_of_a_match_add_up_to_one(
    difference: float, length: int
) -> None:
    both = win_probability(difference, length) + win_probability(-difference, length)

    assert both == pytest.approx(1.0, abs=1e-12)
    assert 0.0 <= win_probability(difference, length) <= 1.0
    assert not math.isnan(both)
