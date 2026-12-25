"""A mini rig for a bot's match reads, over any store (spec BG-60, U002).

The tests import this module as ``server_bot_reads``. It wires what the reads need over
the unit-of-work factory of a store backend (``server_stores.BACKENDS``), so that the
in-memory store and PostgreSQL answer the same questions: the match sessions, with
client seats only (every bot here is an outside bot), the two reads, and the operator's
use case. Matches are recorded as the operator and the use cases record them, then moved
on through the store's own ports.
"""

from dataclasses import dataclass, replace
from datetime import timedelta

from server_bot_api import OTHER_BOT, SPARRING
from server_builders import ALICE, FIVE_POINTS, NOW, RANDOM, USERS, match_over
from server_fakes import CountingIds, ManualClock, RecordingPublisher, ScriptedDice
from server_sessions import RecordingNotifier

from backgammon_engine import MatchSettings
from backgammon_server.application.get_bot_match import GetBotMatch
from backgammon_server.application.handle_turn_command import HandleTurnCommand
from backgammon_server.application.identity import Principal, User
from backgammon_server.application.ids import MatchId
from backgammon_server.application.list_bot_matches import ListBotMatches
from backgammon_server.application.match_session import SessionPorts
from backgammon_server.application.match_sessions import MatchSessions
from backgammon_server.application.matches import Player
from backgammon_server.application.ports import UnitOfWorkFactory
from backgammon_server.application.set_up_bot_match import SetUpBotMatch
from backgammon_server.application.start_match import record_new_match

SPARRING_PLAYS = Principal.of(SPARRING)
"""The outside bot of the tests, as the Bot API sees it."""

OTHER_PLAYS = Principal.of(OTHER_BOT)
"""A second outside bot."""


@dataclass(frozen=True, slots=True)
class BotReads:
    """The reads and the operator's use case over one store, and what they need.

    :param list_matches: A bot's list of matches.
    :param get_match: One match of a bot, in detail.
    :param set_up: The operator's use case.
    :param sessions: The match sessions the reads ask what a bot owes.
    :param unit_of_work: The store.
    :param clock: The clock of the use cases.
    :param ids: The id source of the use cases.
    """

    list_matches: ListBotMatches
    get_match: GetBotMatch
    set_up: SetUpBotMatch
    sessions: MatchSessions
    unit_of_work: UnitOfWorkFactory
    clock: ManualClock
    ids: CountingIds

    async def seed(self, *users: User) -> None:
        """Store users, as the harness's database holds them."""
        async with self.unit_of_work() as uow:
            for user in users:
                await uow.users.add(user)
            await uow.commit()

    async def record(
        self,
        white: User = SPARRING,
        black: User = OTHER_BOT,
        settings: MatchSettings = FIVE_POINTS,
    ) -> MatchId:
        """Record a new match between the two bots, a minute after the last one."""
        self.clock.advance(timedelta(minutes=1))
        async with self.unit_of_work() as uow:
            snapshot, _ = await record_new_match(
                uow,
                match_id=self.ids.new_match_id(),
                settings=settings,
                white=Player.of(white),
                black=Player.of(black),
                now=self.clock.now(),
            )
            await uow.commit()
        return snapshot.match_id

    async def finish(self, match_id: MatchId) -> None:
        """End a match as the store would keep it: Black forfeited, White won."""
        self.clock.advance(timedelta(minutes=5))
        async with self.unit_of_work() as uow:
            record = await uow.matches.get(match_id)
            assert record is not None
            await uow.matches.update(
                replace(
                    record,
                    state=match_over(),
                    version=record.version,
                    updated_at=self.clock.now(),
                )
            )
            await uow.commit()


def bot_reads(unit_of_work: UnitOfWorkFactory) -> BotReads:
    """Wire the reads over a store, with client seats only."""
    clock = ManualClock(NOW)
    ids = CountingIds()
    handle = HandleTurnCommand(
        unit_of_work=unit_of_work,
        publisher=RecordingPublisher(unit_of_work),
        dice=ScriptedDice(),
        clock=clock,
    )
    sessions = MatchSessions(
        ports=SessionPorts(
            handle_turn_command=handle,
            unit_of_work=unit_of_work,
            notifier=RecordingNotifier(),
            ids=ids,
        ),
        agents={},
    )
    return BotReads(
        list_matches=ListBotMatches(unit_of_work=unit_of_work, sessions=sessions),
        get_match=GetBotMatch(unit_of_work=unit_of_work, sessions=sessions),
        set_up=SetUpBotMatch(
            unit_of_work=unit_of_work,
            clock=clock,
            ids=ids,
            built_in=frozenset({RANDOM.id}),
        ),
        sessions=sessions,
        unit_of_work=unit_of_work,
        clock=clock,
        ids=ids,
    )


STORE_USERS = (*USERS, SPARRING, OTHER_BOT)
"""Every user the reads' tests need in a store: the harness's, and two outside bots."""

__all__ = [
    "ALICE",
    "OTHER_PLAYS",
    "SPARRING_PLAYS",
    "STORE_USERS",
    "BotReads",
    "bot_reads",
]
