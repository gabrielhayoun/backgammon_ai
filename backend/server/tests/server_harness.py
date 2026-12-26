"""The use cases wired as the composition root wires them, with fakes, for the tests.

The tests import this module as ``server_harness``. A :class:`Harness` holds a real
in-memory database, seeded with the users of ``server_builders``, and fakes for chance,
time, ids and delivery; its use cases write through the database's units of work, or
through a wrapper of them that a test passes in. The limiters of the cookie routes are
real ones on the manual clock, so generous that a test never meets them unless it asks
for a small one.
"""

from collections.abc import Callable
from datetime import timedelta

from server_builders import ALICE, FIVE_POINTS, NOW, RANDOM, USERS, principal
from server_fakes import (
    CountingIds,
    FakeCatalogue,
    Journal,
    ManualClock,
    RecordingPublisher,
    ScriptedDice,
)

from backgammon_ai.decisions import Comment
from backgammon_engine import MatchSettings, MatchState, Side
from backgammon_server.application.actions import (
    TurnAction,
    TurnCommand,
    TurnOutcome,
)
from backgammon_server.application.catalogue import ListBotCatalogue
from backgammon_server.application.create_guest import CreateGuest
from backgammon_server.application.get_match_replay import GetMatchReplay
from backgammon_server.application.get_match_snapshot import GetMatchSnapshot
from backgammon_server.application.handle_turn_command import HandleTurnCommand
from backgammon_server.application.identity import Principal, SessionPolicy
from backgammon_server.application.ids import CmdId, MatchId, TurnId
from backgammon_server.application.list_my_matches import ListMyMatches
from backgammon_server.application.loading import load_match
from backgammon_server.application.matches import MatchRecord, RecordedEvent
from backgammon_server.application.metrics import NO_METRICS, Metrics
from backgammon_server.application.ports import (
    DiceSource,
    PositionAnalyser,
    UnitOfWorkFactory,
)
from backgammon_server.application.resolve_principal import ResolvePrincipal
from backgammon_server.application.start_match import (
    AgainstBot,
    HotSeat,
    NewMatch,
    StartMatch,
)
from backgammon_server.infrastructure.limits import InMemoryRateLimiter
from backgammon_server.infrastructure.memory import InMemoryDatabase
from backgammon_server.infrastructure.tokens import Sha256SessionHasher

GENEROUS: int = 100_000
"""A limit no test meets by accident."""

type Wrap = Callable[[UnitOfWorkFactory], UnitOfWorkFactory]
"""Wraps the database's unit of work factory, to watch or to race its units of work."""


