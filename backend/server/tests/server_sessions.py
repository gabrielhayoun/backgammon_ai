"""Match sessions over the test harness, and the fakes that drive and watch their seats.

The tests import this module as ``server_sessions``. A :class:`SessionRig` is BG-21's
:class:`~server_harness.Harness` (the use cases over a real in-memory database, with
fakes for chance, time and ids) plus BG-22's match sessions over the same database,
with a recording notifier. The agents here decide in-process, at once or when the test
lets them; the integration tests use BG-20's real ``PolicyAgent`` instead.

The sessions work in tasks of their own, so a test waits for what it expects with
:func:`eventually`, which polls a condition: no outcome depends on timing, and the
timeout is reached only when a test fails.
"""

import asyncio
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from types import TracebackType
from typing import Final, Self, override

from server_harness import Harness, Wrap

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import (
    Action,
    Comment,
    CommentKind,
    Decision,
    DecisionRequest,
    pending_decision,
)
from backgammon_ai.policy import Policy, policy_decision
from backgammon_engine import Phase, PlayId, WinLevel
from backgammon_server.application.actions import (
    AnswerDouble,
    AnswerResignation,
    ChoosePlay,
    Double,
    Resign,
    RollDice,
    StartNextGame,
    TurnAction,
    TurnCommand,
    TurnOutcome,
)
from backgammon_server.application.identity import Principal
from backgammon_server.application.ids import CmdId, MatchId, TurnId, UserId
from backgammon_server.application.match_session import MatchSession, SessionPorts
from backgammon_server.application.match_sessions import (
    DEFAULT_IDLE_TIMEOUT,
    MatchSessions,
)
from backgammon_server.application.metrics import NO_METRICS, Metrics
from backgammon_server.application.ports import (
    BotTokenRepository,
    DiceSource,
    MatchRepository,
    SessionRepository,
    UnitOfWork,
    UnitOfWorkFactory,
    UserRepository,
)
from backgammon_server.application.seats import PendingDecision

WAIT: Final = 30.0
"""Seconds a test waits for something that must happen: far more than it ever takes."""

POLL: Final = 0.001
"""Seconds between two looks at a condition."""


async def eventually(condition: Callable[[], bool]) -> None:
    """Wait until ``condition`` holds, looking every millisecond.

    The conditions are on the sessions' own state, which no event signals, so this
    polls.

    :param condition: What must come true.
    :raises AssertionError: If it does not hold within :data:`WAIT` seconds.
    """
    try:
        async with asyncio.timeout(WAIT):
            while not condition():  # noqa: ASYNC110 - nothing signals these states
                await asyncio.sleep(POLL)
    except TimeoutError:
        msg = f"the condition did not hold within {WAIT} s"
        raise AssertionError(msg) from None


def assert_no_tasks_left() -> None:
    """Check that the test's own task is the only one left on the event loop."""
    assert asyncio.all_tasks() == {asyncio.current_task()}


# --------------------------------------------------------------------- notifiers


class DeliveryBugError(Exception):
    """What a failing notifier raises, as a broken delivery layer would."""


class RecordingNotifier:
    """A decision notifier that writes down every decision it is handed, in order.

    Set :attr:`failing` to make it raise after writing a decision down.
    """

    def __init__(self) -> None:
        self.notified: list[PendingDecision] = []
        self.failing = False

    async def notify(self, decision: PendingDecision) -> None:
        """Write the decision down; raise if told to fail."""
        self.notified.append(decision)
        if self.failing:
            msg = f"cannot deliver turn {decision.turn_id}"
            raise DeliveryBugError(msg)

    def to(self, user_id: UserId) -> list[PendingDecision]:
        """Return the decisions handed to ``user_id``, in order."""
        return [decision for decision in self.notified if decision.user_id == user_id]


# --------------------------------------------------------------------- agents


class AgentBugError(Exception):
    """What a failing agent raises, as a buggy agent would."""


class InstantAgent(Agent):
    """Decides at once, in-process, with a policy: the pool's answers without the pool.

    :param policy: The policy that decides.
    """

    def __init__(self, policy: Policy) -> None:
        self.policy = policy
        self.requests: list[DecisionRequest] = []

    @override
    async def decide(self, request: DecisionRequest) -> Decision:
        """Return the policy's decision, and write the request down."""
        self.requests.append(request)
        return policy_decision(self.policy, request)


class SayingAgent(Agent):
    """Decides as :class:`InstantAgent` does, and says a line with each play (BG-66).

    :param policy: The policy that decides.
    :param kind: What its lines are.
    """

    def __init__(self, policy: Policy, kind: CommentKind = "comment") -> None:
        self.policy = policy
        self.kind: CommentKind = kind

    @override
    async def decide(self, request: DecisionRequest) -> Decision:
        """Return the policy's decision; a play comes with a line naming it."""
        decision = policy_decision(self.policy, request)
        if decision.play_id is None:
            return decision
        text = f"I choose play {decision.play_id} of {len(request.plays)}."
        return replace(decision, comment=Comment(kind=self.kind, text=text))


