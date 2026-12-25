"""The FIBS rating formula, and a deterministic update over match results.

Backgammon servers rate players with the formula of FIBS, the First Internet
Backgammon Server, which accounts for the length of the match. For a match to ``N``
points between two bots whose ratings differ by ``D`` (the winner's minus the loser's,
before the match):

- the chance that the bot rated ``D`` points higher wins is
  ``P = 1 / (1 + 10 ** (-D * sqrt(N) / 2000))`` (:func:`win_probability`);
- the points at stake are ``4 * sqrt(N)`` (:func:`stake`), and the winner gains the
  stake times the chance it had of losing, ``1 - P``, while the loser loses the stake
  times the chance it had of winning: an upset moves more than an expected win.

The change is scaled by the bot's own factor, which is FIBS's way of letting newcomers
find their level: FIBS ramps a newcomer's changes until it has 400 experience points,
the total length of the matches it has rated. A bot has no history on the server, so it
counts the same way from the matches it has been rated on, and :func:`ramp` is the
factor: 5 at no experience, falling in a straight line to 1 at 400 points, where it
stays (ADR-011).

Everything here is a pure function of its arguments and the order of the matches. A
rating run is :func:`rate_matches`: the results in a given order, one update after the
other, so the order is part of the result and nothing may reorder it. There is no
clock, no random number and no I/O. The module has no way to rate a person, a money
game or an outside bot: it rates names that a run of matches to n points played.
"""

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Final

from backgammon_ai.ratings.errors import InvalidRatingsError

__all__ = [
    "RAMP_POINTS",
    "RAMP_START",
    "START_RATING",
    "MatchResult",
    "Rating",
    "RatingChange",
    "RatingOutcome",
    "ramp",
    "rate_match",
    "rate_matches",
    "stake",
    "win_probability",
]

START_RATING: Final = 1500.0
"""Where every bot starts, as every player does on FIBS."""

RAMP_START: Final = 5.0
"""The factor on a bot's changes before it has any experience."""

RAMP_POINTS: Final = 400
"""The experience, in match points, from which a bot's changes are not scaled."""

_STAKE_FACTOR: Final = 4.0
"""The points at stake in a match to N points are this times the root of N."""

_SCALE: Final = 2000.0
"""The rating difference that, per root point of match length, is one decade of odds."""

_LN_10: Final = math.log(10.0)
"""The natural logarithm of ten, to turn decades of odds into a logistic's exponent."""


def _check_length(length: int) -> None:
    """Raise :class:`InvalidRatingsError` unless ``length`` is a match's length."""
    if length < 1:
        msg = f"a match is played to at least one point, not {length}"
        raise InvalidRatingsError(msg)


def win_probability(difference: float, length: int) -> float:
    """Return the chance that the bot rated ``difference`` points higher wins.

    :param difference: Its rating minus its opponent's, negative for an underdog.
    :param length: The match's length in points, at least 1.
    :return: A chance between 0 and 1, exactly one half for equal ratings.
    :raises InvalidRatingsError: If the length is below 1.

    >>> win_probability(0, 5)
    0.5
    >>> round(win_probability(200, 9), 4)
    0.6661
    """
    _check_length(length)
    # 1 / (1 + 10**-x) is the logistic of x ln 10, computed as 0.5 + 0.5 tanh(z / 2),
    # which never overflows however large the difference.
    exponent = difference * math.sqrt(length) / _SCALE * _LN_10
    return 0.5 + 0.5 * math.tanh(exponent / 2.0)


def stake(length: int) -> float:
    """Return the points at stake in a match to ``length`` points: ``4 * sqrt(N)``.

    :param length: The match's length in points, at least 1.
    :raises InvalidRatingsError: If the length is below 1.

    >>> stake(9)
    12.0
    """
    _check_length(length)
    return _STAKE_FACTOR * math.sqrt(length)


def ramp(experience: int) -> float:
    """Return the factor on a bot's changes, from its experience in match points.

    :param experience: The total length of the matches it has been rated on.
    :return: 5 at no experience, falling in a straight line to 1 at 400 points, and 1
        beyond.
    :raises InvalidRatingsError: If the experience is negative.

    >>> ramp(0), ramp(200), ramp(400), ramp(1_000)
    (5.0, 3.0, 1.0, 1.0)
    """
    if experience < 0:
        msg = f"experience is a number of match points, not {experience}"
        raise InvalidRatingsError(msg)
    fraction = min(experience, RAMP_POINTS) / RAMP_POINTS
    return RAMP_START - (RAMP_START - 1.0) * fraction


