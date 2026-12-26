"""The ratings report: BG-59's offline FIBS ratings, read for the catalogue (BG-63).

The report is the JSON file of :mod:`backgammon_ai.ratings` that a rating run writes
beside the TD champion (:data:`RATINGS_FILE`); the server reads it once, at start-up,
with the package's strict reader (:func:`~backgammon_ai.ratings.read_report`), and joins
each bot's rating to its catalogue bot by the arena's name for the bot.

Reading never stops the server and never reaches a client in a broken shape: a report
that is missing, unreadable, damaged or of another version leaves every rating out and
is logged, and the list of bots still works. A bot's results against PubEval whose
interval does not hold their estimate are left out of that bot's rating alone, and
logged: the wire refuses such an interval.

Only bots are rated (ADR-011), and the ratings are relative: every bot started at 1500.
The run's size is read from the report's last run (:class:`~backgammon_server.
application.catalogue.RatingsRun`), so a page can say what the ratings rest on.
"""

import logging
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Final

from backgammon_ai.ratings import (
    BotRating as ReportedRating,
)
from backgammon_ai.ratings import (
    InvalidRatingsError,
    RatingsReport,
    read_report,
)
from backgammon_ai.td import CHAMPION_FOLDER
from backgammon_server.application.catalogue import (
    BotRating,
    PubEvalRecord,
    RatingsRun,
)
from backgammon_server.application.logs import event

__all__ = ["RATINGS_FILE", "Ratings", "read_ratings"]

_LOGGER: Final = logging.getLogger(__name__)

RATINGS_FILE: Final = CHAMPION_FOLDER.parent / "ratings.json"
"""Where the committed report lives: ``models/ratings.json`` of the AI package, beside
the champion's folder (BG-59)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Ratings:
    """What the report gives the catalogue: each rated bot's rating, and the run.

    :param bots: Each rated bot's rating, by the arena's name for the bot.
    :param run: The last run of the report; ``None`` when no report could be read.
    """

    bots: dict[str, BotRating] = field(default_factory=dict)
    run: RatingsRun | None = None


def read_ratings(path: Path = RATINGS_FILE) -> Ratings:
    """Read the ratings report, leaving out what cannot be read, and logging it.

    :param path: The report; the committed one by default.
    :return: The ratings and the run; empty when the report is missing, unreadable or
        not a report this code reads.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        _LOGGER.warning(
            "the ratings report %s cannot be read: %s",
            path,
            error,
            extra=event("ratings.unreadable", path=str(path)),
        )
        return Ratings()
    try:
        report = read_report(text)
    except InvalidRatingsError as error:
        _LOGGER.warning(
            "the ratings report %s is not a valid report: %s",
            path,
            error,
            extra=event("ratings.invalid", path=str(path)),
        )
        return Ratings()
    return _ratings_of(report, path)


def _ratings_of(report: RatingsReport, path: Path) -> Ratings:
    """Return the catalogue's view of a valid report."""
    if not report.runs:
        _LOGGER.warning(
            "the ratings report %s holds no run: no ratings",
            path,
            extra=event("ratings.invalid", path=str(path)),
        )
        return Ratings()
    last = report.runs[-1]
    run = RatingsRun(
        as_of=date.fromisoformat(last.date),
        match_length=last.length,
        matches=last.matches,
        matches_per_pair=last.matches_per_pair,
        cube=last.max_cube > 1,
    )
    return Ratings(
        bots={bot.name: _rating(bot, path) for bot in report.bots},
        run=run,
    )


def _rating(bot: ReportedRating, path: Path) -> BotRating:
    """Return a bot's rating as the application has it."""
    versus = bot.pubeval
    record = None
    if versus is not None:
        low, high = versus.interval.low, versus.interval.high
        if low <= versus.points_per_game <= high:
            record = PubEvalRecord(
                games=versus.games,
                points_per_game=versus.points_per_game,
                low=low,
                high=high,
            )
        else:
            _LOGGER.warning(
                "the ratings report %s gives %s an interval that does not hold its "
                "points per game against PubEval: that result is left out",
                path,
                bot.name,
                extra=event("ratings.inconsistent", path=str(path), bot_id=bot.name),
            )
    return BotRating(
        fibs_rating=bot.rating,
        matches_played=bot.matches,
        matches_won=bot.wins,
        vs_pubeval=record,
    )
