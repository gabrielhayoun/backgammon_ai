"""The composition root: the only module that knows every layer (ADR-002).

:func:`build_application` builds the server by hand (Y103): the adapters of
:mod:`backgammon_server.infrastructure` first, then the use cases of
:mod:`backgammon_server.application`, each given the ports it needs. In M2 everything
lives in memory: one database, seeded with the built-in bots, and one in-process event
bus. Importing this module builds nothing.

Later tickets extend the wiring here: the match sessions and the agent pool (BG-22),
the FastAPI app and its settings (BG-23), the WebSocket hub that listens to the bus
(BG-24), PostgreSQL (M3).

:func:`create_app` is what uvicorn serves (``uvicorn backgammon_server.main:create_app
--factory``): it reads the ``BG_`` settings, builds the server, and puts the REST API of
:mod:`backgammon_server.api` over its use cases, with the matches' live channels, which
listen to the buses.

Every command of a match goes through its match session (BG-22), which asks the
built-in bots' agents for their decisions: one process pool runs their policies, and
:func:`shutdown_application` closes the sessions and the pool when the server stops.
"""

import os
import random
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from fastapi import FastAPI

from backgammon_ai.agent import Agent
from backgammon_ai.policies import HeuristicPolicy, RandomPolicy
from backgammon_ai.policy_agent import PolicyAgent
from backgammon_ai.pool import PolicyPool
from backgammon_server.api import MatchChannels, SessionCookie, create_api
from backgammon_server.application import (
    CatchUp,
    Clock,
    CreateGuest,
    DiceSource,
    GetMatchSnapshot,
    GetParticipation,
    HandleTurnCommand,
    IdSource,
    MatchSessions,
    ResolvePrincipal,
    Role,
    SessionPorts,
    StartMatch,
    User,
    UserId,
    UserKind,
)
from backgammon_server.infrastructure.clock import SystemClock
from backgammon_server.infrastructure.decisions import LocalDecisionBus
from backgammon_server.infrastructure.dice import SecureDiceSource
from backgammon_server.infrastructure.events import LocalEventBus
from backgammon_server.infrastructure.ids import RandomIdSource
from backgammon_server.infrastructure.memory import InMemoryDatabase
from backgammon_server.infrastructure.settings import Settings

__all__ = [
    "BOT_DEADLINE",
    "RANDOM_BOT_ID",
    "Application",
    "build_application",
    "built_in_agents",
    "built_in_bots",
    "create_app",
    "shutdown_application",
]

RANDOM_BOT_ID: Final = UserId("bot-random")
"""The user id of the built-in Random bot, which the playable slice plays against."""

BOT_DEADLINE: Final = 5.0
"""Seconds a built-in bot may think in the process pool before its fallback decides.

A decision takes milliseconds once a worker runs; the first one also pays for a
worker's start, about 0.2 s and more under load (ADR-012)."""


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


def built_in_agents(pool: PolicyPool) -> Mapping[UserId, Agent]:
    """Return the agents that decide for the built-in bots, thinking in ``pool``.

    When the pool cannot decide in time, the heuristic bot decides instead (BG-32):
    in-process, on the event loop, in a fraction of a millisecond typically, and in
    about a twentieth of a second in the worst position measured.

    :param pool: The process pool every bot shares.
    """
    # The bots' choices are game play, not secrets: Python's generator is enough.
    random_bot = PolicyAgent(
        RandomPolicy(random.Random()),  # noqa: S311
        pool=pool,
        fallback=HeuristicPolicy(),
        deadline=BOT_DEADLINE,
    )
    return {RANDOM_BOT_ID: random_bot}


