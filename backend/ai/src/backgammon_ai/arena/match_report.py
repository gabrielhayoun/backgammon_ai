"""The summary of a run of matches, its report as text, and the log as JSON.

:func:`summarize_matches` reads a run's records from the first seat's side. The unit
of a match is its result, not its games, which depend on each other through the
score, the Crawford rule and the cube; so every interval is over matches or pairs:

- the first bot's win rate, with its Wilson interval over the matches (conservative
  with duplicate dice, as for games);
- its **points per match**: the mean of +1 for a match won and -1 for one lost,
  which is twice its win rate less one, with the normal approximation's interval over
  the run's independent units: the matches, or the pairs of matches with duplicate
  dice, each pair counting the mean of its two matches;
- its **game points per match**: its final score minus its opponent's, averaged, with
  the interval over the same units; the cube and gammons show in it;
- the games played, with no interval.

:func:`format_match_report` writes a summary for people. :class:`MatchLog` holds what a
run played, in the order it was played, and :func:`matches_json` writes it as the
versioned document that BG-59's ratings read.
"""

import json
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from backgammon_ai.arena.errors import InvalidSampleError
from backgammon_ai.arena.matches import MatchRecord, MatchSeries
from backgammon_ai.arena.report import format_table, labels, rules_text
from backgammon_ai.arena.stats import Interval, mean_interval, wilson_interval
from backgammon_engine import MatchSettings, Side

__all__ = [
    "JSON_VERSION",
    "MatchLog",
    "MatchSummary",
    "Pairing",
    "PlayedMatch",
    "dice_text",
    "format_match_report",
    "matches_json",
    "summarize_matches",
    "unit_means",
]

JSON_VERSION: Final = 1
"""The version of the JSON log's format: a reader refuses another."""

_MATCHES_PER_PAIR: Final = 2
"""Duplicate dice pair the matches two by two."""

_FEWEST_UNITS: Final = 2
"""A mean's interval needs two units at least."""


@dataclass(frozen=True, slots=True, kw_only=True)
class MatchSummary:
    """A run of matches, read from the first bot's side.

    :param matches: The matches played.
    :param units: The independent units the points intervals are computed over: the
        matches, or the pairs with duplicate dice.
    :param games: The games played, in all the matches.
    :param first_wins: The matches the first bot won.
    :param first_games_won: The games the first bot won.
    :param second_games_won: The games the second bot won.
    :param first_points: The game points the first bot won.
    :param second_points: The game points the second bot won.
    :param win_rate: The first bot's share of the matches.
    :param win_interval: Its Wilson interval, at 95%.
    :param points_per_match: The first bot's points per match: +1 for each match
        won, -1 for each lost, averaged.
    :param points_interval: Its interval at 95%; ``None`` with fewer than two units.
    :param margin_per_match: The first bot's game points minus the second's, per
        match.
    :param margin_interval: Its interval at 95%; ``None`` with fewer than two units.
    """

    matches: int
    units: int
    games: int
    first_wins: int
    first_games_won: int
    second_games_won: int
    first_points: int
    second_points: int
    win_rate: float
    win_interval: Interval
    points_per_match: float
    points_interval: Interval | None
    margin_per_match: float
    margin_interval: Interval | None

    @property
    def second_wins(self) -> int:
        """The matches the second bot won."""
        return self.matches - self.first_wins

    @property
    def games_per_match(self) -> float:
        """The games played, over the matches."""
        return self.games / self.matches


def unit_means(values: Sequence[float], *, duplicate: bool) -> list[float]:
    """Return the independent units of ``values``, one per match, in match order.

    :param values: One value per match, in the order of the matches.
    :param duplicate: Whether the matches were played in pairs with duplicate dice,
        each pair counting as one unit with the mean of its two values.
    :return: The values themselves, or the mean of each pair: matches 0 and 1, then 2
        and 3, and so on.
    :raises InvalidSampleError: If the dice were duplicated and a match is unpaired.
    """
    if not duplicate:
        return [float(value) for value in values]
    if len(values) % _MATCHES_PER_PAIR:
        msg = (
            f"duplicate dice pair the matches, but {len(values)} matches leave one "
            "unpaired"
        )
        raise InvalidSampleError(msg)
    return [
        statistics.fmean(values[start : start + _MATCHES_PER_PAIR])
        for start in range(0, len(values), _MATCHES_PER_PAIR)
    ]