@dataclass(frozen=True, slots=True, kw_only=True)
class Rating:
    """A bot's rating and what stands behind it.

    :param rating: The FIBS rating; bots start at :data:`START_RATING`.
    :param matches: The matches it has been rated on.
    :param wins: The matches among them that it won.
    :param games: The games played in those matches.
    :param experience: The total length of those matches in points, which sets the
        factor on its changes (:func:`ramp`).
    """

    rating: float = START_RATING
    matches: int = 0
    wins: int = 0
    games: int = 0
    experience: int = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class MatchResult:
    """How one match to ``length`` points ended, for two bots.

    :param winner: The winning bot's name.
    :param loser: The losing bot's name.
    :param length: The match's length in points, at least 1.
    :param games: The games it took, at least 1.
    :raises InvalidRatingsError: If the bots are one, or a number is below 1.
    """

    winner: str
    loser: str
    length: int
    games: int = 1

    def __post_init__(self) -> None:
        """Refuse a match that cannot be rated."""
        if self.winner == self.loser:
            msg = f"a bot cannot play itself: {self.winner} is both sides of a match"
            raise InvalidRatingsError(msg)
        _check_length(self.length)
        if self.games < 1:
            msg = f"a match takes at least one game, not {self.games}"
            raise InvalidRatingsError(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class RatingChange:
    """What one match did to the two ratings.

    :param result: The match.
    :param probability: The chance the winner had of winning, from the ratings before.
    :param winner_change: What the winner gained, never below zero.
    :param loser_change: What the loser lost, as a negative number. The two are the
        same size when the bots have the same factor: the points a match moves are
        conserved.
    """

    result: MatchResult
    probability: float
    winner_change: float
    loser_change: float


@dataclass(frozen=True, slots=True, kw_only=True)
class RatingOutcome:
    """What a run of results did.

    :param ratings: Every bot's rating after the last match, the bots that did not
        play carried over unchanged.
    :param changes: The change of each match, in the order the matches were rated.
    """

    ratings: Mapping[str, Rating]
    changes: tuple[RatingChange, ...]


def rate_match(
    ratings: Mapping[str, Rating], result: MatchResult
) -> tuple[dict[str, Rating], RatingChange]:
    """Rate one match: the ratings after it, and its change.

    :param ratings: Every rated bot's rating; a bot not in it starts at
        :data:`START_RATING` with no experience.
    :param result: The match to rate.
    :return: A new mapping, with the two bots' entries replaced, and the change.

    A newcomer's factor is 5, so a first match to one point moves ``5 * 2`` points:

    >>> after, change = rate_match({}, MatchResult(winner="a", loser="b", length=1))
    >>> after["a"].rating, after["b"].rating
    (1510.0, 1490.0)
    """
    winner = ratings.get(result.winner, Rating())
    loser = ratings.get(result.loser, Rating())
    chance = win_probability(winner.rating - loser.rating, result.length)
    moved = stake(result.length) * (1.0 - chance)
    gain = ramp(winner.experience) * moved
    loss = ramp(loser.experience) * moved
    after = dict(ratings)
    after[result.winner] = replace(
        winner,
        rating=winner.rating + gain,
        matches=winner.matches + 1,
        wins=winner.wins + 1,
        games=winner.games + result.games,
        experience=winner.experience + result.length,
    )
    after[result.loser] = replace(
        loser,
        rating=loser.rating - loss,
        matches=loser.matches + 1,
        games=loser.games + result.games,
        experience=loser.experience + result.length,
    )
    change = RatingChange(
        result=result, probability=chance, winner_change=gain, loser_change=-loss
    )
    return after, change


def rate_matches(
    results: Iterable[MatchResult], start: Mapping[str, Rating] | None = None
) -> RatingOutcome:
    """Rate a run of matches in the order given, one update after the other.

    The same results in another order give other ratings: the order is part of the
    result. The same results in the same order always give the same ratings.

    :param results: The matches, in the order they are rated.
    :param start: The ratings to continue from, such as those of an earlier run;
        every bot starts at :data:`START_RATING` by default.
    :return: The ratings after the last match, and each match's change.
    """
    ratings: dict[str, Rating] = dict(start or {})
    changes: list[RatingChange] = []
    for result in results:
        ratings, change = rate_match(ratings, result)
        changes.append(change)
    return RatingOutcome(ratings=ratings, changes=tuple(changes))
