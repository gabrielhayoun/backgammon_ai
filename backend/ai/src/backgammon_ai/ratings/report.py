"""The ratings report: each bot's rating, what stands behind it, and its history.

A report is the committed result of rating runs, which the server's catalogue and the
leaderboard read (BG-63, BG-71). It is a JSON document of format
``backgammon-bot-ratings``, version 1, that holds:

- the constants the ratings were made with: the starting rating and the two numbers
  of the newcomer ramp (``start_rating``, ``ramp_start`` and ``ramp_points``), which
  the reader checks against the code's, so that a run never continues a report that
  was rated with another factor;
- ``runs``: every run that rated matches, oldest first: its date, the seed and rules
  of its round-robin, the games and matches played, and the SHA-256 of the match log
  it was rated from (a log is rated once);
- ``bots``: each rated bot, best first: its rating, its matches, wins and games, its
  experience in match points, its points per game against PubEval when measured (with
  its 95% interval), and its history, one entry per run it took part in.

A new run is added with :func:`add_run`: it continues from the ratings the report
holds and appends to the history, so ratings are kept with their changes. Ratings are
kept to two decimals, as the report writes them, so a report that is read and written
again is the same bytes. :func:`read_report` validates
the document strictly, and refuses what the format does not say.
"""

import datetime
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from backgammon_ai.ratings.errors import InvalidRatingsError, RunAlreadyRatedError
from backgammon_ai.ratings.fibs import (
    RAMP_POINTS,
    RAMP_START,
    START_RATING,
    Rating,
    RatingOutcome,
)

__all__ = [
    "FORMAT",
    "VERSION",
    "BotRating",
    "PubEvalResult",
    "RatingsReport",
    "RunEntry",
    "RunInfo",
    "Span",
    "add_run",
    "read_report",
    "report_json",
]

FORMAT: Final = "backgammon-bot-ratings"
"""The name of the document's format."""

VERSION: Final = 1
"""The version of the document's format: a reader refuses another."""

_RATING_PLACES: Final = 2
"""A rating is kept to this many decimals."""

_DIGEST_LENGTH: Final = 64
"""The length of a SHA-256 digest in hexadecimal."""