class GatedAgent(Agent):
    """Thinks until the test answers for it: each request waits for :meth:`answer`."""

    def __init__(self) -> None:
        self.requests: list[DecisionRequest] = []
        self._answer: asyncio.Future[Decision] | None = None

    @property
    def waiting(self) -> DecisionRequest | None:
        """The request the agent is thinking about now, if any."""
        if self._answer is None or self._answer.done():
            return None
        return self.requests[-1]

    @override
    async def decide(self, request: DecisionRequest) -> Decision:
        """Wait for the test's answer to ``request``."""
        self.requests.append(request)
        self._answer = asyncio.get_running_loop().create_future()
        return await self._answer

    def answer(self, decision: Decision) -> None:
        """Let the agent answer its pending request with ``decision``."""
        assert self._answer is not None, "the agent has not been asked anything"
        self._answer.set_result(decision)


class FailingAgent(Agent):
    """Raises whenever it is asked, as a buggy agent would."""

    def __init__(self) -> None:
        self.requests: list[DecisionRequest] = []

    @override
    async def decide(self, request: DecisionRequest) -> Decision:
        """Write the request down, then fail."""
        self.requests.append(request)
        raise AgentBugError(request.kind.value)


class WrongAgent(Agent):
    """Answers what its requests do not allow: it accepts an offer nobody made."""

    @override
    async def decide(self, request: DecisionRequest) -> Decision:
        """Accept a resignation."""
        return Decision(action=Action.ACCEPT)


# --------------------------------------------------------------------- stores


class OverlapMeter:
    """Wraps a unit-of-work factory: yields inside each unit of work, counts overlaps.

    Every unit of work it opens yields to the event loop as it starts and before it
    commits, as a database's would, so concurrent commands get every chance to overlap.
    :attr:`most` is the largest number open at once. After :meth:`hold`, commits wait
    until :meth:`release`; :attr:`held` counts those waiting.
    """

    def __init__(self) -> None:
        self.open = 0
        self.most = 0
        self.held = 0
        self._inner: UnitOfWorkFactory | None = None
        self._gate: asyncio.Event | None = None

    def wrap(self, inner: UnitOfWorkFactory) -> UnitOfWorkFactory:
        """Wrap ``inner``: the harness calls this with the database's factory."""
        self._inner = inner
        return self.open_unit

    def open_unit(self) -> UnitOfWork:
        """Open a unit of work that is counted, yields, and may wait at the gate."""
        assert self._inner is not None, "wrap a factory first"
        return _MeteredUnitOfWork(self._inner(), self)

    def hold(self) -> None:
        """Make the next commits wait until :meth:`release`."""
        self._gate = asyncio.Event()

    def release(self) -> None:
        """Let the waiting commits, and every later one, go on."""
        assert self._gate is not None, "nothing is held"
        self._gate.set()
        self._gate = None

    async def entering(self) -> None:
        """Count a unit of work that opens, then yield."""
        self.open += 1
        self.most = max(self.most, self.open)
        await asyncio.sleep(0)

    def leaving(self) -> None:
        """Count a unit of work that closes."""
        self.open -= 1

    async def committing(self) -> None:
        """Yield, then wait at the gate if it is held."""
        await asyncio.sleep(0)
        gate = self._gate
        if gate is not None:
            self.held += 1
            try:
                await gate.wait()
            finally:
                self.held -= 1


class _MeteredUnitOfWork:
    """A unit of work that tells its meter when it opens, commits and closes."""

    def __init__(self, inner: UnitOfWork, meter: OverlapMeter) -> None:
        self._inner = inner
        self._meter = meter

    @property
    def matches(self) -> MatchRepository:
        return self._inner.matches

    @property
    def users(self) -> UserRepository:
        return self._inner.users

    @property
    def sessions(self) -> SessionRepository:
        return self._inner.sessions

    @property
    def bot_tokens(self) -> BotTokenRepository:
        return self._inner.bot_tokens

    async def commit(self) -> None:
        await self._meter.committing()
        await self._inner.commit()

    async def rollback(self) -> None:
        await self._inner.rollback()

    async def __aenter__(self) -> Self:
        await self._inner.__aenter__()
        await self._meter.entering()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self._meter.leaving()
        await self._inner.__aexit__(exc_type, exc, traceback)


# --------------------------------------------------------------------- the rig


