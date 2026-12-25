"""The arena's games: money games and matches between two seats.

A game is played through the same loop as the server's matches (ADR-004, ADR-012):

1. :func:`~backgammon_ai.decisions.pending_decision` builds the request the match
   awaits, with the legal plays from the engine;
2. a forced decision is taken at once; any other goes to the seat of the side that
   owes it;
3. :func:`~backgammon_ai.decisions.to_command` turns the decision into a command,
   and the decider checks it and records its events.

When no seat owes a decision, the next opening roll is drawn, again after a tie. The
game ends with the decider's :class:`~backgammon_engine.GameWon` event, which says
who won, at what level and for how many points.

A :class:`Tape` hears every step with the command the decider ran, which is enough to
replay the game with the engine (BG-82): the arena's recording is a tape. A run may
also ask :func:`play_series` to ask ``more()`` before each game, which stops the series
when it says no: the spend guard.

The settings, :data:`ARENA_SETTINGS`, make every game a money game without the cube:
gammons count double and backgammons triple, and nobody can double, so the arena
measures how bots play their checkers. Other settings turn the cube on, with a
maximum, and with the Jacoby rule in money games; the decider applies every rule.

:func:`play_session` is the loop of every kind of play: it creates a match with the
settings and plays it from its first game until the first game is won, for a money
session, or until a side reaches the match's length (:mod:`~backgammon_ai.arena.matches`
builds series of matches on it).

A :class:`Series` plays games one after the other (:func:`play_series`). The first
seat plays White in even games and Black in odd ones. One integer seed gives every
random source, each a :class:`random.Random` seeded with a string, which Python hashes
with SHA-512 the same way on every machine:

- the dice of each game come from :func:`dice_source`, one source per game, or per
  pair of games with duplicate dice, so a game never depends on the games around it;
- each bot is built once per run from :func:`bot_source`.

With duplicate dice, the two games of a pair draw the same opening roll and the same
rolls, in the same order. The same colour opens both games and gets the same rolls,
and the bots swap colours: each bot gets the rolls the other had.
"""

import random
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import cache
from typing import Final, Protocol

from backgammon_ai.arena.errors import EndlessGameError
from backgammon_ai.arena.seats import Seat
from backgammon_ai.decisions import (
    Decision,
    DecisionRequest,
    forced_decision,
    pending_decision,
    to_command,
)
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_engine import (
    DIE_FACES,
    Command,
    CreateMatch,
    Dice,
    Event,
    GameWon,
    MatchDecider,
    MatchSettings,
    MatchState,
    Phase,
    SeatId,
    Side,
    StartGame,
    WinLevel,
)

__all__ = [
    "ARENA_SETTINGS",
    "MOST_STEPS",
    "GameRecord",
    "Observer",
    "Series",
    "Tape",
    "Tapes",
    "bot_source",
    "dice_roller",
    "dice_source",
    "play_game",
    "play_series",
    "play_session",
    "taped",
]

ARENA_SETTINGS: Final = MatchSettings(
    length=None, crawford=False, jacoby=False, max_cube=1
)
"""A money game without the Jacoby rule, whose cube can never be turned."""

MOST_STEPS: Final = 10_000
"""The most steps a game may take: a random game takes about 200, each an opening
roll or a decision."""

_DECIDER: Final = MatchDecider()
"""The match decider; it holds no state, so one serves every game."""


@cache
def _new_session(settings: MatchSettings) -> MatchState:
    """Return a session that has just been created: no game started yet.

    Every session of the same settings starts from this one state, so no game's score
    or number leaks into another's.
    """
    create = CreateMatch(
        settings=settings, white=SeatId("white"), black=SeatId("black")
    )
    (created,) = _DECIDER.decide(None, create)
    return _DECIDER.evolve(None, created)


class Observer(Protocol):
    """Watches the games of a run, such as the terminal's narrator."""

    __slots__ = ()

    def game_started(self, index: int, first: Side) -> None:
        """Hear that a game of a series starts.

        :param index: The game's index in the series, from 0.
        :param first: The colour the first seat plays in this game.
        """
        ...

    def events_recorded(self, events: Sequence[Event], state: MatchState) -> None:
        """Hear what one step of a game recorded.

        :param events: The events of the step, in order.
        :param state: The state they lead to.
        """
        ...


