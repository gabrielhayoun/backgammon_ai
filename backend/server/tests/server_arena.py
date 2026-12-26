"""Helpers for the arena's tests: bots to play, guests to start, and the rig (BG-67).

The tests import this module as ``server_arena``. An :class:`ArenaRig` wires the arena
as the composition root does, over BG-21's :class:`~server_harness.Harness`: its real
in-memory database holds the guests (Alice, Bob and Carol) and four bots, the catalogue
of the tests lists them (the two Claude bots are *metered*, like the paid ones), match
sessions seat the agents the test gives, and ``StartExhibition``, ``ListExhibitions``,
``GetWatching`` and ``CatchUp`` run over the same database.
"""

import asyncio
from collections.abc import Mapping
from typing import Final

from server_builders import ALICE, BOB, RANDOM, THREE_POINTS, a_user, principal
from server_fakes import FakeCatalogue
from server_harness import Harness
from server_sessions import RecordingNotifier

from backgammon_ai.agent import Agent
from backgammon_engine import MatchSettings, MatchState, Phase
from backgammon_server.application import (
    BotSeating,
    CatchUp,
    Difficulty,
    Exhibition,
    ExhibitionLimits,
    ExhibitionSeat,
    GetWatching,
    ListExhibitions,
    MatchId,
    MatchSessions,
    NewExhibition,
    SessionPorts,
    StartExhibition,
    UserId,
    UserKind,
)
from backgammon_server.application.identity import Principal, User
from backgammon_server.application.metrics import NO_METRICS, Metrics
from backgammon_server.application.ports import DiceSource
from backgammon_server.infrastructure.dice import SeededDiceSource

__all__ = [
    "ALICE",
    "BOB",
    "CAROL",
    "HAIKU",
    "HEURISTIC",
    "OPUS",
    "PAID",
    "RANDOM",
    "ArenaRig",
    "Sleeper",
    "between",
    "guest",
]

CAROL: Final = a_user("carol")
"""A third guest."""

HEURISTIC: Final = a_user("bot-heuristic", kind=UserKind.BOT)
"""A second bot of the ladder."""

OPUS: Final = a_user("bot-claude-opus-5-5", kind=UserKind.BOT)
"""A paid bot."""

HAIKU: Final = a_user("bot-claude-haiku-5-5", kind=UserKind.BOT)
"""Another paid bot."""

PAID: Final = (OPUS.id, HAIKU.id)
"""The ids of the metered bots of the tests' catalogue."""


def between(
    white: UserId,
    black: UserId,
    *,
    settings: MatchSettings = THREE_POINTS,
    white_difficulty: Difficulty | None = None,
    black_difficulty: Difficulty | None = None,
) -> NewExhibition:
    """Return the request for an exhibition between two bots."""
    return NewExhibition(
        settings=settings,
        white=ExhibitionSeat(bot_id=white, difficulty=white_difficulty),
        black=ExhibitionSeat(bot_id=black, difficulty=black_difficulty),
    )


def guest(user: User) -> Principal:
    """Return the principal of a user of the tests."""
    return principal(user)


class Sleeper:
    """A fake sleep: it writes each wait down, and ends at once or when released."""

    def __init__(self, *, held: bool = False) -> None:
        self.waits: list[float] = []
        self.cancelled = False
        self.release = asyncio.Event()
        if not held:
            self.release.set()

    async def __call__(self, seconds: float) -> None:
        """Write the wait down, then wait until released."""
        self.waits.append(seconds)
        try:
            await self.release.wait()
        except asyncio.CancelledError:
            self.cancelled = True
            raise


class ArenaRig:
    """The arena over a harness, with the agents the test gives its bots.

    :param agents: The agent of each bot that decides in the server, or a seating that
        builds them; none by default, so every seat waits for a client and no
        exhibition plays by itself.
    :param limits: The arena's limits; the defaults unless given.
    :param unavailable: The ids of the catalogue's bots that cannot play now.
    :param dice: The dice source; seeded dice by default, which the first command of a
        match, the opening roll, needs.
    :param catalogue: The catalogue, if a test needs another than the four bots'.
    :param metrics: What the use cases and the sessions record to; nothing by default.
    """

    def __init__(  # noqa: PLR0913 (the rig's knobs, all keyword-only)
        self,
        *,
        agents: Mapping[UserId, Agent] | BotSeating | None = None,
        limits: ExhibitionLimits | None = None,
        unavailable: tuple[UserId, ...] = (),
        dice: DiceSource | None = None,
        catalogue: FakeCatalogue | None = None,
        metrics: Metrics = NO_METRICS,
    ) -> None:
        catalogue = catalogue or FakeCatalogue(
            RANDOM.id,
            HEURISTIC.id,
            OPUS.id,
            HAIKU.id,
            metered=PAID,
            unavailable=unavailable,
        )
        self.harness = Harness(
            catalogue=catalogue,
            dice=SeededDiceSource(1) if dice is None else dice,
            metrics=metrics,
        )
        harness = self.harness
        self.metrics = metrics
        self.notifier = RecordingNotifier()
        self.sessions = MatchSessions(
            ports=SessionPorts(
                handle_turn_command=harness.handle_turn_command,
                unit_of_work=harness.unit_of_work,
                notifier=self.notifier,
                ids=harness.ids,
                metrics=metrics,
            ),
            agents={} if agents is None else agents,
        )
        self.start = StartExhibition(
            unit_of_work=harness.unit_of_work,
            publisher=harness.publisher,
            clock=harness.clock,
            ids=harness.ids,
            sessions=self.sessions,
            catalogue=catalogue,
            limits=limits,
            metrics=metrics,
        )
        self.list = ListExhibitions(
            unit_of_work=harness.unit_of_work, catalogue=catalogue
        )
        self.watching = GetWatching(unit_of_work=harness.unit_of_work)
        self.catch_up = CatchUp(unit_of_work=harness.unit_of_work)

    async def seed(self, *more: User) -> "ArenaRig":
        """Store Carol, the missing bots and ``more`` users; return the rig."""
        async with self.harness.database.unit_of_work() as uow:
            for user in (CAROL, HEURISTIC, OPUS, HAIKU, *more):
                await uow.users.add(user)
            await uow.commit()
        return self

    def new_sessions(
        self, agents: Mapping[UserId, Agent] | BotSeating
    ) -> MatchSessions:
        """Return another registry of sessions over the rig's database: a restart."""
        return MatchSessions(
            ports=SessionPorts(
                handle_turn_command=self.harness.handle_turn_command,
                unit_of_work=self.harness.unit_of_work,
                notifier=self.notifier,
                ids=self.harness.ids,
                metrics=self.metrics,
            ),
            agents=agents,
        )

    async def until_over(
        self, match_id: MatchId, *, seconds: float = 60.0
    ) -> MatchState:
        """Wait until the match is over, and return its final state.

        :raises AssertionError: If it does not end within ``seconds``.
        """
        loop = asyncio.get_running_loop()
        deadline = loop.time() + seconds
        while loop.time() < deadline:
            state, _ = await self.harness.current(match_id)
            if state.phase is Phase.MATCH_OVER:
                return state
            await asyncio.sleep(0.005)
        msg = f"match {match_id} did not end within {seconds} s"
        raise AssertionError(msg)

    async def exhibit(
        self,
        who: Principal | None = None,
        white: UserId = RANDOM.id,
        black: UserId = HEURISTIC.id,
    ) -> Exhibition:
        """Start a 3-point exhibition for ``who``, Alice unless told."""
        return await self.start.execute(
            guest(ALICE) if who is None else who, between(white, black)
        )