class SessionRig:
    """The harness's use cases, and match sessions over the same database.

    :param dice: The dice source; scripted dice without a roll by default.
    :param agents: The agents of bot users; none by default, so every seat is a client.
    :param idle_timeout: How long a session waits for work before it retires.
    :param wrap: Wraps the unit-of-work factory of the use cases and the sessions.
    :param metrics: What the use cases and the sessions record to; nothing by default.
    """

    def __init__(
        self,
        *,
        dice: DiceSource | None = None,
        agents: Mapping[UserId, Agent] | None = None,
        idle_timeout: float = DEFAULT_IDLE_TIMEOUT,
        wrap: Wrap | None = None,
        metrics: Metrics = NO_METRICS,
    ) -> None:
        self.metrics = metrics
        self.harness = Harness(dice=dice, wrap=wrap, metrics=metrics)
        self.notifier = RecordingNotifier()
        self.agents: Mapping[UserId, Agent] = dict(agents or {})
        self.idle_timeout = idle_timeout
        self.sessions = self.new_sessions()
        self._commands = 0

    def new_sessions(self) -> MatchSessions:
        """Return a new registry of sessions over the rig's database."""
        return MatchSessions(
            ports=self.ports, agents=self.agents, idle_timeout=self.idle_timeout
        )

    @property
    def ports(self) -> SessionPorts:
        """The harness's use case and ports, as the sessions use them."""
        return SessionPorts(
            handle_turn_command=self.harness.handle_turn_command,
            unit_of_work=self.harness.unit_of_work,
            notifier=self.notifier,
            ids=self.harness.ids,
            metrics=self.metrics,
        )

    async def restart(self) -> None:
        """Close the sessions and open a new registry: the server restarts."""
        await self.sessions.close()
        self.sessions = self.new_sessions()

    async def session(self, match_id: MatchId) -> MatchSession:
        """Return the match's live session, built if needed."""
        return await self.sessions.session(match_id)

    def command(
        self,
        match_id: MatchId,
        action: TurnAction,
        *,
        turn_id: int,
        cmd_id: str | None = None,
    ) -> TurnCommand:
        """Return a turn command, with a new command id unless one is given."""
        if cmd_id is None:
            self._commands += 1
            cmd_id = f"c-{self._commands}"
        return TurnCommand(
            match_id=match_id,
            cmd_id=CmdId(cmd_id),
            turn_id=TurnId(turn_id),
            action=action,
        )

    async def submit(
        self,
        who: Principal,
        match_id: MatchId,
        action: TurnAction,
        *,
        turn_id: int,
        cmd_id: str | None = None,
    ) -> TurnOutcome:
        """Send a turn command through the sessions."""
        command = self.command(match_id, action, turn_id=turn_id, cmd_id=cmd_id)
        return await self.sessions.submit(who, command)


# --------------------------------------------------------------------- scripted seats


@dataclass(slots=True)
class ScriptedPerson:
    """What a scripted person answers to each decision it owes.

    It rolls, plays the first legal play, takes doubles, accepts resignations and says
    it is ready for the next game. When told to, it doubles at its first chance and
    offers to resign a single game once, at the start of a later turn.

    :param doubles: Whether it doubles once, at its first chance.
    :param resigns: Whether it offers to resign a single game once.
    """

    doubles: bool = False
    resigns: bool = False
    doubled: bool = field(default=False, init=False)
    resigned: bool = field(default=False, init=False)

    def answer(self, decision: PendingDecision) -> TurnAction:
        """Return what the person sends for ``decision``."""
        match decision.state.phase:
            case Phase.TURN_START:
                return self._start_turn(decision)
            case Phase.AWAITING_PLAY:
                return ChoosePlay(play_id=PlayId(0))
            case Phase.CUBE_OFFERED:
                return AnswerDouble(take=True)
            case Phase.RESIGN_OFFERED:
                return AnswerResignation(accept=True)
            case _:
                return StartNextGame()

    def _start_turn(self, decision: PendingDecision) -> TurnAction:
        """Double, offer to resign, or roll, at the start of a turn."""
        request = pending_decision(decision.state)
        may_double = request is not None and Action.DOUBLE in request.options
        if self.doubles and not self.doubled and may_double:
            self.doubled = True
            return Double()
        if self.resigns and not self.resigned and (self.doubled or not self.doubles):
            self.resigned = True
            return Resign(level=WinLevel.SINGLE)
        return RollDice()


async def play_client_seat(
    sessions: MatchSessions,
    session: MatchSession,
    who: Principal,
    answer: Callable[[PendingDecision], TurnAction],
    *,
    most: int = 2_000,
) -> int:
    """Play a client seat to the end of the match, answering each decision it owes.

    It acts only on the decisions the session holds for ``who``, as a client that
    learns them from the notices would.

    :param sessions: The registry the commands go through.
    :param session: The match's session, whose pending decisions it reads.
    :param who: The seat's holder.
    :param answer: What the holder sends for a decision.
    :param most: How many commands a match may take before the test gives up.
    :return: How many commands it sent.
    """
    sent = 0

    def owed() -> list[PendingDecision]:
        return [d for d in session.pending if d.user_id == who.user_id]

    while True:
        await eventually(
            lambda: session.state.phase is Phase.MATCH_OVER or bool(owed())
        )
        if session.state.phase is Phase.MATCH_OVER:
            return sent
        decision = owed()[0]
        sent += 1
        assert sent <= most, "the match did not end"
        command = TurnCommand(
            match_id=decision.match_id,
            cmd_id=CmdId(f"{who.user_id}-{sent}"),
            turn_id=decision.turn_id,
            action=answer(decision),
        )
        await sessions.submit(who, command)
