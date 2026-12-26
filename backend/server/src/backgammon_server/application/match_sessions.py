"""The live match sessions: one per active match, built from the store on first use.

:class:`MatchSessions` is the entry point of every command and every ``hello``
(ADR-005). It keeps one
:class:`~backgammon_server.application.match_session.MatchSession` per active match, and
builds it lazily: the first command, or the first ``hello``, loads the match (its
snapshot and the events after it) and its seats, and starts the session. So a server
that restarts, or a session that retired when idle, picks the match up where the store
left it.

A seat whose holder is a bot with an agent decides through that agent, which the
seating builds for the seat, with its match, its difficulty (BG-65) and whether the
match is an exhibition, whose seats the arena builds (BG-67); every other seat is a
client seat (:mod:`backgammon_server.application.seats`). Nobody's ``hello`` waits on an
agent, so at startup :meth:`MatchSessions.sweep` builds the sessions of the matches that
wait on one (spec BG-36).
"""

import asyncio
import logging
from collections.abc import Mapping
from typing import Final

from backgammon_ai.agent import Agent
from backgammon_engine import Phase, Side
from backgammon_server.application.actions import TurnCommand, TurnOutcome
from backgammon_server.application.catalogue import (
    BotSeating,
    FixedSeating,
    SeatOptions,
)
from backgammon_server.application.errors import (
    MatchSessionClosedError,
    UserNotFoundError,
)
from backgammon_server.application.identity import Principal, UserKind
from backgammon_server.application.ids import MatchId, UserId
from backgammon_server.application.loading import LoadedMatch, load_match
from backgammon_server.application.logs import event
from backgammon_server.application.match_session import MatchSession, SessionPorts
from backgammon_server.application.ports import UnitOfWork
from backgammon_server.application.seats import (
    AgentSeat,
    ClientSeat,
    MatchSeats,
    PendingDecision,
    Seat,
    acting_seats,
)

__all__ = ["DEFAULT_IDLE_TIMEOUT", "MatchSessions"]

_LOGGER: Final = logging.getLogger(__name__)

DEFAULT_IDLE_TIMEOUT: Final = 600.0
"""Seconds a session waits for work before it retires: ten minutes. The store keeps the
match, so a retired session costs only a rebuild on the next command."""