@dataclass(frozen=True, slots=True, kw_only=True)
class Application:
    """The wired server: its use cases, its match sessions, and the buses of delivery.

    :param create_guest: Creates a guest and its session.
    :param resolve_principal: Turns a session id into a principal.
    :param start_match: Starts a match against a bot or in hot-seat.
    :param handle_turn_command: Carries out every seat's action.
    :param get_match_snapshot: Reads a match.
    :param get_participation: Returns a participant's place in its match.
    :param catch_up: Tells a participant what it missed.
    :param events: The bus the use cases publish to; delivery adds its listeners.
    :param decisions: The bus the match sessions tell client seats through; delivery
        adds its listeners.
    :param match_sessions: The single writer of each active match: delivery sends
        every turn command through it, rather than to ``handle_turn_command``.
    :param pool: The process pool the built-in bots think in.
    """

    create_guest: CreateGuest
    resolve_principal: ResolvePrincipal
    start_match: StartMatch
    handle_turn_command: HandleTurnCommand
    get_match_snapshot: GetMatchSnapshot
    get_participation: GetParticipation
    catch_up: CatchUp
    events: LocalEventBus
    decisions: LocalDecisionBus
    match_sessions: MatchSessions
    pool: PolicyPool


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
    handle_turn_command = HandleTurnCommand(
        unit_of_work=unit_of_work, publisher=events, dice=the_dice, clock=the_clock
    )
    decisions = LocalDecisionBus()
    pool = PolicyPool()
    match_sessions = MatchSessions(
        ports=SessionPorts(
            handle_turn_command=handle_turn_command,
            unit_of_work=unit_of_work,
            notifier=decisions,
            ids=the_ids,
        ),
        agents=built_in_agents(pool),
    )
    return Application(
        create_guest=CreateGuest(
            unit_of_work=unit_of_work, clock=the_clock, ids=the_ids
        ),
        resolve_principal=ResolvePrincipal(unit_of_work=unit_of_work, clock=the_clock),
        start_match=StartMatch(
            unit_of_work=unit_of_work, publisher=events, clock=the_clock, ids=the_ids
        ),
        handle_turn_command=handle_turn_command,
        get_match_snapshot=GetMatchSnapshot(unit_of_work=unit_of_work),
        get_participation=GetParticipation(unit_of_work=unit_of_work),
        catch_up=CatchUp(unit_of_work=unit_of_work),
        events=events,
        decisions=decisions,
        match_sessions=match_sessions,
        pool=pool,
    )


async def shutdown_application(application: Application) -> None:
    """Stop the server's match sessions, then the workers of its pool.

    Senders still waiting get ``MatchSessionClosedError``, and bots still thinking are
    cancelled; a worker stuck in a policy is killed. Call it once the server stops
    taking requests, for example at the end of the web app's lifespan; calling it
    again does nothing.

    :param application: The application :func:`build_application` built.
    """
    await application.match_sessions.close()
    application.pool.close()


def create_app(
    environ: Mapping[str, str] | None = None, *, application: Application | None = None
) -> FastAPI:
    """Build the web app that uvicorn serves, with ``--factory``.

    It reads the settings, builds the server (:func:`build_application`), and puts the
    REST API over its use cases, with the matches' live channels, which listen to the
    application's event and decision buses and admit the pages of the settings' allowed
    origins. The session cookie is Secure unless the settings turn that off for local
    development; ``random`` names the built-in Random bot. When the server stops, the
    app's lifespan closes the channels' sockets, then shuts the application down
    (:func:`shutdown_application`): its match sessions, then its pool's workers.

    :param environ: The environment the ``BG_`` settings come from; the process's own
        unless given.
    :param application: The server to serve; a new one from :func:`build_application`
        unless given.
    :return: The app.
    :raises SettingsError: If a setting is not valid, or insecure cookies are asked for
        outside local development.
    """
    settings = Settings.from_environ(os.environ if environ is None else environ)
    served = build_application() if application is None else application
    channels = MatchChannels(served, allowed_origins=settings.allowed_origins)
    served.events.add_listener(channels)
    served.decisions.add_listener(channels)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        """Serve, then close the sockets and shut the application down."""
        try:
            yield
        finally:
            channels.close()
            await shutdown_application(served)

    return create_api(
        served,
        session_cookie=SessionCookie(secure=settings.cookie_secure),
        random_bot_id=RANDOM_BOT_ID,
        channels=channels,
        lifespan=lifespan,
    )
