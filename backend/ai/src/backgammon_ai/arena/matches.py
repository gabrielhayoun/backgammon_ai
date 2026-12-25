"""The arena's matches: games played to n points, with the cube, in series.

A match is a session of games between the same two seats, played through the same
loop as a money game (:func:`~backgammon_ai.arena.games.play_session`), so the
match decider alone decides the cube, the Crawford game and the score (ADR-004).
A :class:`MatchSeries` plays matches in *units*, which are independent of each other:

- a unit is one match, or with duplicate dice the pair of matches ``2u`` and
  ``2u + 1``, in which the same dice come in every game, by the game's number in the
  match (:func:`match_dice_source`), and the seats swap colours;
- the first seat plays White in even matches and Black in odd ones, and keeps its
  colour for every game of a match, as a player does;
- a unit's seats are built when it starts, from sources named by the unit
  (:func:`unit_bot_source`), so a unit's result depends on the seed and on the unit
  alone: not on the matches before it, nor on which process plays it.

After the first game of two duplicate matches the positions differ, so the games
share the same dice, not the same plays: luck cancels as far as the bots' decisions
let it.
"""

import random
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Final, Protocol

from backgammon_ai.arena.games import (
    GameRecord,
    Tapes,
    dice_roller,
    play_session,
    taped,
)
from backgammon_ai.arena.seats import Seat
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_engine import GameWon, MatchSettings, Side

__all__ = [
    "MakeSeats",
    "MatchRecord",
    "MatchSeries",
    "match_dice_source",
    "play_matches",
    "play_unit",
    "unit_bot_source",
]

_MATCHES_PER_PAIR: Final = 2
"""Duplicate dice play the matches two by two."""


class MakeSeats(Protocol):
    """Builds the seats of a unit, from the unit's number."""

    __slots__ = ()

    def __call__(self, unit: int, /) -> tuple[Seat, Seat]:
        """Return the first and the second seat of unit ``unit``, newly built.

        :param unit: The unit's number, from 0.
        """
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class MatchSeries:
    """How a run of matches is played: how many, from which seed, with which rules.

    :param matches: How many matches to play, at least one.
    :param seed: The seed every random source of the run comes from.
    :param duplicate: Whether the matches are played in pairs with the same dice and
        the sides swapped.
    :param settings: The rules of every match: its length, and whether the cube may
        be turned.
    :raises InvalidConfigurationError: If there is no match, or an odd number of
        matches with duplicate dice, or the settings are a money session's.
    """

    matches: int
    seed: int
    settings: MatchSettings
    duplicate: bool = False

    def __post_init__(self) -> None:
        """Refuse no match, an unpaired match and the settings of a money session."""
        if self.matches < 1:
            msg = f"a series plays at least one match, not {self.matches}"
            raise InvalidConfigurationError(msg)
        if self.duplicate and self.matches % _MATCHES_PER_PAIR:
            msg = (
                "duplicate dice play matches in pairs, so the number of matches must "
                f"be even, not {self.matches}"
            )
            raise InvalidConfigurationError(msg)
        if self.settings.length is None:
            msg = (
                "a series of matches needs a match's settings: a money session has "
                "no length, and is played by a Series of games"
            )
            raise InvalidConfigurationError(msg)

    @property
    def units(self) -> int:
        """Its independent units: the pairs with duplicate dice, else the matches."""
        return self.matches // _MATCHES_PER_PAIR if self.duplicate else self.matches


@dataclass(frozen=True, slots=True, kw_only=True)
class MatchRecord:
    """How one match of a series ended.

    :param index: The match's index in the series, from 0.
    :param first: The colour the first seat played in every game of the match.
    :param winner: The colour that won the match.
    :param first_score: The points the first seat won: the sum of its games.
    :param second_score: The points the second seat won.
    :param games: The games in order, numbered from 0. The winner's score is at least
        the match's length and the loser's is below it: the last game can take the
        winner past the length.
    """

    index: int
    first: Side
    winner: Side
    first_score: int
    second_score: int
    games: tuple[GameRecord, ...]

    @property
    def first_won(self) -> bool:
        """Whether the first seat won the match."""
        return self.winner is self.first

    @property
    def first_result(self) -> int:
        """The first seat's match points: +1 for a match won, -1 for one lost."""
        return 1 if self.first_won else -1

    @property
    def margin(self) -> int:
        """The first seat's score minus the second's."""
        return self.first_score - self.second_score