class MatchSessions:
    """The sessions of the active matches: built on first use, stopped at shutdown.

    :param ports: The use case and the ports every session uses.
    :param agents: The agents of the bot users that decide in the server: a seating,
        which builds one for each seat, or a mapping, whose agent of a bot plays all its
        seats.
    :param idle_timeout: How many seconds a session waits for work before it retires.
    :raises ValueError: If ``idle_timeout`` is not a positive number.
    """

    __slots__ = (
        "_build_lock",
        "_idle_timeout",
        "_ports",
        "_seating",
        "_sessions",
        "closed",
    )

    def __init__(
        self,
        *,
        ports: SessionPorts,
        agents: Mapping[UserId, Agent] | BotSeating,
        idle_timeout: float = DEFAULT_IDLE_TIMEOUT,
    ) -> None:
        """Keep the ports; no session exists until a match is used."""
        if not idle_timeout > 0:
            msg = f"an idle timeout is a positive number of seconds, not {idle_timeout}"
            raise ValueError(msg)
        self._ports = ports
        self._seating: BotSeating = (
            FixedSeating(agents) if isinstance(agents, Mapping) else agents
        )
        self._idle_timeout = idle_timeout
        self._sessions: dict[MatchId, MatchSession] = {}
        self._build_lock = asyncio.Lock()
        self.closed = False

    @property
    def active(self) -> frozenset[MatchId]:
        """The matches whose session is live."""
        return frozenset(self._sessions)

    @property
    def exhibitions_running(self) -> int:
        """How many live sessions are of an exhibition that has not ended (BG-74)."""
        return sum(
            session.exhibition and session.state.phase is not Phase.MATCH_OVER
            for session in self._sessions.values()
        )

    async def submit(self, principal: Principal, command: TurnCommand) -> TurnOutcome:
        """Send a command through its match's session, built first if needed.

        :param principal: Who sends it.
        :param command: The command.
        :return: Its outcome, as
            :meth:`~backgammon_server.application.match_session.MatchSession.submit`
            gives it.
        :raises MatchNotFoundError: If the match does not exist.
        :raises MatchSessionClosedError: If the sessions are closed.
        """
        session = await self.session(command.match_id)
        return await session.submit(principal, command)

    async def pending_decisions(
        self, principal: Principal, match_id: MatchId
    ) -> tuple[PendingDecision, ...]:
        """Return the decisions ``principal`` owes the match now, building its session.

        The delivery layer sends them again after a ``hello``. A principal that holds no
        seat owes nothing, so it learns nothing but that the match exists.

        :param principal: Who asks.
        :param match_id: The match.
        :raises MatchNotFoundError: If the match does not exist.
        :raises MatchSessionClosedError: If the sessions are closed.
        """
        session = await self.session(match_id)
        return tuple(
            decision
            for decision in session.pending
            if decision.user_id == principal.user_id
        )

    async def session(self, match_id: MatchId) -> MatchSession:
        """Return the match's live session, built and started first if there is none.

        Keep it only as long as a command takes: a session retires when it has been
        idle, and the next call builds a new one.

        :param match_id: The match.
        :raises MatchNotFoundError: If the match does not exist.
        :raises UserNotFoundError: If a bot with an agent holds a seat but its user is
            missing, which only corrupt data can cause.
        :raises MatchSessionClosedError: If the sessions are closed.
        """
        self._check_open()
        session = self._sessions.get(match_id)
        if session is not None:
            return session
        async with self._build_lock:
            session = self._sessions.get(match_id)
            if session is None:
                session = await self._build(match_id)
                self._check_open()
                self._sessions[match_id] = session
                session.start()
        return session

    async def sweep(self) -> tuple[MatchId, ...]:
        """Resume the matches that wait on an agent: build their sessions, which ask it.

        Run it once at startup, before any client connects (ADR-005): a restart stops
        the agents that were deciding, and no client would ever build the sessions of
        the matches they were deciding in. The sweep loads each unfinished match where
        an agent's bot holds a seat, and builds and starts its session when an agent
        seat must act now: to roll, play or answer, or to start the next game. The
        session asks the agent, whose decision comes back as the bot's command.

        The other matches stay lazy: one that waits on its person is built when the
        person comes back, and one with client seats only never waits on the server.
        A live session is left as it is. A match that cannot be loaded is logged, and
        the sweep goes on with the others.

        :return: The matches whose sessions it built and started, in the order the
            store listed them, agent by agent.
        :raises MatchSessionClosedError: If the sessions are closed, or close meanwhile.
        """
        self._check_open()
        waiting: dict[MatchId, None] = {}
        async with self._ports.unit_of_work() as uow:
            for user_id in self._seating.bot_ids():
                waiting.update(
                    dict.fromkeys(await uow.matches.unfinished(user_id=user_id))
                )
        resumed: list[MatchId] = []
        for match_id in waiting:
            try:
                if await self._resume(match_id):
                    resumed.append(match_id)
            except MatchSessionClosedError:
                raise
            except Exception:  # one broken match must not keep the others waiting
                _LOGGER.exception(
                    "match %s cannot be resumed; it waits until its session is built",
                    match_id,
                    extra=event("sweep.match_failed"),
                )
        _LOGGER.info(
            "the sweep resumed %d of %d matches that wait on a bot",
            len(resumed),
            len(waiting),
            extra=event("sweep.completed", scanned=len(waiting), resumed=len(resumed)),
        )
        return tuple(resumed)

    async def close(self) -> None:
        """Stop every session: the sessions take no more commands.

        Every sender still waiting gets
        :class:`~backgammon_server.application.errors.MatchSessionClosedError`. Closing
        again does nothing.
        """
        self.closed = True
        sessions = tuple(self._sessions.values())
        self._sessions.clear()
        await asyncio.gather(*(session.stop() for session in sessions))

    async def _build(self, match_id: MatchId) -> MatchSession:
        """Load the match and its seats, and return its session, not started yet."""
        async with self._ports.unit_of_work() as uow:
            loaded = await load_match(uow.matches, match_id)
            seats = MatchSeats(
                white=await self._seat(uow, loaded, Side.WHITE),
                black=await self._seat(uow, loaded, Side.BLACK),
            )
        return MatchSession(
            loaded=loaded,
            seats=seats,
            ports=self._ports,
            idle_timeout=self._idle_timeout,
            on_retire=self._forget,
        )

    async def _seat(self, uow: UnitOfWork, loaded: LoadedMatch, side: Side) -> Seat:
        """Return how ``side``'s seat decides: by an agent built for it, if a bot's."""
        match_id = loaded.record.match_id
        holders = loaded.record.seats
        user_id = holders.holder(side)
        if user_id not in self._seating.bot_ids():
            return ClientSeat(user_id=user_id)
        user = await uow.users.get(user_id)
        if user is None:
            msg = f"match {match_id} seats user {user_id}, who does not exist"
            raise UserNotFoundError(msg)
        if user.kind is not UserKind.BOT:
            return ClientSeat(user_id=user_id)
        options = SeatOptions(
            difficulty=holders.difficulty(side),
            match_id=match_id,
            exhibition=loaded.record.is_exhibition,
        )
        agent = self._seating.agent(user_id, options)
        if agent is None:
            return ClientSeat(user_id=user_id)
        return AgentSeat(principal=Principal.of(user), agent=agent)

    async def _resume(self, match_id: MatchId) -> bool:
        """Build and start the match's session if an agent seat must act now.

        :return: Whether it did; not when the session is live already.
        """
        self._check_open()
        async with self._build_lock:
            if match_id in self._sessions:
                return False
            session = await self._build(match_id)
            acting = acting_seats(session.state, session.seats)
            if not any(isinstance(seat.seat, AgentSeat) for seat in acting):
                return False
            self._check_open()
            self._sessions[match_id] = session
            session.start()
        return True

    def _forget(self, session: MatchSession) -> None:
        """Drop a session that retired."""
        self._sessions.pop(session.match_id, None)

    def _check_open(self) -> None:
        """Raise if the sessions are closed."""
        if self.closed:
            msg = "the match sessions are closed: the server is shutting down"
            raise MatchSessionClosedError(msg)
