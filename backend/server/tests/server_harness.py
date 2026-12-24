"""The use cases wired as the composition root wires them, with fakes, for the tests.

The tests import this module as ``server_harness``. A :class:`Harness` holds a real
in-memory database, seeded with the users of ``server_builders``, and fakes for chance,
time, ids and delivery; its use cases write through the database's units of work, or
through a wrapper of them that a test passes in.
"""

from collections.abc import Callable

from server_builders import ALICE, FIVE_POINTS, NOW, RANDOM, USERS, principal
from server_fakes import (
    CountingIds,
    Journal,
    ManualClock,
    RecordingPublisher,
    ScriptedDice,
)

from backgammon_engine import MatchSettings, MatchState, Side
from backgammon_server.application.actions import (
    TurnAction,
    TurnCommand,
    TurnOutcome,
)
from backgammon_server.application.create_guest import CreateGuest
from backgammon_server.application.get_match_replay import GetMatchReplay
from backgammon_server.application.get_match_snapshot import GetMatchSnapshot
from backgammon_server.application.handle_turn_command import HandleTurnCommand
from backgammon_server.application.identity import Principal
from backgammon_server.application.ids import CmdId, MatchId, TurnId
from backgammon_server.application.list_my_matches import ListMyMatches
from backgammon_server.application.loading import load_match
from backgammon_server.application.matches import MatchRecord, RecordedEvent
from backgammon_server.application.ports import DiceSource, UnitOfWorkFactory
from backgammon_server.application.resolve_principal import ResolvePrincipal
from backgammon_server.application.start_match import (
    AgainstBot,
    HotSeat,
    NewMatch,
    StartMatch,
)
from backgammon_server.infrastructure.memory import InMemoryDatabase

type Wrap = Callable[[UnitOfWorkFactory], UnitOfWorkFactory]
"""Wraps the database's unit of work factory, to watch or to race its units of work."""


class Harness:
    """The use cases over an in-memory database, with a manual clock and counted ids.

    :param dice: The dice source of the use cases that roll; scripted dice without a
        roll by default, which fail loudly if a test rolls without saying so.
    :param wrap: Wraps the unit of work factory the use cases write through.
    :param journal: Where the publisher writes ``publish``, if given.
    """

    def __init__(
        self,
        *,
        dice: DiceSource | None = None,
        wrap: Wrap | None = None,
        journal: Journal | None = None,
    ) -> None:
        self.database = InMemoryDatabase(users=USERS)
        self.clock = ManualClock(NOW)
        self.ids = CountingIds()
        self.publisher = RecordingPublisher(self.database.unit_of_work, journal=journal)
        self.dice = ScriptedDice() if dice is None else dice
        factory: UnitOfWorkFactory = self.database.unit_of_work
        self.unit_of_work = factory if wrap is None else wrap(factory)
        self._commands = 0
        self.create_guest = CreateGuest(
            unit_of_work=self.unit_of_work, clock=self.clock, ids=self.ids
        )
        self.resolve_principal = ResolvePrincipal(
            unit_of_work=self.unit_of_work, clock=self.clock
        )
        self.start_match = StartMatch(
            unit_of_work=self.unit_of_work,
            publisher=self.publisher,
            clock=self.clock,
            ids=self.ids,
        )
        self.handle_turn_command = HandleTurnCommand(
            unit_of_work=self.unit_of_work,
            publisher=self.publisher,
            dice=self.dice,
            clock=self.clock,
        )
        self.get_match_snapshot = GetMatchSnapshot(unit_of_work=self.unit_of_work)
        self.list_my_matches = ListMyMatches(unit_of_work=self.unit_of_work)
        self.get_match_replay = GetMatchReplay(unit_of_work=self.unit_of_work)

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

    async def act(
        self,
        who: Principal,
        match_id: MatchId,
        action: TurnAction,
        *,
        cmd_id: str | None = None,
        turn_id: int | None = None,
    ) -> TurnOutcome:
        """Send a turn command, with a new command id and the current turn id unless
        the test gives them."""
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
