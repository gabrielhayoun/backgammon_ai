"""Ratings for the built-in bots, by the FIBS formula (BG-59, ADR-011).

Only bots are rated: people play as guests and never against each other (ADR-010), and
outside bots are not in the arena. A rating is the result of a seeded round-robin of
matches to n points, played offline by the arena, whose results are rated one after
the other in the order they were played; the report that holds them is committed
beside the champion and read by the server.

- :mod:`~backgammon_ai.ratings.fibs` is the formula and the deterministic update: pure
  functions of the matches' results and their order, with no I/O and no numpy.
- :mod:`~backgammon_ai.ratings.report` is the versioned JSON report, with its strict
  reader and the append of a run to the history.
- :mod:`~backgammon_ai.ratings.errors` holds the package's exceptions.

The package imports the AI package's errors only: it knows nothing of the arena that
plays the matches (the arena's ``ratings`` command is its caller). Every public name is
importable from here.

>>> results = [MatchResult(winner="a", loser="b", length=5)]
>>> after = rate_matches(results).ratings
>>> round(after["a"].rating, 2), round(after["b"].rating, 2)
(1522.36, 1477.64)
"""

from backgammon_ai.ratings.errors import (
    InvalidRatingsError,
    RatingsError,
    RunAlreadyRatedError,
)
from backgammon_ai.ratings.fibs import (
    RAMP_POINTS,
    RAMP_START,
    START_RATING,
    MatchResult,
    Rating,
    RatingChange,
    RatingOutcome,
    ramp,
    rate_match,
    rate_matches,
    stake,
    win_probability,
)
from backgammon_ai.ratings.report import (
    FORMAT,
    VERSION,
    BotRating,
    PubEvalResult,
    RatingsReport,
    RunEntry,
    RunInfo,
    Span,
    add_run,
    read_report,
    report_json,
)

__all__ = [
    "FORMAT",
    "RAMP_POINTS",
    "RAMP_START",
    "START_RATING",
    "VERSION",
    "BotRating",
    "InvalidRatingsError",
    "MatchResult",
    "PubEvalResult",
    "Rating",
    "RatingChange",
    "RatingOutcome",
    "RatingsError",
    "RatingsReport",
    "RunAlreadyRatedError",
    "RunEntry",
    "RunInfo",
    "Span",
    "add_run",
    "ramp",
    "rate_match",
    "rate_matches",
    "read_report",
    "report_json",
    "stake",
    "win_probability",
]