_HEX: Final = frozenset("0123456789abcdef")
"""The characters of a lower-case hexadecimal digest."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Span:
    """A confidence interval: the values between ``low`` and ``high``.

    :param low: The lower end.
    :param high: The upper end, not below the lower.
    """

    low: float
    high: float


@dataclass(frozen=True, slots=True, kw_only=True)
class PubEvalResult:
    """A bot's results against PubEval in single money games without the cube.

    :param games: The duplicate-dice games played.
    :param wins: The games the bot won.
    :param seed: The seed the games were drawn from.
    :param points_per_game: The bot's points per game, which is 0 for PubEval itself.
    :param interval: Its 95% interval over the pairs of games.
    """

    games: int
    wins: int
    seed: int
    points_per_game: float
    interval: Span


@dataclass(frozen=True, slots=True, kw_only=True)
class RunEntry:
    """What one run did to one bot: its place in the bot's history.

    :param date: The run's date, ``YYYY-MM-DD``.
    :param seed: The run's seed.
    :param matches: The bot's matches in the run.
    :param wins: The matches among them it won.
    :param before: Its rating before the run.
    :param after: Its rating after the run.
    """

    date: str
    seed: int
    matches: int
    wins: int
    before: float
    after: float

    @property
    def change(self) -> float:
        """What the run changed the rating by."""
        return round(self.after - self.before, _RATING_PLACES)


@dataclass(frozen=True, slots=True, kw_only=True)
class BotRating:
    """One rated bot.

    :param name: The bot's name in the arena's registry.
    :param rating: Its FIBS rating, after the last run.
    :param matches: The matches it has been rated on, in every run.
    :param wins: The matches among them it won.
    :param games: The games played in those matches.
    :param experience: The total length of those matches in points.
    :param pubeval: Its results against PubEval, or ``None`` if never measured.
    :param history: One entry for each run it took part in, oldest first.
    """

    name: str
    rating: float
    matches: int
    wins: int
    games: int
    experience: int
    pubeval: PubEvalResult | None
    history: tuple[RunEntry, ...]

    @property
    def state(self) -> Rating:
        """The bot's rating as the update continues from it."""
        return Rating(
            rating=self.rating,
            matches=self.matches,
            wins=self.wins,
            games=self.games,
            experience=self.experience,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class RunInfo:
    """A rating run: the round-robin it was rated from, and when.

    :param date: The run's date, ``YYYY-MM-DD``.
    :param seed: The round-robin's seed.
    :param length: The matches' length in points.
    :param crawford: Whether the matches had the Crawford rule.
    :param max_cube: The highest value the cube could reach; 1 is no cube.
    :param duplicate: Whether the matches were played in pairs with duplicate dice.
    :param matches_per_pair: How many matches each pair was to play.
    :param matches: The matches rated.
    :param games: The games they took.
    :param log_sha256: The SHA-256 of the match log's bytes, in hexadecimal.
    :param bots: The bots that played, in the order the log lists them.
    """

    date: str
    seed: int
    length: int
    crawford: bool
    max_cube: int
    duplicate: bool
    matches_per_pair: int
    matches: int
    games: int
    log_sha256: str
    bots: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class RatingsReport:
    """The report: its runs and its rated bots.

    :param runs: Every run, oldest first.
    :param bots: Every rated bot, best rated first.
    """

    runs: tuple[RunInfo, ...]
    bots: tuple[BotRating, ...]

    def bot(self, name: str) -> BotRating | None:
        """Return the bot called ``name``, or ``None`` if it was never rated."""
        return next((bot for bot in self.bots if bot.name == name), None)

    @property
    def ratings(self) -> dict[str, Rating]:
        """Every bot's rating as the next run continues from it."""
        return {bot.name: bot.state for bot in self.bots}


def add_run(
    previous: RatingsReport | None,
    run: RunInfo,
    outcome: RatingOutcome,
    pubeval: Mapping[str, PubEvalResult],
) -> RatingsReport:
    """Add a run to a report: the ratings it ended with and one history entry each.

    The bots that played the run move to their new ratings; the others keep theirs.
    A bot's results against PubEval are replaced when the run measured them and kept
    when it did not.

    :param previous: The report so far, or ``None`` for the first run.
    :param run: The run that was rated.
    :param outcome: Its ratings, which continued from ``previous``'s.
    :param pubeval: The bots' results against PubEval measured by this run.
    :return: The new report.
    :raises RunAlreadyRatedError: If a run with the same log is already in it.
    """
    before = previous or RatingsReport(runs=(), bots=())
    if any(known.log_sha256 == run.log_sha256 for known in before.runs):
        msg = f"the match log {run.log_sha256[:12]} is already rated in this report"
        raise RunAlreadyRatedError(msg)
    bots = {bot.name: bot for bot in before.bots}
    for name in run.bots:
        old = bots.get(name)
        state = outcome.ratings[name]
        start = START_RATING if old is None else old.rating
        entry = RunEntry(
            date=run.date,
            seed=run.seed,
            matches=state.matches - (0 if old is None else old.matches),
            wins=state.wins - (0 if old is None else old.wins),
            before=start,
            after=round(state.rating, _RATING_PLACES),
        )
        bots[name] = BotRating(
            name=name,
            rating=entry.after,
            matches=state.matches,
            wins=state.wins,
            games=state.games,
            experience=state.experience,
            pubeval=pubeval.get(name, None if old is None else old.pubeval),
            history=(*(() if old is None else old.history), entry),
        )
    ranked = sorted(bots.values(), key=lambda bot: (-bot.rating, bot.name))
    return RatingsReport(runs=(*before.runs, run), bots=tuple(ranked))


def report_json(report: RatingsReport) -> str:
    """Write ``report`` as the JSON document of format version :data:`VERSION`.

    The same report gives the same text, byte for byte.

    :param report: The report to write.
    :return: The document, indented, with a final newline.
    """
    document = {
        "format": FORMAT,
        "version": VERSION,
        "start_rating": START_RATING,
        "ramp_start": RAMP_START,
        "ramp_points": RAMP_POINTS,
        "runs": [_run_entry(run) for run in report.runs],
        "bots": [_bot_entry(bot) for bot in report.bots],
    }
    return f"{json.dumps(document, indent=2)}\n"


def _run_entry(run: RunInfo) -> dict[str, object]:
    """Return a run's entry of the document."""
    return {
        "date": run.date,
        "seed": run.seed,
        "length": run.length,
        "crawford": run.crawford,
        "max_cube": run.max_cube,
        "duplicate": run.duplicate,
        "matches_per_pair": run.matches_per_pair,
        "matches": run.matches,
        "games": run.games,
        "log_sha256": run.log_sha256,
        "bots": list(run.bots),
    }


def _bot_entry(bot: BotRating) -> dict[str, object]:
    """Return a bot's entry of the document."""
    pubeval = bot.pubeval
    return {
        "name": bot.name,
        "rating": bot.rating,
        "matches": bot.matches,
        "wins": bot.wins,
        "games": bot.games,
        "experience": bot.experience,
        "pubeval": None
        if pubeval is None
        else {
            "games": pubeval.games,
            "wins": pubeval.wins,
            "seed": pubeval.seed,
            "points_per_game": pubeval.points_per_game,
            "low": pubeval.interval.low,
            "high": pubeval.interval.high,
        },
        "history": [
            {
                "date": entry.date,
                "seed": entry.seed,
                "matches": entry.matches,
                "wins": entry.wins,
                "before": entry.before,
                "after": entry.after,
                "change": entry.change,
            }
            for entry in bot.history
        ],
    }


def read_report(text: str) -> RatingsReport:
    """Read a ratings document, and validate it strictly.

    :param text: The document.
    :return: The report.
    :raises InvalidRatingsError: If the text is not JSON, is of another format or
        version, lacks a field, holds one the format does not know, has a value of the
        wrong kind or out of range, or has a history that does not add up to its bot's
        totals.
    """
    try:
        document: object = json.loads(text)
    except ValueError as error:
        msg = f"the ratings are not JSON: {error}"
        raise InvalidRatingsError(msg) from error
    keys = ("format", "version", "start_rating", "ramp_start", "ramp_points")
    top = _fields(document, (*keys, "runs", "bots"), "the document")
    if top["format"] != FORMAT:
        msg = f"the document's format is {top['format']!r}, not {FORMAT!r}"
        raise InvalidRatingsError(msg)
    if top["version"] != VERSION:
        msg = f"the document's version is {top['version']!r}, not {VERSION}"
        raise InvalidRatingsError(msg)
    for key, known in (
        ("start_rating", START_RATING),
        ("ramp_start", RAMP_START),
        ("ramp_points", RAMP_POINTS),
    ):
        if top[key] != known:
            msg = f"the report was rated with {key} {top[key]!r}, not {known}"
            raise InvalidRatingsError(msg)
    runs = tuple(_read_run(run) for run in _items(top["runs"], "runs"))
    bots = tuple(_read_bot(bot) for bot in _items(top["bots"], "bots"))
    names = [bot.name for bot in bots]
    if len(set(names)) != len(names):
        msg = "a bot is listed more than once"
        raise InvalidRatingsError(msg)
    if bots != tuple(sorted(bots, key=lambda bot: (-bot.rating, bot.name))):
        msg = "the bots are not listed best rated first"
        raise InvalidRatingsError(msg)
    return RatingsReport(runs=runs, bots=bots)


def _read_run(value: object) -> RunInfo:
    """Read and validate a run's entry."""
    where = "a run"
    fields = _fields(
        value,
        (
            "date",
            "seed",
            "length",
            "crawford",
            "max_cube",
            "duplicate",
            "matches_per_pair",
            "matches",
            "games",
            "log_sha256",
            "bots",
        ),
        where,
    )
    digest = _text(fields, "log_sha256", where)
    if len(digest) != _DIGEST_LENGTH or not set(digest) <= _HEX:
        msg = f"{where}'s log_sha256 is not a SHA-256 in hexadecimal: {digest!r}"
        raise InvalidRatingsError(msg)
    names = tuple(_name(name) for name in _items(fields["bots"], "the bots of a run"))
    return RunInfo(
        date=_date(fields, where),
        seed=_int(fields, "seed", where, minimum=None),
        length=_int(fields, "length", where, minimum=1),
        crawford=_flag(fields, "crawford", where),
        max_cube=_int(fields, "max_cube", where, minimum=1),
        duplicate=_flag(fields, "duplicate", where),
        matches_per_pair=_int(fields, "matches_per_pair", where, minimum=1),
        matches=_int(fields, "matches", where, minimum=1),
        games=_int(fields, "games", where, minimum=1),
        log_sha256=digest,
        bots=names,
    )


def _name(value: object) -> str:
    """Return a bot's name, which is a non-empty text."""
    if not isinstance(value, str) or not value:
        msg = f"a bot's name is not a text: {value!r}"
        raise InvalidRatingsError(msg)
    return value


def _read_bot(value: object) -> BotRating:
    """Read and validate a bot's entry, and that its history adds up."""
    keys = ("name", "rating", "matches", "wins", "games", "experience")
    fields = _fields(value, (*keys, "pubeval", "history"), "a bot")
    name = _text(fields, "name", "a bot")
    where = f"bot {name}"
    entries = _items(fields["history"], where)
    history = tuple(_read_entry(entry, where) for entry in entries)
    bot = BotRating(
        name=name,
        rating=_number(fields, "rating", where),
        matches=_int(fields, "matches", where, minimum=0),
        wins=_int(fields, "wins", where, minimum=0),
        games=_int(fields, "games", where, minimum=0),
        experience=_int(fields, "experience", where, minimum=0),
        pubeval=_read_pubeval(fields["pubeval"], where),
        history=history,
    )
    _check_history(bot)
    return bot


def _check_history(bot: BotRating) -> None:
    """Raise :class:`InvalidRatingsError` unless a bot's history adds up."""
    where = f"bot {bot.name}"
    if bot.wins > bot.matches:
        msg = f"{where} has more wins than matches"
        raise InvalidRatingsError(msg)
    if sum(entry.matches for entry in bot.history) != bot.matches:
        msg = f"{where}'s history does not add up to its matches"
        raise InvalidRatingsError(msg)
    if sum(entry.wins for entry in bot.history) != bot.wins:
        msg = f"{where}'s history does not add up to its wins"
        raise InvalidRatingsError(msg)
    if bot.history and bot.history[-1].after != bot.rating:
        msg = f"{where}'s last history entry does not end at its rating"
        raise InvalidRatingsError(msg)


def _read_entry(value: object, where: str) -> RunEntry:
    """Read and validate one history entry of a bot."""
    keys = ("date", "seed", "matches", "wins", "before", "after", "change")
    fields = _fields(value, keys, f"a history entry of {where}")
    entry = RunEntry(
        date=_date(fields, where),
        seed=_int(fields, "seed", where, minimum=None),
        matches=_int(fields, "matches", where, minimum=0),
        wins=_int(fields, "wins", where, minimum=0),
        before=_number(fields, "before", where),
        after=_number(fields, "after", where),
    )
    if _number(fields, "change", where) != entry.change:
        msg = f"a history entry of {where} has a change that is not after minus before"
        raise InvalidRatingsError(msg)
    return entry


def _read_pubeval(value: object, where: str) -> PubEvalResult | None:
    """Read and validate a bot's results against PubEval, which may be ``None``."""
    if value is None:
        return None
    keys = ("games", "wins", "seed", "points_per_game", "low", "high")
    fields = _fields(value, keys, f"the PubEval results of {where}")
    low, high = _number(fields, "low", where), _number(fields, "high", where)
    if low > high:
        msg = f"the PubEval interval of {where} ends before it starts"
        raise InvalidRatingsError(msg)
    games = _int(fields, "games", where, minimum=1)
    wins = _int(fields, "wins", where, minimum=0)
    if wins > games:
        msg = f"{where} has more PubEval wins than games"
        raise InvalidRatingsError(msg)
    return PubEvalResult(
        games=games,
        wins=wins,
        seed=_int(fields, "seed", where, minimum=None),
        points_per_game=_number(fields, "points_per_game", where),
        interval=Span(low=low, high=high),
    )


def _fields(value: object, keys: tuple[str, ...], where: str) -> dict[str, object]:
    """Return ``value`` as an object with exactly ``keys``, or refuse it."""
    if not isinstance(value, dict):
        msg = f"{where} is not an object"
        raise InvalidRatingsError(msg)
    fields: dict[str, object] = {str(key): item for key, item in value.items()}
    missing = [key for key in keys if key not in fields]
    unknown = [key for key in fields if key not in keys]
    if missing or unknown:
        msg = f"{where} lacks {missing} and has the unknown {unknown}"
        raise InvalidRatingsError(msg)
    return fields


def _items(value: object, where: str) -> list[object]:
    """Return ``value`` as a list, or refuse it."""
    if not isinstance(value, list):
        msg = f"{where} is not a list"
        raise InvalidRatingsError(msg)
    return list(value)


def _int(
    fields: Mapping[str, object], key: str, where: str, *, minimum: int | None
) -> int:
    """Return a whole number field, at least ``minimum`` if one is given."""
    value = fields[key]
    if not isinstance(value, int) or isinstance(value, bool):
        msg = f"{key} of {where} is not a whole number: {value!r}"
        raise InvalidRatingsError(msg)
    if minimum is not None and value < minimum:
        msg = f"{key} of {where} is below {minimum}: {value}"
        raise InvalidRatingsError(msg)
    return value


def _number(fields: Mapping[str, object], key: str, where: str) -> float:
    """Return a finite number field."""
    value = fields[key]
    if (
        not isinstance(value, int | float)
        or isinstance(value, bool)
        or not math.isfinite(value)
    ):
        msg = f"{key} of {where} is not a finite number: {value!r}"
        raise InvalidRatingsError(msg)
    return float(value)


def _text(fields: Mapping[str, object], key: str, where: str) -> str:
    """Return a non-empty text field."""
    value = fields[key]
    if not isinstance(value, str) or not value:
        msg = f"{key} of {where} is not a text: {value!r}"
        raise InvalidRatingsError(msg)
    return value


def _flag(fields: Mapping[str, object], key: str, where: str) -> bool:
    """Return a true-or-false field."""
    value = fields[key]
    if not isinstance(value, bool):
        msg = f"{key} of {where} is not true or false: {value!r}"
        raise InvalidRatingsError(msg)
    return value


def _date(fields: Mapping[str, object], where: str) -> str:
    """Return a date field, ``YYYY-MM-DD``."""
    value = _text(fields, "date", where)
    try:
        parsed = datetime.date.fromisoformat(value)
    except ValueError as error:
        msg = f"date of {where} is not a date: {value!r}"
        raise InvalidRatingsError(msg) from error
    if parsed.isoformat() != value:
        msg = f"date of {where} is not written YYYY-MM-DD: {value!r}"
        raise InvalidRatingsError(msg)
    return value
