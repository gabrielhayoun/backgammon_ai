"""The summary of a run, and its report as text.

:func:`summarize` reads a run's records from the first seat's side:

- each bot's :class:`Tally`: its wins, the gammons and backgammons among them, and
  the points it won;
- the first bot's win rate, with its Wilson interval over the games;
- the first bot's points per game, with the normal approximation's interval over the
  run's independent units: the games, or the pairs of games with duplicate dice,
  each pair counting the mean of its two games. That is where duplicate dice show
  the luck they remove.

:func:`format_report` writes the summary for people, in plain text: what was played,
one row per bot, the points per game, and how each interval was computed.
"""

import statistics
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from typing import Final

from backgammon_ai.arena.errors import InvalidSampleError
from backgammon_ai.arena.games import GameRecord, Series
from backgammon_ai.arena.stats import Interval, mean_interval, wilson_interval
from backgammon_engine import MatchSettings, WinLevel

__all__ = [
    "Summary",
    "Tally",
    "format_report",
    "format_table",
    "labels",
    "rules_text",
    "summarize",
]

_GAMES_PER_PAIR: Final = 2
"""Duplicate dice pair the games two by two."""

_FEWEST_UNITS: Final = 2
"""A mean's interval needs two units at least."""

_WILSON: Final = "Win-rate interval: Wilson score."
"""How the report names the win rate's interval."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Tally:
    """What one bot won over a run.

    :param wins: The games it won.
    :param gammons: The games among them it won with a gammon.
    :param backgammons: The games among them it won with a backgammon.
    :param points: The points it won.
    """

    wins: int
    gammons: int
    backgammons: int
    points: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Summary:
    """A run's results, read from the first bot's side.

    :param games: The games played.
    :param units: The independent units the points interval is computed over: the
        games, or the pairs with duplicate dice.
    :param first: What the first bot won.
    :param second: What the second bot won.
    :param win_rate: The first bot's share of the games.
    :param win_interval: Its Wilson interval, at 95%.
    :param points_per_game: The first bot's points per game: what it won minus what
        it lost, over the games.
    :param points_interval: Its interval at 95%; ``None`` with fewer than two units.
    """

    games: int
    units: int
    first: Tally
    second: Tally
    win_rate: float
    win_interval: Interval
    points_per_game: float
    points_interval: Interval | None


def summarize(records: Sequence[GameRecord], series: Series) -> Summary:
    """Summarize the records of a run, which may have been cut short.

    :param records: The games played, in order.
    :param series: How they were played; only whether the dice were duplicated
        counts here.
    :return: The summary.
    :raises InvalidSampleError: If there is no record, or if the dice were duplicated
        and the records leave a game unpaired.
    """
    if not records:
        msg = "a summary needs at least one game"
        raise InvalidSampleError(msg)
    if series.duplicate and len(records) % _GAMES_PER_PAIR:
        msg = (
            f"duplicate dice pair the games, but {len(records)} games leave one "
            "unpaired"
        )
        raise InvalidSampleError(msg)
    first = _tally(record for record in records if record.first_won)
    second = _tally(record for record in records if not record.first_won)
    points = [record.first_points for record in records]
    units = _pair_means(points) if series.duplicate else [float(p) for p in points]
    return Summary(
        games=len(records),
        units=len(units),
        first=first,
        second=second,
        win_rate=first.wins / len(records),
        win_interval=wilson_interval(first.wins, len(records)),
        points_per_game=statistics.fmean(points),
        points_interval=mean_interval(units) if len(units) >= _FEWEST_UNITS else None,
    )


def _tally(won: Iterable[GameRecord]) -> Tally:
    """Return the tally of the games in ``won``, all won by the same bot."""
    games = list(won)
    return Tally(
        wins=len(games),
        gammons=sum(game.level is WinLevel.GAMMON for game in games),
        backgammons=sum(game.level is WinLevel.BACKGAMMON for game in games),
        points=sum(game.points for game in games),
    )


def _pair_means(points: Sequence[int]) -> list[float]:
    """Return the mean of each pair of games: games 0 and 1, then 2 and 3, and so on."""
    return [
        statistics.fmean(points[start : start + _GAMES_PER_PAIR])
        for start in range(0, len(points), _GAMES_PER_PAIR)
    ]


def labels(first: str, second: str) -> tuple[str, str]:
    """Return how the report names the two bots: by name, and by position if needed.

    :param first: The first bot's name.
    :param second: The second bot's name.
    :return: The names, followed by ``(1)`` and ``(2)`` when they are the same.

    >>> labels("random", "random")
    ('random (1)', 'random (2)')
    """
    if first == second:
        return f"{first} (1)", f"{second} (2)"
    return first, second


def format_report(summary: Summary, series: Series, names: tuple[str, str]) -> str:
    """Write ``summary`` as plain text, for people.

    :param summary: The run's summary.
    :param series: How the run was played: its seed and its dice.
    :param names: The two bots' names, in order.
    :return: The report, without a final newline.
    """
    first, second = labels(*names)
    dice = (
        "Each pair of games has the same dice, with the sides swapped."
        if series.duplicate
        else "Each game has its own dice."
    )
    lines = [
        f"{first} against {second}: {_count(summary.games, 'game')} from seed "
        f"{series.seed}.",
        f"{rules_text(series.settings)}; the players take turns at White.",
        dice,
        "",
        *_table(summary, (first, second)),
        "",
        *_points_lines(summary, series, first),
    ]
    return "\n".join(lines)


def rules_text(settings: MatchSettings) -> str:
    """Describe how the games or matches of a run are played, without a final stop.

    :param settings: The rules of the run.
    :return: For example ``Single money games without the cube``, or ``Matches to 5
        points with the cube up to 64 and the Crawford rule``.

    >>> rules_text(MatchSettings(length=None, crawford=False, jacoby=False, max_cube=1))
    'Single money games without the cube'
    >>> rules_text(MatchSettings(length=3, crawford=True, jacoby=False, max_cube=8))
    'Matches to 3 points with the cube up to 8 and the Crawford rule'
    """
    cube = settings.max_cube > 1
    if settings.length is None:
        if not cube:
            return "Single money games without the cube"
        jacoby = "with" if settings.jacoby else "without"
        return (
            f"Money games with the cube up to {settings.max_cube}, {jacoby} the "
            "Jacoby rule"
        )
    points = _count(settings.length, "point")
    played = f"Matches to {points}"
    if not cube:
        return f"{played} without the cube"
    crawford = " and the Crawford rule" if settings.length > 1 else ""
    return f"{played} with the cube up to {settings.max_cube}{crawford}"


def _table(summary: Summary, names: tuple[str, str]) -> list[str]:
    """Return the table: a header, then one row per bot."""
    high, low = summary.win_interval.high, summary.win_interval.low
    return format_table(
        [
            (
                "",
                "Wins",
                "Win rate",
                "95% interval",
                "Gammons",
                "Backgammons",
                "Points",
            ),
            _row(names[0], summary.first, summary.win_rate, low, high),
            _row(names[1], summary.second, 1 - summary.win_rate, 1 - high, 1 - low),
        ],
        left={0, 3},
    )


def format_table(rows: Sequence[Sequence[str]], *, left: Collection[int]) -> list[str]:
    """Lay out rows of cells in aligned columns, two spaces apart.

    :param rows: The rows, the header first; every row has the same cells.
    :param left: The columns whose cells are left-aligned; the others are right-aligned.
    :return: One line per row, without trailing spaces.

    >>> format_table([("bot", "wins"), ("random", "2")], left={0})
    ['bot     wins', 'random     2']
    """
    widths = [max(len(row[column]) for row in rows) for column in range(len(rows[0]))]
    return [
        "  ".join(
            cell.ljust(width) if column in left else cell.rjust(width)
            for column, (cell, width) in enumerate(zip(row, widths, strict=True))
        ).rstrip()
        for row in rows
    ]


def _row(
    name: str, tally: Tally, rate: float, low: float, high: float
) -> tuple[str, ...]:
    """Return one bot's row of the table."""
    return (
        name,
        f"{tally.wins:,}",
        f"{rate:.1%}",
        f"{low:.1%} to {high:.1%}",
        f"{tally.gammons:,}",
        f"{tally.backgammons:,}",
        f"{tally.points:,}",
    )


def _points_lines(summary: Summary, series: Series, first: str) -> list[str]:
    """Return the points per game, then how each interval was computed."""
    unit = "pair" if series.duplicate else "game"
    points = f"Points per game for {first}: {summary.points_per_game:+.3f}"
    interval = summary.points_interval
    if interval is None:
        return [f"{points}; an interval needs two {unit}s.", _WILSON]
    return [
        f"{points}, 95% interval {interval.low:+.3f} to {interval.high:+.3f}.",
        _WILSON,
        f"Points interval: normal approximation over {_count(summary.units, unit)}.",
    ]


def _count(number: int, noun: str) -> str:
    """Write a count with its noun: ``1 game``, ``1,000 games``."""
    return f"{number:,} {noun}" if number == 1 else f"{number:,} {noun}s"
