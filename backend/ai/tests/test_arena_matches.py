"""The arena's matches: series of matches to n points, with duplicate dice."""

import random

import pytest
from ai_test_arena import EagerPolicy, RecordingSeat

from backgammon_ai.arena.games import GameRecord
from backgammon_ai.arena.matches import (
    MatchRecord,
    MatchSeries,
    match_dice_source,
    play_matches,
    play_unit,
    unit_bot_source,
)
from backgammon_ai.arena.seats import PolicySeat, Seat
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.policies import HeuristicPolicy
from backgammon_engine import MatchSettings, Side, WinLevel

THREE: MatchSettings = MatchSettings(length=3, crawford=True, jacoby=False, max_cube=8)
"""A 3-point match whose cube goes up to 8."""


def eager_seats(seed: int, unit: int) -> tuple[Seat, Seat]:
    """Build the two seats of a unit from its sources, as a command does."""
    first, second = (
        PolicySeat(EagerPolicy(unit_bot_source(seed, unit, position), double=0.4))
        for position in (1, 2)
    )
    return first, second


def heuristic_seats(_unit: int) -> tuple[Seat, Seat]:
    """Seat the deterministic heuristic bot on both sides."""
    return PolicySeat(HeuristicPolicy()), PolicySeat(HeuristicPolicy())


def records_of(series: MatchSeries) -> list[MatchRecord]:
    """Play ``series`` between two cube-happy random bots built by unit."""
    return list(play_matches(lambda unit: eager_seats(series.seed, unit), series))


def test_a_series_counts_its_independent_units() -> None:
    assert MatchSeries(matches=5, seed=0, settings=THREE).units == 5
    assert MatchSeries(matches=6, seed=0, duplicate=True, settings=THREE).units == 3


def test_a_series_plays_at_least_one_match() -> None:
    with pytest.raises(InvalidConfigurationError, match="at least one match"):
        MatchSeries(matches=0, seed=1, settings=THREE)


def test_duplicate_dice_need_whole_pairs_of_matches() -> None:
    with pytest.raises(InvalidConfigurationError, match="pairs"):
        MatchSeries(matches=3, seed=1, duplicate=True, settings=THREE)


def test_a_series_of_money_sessions_plays_one_game_a_match() -> None:
    money = MatchSettings(length=None, crawford=False, jacoby=False, max_cube=1)

    records = records_of(MatchSeries(matches=4, seed=1, duplicate=True, settings=money))

    assert [record.index for record in records] == [0, 1, 2, 3]
    for record in records:
        (game,) = record.games
        assert record.winner is game.winner
        assert record.margin == game.points * (1 if record.first_won else -1)


def test_the_first_seat_plays_white_in_even_matches_and_black_in_odd_ones() -> None:
    records = records_of(MatchSeries(matches=4, seed=1, settings=THREE))

    assert [record.index for record in records] == [0, 1, 2, 3]
    assert [record.first for record in records] == [Side.WHITE, Side.BLACK] * 2
    for record in records:
        assert {game.first for game in record.games} == {record.first}


def test_a_match_record_reads_the_scores_from_the_first_seats_side() -> None:
    won = GameRecord(
        index=0, first=Side.WHITE, winner=Side.WHITE, level=WinLevel.GAMMON, points=4
    )
    lost = GameRecord(
        index=1, first=Side.WHITE, winner=Side.BLACK, level=WinLevel.SINGLE, points=1
    )
    record = MatchRecord(
        index=0,
        first=Side.WHITE,
        winner=Side.WHITE,
        first_score=4,
        second_score=1,
        games=(won, lost),
    )
    mirrored = MatchRecord(
        index=1,
        first=Side.BLACK,
        winner=Side.WHITE,
        first_score=1,
        second_score=4,
        games=(),
    )

    assert (record.first_won, record.first_result, record.margin) == (True, 1, 3)
    assert (mirrored.first_won, mirrored.first_result, mirrored.margin) == (
        False,
        -1,
        -3,
    )


def test_the_same_seed_plays_the_same_matches() -> None:
    series = MatchSeries(matches=4, seed=17, settings=THREE)

    assert records_of(series) == records_of(series)


def test_another_seed_plays_other_matches() -> None:
    first = records_of(MatchSeries(matches=4, seed=1, settings=THREE))
    other = records_of(MatchSeries(matches=4, seed=2, settings=THREE))

    assert first != other


def test_a_unit_does_not_depend_on_the_units_around_it() -> None:
    short = records_of(MatchSeries(matches=2, seed=5, settings=THREE))
    long = records_of(MatchSeries(matches=6, seed=5, settings=THREE))
    alone = play_unit(
        lambda unit: eager_seats(5, unit),
        MatchSeries(matches=6, seed=5, settings=THREE),
        1,
    )

    assert long[:2] == short
    assert alone == (long[1],)


def test_a_duplicate_pair_swaps_the_sides_and_numbers_its_matches() -> None:
    series = MatchSeries(matches=4, seed=3, duplicate=True, settings=THREE)

    records = records_of(series)

    assert [record.index for record in records] == [0, 1, 2, 3]
    assert [record.first for record in records] == [Side.WHITE, Side.BLACK] * 2


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_deterministic_bot_against_itself_has_mirrored_duplicate_matches(
    seed: int,
) -> None:
    series = MatchSeries(matches=2, seed=seed, duplicate=True, settings=THREE)

    one, other = play_matches(heuristic_seats, series)

    assert one.winner is other.winner
    assert one.first_won is not other.first_won
    assert one.first_score == other.second_score
    assert [(g.winner, g.points) for g in one.games] == [
        (g.winner, g.points) for g in other.games
    ]


def test_both_seats_are_built_once_per_unit_and_asked_at_every_cube_decision() -> None:
    built: list[int] = []
    seats: list[RecordingSeat] = []

    def make(unit: int) -> tuple[Seat, Seat]:
        """Build recording seats, noting the unit."""
        built.append(unit)
        first, second = (RecordingSeat(seat) for seat in eager_seats(9, unit))
        seats.extend((first, second))
        return first, second

    series = MatchSeries(matches=4, seed=9, duplicate=True, settings=THREE)
    list(play_matches(make, series))

    assert built == [0, 1]
    kinds = {request.kind.value for seat in seats for request in seat.requests}
    assert {"roll", "play", "respond_double"} <= kinds


def test_the_sources_are_reproducible_and_distinct() -> None:
    assert match_dice_source(1, 0, 0).random() == match_dice_source(1, 0, 0).random()
    assert unit_bot_source(1, 0, 1).random() == unit_bot_source(1, 0, 1).random()
    draws = {
        match_dice_source(1, 0, 0).random(),
        match_dice_source(1, 0, 1).random(),
        match_dice_source(1, 1, 0).random(),
        match_dice_source(2, 0, 0).random(),
        unit_bot_source(1, 0, 1).random(),
        unit_bot_source(1, 0, 2).random(),
        unit_bot_source(1, 1, 1).random(),
    }
    assert len(draws) == 7


def test_the_dice_of_a_game_come_from_its_unit_and_its_number() -> None:
    source = match_dice_source(4, 2, 1)

    assert source.random() == random.Random("4/dice/2/1").random()  # noqa: S311
