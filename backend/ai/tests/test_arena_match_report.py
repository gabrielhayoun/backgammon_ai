"""The summary of a run of matches, its text, and the JSON log that BG-59 reads."""

import json

import pytest

from backgammon_ai.arena.errors import InvalidSampleError
from backgammon_ai.arena.games import GameRecord
from backgammon_ai.arena.match_report import (
    JSON_VERSION,
    MatchLog,
    MatchSummary,
    Pairing,
    PlayedMatch,
    format_match_report,
    matches_json,
    summarize_matches,
)
from backgammon_ai.arena.matches import MatchRecord, MatchSeries
from backgammon_ai.arena.stats import mean_interval, wilson_interval
from backgammon_engine import MatchSettings, Side, WinLevel

FIVE = MatchSettings(length=5, crawford=True, jacoby=False, max_cube=64)
"""A 5-point match with the cube."""


def game(
    index: int, first: Side, winner: Side, points: int, level: WinLevel
) -> GameRecord:
    """Build a game record."""
    return GameRecord(
        index=index, first=first, winner=winner, level=level, points=points
    )


def match(index: int, first_score: int, second_score: int) -> MatchRecord:
    """Build the record of a match the first seat played as White, in two games.

    The first seat wins one game with ``first_score`` points and loses one with
    ``second_score``, in the order that ends the match with the larger.
    """
    first = Side.WHITE if index % 2 == 0 else Side.BLACK
    second = first.opponent
    mine = game(0, first, first, first_score, WinLevel.SINGLE)
    theirs = game(1, first, second, second_score, WinLevel.GAMMON)
    won = first_score > second_score
    games = (theirs, mine) if won else (mine, theirs)
    return MatchRecord(
        index=index,
        first=first,
        winner=first if won else second,
        first_score=first_score,
        second_score=second_score,
        games=games,
    )


RECORDS = [match(0, 5, 2), match(1, 1, 5), match(2, 5, 0), match(3, 6, 4)]
"""The first bot wins three of four matches, by 3, -4, 5 and 2 points."""


def test_a_summary_counts_matches_games_and_points() -> None:
    summary = summarize_matches(RECORDS, duplicate=False)

    assert (summary.matches, summary.units, summary.games) == (4, 4, 8)
    assert (summary.first_wins, summary.second_wins) == (3, 1)
    assert (summary.first_games_won, summary.second_games_won) == (4, 4)
    assert (summary.first_points, summary.second_points) == (17, 11)
    assert summary.games_per_match == 2.0


def test_the_win_rate_has_a_wilson_interval_over_the_matches() -> None:
    summary = summarize_matches(RECORDS, duplicate=False)

    assert summary.win_rate == 0.75
    assert summary.win_interval == wilson_interval(3, 4)


def test_points_per_match_are_plus_or_minus_one_over_the_matches() -> None:
    summary = summarize_matches(RECORDS, duplicate=False)

    assert summary.points_per_match == 0.5
    assert summary.points_interval == mean_interval([1, -1, 1, 1])
    assert summary.margin_per_match == (3 - 4 + 5 + 2) / 4
    assert summary.margin_interval == mean_interval([3, -4, 5, 2])


def test_with_duplicate_dice_the_intervals_are_over_the_pairs() -> None:
    summary = summarize_matches(RECORDS, duplicate=True)

    assert summary.units == 2
    assert summary.points_per_match == 0.5
    assert summary.points_interval == mean_interval([0, 1])
    assert summary.margin_interval == mean_interval([-0.5, 3.5])
    assert summary.win_interval == wilson_interval(3, 4)


def test_a_single_unit_has_no_interval() -> None:
    summary = summarize_matches(RECORDS[:1], duplicate=False)

    assert summary.points_interval is None
    assert summary.margin_interval is None


def test_a_summary_needs_a_match_and_whole_pairs() -> None:
    with pytest.raises(InvalidSampleError, match="at least one match"):
        summarize_matches([], duplicate=False)
    with pytest.raises(InvalidSampleError, match="unpaired"):
        summarize_matches(RECORDS[:3], duplicate=True)


