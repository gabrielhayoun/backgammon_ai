"""Builders shared by the server's tests: users, principals, settings and match states.

The tests import this module as ``server_builders``: the root ``pyproject.toml`` puts
the server's tests folder on pytest's ``pythonpath``. Match states are reached the way
the server reaches them, by running engine commands through the decider.
"""

import asyncio
import functools
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from typing import Final

from backgammon_engine import (
    Command,
    CreateMatch,
    Dice,
    DropDouble,
    Forfeit,
    MatchDecider,
    MatchSettings,
    MatchState,
    OfferDouble,
    OfferResignation,
    PlayId,
    SeatId,
    Side,
    StartGame,
    SubmitPlay,
    WinLevel,
)
from backgammon_server.application.identity import Principal, Role, User, UserKind
from backgammon_server.application.ids import UserId

NOW: Final = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
"""The time every fake clock starts at."""

DECIDER: Final = MatchDecider()
"""The engine's decider: it holds no state, so one serves every test."""

WHITE: Final = Side.WHITE
BLACK: Final = Side.BLACK

ONE_POINT: Final = MatchSettings(length=1, crawford=True, jacoby=False)
THREE_POINTS: Final = MatchSettings(length=3, crawford=True, jacoby=False)
FIVE_POINTS: Final = MatchSettings(length=5, crawford=True, jacoby=False)
MONEY_JACOBY: Final = MatchSettings(length=None, crawford=False, jacoby=True)


# --------------------------------------------------------------------- async tests


def run_async[**P](
    test: Callable[P, Coroutine[None, None, None]],
) -> Callable[P, None]:
    """Run an async test function to completion, in a fresh event loop.

    pytest sees a plain function with the same signature, so fixtures and
    ``pytest.mark.parametrize`` reach the coroutine unchanged.

    :param test: The async test.
    """

    @functools.wraps(test)
    def run(*args: P.args, **kwargs: P.kwargs) -> None:
        asyncio.run(test(*args, **kwargs))

    return run


# --------------------------------------------------------------------- users


def a_user(
    user_id: str,
    *,
    kind: UserKind = UserKind.GUEST,
    roles: frozenset[Role] = frozenset({Role.PLAYER}),
    owner_id: str | None = None,
) -> User:
    """Return a user created at :data:`NOW`, named after its id.

    :param user_id: The id.
    :param kind: Its kind; a guest by default.
    :param roles: Its roles; the player role by default.
    :param owner_id: A bot's owner.
    """
    return User(
        id=UserId(user_id),
        kind=kind,
        display_name=user_id.title(),
        roles=roles,
        created_at=NOW,
        owner_id=None if owner_id is None else UserId(owner_id),
    )


ALICE: Final = a_user("alice")
"""A guest player."""

BOB: Final = a_user("bob", kind=UserKind.REGISTERED)
"""A registered player."""

ADMIN: Final = a_user(
    "root", kind=UserKind.REGISTERED, roles=frozenset({Role.PLAYER, Role.ADMIN})
)
"""An administrator, who holds no seat."""

OWNER: Final = a_user(
    "olga", kind=UserKind.REGISTERED, roles=frozenset({Role.PLAYER, Role.BOT_OWNER})
)
"""A bot owner."""

RANDOM: Final = a_user("bot-random", kind=UserKind.BOT)
"""A bot user."""

SPECTATOR: Final = a_user("eve", roles=frozenset())
"""A guest without the player role."""

USERS: Final = (ALICE, BOB, ADMIN, OWNER, RANDOM, SPECTATOR)
"""Every user the tests' databases start with."""


def principal(user: User) -> Principal:
    """Return the principal of ``user``.

    :param user: One of the users above.
    """
    return Principal.of(user)


# --------------------------------------------------------------------- states


def run(state: MatchState | None, *commands: Command) -> MatchState:
    """Run engine commands through the decider, one after the other.

    :param state: The state to start from; ``None`` before the match exists.
    :param commands: The commands; each must be accepted.
    """
    for command in commands:
        state = DECIDER.fold(DECIDER.decide(state, command), state)
    assert state is not None, "no command was run"
    return state


def created(settings: MatchSettings = FIVE_POINTS) -> MatchState:
    """A new match between Alice (White) and Bob (Black), before its first game."""
    return run(
        None,
        CreateMatch(settings=settings, white=SeatId("alice"), black=SeatId("bob")),
    )


def awaiting_play() -> MatchState:
    """The first game, after White wins the opening roll with 3-1."""
    return run(created(), StartGame(opening=Dice(3, 1)))


def turn_start() -> MatchState:
    """The first game, Black on turn, before rolling."""
    return run(awaiting_play(), SubmitPlay(side=WHITE, play_id=PlayId(0)))


def cube_offered() -> MatchState:
    """Black has doubled; White must take or drop."""
    return run(turn_start(), OfferDouble(side=BLACK))


def resign_offered() -> MatchState:
    """Black has offered to resign a single game; White must accept or reject."""
    return run(turn_start(), OfferResignation(side=BLACK, level=WinLevel.SINGLE))


def between_games() -> MatchState:
    """White dropped Black's double: the first game is over, the next not started."""
    return run(cube_offered(), DropDouble(side=WHITE))


def match_over() -> MatchState:
    """Black forfeited the match during its turn."""
    return run(turn_start(), Forfeit(side=BLACK))