def match_dice_source(seed: int, unit: int, game: int) -> random.Random:
    """Return the dice source of one game of a unit.

    :param seed: The run's seed.
    :param unit: The unit's number: the match's, or the pair's with duplicate dice.
    :param game: The game's number in the match, from 0.
    """
    return random.Random(f"{seed}/dice/{unit}/{game}")  # noqa: S311 - reproducible


def unit_bot_source(seed: int, unit: int, position: int) -> random.Random:
    """Return the source a unit's bot is built from.

    :param seed: The run's seed.
    :param unit: The unit's number.
    :param position: The bot's position: 1 for the first seat, 2 for the second.
    """
    return random.Random(f"{seed}/bot/{unit}/{position}")  # noqa: S311 - reproducible


def play_unit(
    make_seats: MakeSeats,
    series: MatchSeries,
    unit: int,
    *,
    tapes: Tapes | None = None,
) -> tuple[MatchRecord, ...]:
    """Play one unit of ``series``: a match, or a pair of matches with duplicate dice.

    :param make_seats: Builds the unit's seats; called once, with ``unit``.
    :param series: How the matches are played.
    :param unit: The unit's number, from 0.
    :param tapes: Gives the tape of each match by its index in the series, if given.
    :return: The records of its matches, in order: one, or two with duplicate dice.
    :raises EndlessGameError: If a game does not end within the bound of its steps.
    """
    first, second = make_seats(unit)
    indices = (
        range(_MATCHES_PER_PAIR * unit, _MATCHES_PER_PAIR * (unit + 1))
        if series.duplicate
        else range(unit, unit + 1)
    )
    return tuple(
        _play_match(first, second, series, unit, index, tapes) for index in indices
    )


def _play_match(  # noqa: PLR0913, PLR0917 (a match's parts, all needed to play it)
    first: Seat,
    second: Seat,
    series: MatchSeries,
    unit: int,
    index: int,
    tapes: Tapes | None,
) -> MatchRecord:
    """Play match ``index`` of ``unit``, the first seat White in even matches."""
    first_side = Side.WHITE if index % 2 == 0 else Side.BLACK
    white, black = (first, second) if first_side is Side.WHITE else (second, first)
    with taped(tapes, index) as tape:
        won = play_session(
            white,
            black,
            settings=series.settings,
            rolls=lambda game: dice_roller(match_dice_source(series.seed, unit, game)),
            tape=tape,
        )
    return _record(index, first_side, won)


def _record(index: int, first: Side, won: tuple[GameWon, ...]) -> MatchRecord:
    """Return the record of a match from the games the decider recorded."""
    games = tuple(
        GameRecord(
            index=number,
            first=first,
            winner=game.winner,
            level=game.level,
            points=game.points,
        )
        for number, game in enumerate(won)
    )
    return MatchRecord(
        index=index,
        first=first,
        winner=won[-1].winner,
        first_score=sum(game.points for game in games if game.first_won),
        second_score=sum(game.points for game in games if not game.first_won),
        games=games,
    )


def play_matches(
    make_seats: MakeSeats,
    series: MatchSeries,
    *,
    tapes: Tapes | None = None,
    more: Callable[[], bool] | None = None,
) -> Iterator[MatchRecord]:
    """Play the units of ``series`` one after the other, and yield each match's record.

    The records of a unit come when the whole unit has been played, so a caller that
    stops early never holds half a duplicate pair.

    :param make_seats: Builds the seats of each unit, from its number.
    :param series: How many matches, from which seed, with which rules.
    :param tapes: Gives the tape of each match by its index, if given.
    :param more: Asked before each unit: when it says no, the series ends there.
    :return: The records, in the order of the matches.
    """
    for unit in range(series.units):
        if more is not None and not more():
            return
        yield from play_unit(make_seats, series, unit, tapes=tapes)