def test_the_report_tells_what_was_played_and_how_sure_it_is() -> None:
    series = MatchSeries(matches=4, seed=7, duplicate=True, settings=FIVE)

    text = format_match_report(
        summarize_matches(RECORDS, duplicate=True), series, ("heuristic", "pubeval")
    )

    assert text == "\n".join(
        [
            "heuristic against pubeval: 4 matches to 5 points from seed 7.",
            "Matches to 5 points with the cube up to 64 and the Crawford rule; the "
            "first bot plays White in even matches and Black in odd ones.",
            "Each pair of matches has the same dice in every game, by the game's "
            "number, with the sides swapped.",
            "",
            "           Matches won  Win rate  95% interval    Games won  Game points",
            "heuristic            3     75.0%  30.1% to 95.4%          4           17",
            "pubeval              1     25.0%  4.6% to 69.9%           4           11",
            "",
            "Points per match for heuristic: +0.500, 95% interval -0.480 to +1.480.",
            "Game points per match for heuristic: +1.500, "
            "95% interval -2.420 to +5.420.",
            "Games played: 8, 2.0 per match.",
            "A match is worth +1 to its winner and -1 to its loser.",
            "Win-rate interval: Wilson score over the matches.",
            "Points intervals: normal approximation over 2 pairs.",
        ]
    )


def test_the_report_of_matches_without_the_cube_and_with_their_own_dice() -> None:
    rules = MatchSettings(length=1, crawford=True, jacoby=False, max_cube=1)
    series = MatchSeries(matches=1, seed=1, settings=rules)

    text = format_match_report(
        summarize_matches(RECORDS[:1], duplicate=False), series, ("random", "random")
    )

    lines = text.split("\n")
    assert lines[0] == "random (1) against random (2): 1 match to 1 point from seed 1."
    assert lines[1].startswith("Matches to 1 point without the cube; ")
    assert lines[2] == "Each match has its own dice."
    assert "an interval needs two matches." in text


def log_of(*played: PlayedMatch) -> MatchLog:
    """Build the log of a run of three bots with the given matches."""
    return MatchLog(
        seed=3,
        settings=FIVE,
        duplicate=True,
        matches=2,
        pairings=(
            Pairing(first="random", second="heuristic", seed=11),
            Pairing(first="random", second="pubeval", seed=12),
        ),
        played=played,
    )


def test_the_json_log_is_versioned_and_lists_every_match_in_order() -> None:
    log = log_of(
        PlayedMatch(order=0, first="random", second="pubeval", record=match(0, 1, 5)),
        PlayedMatch(order=1, first="random", second="heuristic", record=match(1, 5, 3)),
    )

    text = matches_json(log)

    assert text == "\n".join(
        [
            "{",
            '  "version": 1,',
            '  "seed": 3,',
            '  "length": 5,',
            '  "crawford": true,',
            '  "jacoby": false,',
            '  "max_cube": 64,',
            '  "duplicate": true,',
            '  "matches_per_pair": 2,',
            '  "bots": ["random", "heuristic", "pubeval"],',
            '  "pairs": [',
            '    {"first": "random", "second": "heuristic", "seed": 11},',
            '    {"first": "random", "second": "pubeval", "seed": 12}',
            "  ],",
            '  "matches": [',
            '    {"order": 0, "first": "random", "second": "pubeval", "index": 0, '
            '"white": "random", "winner": "pubeval", "first_score": 1, '
            '"second_score": 5, "games": 2},',
            '    {"order": 1, "first": "random", "second": "heuristic", "index": 1, '
            '"white": "heuristic", "winner": "random", "first_score": 5, '
            '"second_score": 3, "games": 2}',
            "  ]",
            "}",
            "",
        ]
    )
    assert json.loads(text)["version"] == JSON_VERSION == 1


def test_an_empty_log_is_valid_json() -> None:
    document = json.loads(matches_json(log_of()))

    assert document["matches"] == []


def test_the_log_of_a_bot_against_itself_keeps_its_labels() -> None:
    log = MatchLog(
        seed=1,
        settings=FIVE,
        duplicate=False,
        matches=1,
        pairings=(Pairing(first="random (1)", second="random (2)", seed=1),),
        played=(
            PlayedMatch(
                order=0, first="random (1)", second="random (2)", record=match(0, 5, 1)
            ),
        ),
    )

    document = json.loads(matches_json(log))

    assert document["bots"] == ["random (1)", "random (2)"]
    assert document["matches"][0]["winner"] == "random (1)"


def test_a_summary_is_a_value() -> None:
    assert isinstance(summarize_matches(RECORDS, duplicate=False), MatchSummary)
