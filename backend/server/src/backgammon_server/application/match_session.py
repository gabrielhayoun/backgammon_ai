"""The match session: the single writer of one active match (ADR-005).

Every command of a match goes through its session, whatever its source: a browser, a
bot's decision, or the session itself starting the next game. The session takes them
one at a time from an :class:`asyncio.Queue`, runs each through
:class:`~backgammon_server.application.handle_turn_command.HandleTurnCommand` as one
unit of work, and hands each sender its own answer: the outcome, or the error the use
case raised. So two commands of one match never decide on the same state, and the
store never sees two of its units of work at once.

After each command that moved the match, the session works out the seats that must act
(:func:`~backgammon_server.application.seats.acting_seats`):

- it tells each client seat what it must decide, through the
  :class:`~backgammon_server.application.ports.DecisionNotifier` port;
- it asks an agent seat's :class:`~backgammon_ai.agent.Agent` in a task of its own, so
  the session never waits on a bot, and queues the decision as the bot's command,
  ordered with every other one; between games, it starts the next game itself.

Sessions share nothing mutable (PZ203): each owns its queue, its view of the match and
its tasks. :class:`~backgammon_server.application.match_sessions.MatchSessions` builds
them, from the store, and stops them.
"""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from backgammon_ai.decisions import (
    Comment,
    DecisionRequest,
    check_decision,
    pending_decision,
)
from backgammon_ai.fallbacks import watching_fallbacks
from backgammon_engine import MatchState, Phase
from backgammon_server.application.actions import (
    StartNextGame,
    TurnAction,
    TurnCommand,
    TurnOutcome,
)
from backgammon_server.application.errors import (
    MatchSessionClosedError,
    StaleTurnError,
)
from backgammon_server.application.handle_turn_command import HandleTurnCommand
from backgammon_server.application.identity import Principal
from backgammon_server.application.ids import TurnId
from backgammon_server.application.loading import LoadedMatch, load_match
from backgammon_server.application.logs import (
    Correlation,
    bind_correlation,
    current,
    event,
    fresh,
)
from backgammon_server.application.metrics import NO_METRICS, Metrics
from backgammon_server.application.ports import (
    DecisionNotifier,
    IdSource,
    UnitOfWorkFactory,
)
from backgammon_server.application.seats import (
    AgentSeat,
    ClientSeat,
    MatchSeats,
    PendingDecision,
    acting_seats,
    agent_action,
)

__all__ = ["MatchSession", "SessionPorts"]

_LOGGER: Final = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionPorts:
    """What every match session uses: the use case it runs commands through, and ports.

    :param handle_turn_command: The use case every command goes through.
    :param unit_of_work: Opens a unit of work, to load a match and to read it again.
    :param notifier: Tells client seats what they must decide.
    :param ids: Names the commands the sessions send themselves.
    :param metrics: Counts the exhibitions that end (BG-74).
    """

    handle_turn_command: HandleTurnCommand
    unit_of_work: UnitOfWorkFactory
    notifier: DecisionNotifier
    ids: IdSource
    metrics: Metrics = NO_METRICS


class _Submission:
    """A command in a session's queue, and the future its sender awaits.

    The session's own commands have no future: nobody awaits their answer.
    """

    __slots__ = ("command", "correlation", "principal", "reply")

    def __init__(
        self,
        principal: Principal,
        command: TurnCommand,
        reply: asyncio.Future[TurnOutcome] | None,
        correlation: Correlation,
    ) -> None:
        """Keep the command, its sender, the future of its answer and the sender's ids.

        The session runs the command in a task of its own: the correlation is how its
        lines still carry the request or the connection that sent it (BG-73).
        """
        self.principal = principal
        self.command = command
        self.reply = reply
        self.correlation = correlation

    @property
    def abandoned(self) -> bool:
        """Whether its sender has stopped waiting for the answer."""
        return self.reply is not None and self.reply.done()

    def answer(self, outcome: TurnOutcome) -> None:
        """Hand the outcome to the sender, if it still waits."""
        if self.reply is not None and not self.reply.done():
            self.reply.set_result(outcome)

    def fail(self, error: Exception) -> None:
        """Hand an error to the sender, if it still waits."""
        if self.reply is not None and not self.reply.done():
            self.reply.set_exception(error)


