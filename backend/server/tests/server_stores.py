"""The store backends of the repository contract suite, and the values it round-trips.

The tests import this module as ``server_stores``. Each backend opens a fresh, empty
store inside the running test's event loop, as an async SQLAlchemy engine must be, and
yields a unit-of-work factory over it. The suite uses nothing but the ports, so M3 adds
a PostgreSQL backend to :data:`BACKENDS` and runs it unchanged (spec BG-21, Q019).
"""

from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import replace
from typing import Final, Protocol

from server_builders import (
    BLACK,
    FIVE_POINTS,
    MONEY_JACOBY,
    WHITE,
    awaiting_play,
    between_games,
    created,
    cube_offered,
    match_over,
    resign_offered,
    run,
    turn_start,
)

from backgammon_engine import (
    CrawfordStatus,
    CubeDropped,
    CubeOffered,
    CubeTaken,
    Dice,
    DiceRolled,
    Event,
    GameStarted,
    GameWon,
    MatchCreated,
    MatchForfeited,
    MatchSettings,
    MatchState,
    MatchWon,
    OfferResignation,
    OpeningRolled,
    PlayMade,
    ResignAccepted,
    ResignOffered,
    ResignRejected,
    Score,
    SeatId,
    StartGame,
    TakeDouble,
    TurnPassed,
    WinLevel,
    legal_plays,
    starting_board,
)
from backgammon_server.application.ports import UnitOfWorkFactory
from backgammon_server.infrastructure.memory import InMemoryDatabase


class StoreBackend(Protocol):
    """A kind of store the contract suite runs against."""

    @property
    def name(self) -> str:
        """The backend's name, in test ids."""

    def open(self) -> AbstractAsyncContextManager[UnitOfWorkFactory]:
        """Open a fresh, empty store; close it when the block ends."""


class InMemoryBackend:
    """The in-memory store: a new :class:`InMemoryDatabase` per test."""

    @property
    def name(self) -> str:
        """The backend's name."""
        return "in-memory"

    @asynccontextmanager
    async def open(self) -> AsyncIterator[UnitOfWorkFactory]:
        """Yield the unit-of-work factory of a new, empty database."""
        yield InMemoryDatabase().unit_of_work


BACKENDS: Final[tuple[StoreBackend, ...]] = (InMemoryBackend(),)
"""Every backend the contract suite runs against; PostgreSQL joins in M3."""


def every_event() -> tuple[Event, ...]:
    """Return one event of each of the engine's 15 types, two for the opening roll.

    The store never folds what it holds, so the events need not form a match; they only
    need every shape a log can hold, a real play of the engine's included.
    """
    money = MatchSettings(length=None, crawford=False, jacoby=True, max_cube=8)
    play = legal_plays(starting_board(), WHITE, Dice(6, 5))[0]
    return (
        MatchCreated(settings=money, white=SeatId("alice"), black=SeatId("bob")),
        GameStarted(
            number=3,
            score=Score(white=1, black=2),
            crawford=CrawfordStatus.POST_CRAWFORD,
        ),
        OpeningRolled(dice=Dice(4, 4), opener=None),
        OpeningRolled(dice=Dice(6, 5), opener=WHITE),
        PlayMade(side=WHITE, play=play),
        DiceRolled(side=BLACK, dice=Dice(2, 2)),
        TurnPassed(side=BLACK),
        CubeOffered(side=WHITE),
        CubeTaken(side=BLACK),
        CubeDropped(side=BLACK),
        ResignOffered(side=WHITE, level=WinLevel.BACKGAMMON),
        ResignRejected(side=BLACK),
        ResignAccepted(side=BLACK),
        GameWon(winner=BLACK, level=WinLevel.GAMMON, points=4),
        MatchWon(winner=BLACK),
        MatchForfeited(side=WHITE),
    )


def states_of_every_phase() -> dict[str, MatchState]:
    """Return match states of every phase, and the shapes a snapshot must keep.

    Among them: dice kept during a resignation offered after rolling, an owned cube, a
    Crawford game with a score, and a money game with the Jacoby rule.
    """
    return {
        "GAME_OVER, new": created(),
        "GAME_OVER, between games": between_games(),
        "AWAITING_PLAY": awaiting_play(),
        "TURN_START": turn_start(),
        "TURN_START, owned cube": run(cube_offered(), TakeDouble(side=WHITE)),
        "TURN_START, Crawford game": replace(
            turn_start(),
            score=Score(white=4, black=2),
            crawford=CrawfordStatus.CRAWFORD,
        ),
        "CUBE_OFFERED": cube_offered(),
        "RESIGN_OFFERED, before rolling": resign_offered(),
        "RESIGN_OFFERED, after rolling": run(
            awaiting_play(), OfferResignation(side=WHITE, level=WinLevel.GAMMON)
        ),
        "MATCH_OVER": match_over(),
        "money game with Jacoby": run(
            created(MONEY_JACOBY), StartGame(opening=Dice(5, 2))
        ),
        "five-point match": created(FIVE_POINTS),
    }
