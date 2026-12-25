"""The reader of a match log: the JSON a round-robin writes, as a rating run reads it.

:func:`~backgammon_ai.arena.match_report.matches_json` writes a run of matches as a
versioned document, each match on a line of its own with its place, ``order``, in the
schedule. The ratings of BG-59 read that document back with :func:`read_match_log`,
which validates it strictly and refuses what the writer cannot have written, and
:func:`rated_results` turns it into the results the update takes, in ``order``: the
order of the lines in the file never counts.

Only matches to n points are rated: a log of money games has no length, and is refused.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from backgammon_ai.arena.errors import ArenaError
from backgammon_ai.arena.match_report import JSON_VERSION
from backgammon_ai.ratings import MatchResult

__all__ = [
    "InvalidMatchLogError",
    "LoggedMatch",
    "LoggedPair",
    "MatchLogDocument",
    "rated_results",
    "read_match_log",
]

_HEADER: Final = (
    "version",
    "seed",
    "length",
    "crawford",
    "jacoby",
    "max_cube",
    "duplicate",
    "matches_per_pair",
    "bots",
)
"""The header's keys, as the writer lists them."""

_MATCH: Final = (
    "order",
    "first",
    "second",
    "index",
    "white",
    "winner",
    "first_score",
    "second_score",
    "games",
)
"""A match's keys."""


class InvalidMatchLogError(ArenaError, ValueError):
    """A match log is not a document the arena's writer could have written.

    The message says what is wrong and where.
    """


@dataclass(frozen=True, slots=True, kw_only=True)
class LoggedPair:
    """Two bots that played each other, and the seed of their matches.

    :param first: The name of the first seat's bot.
    :param second: The name of the second seat's bot.
    :param seed: The seed of the pair's matches.
    """

    first: str
    second: str
    seed: int


@dataclass(frozen=True, slots=True, kw_only=True)
class LoggedMatch:
    """One match of a log.

    :param order: Its place in the schedule, from 0.
    :param first: The name of the first seat's bot.
    :param second: The name of the second seat's bot.
    :param index: Its index in its pair's series.
    :param white: The bot that played White in its first game.
    :param winner: The bot that won.
    :param first_score: The first bot's final score.
    :param second_score: The second bot's final score.
    :param games: The games it took.
    """

    order: int
    first: str
    second: str
    index: int
    white: str
    winner: str
    first_score: int
    second_score: int
    games: int

    @property
    def loser(self) -> str:
        """The bot that lost."""
        return self.second if self.winner == self.first else self.first


@dataclass(frozen=True, slots=True, kw_only=True)
class MatchLogDocument:
    """A match log, as written.

    :param seed: The round-robin's seed.
    :param length: The matches' length in points.
    :param crawford: Whether the matches had the Crawford rule.
    :param jacoby: Whether the Jacoby rule was on (it is for money games only).
    :param max_cube: The highest value the cube could reach; 1 is no cube.
    :param duplicate: Whether the matches were played in pairs with duplicate dice.
    :param matches_per_pair: How many matches each pair was to play.
    :param bots: The bots' names, in the order they first appear in the pairs.
    :param pairs: The pairs, in order.
    :param matches: The matches, sorted by ``order``.
    """

    seed: int
    length: int
    crawford: bool
    jacoby: bool
    max_cube: int
    duplicate: bool
    matches_per_pair: int
    bots: tuple[str, ...]
    pairs: tuple[LoggedPair, ...]
    matches: tuple[LoggedMatch, ...]

    @property
    def games(self) -> int:
        """The games played in all the matches."""
        return sum(match.games for match in self.matches)

    @property
    def players(self) -> tuple[str, ...]:
        """The bots that played a match, in the order of ``bots``.

        A log cut short can list a bot that has not played yet.
        """
        played = {
            name for match in self.matches for name in (match.first, match.second)
        }
        return tuple(name for name in self.bots if name in played)


def read_match_log(text: str) -> MatchLogDocument:
    """Read a match log, and validate it.

    :param text: The document the round-robin's ``--json`` wrote.
    :return: The log, its matches sorted by ``order``.
    :raises InvalidMatchLogError: If the text is not JSON, is of another version, lacks
        a field or holds one it does not know, has a value of the wrong kind, is a log
        of money games, holds no match, names a bot that is not in its list, has a
        winner who did not play the match, or numbers its matches other than from 0
        without a gap.
    """
    try:
        document: object = json.loads(text)
    except ValueError as error:
        msg = f"the match log is not JSON: {error}"
        raise InvalidMatchLogError(msg) from error
    top = _fields(document, (*_HEADER, "pairs", "matches"), "the log")
    if top["version"] != JSON_VERSION:
        msg = (
            f"the log's version is {top['version']!r}: this reader knows {JSON_VERSION}"
        )
        raise InvalidMatchLogError(msg)
    if top["length"] is None:
        msg = "the log is of money games: only matches to n points are rated"
        raise InvalidMatchLogError(msg)
    bots = tuple(_text(name, "a bot") for name in _items(top["bots"], "bots"))
    pairs = tuple(_pair(pair, bots) for pair in _items(top["pairs"], "pairs"))
    matches = sorted(
        (_match(match, bots) for match in _items(top["matches"], "matches")),
        key=lambda match: match.order,
    )
    if not matches:
        msg = "the log holds no match to rate"
        raise InvalidMatchLogError(msg)
    if [match.order for match in matches] != list(range(len(matches))):
        msg = "the matches are not numbered 0, 1, 2... without a gap or a repeat"
        raise InvalidMatchLogError(msg)
    return MatchLogDocument(
        seed=_int(top, "seed", "the log"),
        length=_int(top, "length", "the log", minimum=1),
        crawford=_flag(top, "crawford"),
        jacoby=_flag(top, "jacoby"),
        max_cube=_int(top, "max_cube", "the log", minimum=1),
        duplicate=_flag(top, "duplicate"),
        matches_per_pair=_int(top, "matches_per_pair", "the log", minimum=1),
        bots=bots,
        pairs=pairs,
        matches=tuple(matches),
    )