class MatchSession:
    """The single writer of one active match: one command at a time, from one queue.

    Build it with
    :class:`~backgammon_server.application.match_sessions.MatchSessions`, which loads
    the match, starts the session, and stops it at shutdown. Its view of the match
    (:attr:`state`, :attr:`version` and :attr:`pending`) is public and read-only: only
    the session's own task changes it.

    :param loaded: The match as the store holds it: its row, its state and its version.
    :param seats: How each side decides.
    :param ports: The use case and the ports the session uses.
    :param idle_timeout: How many seconds the session waits for work before it retires.
    :param on_retire: Called with the session when it retires.
    """

    __slots__ = (
        "_agent_tasks",
        "_idle_timeout",
        "_on_retire",
        "_ports",
        "_queue",
        "_task",
        "closed",
        "exhibition",
        "match_id",
        "pending",
        "seats",
        "state",
        "version",
    )

    def __init__(
        self,
        *,
        loaded: LoadedMatch,
        seats: MatchSeats,
        ports: SessionPorts,
        idle_timeout: float,
        on_retire: Callable[["MatchSession"], None],
    ) -> None:
        """Keep the match and the ports; nothing runs until :meth:`start`."""
        self.match_id = loaded.record.match_id
        self.exhibition = loaded.record.is_exhibition
        self.seats = seats
        self.state = loaded.state
        self.version = loaded.version
        self.pending: tuple[PendingDecision, ...] = ()
        self.closed = False
        self._ports = ports
        self._idle_timeout = idle_timeout
        self._on_retire = on_retire
        self._queue: asyncio.Queue[_Submission] = asyncio.Queue()
        self._task: asyncio.Task[None] | None = None
        self._agent_tasks: set[asyncio.Task[None]] = set()

    @property
    def turn_id(self) -> TurnId:
        """The turn id the match's next command must carry: its version."""
        return TurnId(self.version)

    def start(self) -> None:
        """Start taking commands, and set the match going from where the store left it.

        The session works out who must act now, and sets its agent seats to work; it
        tells no client seat, since whoever caused the session to be built asks for the
        pending decisions.

        :raises RuntimeError: If the session has been started before.
        """
        if self._task is not None:
            msg = f"the session of match {self.match_id} has already been started"
            raise RuntimeError(msg)
        self._task = asyncio.create_task(
            self._run(), name=f"match session {self.match_id}"
        )
        self._adopt(self.state, self.version)

    async def submit(self, principal: Principal, command: TurnCommand) -> TurnOutcome:
        """Queue a command, and return its outcome once the session has run it.

        :param principal: Who sends it.
        :param command: The command, for this session's match.
        :return: What the command recorded, or recorded the first time for a
            duplicate, and where the match stands.
        :raises ValueError: If the command is for another match.
        :raises MatchSessionClosedError: If the session has stopped, or stops before
            it answers.
        :raises ApplicationError: Whatever the use case raises, unchanged: a stale turn,
            a principal without a seat, and the others.
        :raises IllegalCommandError: If the engine refuses the command.
        """
        if command.match_id != self.match_id:
            msg = (
                f"a command for match {command.match_id} was sent to the session of "
                f"match {self.match_id}"
            )
            raise ValueError(msg)
        if self.closed:
            raise MatchSessionClosedError(self._closed_message())
        reply: asyncio.Future[TurnOutcome] = asyncio.get_running_loop().create_future()
        self._queue.put_nowait(_Submission(principal, command, reply, current()))
        return await reply

    async def stop(self) -> None:
        """Stop the session and its agents: it takes no more commands.

        Every sender still waiting gets
        :class:`~backgammon_server.application.errors.MatchSessionClosedError`,
        including the one whose command was running; an agent still deciding is
        cancelled. Stopping again does nothing.
        """
        self.closed = True
        tasks = [task for task in (self._task, *self._agent_tasks) if task is not None]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        while not self._queue.empty():
            self._queue.get_nowait().fail(
                MatchSessionClosedError(self._closed_message())
            )

    async def _run(self) -> None:
        """Take the commands one at a time, until the session stops or retires."""
        while True:
            submission = await self._next()
            if submission is None:
                return
            with bind_correlation(submission.correlation):
                try:
                    await self._process(submission)
                except asyncio.CancelledError:
                    submission.fail(MatchSessionClosedError(self._closed_message()))
                    raise
                except Exception:  # the error boundary: a match's writer outlives a bug
                    _LOGGER.exception(
                        "match %s: the session failed after a command, and carries on",
                        self.match_id,
                        extra=event("session.failed"),
                    )

    async def _next(self) -> _Submission | None:
        """Return the next command, or ``None`` once the session has retired.

        The session retires when no command arrives for its idle timeout while no
        agent of it is deciding: an agent's decision is work still to come.
        """
        while True:
            try:
                async with asyncio.timeout(self._idle_timeout):
                    return await self._queue.get()
            except TimeoutError:
                thinking = any(not task.done() for task in self._agent_tasks)
                if self._queue.empty() and not thinking:
                    self._retire()
                    return None

    def _retire(self) -> None:
        """Stop taking commands, and let the registry forget the session."""
        self.closed = True
        self._on_retire(self)

    async def _process(self, submission: _Submission) -> None:
        """Run one command, answer its sender, and tell the seats that must act."""
        if submission.abandoned:
            return
        try:
            outcome = await self._ports.handle_turn_command.execute(
                submission.principal, submission.command
            )
        except Exception as error:  # every refusal goes back to the command's sender
            self._refuse(submission, error)
            if isinstance(error, StaleTurnError) and error.current > self.version:
                await self._resync()
            return
        moved = outcome.version > self.version
        if moved:
            self._adopt(outcome.state, outcome.version)
        submission.answer(outcome)
        if moved:
            await self._announce()

    def _refuse(self, submission: _Submission, error: Exception) -> None:
        """Hand a refusal to the command's sender, or log it if the session sent it."""
        if submission.reply is not None:
            submission.fail(error)
        elif isinstance(error, StaleTurnError):
            _LOGGER.info(
                "match %s: a command the session sent itself was overtaken (%s); "
                "nothing changed",
                self.match_id,
                error,
                extra=event("session.own_command_overtaken"),
            )
        else:
            _LOGGER.error(
                "match %s: a command the session sent itself failed; nothing changed",
                self.match_id,
                exc_info=error,
                extra=event("session.own_command_failed"),
            )

    async def _resync(self) -> None:
        """Read the match again, after another writer moved it, and catch up."""
        async with self._ports.unit_of_work() as uow:
            loaded = await load_match(uow.matches, self.match_id)
        self._adopt(loaded.state, loaded.version)
        await self._announce()

    def _adopt(self, state: MatchState, version: int) -> None:
        """Take the match's new state and set the acting seats to work; never awaits.

        Agents still deciding answer a turn that has passed, so they are cancelled.
        """
        for task in self._agent_tasks:
            task.cancel()
        ended = (
            self.exhibition
            and self.state.phase is not Phase.MATCH_OVER
            and state.phase is Phase.MATCH_OVER
        )
        self.state, self.version = state, version
        if ended:
            self._ports.metrics.exhibition_finished()
        acting = acting_seats(state, self.seats)
        self.pending = tuple(
            PendingDecision(
                match_id=self.match_id,
                user_id=seat.seat.user_id,
                side=seat.side,
                turn_id=TurnId(version),
                state=state,
            )
            for seat in acting
            if isinstance(seat.seat, ClientSeat)
        )
        for seat in acting:
            if isinstance(seat.seat, AgentSeat):
                self._drive(seat.seat)

    def _drive(self, seat: AgentSeat) -> None:
        """Set an agent seat to work on the decision the match awaits from it.

        Between games no decision is pending, and the next step belongs to the match:
        the session starts the next game itself, as the bot.
        """
        request = pending_decision(self.state)
        if request is None:
            self._queue_own(seat, StartNextGame(), self.turn_id)
            return
        task = asyncio.create_task(
            self._ask(seat, request, self.turn_id),
            name=f"agent of {seat.user_id} in match {self.match_id}",
        )
        self._agent_tasks.add(task)
        task.add_done_callback(self._agent_tasks.discard)

    async def _ask(
        self, seat: AgentSeat, request: DecisionRequest, turn_id: TurnId
    ) -> None:
        """Ask the seat's agent, and queue its decision as the bot's command.

        The task starts from nothing but its match: the command that set the match going
        is not the bot's sender, so its ids stay out of the bot's lines (BG-73).
        """
        with fresh(match_id=str(self.match_id)):
            loop = asyncio.get_running_loop()
            started = loop.time()
            try:
                with watching_fallbacks() as fallbacks:
                    decision = await seat.agent.decide(request)
                check_decision(request, decision)
            except Exception:  # an agent is code the session must outlive: log, wait
                _LOGGER.exception(
                    "match %s: the agent of %s could not decide turn %s; "
                    "the seat waits",
                    self.match_id,
                    seat.user_id,
                    turn_id,
                    extra=event(
                        "bot.failed", bot_id=seat.user_id, turn_id=int(turn_id)
                    ),
                )
                return
            milliseconds = round((loop.time() - started) * 1000, 1)
            _LOGGER.info(
                "match %s: %s decided turn %s in %.1f ms%s",
                self.match_id,
                seat.user_id,
                turn_id,
                milliseconds,
                f", the fallback played ({fallbacks[0]})" if fallbacks else "",
                extra=event(
                    "bot.decided",
                    bot_id=seat.user_id,
                    turn_id=int(turn_id),
                    action=decision.action.value,
                    duration_ms=milliseconds,
                    fallback=bool(fallbacks),
                    reason=fallbacks[0] if fallbacks else None,
                ),
            )
            self._queue_own(seat, agent_action(decision), turn_id, decision.comment)

    def _queue_own(
        self,
        seat: AgentSeat,
        action: TurnAction,
        turn_id: TurnId,
        comment: Comment | None = None,
    ) -> None:
        """Queue a command of the session's own, sent as the seat's bot.

        What the agent said with its decision goes with the command, so that the use
        case stores it with the events (BG-66): no other command carries a comment.
        """
        command = TurnCommand(
            match_id=self.match_id,
            cmd_id=self._ports.ids.new_cmd_id(),
            turn_id=turn_id,
            action=action,
            comment=comment,
        )
        own = Correlation(match_id=str(self.match_id), command_id=str(command.cmd_id))
        self._queue.put_nowait(_Submission(seat.principal, command, None, own))

    async def _announce(self) -> None:
        """Tell each client seat that must act what it must decide."""
        for decision in self.pending:
            await self._ports.notifier.notify(decision)

    def _closed_message(self) -> str:
        """Say that the session has stopped, and what a client does about it."""
        return (
            f"the session of match {self.match_id} has stopped: the server is shutting "
            "down; send the command again, with the same command id, after reconnecting"
        )