class Tape(Protocol):
    """Records one game or match, step by step, such as the arena's recording."""

    __slots__ = ()

    def step(
        self,
        request: DecisionRequest | None,
        decision: Decision | None,
        command: Command,
        events: Sequence[Event],
    ) -> None:
        """Hear one step of the session.

        :param request: The decision the step answered, or ``None`` for an opening
            roll, which no seat decides.
        :param decision: The decision made, forced or a seat's; ``None`` with no
            request.
        :param command: The command the decider ran: the opening roll, the dice of a
            roll, a play, a double or an answer.
        :param events: The events the command made, in order.
        """
        ...

    def finish(self, *, complete: bool) -> None:
        """Hear that the session is over.

        :param complete: Whether it ended by itself; ``False`` when it was stopped,
            by the spend guard, Ctrl-C or an error, with the steps heard so far.
        """
        ...


type Tapes = Callable[[int], Tape]
"""Gives the tape of the game or match with the given index in its series."""


@contextmanager
def taped(tapes: Tapes | None, index: int) -> Iterator[Tape | None]:
    """Open the tape of game or match ``index``, and finish it whatever happens.

    :param tapes: Gives the tapes; ``None`` records nothing.
    :param index: The game's or match's index in its series, from 0.
    :return: The tape, or ``None``; it is finished as incomplete if the body of the
        ``with`` raises, and as complete if it ends.
    """
    tape = None if tapes is None else tapes(index)
    complete = False
    try:
        yield tape
        complete = True
    finally:
        if tape is not None:
            tape.finish(complete=complete)


def dice_roller(source: random.Random) -> Callable[[], Dice]:
    """Return a function that draws two dice from ``source`` each time it is called.

    :param source: The random source; a seeded one gives the same rolls each time.

    >>> roll = dice_roller(random.Random(1))
    >>> roll() == dice_roller(random.Random(1))()
    True
    """

    def roll() -> Dice:
        """Draw two dice."""
        return Dice(source.choice(DIE_FACES), source.choice(DIE_FACES))

    return roll


def play_session(  # noqa: PLR0913 (a session's parts, all keyword-only)
    white: Seat,
    black: Seat,
    *,
    settings: MatchSettings,
    rolls: Callable[[int], Callable[[], Dice]],
    observer: Observer | None = None,
    tape: Tape | None = None,
    most_steps: int = MOST_STEPS,
) -> tuple[GameWon, ...]:
    """Play a session between two seats, and return how each of its games was won.

    The session is a match that has just been created with ``settings``. A money
    session ends with its first game; a match, when a side reaches its length.

    :param white: The seat that plays White.
    :param black: The seat that plays Black.
    :param settings: How the session is played: its length, the cube and the rules.
    :param rolls: Gives the dice function of the game numbered from 0, which draws
        the dice of every roll of that game, openings included.
    :param observer: Hears every step's events, if given; the games' starts are not
        announced (:func:`play_series` does that).
    :param tape: Hears every step with its command, if given; the caller finishes it.
    :param most_steps: How many steps one game may take; each is an opening roll or a
        decision.
    :return: The decider's event for each game won, in order: the winner, the level
        and the points.
    :raises EndlessGameError: If a game has not ended after ``most_steps`` steps.
    """
    seats = {Side.WHITE: white, Side.BLACK: black}
    state = _new_session(settings)
    money = settings.length is None
    won: list[GameWon] = []
    roll = rolls(0)
    steps = 0
    while state.phase is not Phase.MATCH_OVER and not (money and won):
        if steps == most_steps:
            msg = f"the game did not end within {most_steps} steps"
            raise EndlessGameError(msg)
        steps += 1
        request = pending_decision(state)
        command: Command
        decision: Decision | None = None
        if request is None:
            command = StartGame(opening=roll())
        else:
            decision = forced_decision(request)
            if decision is None:
                decision = seats[request.side].decide(request)
            command = to_command(request, decision, roll=roll)
        events = _DECIDER.decide(state, command)
        state = _DECIDER.fold(events, state)
        if tape is not None:
            tape.step(request, decision, command, events)
        if observer is not None:
            observer.events_recorded(events, state)
        for event in events:
            if isinstance(event, GameWon):
                won.append(event)
                steps = 0
                roll = rolls(len(won))
    return tuple(won)


def play_game(  # noqa: PLR0913 (a game's parts, all keyword-only)
    white: Seat,
    black: Seat,
    *,
    roll: Callable[[], Dice],
    observer: Observer | None = None,
    tape: Tape | None = None,
    most_steps: int = MOST_STEPS,
    settings: MatchSettings = ARENA_SETTINGS,
) -> GameWon:
    """Play one money game between two seats, and return how it was won.

    :param white: The seat that plays White.
    :param black: The seat that plays Black.
    :param roll: Draws the dice of every roll, openings included.
    :param observer: Hears every step's events, if given.
    :param tape: Hears every step with its command, if given.
    :param most_steps: How many steps the game may take; each is an opening roll or
        a decision.
    :param settings: The rules of the money game; no cube by default. They must
        describe a money session: a match is played by :func:`play_session`.
    :return: The decider's event for the win: the winner, the level and the points.
    :raises EndlessGameError: If the game has not ended after ``most_steps`` steps.
    """
    (won,) = play_session(
        white,
        black,
        settings=settings,
        rolls=lambda _game: roll,
        observer=observer,
        tape=tape,
        most_steps=most_steps,
    )
    return won