class Harness:
    """The use cases over an in-memory database, with a manual clock and counted ids.

    :param dice: The dice source of the use cases that roll; scripted dice without a
        roll by default, which fail loudly if a test rolls without saying so.
    :param wrap: Wraps the unit of work factory the use cases write through.
    :param journal: Where the publisher writes ``publish``, if given.
    :param policy: How sessions last and slide; the default policy unless given.
    :param guest_creations: How many guests an address may create in an hour.
    :param session_calls: How many cookie calls a guest may make in a minute.
    :param match_starts: How many matches a guest may start in an hour.
    :param analyser: The port to the network that analyses replays; none by default,
        so a replay carries no analysis.
    :param most_bot_matches: How many matches against bots a guest may have in
        progress; so many by default that a test never meets the limit by accident.
    :param catalogue: The built-in bots; the Random bot alone by default.
    :param metrics: What the use cases record to; nothing by default (BG-74).
    """

    def __init__(  # noqa: PLR0913 (the harness's knobs, all keyword-only)
        self,
        *,
        dice: DiceSource | None = None,
        wrap: Wrap | None = None,
        journal: Journal | None = None,
        policy: SessionPolicy | None = None,
        guest_creations: int = GENEROUS,
        session_calls: int = GENEROUS,
        match_starts: int = GENEROUS,
        analyser: PositionAnalyser | None = None,
        most_bot_matches: int = GENEROUS,
        catalogue: FakeCatalogue | None = None,
        metrics: Metrics = NO_METRICS,
    ) -> None:
        self.metrics = metrics
        self.database = InMemoryDatabase(users=USERS)
        self.clock = ManualClock(NOW)
        self.ids = CountingIds()
        self.publisher = RecordingPublisher(self.database.unit_of_work, journal=journal)
        self.dice = ScriptedDice() if dice is None else dice
        factory: UnitOfWorkFactory = self.database.unit_of_work
        self.unit_of_work = factory if wrap is None else wrap(factory)
        self._commands = 0
        self.hasher = Sha256SessionHasher()
        self.policy = SessionPolicy() if policy is None else policy
        self.create_guest = CreateGuest(
            unit_of_work=self.unit_of_work,
            clock=self.clock,
            ids=self.ids,
            hasher=self.hasher,
            policy=self.policy,
        )
        self.resolve_principal = ResolvePrincipal(
            unit_of_work=self.unit_of_work,
            clock=self.clock,
            hasher=self.hasher,
            policy=self.policy,
        )
        self.guest_creations = InMemoryRateLimiter(
            limit=guest_creations, window=timedelta(hours=1), clock=self.clock
        )
        self.session_calls = InMemoryRateLimiter(
            limit=session_calls, window=timedelta(minutes=1), clock=self.clock
        )
        self.match_starts = InMemoryRateLimiter(
            limit=match_starts, window=timedelta(hours=1), clock=self.clock
        )
        self.catalogue = FakeCatalogue(RANDOM.id) if catalogue is None else catalogue
        self.list_bot_catalogue = ListBotCatalogue(catalogue=self.catalogue)
        self.start_match = StartMatch(
            unit_of_work=self.unit_of_work,
            publisher=self.publisher,
            clock=self.clock,
            ids=self.ids,
            catalogue=self.catalogue,
            most_bot_matches=most_bot_matches,
        )
        self.handle_turn_command = HandleTurnCommand(
            unit_of_work=self.unit_of_work,
            publisher=self.publisher,
            dice=self.dice,
            clock=self.clock,
            metrics=metrics,
        )
        self.get_match_snapshot = GetMatchSnapshot(unit_of_work=self.unit_of_work)
        self.list_my_matches = ListMyMatches(unit_of_work=self.unit_of_work)
        self.get_match_replay = GetMatchReplay(
            unit_of_work=self.unit_of_work, analyser=analyser
        )

    async def hot_seat(self, settings: MatchSettings = FIVE_POINTS) -> MatchId:
        """Start a hot-seat match for Alice."""
        request = NewMatch(settings=settings, opponent=HotSeat())
        return (await self.start_match.execute(principal(ALICE), request)).match_id

    async def against_bot(
        self, side: Side = Side.WHITE, settings: MatchSettings = FIVE_POINTS
    ) -> MatchId:
        """Start a match between Alice, on ``side``, and the Random bot."""
        request = NewMatch(
            settings=settings, opponent=AgainstBot(bot_id=RANDOM.id, side=side)
        )
        return (await self.start_match.execute(principal(ALICE), request)).match_id

    async def act(  # noqa: PLR0913 (a command's parts, all keyword-only but three)
        self,
        who: Principal,
        match_id: MatchId,
        action: TurnAction,
        *,
        cmd_id: str | None = None,
        turn_id: int | None = None,
        comment: Comment | None = None,
    ) -> TurnOutcome:
        """Send a turn command, with a new command id and the current turn id unless
        the test gives them, and what the seat says with it, if anything."""
        if cmd_id is None:
            self._commands += 1
            cmd_id = f"cmd-{self._commands}"
        if turn_id is None:
            turn_id = (await self.current(match_id))[1]
        command = TurnCommand(
            match_id=match_id,
            cmd_id=CmdId(cmd_id),
            turn_id=TurnId(turn_id),
            action=action,
            comment=comment,
        )
        return await self.handle_turn_command.execute(who, command)

    async def current(self, match_id: MatchId) -> tuple[MatchState, int]:
        """Read a match's committed state and version."""
        async with self.database.unit_of_work() as uow:
            loaded = await load_match(uow.matches, match_id)
        return loaded.state, loaded.version

    async def record(self, match_id: MatchId) -> MatchRecord | None:
        """Read a match's committed row."""
        async with self.database.unit_of_work() as uow:
            return await uow.matches.get(match_id)

    async def log(self, match_id: MatchId) -> tuple[RecordedEvent, ...]:
        """Read a match's committed log."""
        async with self.database.unit_of_work() as uow:
            return await uow.matches.events(match_id)