def summarize_matches(
    records: Sequence[MatchRecord], *, duplicate: bool
) -> MatchSummary:
    """Summarize the records of a run of matches, which may have been cut short.

    :param records: The matches played, in order of their index.
    :param duplicate: Whether the matches were played in pairs with duplicate dice.
    :return: The summary.
    :raises InvalidSampleError: If there is no record, or if the dice were duplicated
        and the records leave a match unpaired.
    """
    if not records:
        msg = "a summary needs at least one match"
        raise InvalidSampleError(msg)
    results = unit_means(
        [record.first_result for record in records], duplicate=duplicate
    )
    margins = unit_means([record.margin for record in records], duplicate=duplicate)
    games = [game for record in records for game in record.games]
    wins = sum(record.first_won for record in records)
    enough = len(results) >= _FEWEST_UNITS
    return MatchSummary(
        matches=len(records),
        units=len(results),
        games=len(games),
        first_wins=wins,
        first_games_won=sum(game.first_won for game in games),
        second_games_won=sum(not game.first_won for game in games),
        first_points=sum(record.first_score for record in records),
        second_points=sum(record.second_score for record in records),
        win_rate=wins / len(records),
        win_interval=wilson_interval(wins, len(records)),
        points_per_match=statistics.fmean(record.first_result for record in records),
        points_interval=mean_interval(results) if enough else None,
        margin_per_match=statistics.fmean(record.margin for record in records),
        margin_interval=mean_interval(margins) if enough else None,
    )


def format_match_report(
    summary: MatchSummary, series: MatchSeries, names: tuple[str, str]
) -> str:
    """Write ``summary`` as plain text, for people.

    :param summary: The run's summary.
    :param series: How the run was played: its seed, its rules and its dice.
    :param names: The two bots' names, in order.
    :return: The report, without a final newline.
    """
    first, second = labels(*names)
    length = series.settings.length
    lines = [
        f"{first} against {second}: {_count(summary.matches, 'match', 'es')} to "
        f"{_count(length or 0, 'point')} from seed {series.seed}.",
        f"{rules_text(series.settings)}; the first bot plays White in even matches "
        "and Black in odd ones.",
        dice_text(duplicate=series.duplicate),
        "",
        *_table(summary, (first, second)),
        "",
        *_points_lines(summary, series, first),
    ]
    return "\n".join(lines)


def dice_text(*, duplicate: bool) -> str:
    """Say how the matches' dice are drawn, as the report's sentence.

    :param duplicate: Whether the matches are played in pairs with duplicate dice.
    """
    if duplicate:
        return (
            "Each pair of matches has the same dice in every game, by the game's "
            "number, with the sides swapped."
        )
    return "Each match has its own dice."


def _count(number: int, noun: str, plural: str = "s") -> str:
    """Write a count with its noun: ``1 match``, ``1,000 matches``."""
    return f"{number:,} {noun}" if number == 1 else f"{number:,} {noun}{plural}"


def _table(summary: MatchSummary, names: tuple[str, str]) -> list[str]:
    """Return the table: a header, then one row per bot."""
    low, high = summary.win_interval.low, summary.win_interval.high
    rows = [
        ("", "Matches won", "Win rate", "95% interval", "Games won", "Game points"),
        (
            names[0],
            f"{summary.first_wins:,}",
            f"{summary.win_rate:.1%}",
            f"{low:.1%} to {high:.1%}",
            f"{summary.first_games_won:,}",
            f"{summary.first_points:,}",
        ),
        (
            names[1],
            f"{summary.second_wins:,}",
            f"{1 - summary.win_rate:.1%}",
            f"{1 - high:.1%} to {1 - low:.1%}",
            f"{summary.second_games_won:,}",
            f"{summary.second_points:,}",
        ),
    ]
    return format_table(rows, left={0, 3})


def _points_lines(summary: MatchSummary, series: MatchSeries, first: str) -> list[str]:
    """Return the points per match and the games played, then how they were computed."""
    unit = "pair" if series.duplicate else "match"
    unit_text = _count(summary.units, unit, "es" if unit == "match" else "s")
    lines = [
        _mean_line(
            f"Points per match for {first}",
            summary.points_per_match,
            summary.points_interval,
            unit,
        ),
        _mean_line(
            f"Game points per match for {first}",
            summary.margin_per_match,
            summary.margin_interval,
            unit,
        ),
        f"Games played: {summary.games:,}, {summary.games_per_match:.1f} per match.",
        "A match is worth +1 to its winner and -1 to its loser.",
        "Win-rate interval: Wilson score over the matches.",
    ]
    if summary.points_interval is not None:
        lines.append(f"Points intervals: normal approximation over {unit_text}.")
    return lines


