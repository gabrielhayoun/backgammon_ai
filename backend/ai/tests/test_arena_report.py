"""The summary of a run, its text, and Random against Random over 200 games."""

import random

import pytest

from backgammon_ai.arena.errors import InvalidSampleError
from backgammon_ai.arena.games import GameRecord, Series, play_series
from backgammon_ai.arena.report import (
    Summary,
    Tally,
    format_report,
    format_table,
    labels,
    rules_text,
    summarize,
)
from backgammon_ai.arena.seats import PolicySeat
from backgammon_ai.arena.stats import Interval, mean_interval, wilson_interval
from backgammon_ai.policies import RandomPolicy
from backgammon_engine import MatchSettings, Side, WinLevel

WHITE, BLACK = Side.WHITE, Side.BLACK
SINGLE, GAMMON, BACKGAMMON = WinLevel.SINGLE, WinLevel.GAMMON, WinLevel.BACKGAMMON


def record(index: int, *, first_won: bool, level: WinLevel = SINGLE) -> GameRecord:
    """Return game ``index`` of a series, won or lost by the first seat at ``level``.

    The first seat plays White in even games and Black in odd ones, as in a series.
    """
    first = WHITE if index % 2 == 0 else BLACK
    winner = first if first_won else first.opponent
    return GameRecord(
        index=index, first=first, winner=winner, level=level, points=level.multiplier
    )


RECORDS = [
    record(0, first_won=True, level=GAMMON),
    record(1, first_won=True),
    record(2, first_won=False, level=BACKGAMMON),
    record(3, first_won=True),
    record(4, first_won=False),
    record(5, first_won=True, level=GAMMON),
]
"""Six games: the first seat wins four (two gammons), the second two (a backgammon)."""

FIRST_POINTS = [2, 1, -3, 1, -1, 2]
"""The first seat's points in each of :data:`RECORDS`."""


def test_each_seat_tallies_its_wins_by_level_and_its_points() -> None:
    summary = summarize(RECORDS, Series(games=6, seed=1))

    assert summary.first == Tally(wins=4, gammons=2, backgammons=0, points=6)
    assert summary.second == Tally(wins=2, gammons=0, backgammons=1, points=4)


def test_the_win_rate_comes_with_its_wilson_interval_over_the_games() -> None:
    summary = summarize(RECORDS, Series(games=6, seed=1))

    assert summary.games == 6
    assert summary.win_rate == pytest.approx(4 / 6)
    assert summary.win_interval == wilson_interval(4, 6)


def test_points_per_game_come_with_their_interval_over_the_games() -> None:
    summary = summarize(RECORDS, Series(games=6, seed=1))

    assert summary.points_per_game == pytest.approx(2 / 6)
    assert summary.units == 6
    assert summary.points_interval == mean_interval(FIRST_POINTS)


def test_with_duplicate_dice_the_points_interval_is_over_the_pairs() -> None:
    summary = summarize(RECORDS, Series(games=6, seed=1, duplicate=True))

    assert summary.points_per_game == pytest.approx(2 / 6)
    assert summary.units == 3
    assert summary.points_interval == mean_interval([1.5, -1.0, 0.5])
    assert summary.win_interval == wilson_interval(4, 6)


def test_one_unit_gives_no_points_interval() -> None:
    alone = summarize(RECORDS[:1], Series(games=1, seed=1))
    pair = summarize(RECORDS[:2], Series(games=2, seed=1, duplicate=True))

    assert alone.points_interval is None
    assert pair.points_interval is None
    assert alone.win_interval == wilson_interval(1, 1)


def test_a_seat_that_wins_every_game_keeps_an_interval_below_certainty() -> None:
    summary = summarize(
        [record(i, first_won=True) for i in range(5)], Series(games=5, seed=1)
    )

    assert summary.win_rate == 1.0
    assert summary.win_interval.high == 1.0
    assert summary.win_interval.low < 1.0
    assert summary.points_interval == Interval(low=1.0, high=1.0)


def test_a_summary_needs_a_game() -> None:
    with pytest.raises(InvalidSampleError, match="at least one game"):
        summarize([], Series(games=2, seed=1))


def test_a_duplicate_summary_needs_whole_pairs() -> None:
    with pytest.raises(InvalidSampleError, match="unpaired"):
        summarize(RECORDS[:3], Series(games=6, seed=1, duplicate=True))


