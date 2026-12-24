"""The composition root: the only module that knows every layer (ADR-002).

:func:`build_application` builds the server by hand (Y103): the adapters of
:mod:`backgammon_server.infrastructure` first, then the use cases of
:mod:`backgammon_server.application`, each given the ports it needs. In M2 everything
lives in memory: one database, seeded with the built-in bots, and one in-process event
bus. Importing this module builds nothing.

Later tickets extend the wiring here: the match sessions and the agent pool (BG-22),
the FastAPI app and its settings (BG-23), the WebSocket hub that listens to the bus
(BG-24), PostgreSQL (M3).
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Final

from backgammon_server.application import (
    Clock,
    CreateGuest,
    DiceSource,
    GetMatchSnapshot,
    HandleTurnCommand,
    IdSource,
    ResolvePrincipal,
    Role,
    StartMatch,
    User,
    UserId,
    UserKind,
)
from backgammon_server.infrastructure.clock import SystemClock
from backgammon_server.infrastructure.dice import SecureDiceSource
from backgammon_server.infrastructure.events import LocalEventBus
from backgammon_server.infrastructure.ids import RandomIdSource
from backgammon_server.infrastructure.memory import InMemoryDatabase

__all__ = ["RANDOM_BOT_ID", "Application", "build_application", "built_in_bots"]

RANDOM_BOT_ID: Final = UserId("bot-random")
"""The user id of the built-in Random bot, which the playable slice plays against."""


def built_in_bots(created_at: datetime) -> tuple[User, ...]:
    """Return the users of the built-in bots, which the database starts with.

    Bots are users, so seats, history and ratings work the same way for them. The
    built-in ones belong to nobody.

    :param created_at: When they are created: when the server starts.
    """
    random_bot = User(
        id=RANDOM_BOT_ID,
        kind=UserKind.BOT,
        display_name="Random",
        roles=frozenset({Role.PLAYER}),
        created_at=created_at,
    )
    return (random_bot,)


@dataclass(frozen=True, slots=True, kw_only=True)
class Application:
    """The wired server: its use cases, and the event bus that delivery listens to.

    :param create_guest: Creates a guest and its session.
    :param resolve_principal: Turns a session id into a principal.
    :param start_match: Starts a match against a bot or in hot-seat.
    :param handle_turn_command: Carries out every seat's action.
    :param get_match_snapshot: Reads a match.
    :param events: The bus the use cases publish to; delivery adds its listeners.
    """

    create_guest: CreateGuest
    resolve_principal: ResolvePrincipal
    start_match: StartMatch
    handle_turn_command: HandleTurnCommand
    get_match_snapshot: GetMatchSnapshot
    events: LocalEventBus


def build_application(
    *,
    dice: DiceSource | None = None,
    clock: Clock | None = None,
    ids: IdSource | None = None,
) -> Application:
    """Build the server: the in-memory adapters, then the use cases.

    :param dice: The dice source; unpredictable dice from :mod:`secrets` unless given,
        so that tests and reproducible runs can pass seeded ones.
    :param clock: The clock; the system's, in UTC, unless given.
    :param ids: The id source; random ids unless given.
    :return: Every use case, wired to the same database and bus.
    """
    the_dice = SecureDiceSource() if dice is None else dice
    the_clock = SystemClock() if clock is None else clock
    the_ids = RandomIdSource() if ids is None else ids
    database = InMemoryDatabase(users=built_in_bots(the_clock.now()))
    events = LocalEventBus()
    unit_of_work = database.unit_of_work
    return Application(
        create_guest=CreateGuest(
            unit_of_work=unit_of_work, clock=the_clock, ids=the_ids
        ),
        resolve_principal=ResolvePrincipal(unit_of_work=unit_of_work, clock=the_clock),
        start_match=StartMatch(
            unit_of_work=unit_of_work, publisher=events, clock=the_clock, ids=the_ids
        ),
        handle_turn_command=HandleTurnCommand(
            unit_of_work=unit_of_work,
            publisher=events,
            dice=the_dice,
            clock=the_clock,
        ),
        get_match_snapshot=GetMatchSnapshot(unit_of_work=unit_of_work),
        events=events,
    )