@dataclass(frozen=True, slots=True, kw_only=True)
class Series:
    """How a run is played: how many games, from which seed, with which dice.

    :param games: How many games to play, at least one.
    :param seed: The seed every random source of the run comes from.
    :param duplicate: Whether the games are played in pairs with the same dice and
        the sides swapped.
    :param settings: The rules of every game, a money session: without the cube by
        default (:data:`ARENA_SETTINGS`).
    :raises InvalidConfigurationError: If there is no game, or an odd number of games
        with duplicate dice, or the settings are a match's.
    """

    games: int
    seed: int
    duplicate: bool = False
    settings: MatchSettings = field(default=ARENA_SETTINGS)

    def __post_init__(self) -> None:
        """Refuse a series of no game, an unpaired game and settings of a match."""
        if self.settings.length is not None:
            msg = (
                f"a series plays money games, not a match to {self.settings.length} "
                "points: matches are played by a MatchSeries"
            )
            raise InvalidConfigurationError(msg)
        if self.games < 1:
            msg = f"a series plays at least one game, not {self.games}"
            raise InvalidConfigurationError(msg)
        if self.duplicate and self.games % 2:
            msg = (
                "duplicate dice play games in pairs, so the number of games must be "
                f"even, not {self.games}"
            )
            raise InvalidConfigurationError(msg)

    @property
    def units(self) -> int:
        """Its independent units: the pairs with duplicate dice, else the games."""
        return self.games // 2 if self.duplicate else self.games


@dataclass(frozen=True, slots=True, kw_only=True)
class GameRecord:
    """How one game of a series ended.

    :param index: The game's index in the series, from 0.
    :param first: The colour the first seat played.
    :param winner: The colour that won.
    :param level: How much it won by.
    :param points: The points it won: 1, 2 or 3 without the cube, times the cube's
        value with it.
    """

    index: int
    first: Side
    winner: Side
    level: WinLevel
    points: int

    @property
    def first_won(self) -> bool:
        """Whether the first seat won the game."""
        return self.winner is self.first

    @property
    def first_points(self) -> int:
        """The first seat's points: positive if it won, negative if it lost."""
        return self.points if self.first_won else -self.points


def dice_source(seed: int, unit: int) -> random.Random:
    """Return the dice source of one game, or of one pair of games.

    :param seed: The run's seed.
    :param unit: The game's index, or the pair's with duplicate dice.
    """
    return random.Random(f"{seed}/dice/{unit}")  # noqa: S311 - reproducible dice


def bot_source(seed: int, position: int) -> random.Random:
    """Return the source a run's bot is built from.

    :param seed: The run's seed.
    :param position: The bot's position on the command line: 1 or 2.
    """
    return random.Random(f"{seed}/bot/{position}")  # noqa: S311 - reproducible play


def play_series(  # noqa: PLR0913 (a series' hooks, all keyword-only)
    first: Seat,
    second: Seat,
    series: Series,
    *,
    observer: Observer | None = None,
    tapes: Tapes | None = None,
    more: Callable[[], bool] | None = None,
) -> Iterator[GameRecord]:
    """Play the games of ``series`` one after the other, and yield each record.

    The records come as soon as each game ends, so a caller that stops early keeps
    the games already played.

    :param first: The first seat: White in even games, Black in odd ones.
    :param second: The second seat: the other colour.
    :param series: How many games, from which seed, with which dice.
    :param observer: Hears each game start, and every step's events, if given.
    :param tapes: Gives the tape of each game by its index, if given.
    :param more: Asked before each game: when it says no, the series ends there.
    :return: The records, in the order of the games.
    """
    for index in range(series.games):
        if more is not None and not more():
            return
        first_side = Side.WHITE if index % 2 == 0 else Side.BLACK
        white, black = (first, second) if first_side is Side.WHITE else (second, first)
        unit = index // 2 if series.duplicate else index
        if observer is not None:
            observer.game_started(index, first_side)
        roll = dice_roller(dice_source(series.seed, unit))
        with taped(tapes, index) as tape:
            won = play_game(
                white,
                black,
                roll=roll,
                observer=observer,
                tape=tape,
                settings=series.settings,
            )
        yield GameRecord(
            index=index,
            first=first_side,
            winner=won.winner,
            level=won.level,
            points=won.points,
        )