def rated_results(log: MatchLogDocument) -> tuple[MatchResult, ...]:
    """Return the log's matches as results to rate, in the order they were played.

    :param log: The log.
    :return: One result per match, by ``order``.
    """
    return tuple(
        MatchResult(
            winner=match.winner, loser=match.loser, length=log.length, games=match.games
        )
        for match in log.matches
    )


def _pair(value: object, bots: tuple[str, ...]) -> LoggedPair:
    """Read a pair of the log."""
    fields = _fields(value, ("first", "second", "seed"), "a pair")
    first, second = (
        _text(fields["first"], "a pair's bot"),
        _text(fields["second"], "a pair's bot"),
    )
    _known(bots, first, second)
    return LoggedPair(first=first, second=second, seed=_int(fields, "seed", "a pair"))


def _match(value: object, bots: tuple[str, ...]) -> LoggedMatch:
    """Read a match of the log, and check who played it and who won."""
    fields = _fields(value, _MATCH, "a match")
    first, second = (
        _text(fields["first"], "a match's bot"),
        _text(fields["second"], "a match's bot"),
    )
    white, winner = (
        _text(fields["white"], "a match's white"),
        _text(fields["winner"], "a match's winner"),
    )
    _known(bots, first, second)
    if first == second or {white, winner} - {first, second}:
        msg = f"a match of {first} and {second} has White {white} and winner {winner}"
        raise InvalidMatchLogError(msg)
    return LoggedMatch(
        order=_int(fields, "order", "a match", minimum=0),
        first=first,
        second=second,
        index=_int(fields, "index", "a match", minimum=0),
        white=white,
        winner=winner,
        first_score=_int(fields, "first_score", "a match", minimum=0),
        second_score=_int(fields, "second_score", "a match", minimum=0),
        games=_int(fields, "games", "a match", minimum=1),
    )


def _known(bots: tuple[str, ...], *names: str) -> None:
    """Raise :class:`InvalidMatchLogError` unless every name is in the log's bots."""
    for name in names:
        if name not in bots:
            msg = f"{name} plays in the log but is not among its bots"
            raise InvalidMatchLogError(msg)


def _fields(value: object, keys: tuple[str, ...], where: str) -> dict[str, object]:
    """Return ``value`` as an object with exactly ``keys``, or refuse it."""
    if not isinstance(value, dict):
        msg = f"{where} is not an object"
        raise InvalidMatchLogError(msg)
    fields: dict[str, object] = {str(key): item for key, item in value.items()}
    missing = [key for key in keys if key not in fields]
    unknown = [key for key in fields if key not in keys]
    if missing or unknown:
        msg = f"{where} lacks {missing} and has the unknown {unknown}"
        raise InvalidMatchLogError(msg)
    return fields


def _items(value: object, where: str) -> list[object]:
    """Return ``value`` as a list, or refuse it."""
    if not isinstance(value, list):
        msg = f"the log's {where} are not a list"
        raise InvalidMatchLogError(msg)
    return list(value)


def _int(
    fields: Mapping[str, object], key: str, where: str, *, minimum: int | None = None
) -> int:
    """Return a whole number field, at least ``minimum`` if one is given."""
    value = fields[key]
    if not isinstance(value, int) or isinstance(value, bool):
        msg = f"{key} of {where} is not a whole number: {value!r}"
        raise InvalidMatchLogError(msg)
    if minimum is not None and value < minimum:
        msg = f"{key} of {where} is below {minimum}: {value}"
        raise InvalidMatchLogError(msg)
    return value


def _flag(fields: Mapping[str, object], key: str) -> bool:
    """Return a true-or-false field of the header."""
    value = fields[key]
    if not isinstance(value, bool):
        msg = f"{key} of the log is not true or false: {value!r}"
        raise InvalidMatchLogError(msg)
    return value


def _text(value: object, where: str) -> str:
    """Return a non-empty text."""
    if not isinstance(value, str) or not value:
        msg = f"{where} is not a text: {value!r}"
        raise InvalidMatchLogError(msg)
    return value