def test_two_bots_with_one_name_are_told_apart_by_their_position() -> None:
    assert labels("random", "random") == ("random (1)", "random (2)")
    assert labels("heuristic", "random") == ("heuristic", "random")


def test_the_report_gives_the_run_the_table_and_the_points_per_game() -> None:
    summary = summarize(RECORDS, Series(games=6, seed=7))

    text = format_report(summary, Series(games=6, seed=7), ("heuristic", "random"))

    assert text == (
        "heuristic against random: 6 games from seed 7.\n"
        "Single money games without the cube; the players take turns at White.\n"
        "Each game has its own dice.\n"
        "\n"
        "           Wins  Win rate  95% interval    Gammons  Backgammons  Points\n"
        "heuristic     4     66.7%  30.0% to 90.3%        2            0       6\n"
        "random        2     33.3%  9.7% to 70.0%         0            1       4\n"
        "\n"
        "Points per game for heuristic: +0.333, 95% interval -1.240 to +1.907.\n"
        "Win-rate interval: Wilson score.\n"
        "Points interval: normal approximation over 6 games."
    )


def test_a_duplicate_report_says_how_the_dice_are_paired() -> None:
    series = Series(games=6, seed=7, duplicate=True)

    text = format_report(summarize(RECORDS, series), series, ("random", "random"))

    lines = text.splitlines()
    assert lines[0] == "random (1) against random (2): 6 games from seed 7."
    assert lines[2] == "Each pair of games has the same dice, with the sides swapped."
    assert lines[-1] == "Points interval: normal approximation over 3 pairs."


def test_a_report_without_a_points_interval_says_why() -> None:
    series = Series(games=1, seed=3)

    text = format_report(summarize(RECORDS[:1], series), series, ("human", "random"))

    assert "1 game from seed 3." in text
    assert "Points per game for human: +2.000; an interval needs two games." in text
    assert text.endswith("needs two games.\nWin-rate interval: Wilson score.")


@pytest.mark.parametrize(
    ("settings", "text"),
    [
        (
            MatchSettings(length=None, crawford=False, jacoby=False, max_cube=1),
            "Single money games without the cube",
        ),
        (
            MatchSettings(length=None, crawford=False, jacoby=False, max_cube=64),
            "Money games with the cube up to 64, without the Jacoby rule",
        ),
        (
            MatchSettings(length=None, crawford=False, jacoby=True, max_cube=4),
            "Money games with the cube up to 4, with the Jacoby rule",
        ),
        (
            MatchSettings(length=1, crawford=True, jacoby=False, max_cube=1),
            "Matches to 1 point without the cube",
        ),
        (
            MatchSettings(length=1, crawford=True, jacoby=False, max_cube=8),
            "Matches to 1 point with the cube up to 8",
        ),
        (
            MatchSettings(length=7, crawford=True, jacoby=False, max_cube=8),
            "Matches to 7 points with the cube up to 8 and the Crawford rule",
        ),
    ],
)
def test_the_rules_are_described_in_words(settings: MatchSettings, text: str) -> None:
    assert rules_text(settings) == text


def test_a_report_of_money_games_with_the_cube_says_so() -> None:
    cube = MatchSettings(length=None, crawford=False, jacoby=True, max_cube=8)
    series = Series(games=2, seed=3, settings=cube)

    text = format_report(summarize(RECORDS[:2], series), series, ("a", "b"))

    assert text.splitlines()[1] == (
        "Money games with the cube up to 8, with the Jacoby rule; "
        "the players take turns at White."
    )


def test_a_table_aligns_its_columns_and_drops_trailing_spaces() -> None:
    rows = [("", "Wins", "Note"), ("random", "12", "left"), ("pubeval", "3", "x")]

    assert format_table(rows, left={0, 2}) == [
        "         Wins  Note",
        "random     12  left",
        "pubeval     3  x",
    ]


def test_random_against_random_comes_out_near_even() -> None:
    first = PolicySeat(RandomPolicy(random.Random("1/bot/1")))  # noqa: S311
    second = PolicySeat(RandomPolicy(random.Random("1/bot/2")))  # noqa: S311
    series = Series(games=200, seed=1)

    summary: Summary = summarize(list(play_series(first, second, series)), series)

    assert summary.win_interval.low < 0.5 < summary.win_interval.high
    assert summary.points_interval is not None
    assert summary.points_interval.low < 0 < summary.points_interval.high