def _mean_line(label: str, mean: float, interval: Interval | None, unit: str) -> str:
    """Write a mean with its interval, or say that an interval needs two units."""
    if interval is None:
        plural = "matches" if unit == "match" else "pairs"
        return f"{label}: {mean:+.3f}; an interval needs two {plural}."
    return (
        f"{label}: {mean:+.3f}, 95% interval {interval.low:+.3f} to "
        f"{interval.high:+.3f}."
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class PlayedMatch:
    """A match of a run, with where it came in the run and who played it.

    :param order: Its place in the schedule, from 0: the order in which BG-59 applies
        results.
    :param first: The name of the first seat's bot.
    :param second: The name of the second seat's bot.
    :param record: How the match ended.
    """

    order: int
    first: str
    second: str
    record: MatchRecord

    @property
    def white(self) -> str:
        """The name of the bot that played White."""
        return self.first if self.record.first is Side.WHITE else self.second

    @property
    def winner(self) -> str:
        """The name of the bot that won."""
        return self.first if self.record.first_won else self.second


@dataclass(frozen=True, slots=True, kw_only=True)
class Pairing:
    """Two bots that play each other, and the seed of their matches.

    :param first: The name of the first seat's bot.
    :param second: The name of the second seat's bot.
    :param seed: The seed of the pair's matches: a series run with it replays them.
    """

    first: str
    second: str
    seed: int


@dataclass(frozen=True, slots=True, kw_only=True)
class MatchLog:
    """Everything a run of matches played, in the order it played it.

    :param seed: The run's seed.
    :param settings: The rules of every match.
    :param duplicate: Whether the matches were played in pairs with duplicate dice.
    :param matches: How many matches each pair was to play.
    :param pairings: The pairs, in order.
    :param played: The matches played, in schedule order.
    """

    seed: int
    settings: MatchSettings
    duplicate: bool
    matches: int
    pairings: tuple[Pairing, ...]
    played: tuple[PlayedMatch, ...]

    @property
    def bots(self) -> tuple[str, ...]:
        """The bots' names, in the order they first appear in the pairs."""
        names = (name for pair in self.pairings for name in (pair.first, pair.second))
        return tuple(dict.fromkeys(names))


def matches_json(log: MatchLog) -> str:
    """Write ``log`` as the JSON document of format version :data:`JSON_VERSION`.

    The header and the pairs are written compactly, and each match on a line of its
    own, in schedule order. The same log gives the same text, byte for byte: nothing
    in it depends on the clock or the machine.

    :param log: What the run played.
    :return: The document, with a final newline.
    """
    settings = log.settings
    header = [
        ("version", JSON_VERSION),
        ("seed", log.seed),
        ("length", settings.length),
        ("crawford", settings.crawford),
        ("jacoby", settings.jacoby),
        ("max_cube", settings.max_cube),
        ("duplicate", log.duplicate),
        ("matches_per_pair", log.matches),
        ("bots", list(log.bots)),
    ]
    pairs = [
        {"first": pair.first, "second": pair.second, "seed": pair.seed}
        for pair in log.pairings
    ]
    matches = [_match_entry(played) for played in log.played]
    lines = [f"  {json.dumps(key)}: {json.dumps(value)}," for key, value in header]
    lines += [*_block("pairs", pairs), *_block("matches", matches, last=True)]
    return "\n".join(["{", *lines, "}", ""])


def _match_entry(played: PlayedMatch) -> dict[str, object]:
    """Return one match's entry of the log."""
    record = played.record
    return {
        "order": played.order,
        "first": played.first,
        "second": played.second,
        "index": record.index,
        "white": played.white,
        "winner": played.winner,
        "first_score": record.first_score,
        "second_score": record.second_score,
        "games": len(record.games),
    }


def _block(key: str, entries: Sequence[object], *, last: bool = False) -> list[str]:
    """Write a list of entries, one per line, as the lines of a JSON member."""
    body = [f"    {json.dumps(entry)}" for entry in entries]
    body = [f"{line}," for line in body[:-1]] + body[-1:]
    tail = "  ]" if last else "  ],"
    return [f'  "{key}": [', *body, tail]
