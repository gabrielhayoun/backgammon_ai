"""Helpers for the match channel's tests: the wired app, its sockets, long matches.

The tests import this module as ``server_sockets``. A :class:`SocketRig` wires the
server as the composition root does, over BG-21's :class:`~server_harness.Harness`: the
real use cases, match sessions and in-process buses over an in-memory database, with a
manual clock, counted ids, scripted or seeded dice and in-process agents, and the app
with its match channels. A :class:`Peer` is a test's end of one socket: it sends
messages and reads every frame through the protocol's parser, with a bounded wait, so
that a frame that must come never hangs a failing test.

Tests open the app's ``TestClient`` in a ``with`` block, so that the app, its sessions
and every socket share one event loop, and run their async set-up in it through
``client.portal.call``.
"""

import itertools
from collections.abc import (
    AsyncIterator,
    Awaitable,
    Callable,
    Iterable,
    Iterator,
    Mapping,
)
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, field
from typing import Final
from uuid import UUID

import anyio
from fastapi import FastAPI
from fastapi.testclient import TestClient
from server_api import PLAIN_BASE_URL, store_session
from server_builders import ALICE, BOB, FIVE_POINTS, NOW, RANDOM, principal
from server_harness import Harness
from starlette.testclient import WebSocketTestSession
from starlette.types import Message

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import Comment
from backgammon_engine import (
    CreateMatch,
    MatchDecider,
    MatchSettings,
    MatchState,
    Phase,
    PlayId,
    SeatId,
)
from backgammon_protocol import (
    PROTOCOL_VERSION,
    AckMessage,
    CommandMessage,
    DecisionRequiredMessage,
    ErrorMessage,
    EventMessage,
    HelloMessage,
    MatchView,
    OfferDoubleMessage,
    PresenceMessage,
    ReadyMessage,
    RespondDoubleMessage,
    RespondResignMessage,
    RollMessage,
    ServerMessage,
    SnapshotMessage,
    SubmitPlayMessage,
    WireModel,
    parse_server_message,
)
from backgammon_server.api.app import create_api
from backgammon_server.api.channels import MatchChannels
from backgammon_server.api.connection import SEND_QUEUE_LIMIT
from backgammon_server.api.paths import match_channel_path
from backgammon_server.api.sessions import SESSION_COOKIE_NAME, SessionCookie
from backgammon_server.application.actions import (
    ChoosePlay,
    RollDice,
    StartNextGame,
    TurnAction,
)
from backgammon_server.application.catch_up import CatchUp
from backgammon_server.application.handle_turn_command import HandleTurnCommand
from backgammon_server.application.identity import User
from backgammon_server.application.ids import MatchId, UserId
from backgammon_server.application.match_session import SessionPorts
from backgammon_server.application.match_sessions import MatchSessions
from backgammon_server.application.matches import MatchRecord, Seats
from backgammon_server.application.metrics import NO_METRICS, Metrics
from backgammon_server.application.participation import GetParticipation
from backgammon_server.application.ports import DiceSource
from backgammon_server.application.start_match import StartMatch
from backgammon_server.infrastructure.decisions import LocalDecisionBus
from backgammon_server.infrastructure.events import LocalEventBus

WAIT: Final = 10.0
"""Seconds a test waits for a frame that must come: far more than it ever takes."""

BROWSER: Final = "http://localhost:3000"
"""The origin of the frontend's development server, which the rig allows."""

_DECIDER: Final = MatchDecider()
_NUMBERS: Final = itertools.count(0x100000)
"""The numbers of new command ids: far above those tests write themselves."""

# --------------------------------------------------------------------- the rig


class SocketRig:
    """The server wired as the composition root wires it, and its app.

    :param dice: The dice source; scripted dice without a roll by default.
    :param agents: The agents of bot users; none by default, so every seat is a client.
    :param allowed_origins: The origins whose pages may open a socket.
    :param queue_limit: How many items each connection's queue holds.
    :param metrics: What the use cases, the sessions and the sockets record to;
        nothing by default.
    """

    def __init__(
        self,
        *,
        dice: DiceSource | None = None,
        agents: Mapping[UserId, Agent] | None = None,
        allowed_origins: Iterable[str] = (BROWSER,),
        queue_limit: int = SEND_QUEUE_LIMIT,
        metrics: Metrics = NO_METRICS,
    ) -> None:
        self.harness = Harness(dice=dice)
        harness = self.harness
        self.events = LocalEventBus()
        self.decisions = LocalDecisionBus()
        self.create_guest = harness.create_guest
        self.resolve_principal = harness.resolve_principal
        self.get_match_snapshot = harness.get_match_snapshot
        self.list_my_matches = harness.list_my_matches
        self.get_match_replay = harness.get_match_replay
        self.guest_creations = harness.guest_creations
        self.session_calls = harness.session_calls
        self.match_starts = harness.match_starts
        self.list_bot_catalogue = harness.list_bot_catalogue
        self.start_match = StartMatch(
            unit_of_work=harness.unit_of_work,
            publisher=self.events,
            clock=harness.clock,
            ids=harness.ids,
            catalogue=harness.catalogue,
        )
        self.handle_turn_command = HandleTurnCommand(
            unit_of_work=harness.unit_of_work,
            publisher=self.events,
            dice=harness.dice,
            clock=harness.clock,
            metrics=metrics,
        )
        self.get_participation = GetParticipation(unit_of_work=harness.unit_of_work)
        self.catch_up = CatchUp(unit_of_work=harness.unit_of_work)
        self.match_sessions = MatchSessions(
            ports=SessionPorts(
                handle_turn_command=self.handle_turn_command,
                unit_of_work=harness.unit_of_work,
                notifier=self.decisions,
                ids=harness.ids,
                metrics=metrics,
            ),
            agents=dict(agents or {}),
        )
        self.channels = MatchChannels(
            self,
            allowed_origins=allowed_origins,
            queue_limit=queue_limit,
            metrics=metrics,
        )
        self.events.add_listener(self.channels)
        self.decisions.add_listener(self.channels)
        self.app = create_api(
            self,
            session_cookie=SessionCookie(secure=False),
            random_bot_id=RANDOM.id,
            channels=self.channels,
            lifespan=self._lifespan,
            metrics=metrics,
        )

    def client(self) -> TestClient:
        """Return a test client of the app; open it in a ``with`` block."""
        return TestClient(self.app, base_url=PLAIN_BASE_URL)

    @asynccontextmanager
    async def _lifespan(self, _app: FastAPI) -> AsyncIterator[None]:
        """Close the channels, then the sessions, when the app stops."""
        try:
            yield
        finally:
            self.channels.close()
            await self.match_sessions.close()


def in_app[*Args, Result](
    client: TestClient,
    function: Callable[[*Args], Awaitable[Result]],
    *args: *Args,
) -> Result:
    """Run an async function in the app's event loop, and return what it returns.

    :param client: A test client open in a ``with`` block.
    :param function: The function, such as a use case's ``execute``.
    :param args: Its positional arguments.
    """
    portal = client.portal
    assert portal is not None, "open the test client in a with block first"
    return portal.call(function, *args)


def sign_in(client: TestClient, rig: SocketRig, *users: User) -> None:
    """Give each user a session, whose id is ``session-`` and its user id."""
    for user in users:
        in_app(client, store_session, rig.harness, user)


async def two_people(
    harness: Harness, settings: MatchSettings = FIVE_POINTS
) -> MatchId:
    """Store a match between Alice (White) and Bob (Black), before its first game.

    ``StartMatch`` seats a bot or the same person twice in M2; a match between two
    people arrives with M4, and is stored here as ``StartMatch`` stores one.
    """
    match_id = harness.ids.new_match_id()
    create = CreateMatch(
        settings=settings, white=SeatId(ALICE.id), black=SeatId(BOB.id)
    )
    (created,) = _DECIDER.decide(None, create)
    async with harness.unit_of_work() as uow:
        await uow.matches.add(
            MatchRecord(
                match_id=match_id,
                seats=Seats(white=ALICE.id, black=BOB.id),
                state=_DECIDER.evolve(None, created),
                version=1,
                created_at=NOW,
                updated_at=NOW,
            )
        )
        await uow.matches.append(
            match_id, (created,), expected_version=0, cmd_id=None, recorded_at=NOW
        )
        await uow.commit()
    return match_id


# --------------------------------------------------------------------- sockets


class SocketClosedError(Exception):
    """The server closed the socket while the test expected a message.

    :param code: The close code.
    :param reason: The close reason.
    """

    def __init__(self, code: int, reason: str) -> None:
        super().__init__(f"the socket closed with {code}: {reason}")
        self.code = code
        self.reason = reason


class Peer:
    """A test's end of one socket: it sends messages and reads parsed frames.

    :param socket: The socket ``TestClient.websocket_connect`` opened.
    """

    def __init__(self, socket: WebSocketTestSession) -> None:
        self.socket = socket

    def send(self, message: WireModel) -> None:
        """Send a message, written as the protocol writes it."""
        self.socket.send_text(message.model_dump_json())

    def send_text(self, text: str) -> None:
        """Send a text frame as it is."""
        self.socket.send_text(text)

    def send_bytes(self, data: bytes) -> None:
        """Send a binary frame."""
        self.socket.send_bytes(data)

    def receive(self) -> ServerMessage:
        """Read the next frame, which must be a valid server message.

        :raises SocketClosedError: If the server closed the socket instead.
        """
        raw = self._next()
        if raw["type"] == "websocket.close":
            raise SocketClosedError(raw.get("code", 1000), raw.get("reason") or "")
        return parse_server_message(raw["text"])

    def receive_many(self, count: int) -> list[ServerMessage]:
        """Read the next ``count`` frames."""
        return [self.receive() for _ in range(count)]

    def read_until(self, last: Callable[[ServerMessage], bool]) -> list[ServerMessage]:
        """Read frames up to the first for which ``last`` holds, that one included."""
        messages = [self.receive()]
        while not last(messages[-1]):
            messages.append(self.receive())
        return messages

    def closed(self) -> tuple[int, str]:
        """Read the close the server must send next, and return its code and reason."""
        raw = self._next()
        assert raw["type"] == "websocket.close", f"expected a close, got {raw}"
        return raw.get("code", 1000), raw.get("reason") or ""

    def until_closed(self) -> tuple[int, str]:
        """Read frames until the server closes the socket; return the close's code and
        reason. For a close that may follow messages already on their way."""
        while True:
            try:
                self.receive()
            except SocketClosedError as closed:
                return closed.code, closed.reason

    def _next(self) -> Message:
        """Return the app's next ASGI message to the socket, waiting at most WAIT s."""
        socket = self.socket

        async def within() -> Message:
            # The session's own receive() waits forever; its stream is what it reads.
            with anyio.fail_after(WAIT):
                return await socket._send_rx.receive()

        return socket.portal.call(within)


@contextmanager
def connect(
    client: TestClient,
    match_id: str,
    *,
    user: User | None = ALICE,
    origin: str | None = BROWSER,
) -> Iterator[Peer]:
    """Open a match's socket as a browser of ``user`` would, from ``origin``.

    :param client: The open test client.
    :param match_id: The match the path names.
    :param user: Whose session cookie the socket carries; ``None`` for none.
    :param origin: The page's origin; ``None`` for a client that names none.
    """
    headers: dict[str, str] = {}
    if user is not None:
        headers["cookie"] = f"{SESSION_COOKIE_NAME}=session-{user.id}"
    if origin is not None:
        headers["origin"] = origin
    with client.websocket_connect(
        match_channel_path(match_id), headers=headers
    ) as socket:
        yield Peer(socket)


def answers(cmd_id: UUID) -> Callable[[ServerMessage], bool]:
    """Return whether a message answers the command ``cmd_id``: its ack or its error."""

    def check(message: ServerMessage) -> bool:
        return (
            isinstance(message, AckMessage | ErrorMessage) and message.cmd_id == cmd_id
        )

    return check


def is_decision(message: ServerMessage) -> bool:
    """Return whether a message is a ``decision_required``."""
    return isinstance(message, DecisionRequiredMessage)


def is_presence(message: ServerMessage) -> bool:
    """Return whether a message is a ``presence``."""
    return isinstance(message, PresenceMessage)


def seqs(messages: Iterable[ServerMessage]) -> list[int]:
    """Return the ``seq`` of each ``event`` among ``messages``, in order."""
    return [message.seq for message in messages if isinstance(message, EventMessage)]


def decisions(messages: Iterable[ServerMessage]) -> list[DecisionRequiredMessage]:
    """Return the ``decision_required`` messages among ``messages``, in order."""
    return [
        message for message in messages if isinstance(message, DecisionRequiredMessage)
    ]


# --------------------------------------------------------------------- messages


def command_id(number: int | None = None) -> UUID:
    """Return a UUIDv7 command id: one fixed time, then a number, new unless given."""
    return UUID(
        f"01a2a7ec-2200-7000-8000-{next(_NUMBERS) if number is None else number:012x}"
    )


def hello(last_seq: int = 0, *, version: int = PROTOCOL_VERSION) -> HelloMessage:
    """Return ``hello``."""
    return HelloMessage(type="hello", protocol_version=version, last_seq=last_seq)


def roll(turn_id: int, cmd_id: UUID | None = None) -> RollMessage:
    """Return ``roll``, with a new command id unless given."""
    return RollMessage(type="roll", cmd_id=cmd_id or command_id(), turn_id=turn_id)


def ready(turn_id: int, cmd_id: UUID | None = None) -> ReadyMessage:
    """Return ``ready``, with a new command id unless given."""
    return ReadyMessage(type="ready", cmd_id=cmd_id or command_id(), turn_id=turn_id)


def submit_play(
    turn_id: int, play_id: int = 0, cmd_id: UUID | None = None
) -> SubmitPlayMessage:
    """Return ``submit_play``, with a new command id unless given."""
    return SubmitPlayMessage(
        type="submit_play",
        cmd_id=cmd_id or command_id(),
        turn_id=turn_id,
        play_id=play_id,
    )


# --------------------------------------------------------------------- a client


@dataclass(slots=True)
class ClientView:
    """What a client knows of its match, as BG-26's ``GameSession`` will keep it.

    It applies events strictly in ``seq`` order: an event that is not the next one is a
    broken stream, and fails the test.
    """

    seq: int = 0
    state: MatchView | None = None
    decision: DecisionRequiredMessage | None = None
    presence: PresenceMessage | None = None
    answers: dict[UUID, list[AckMessage | ErrorMessage]] = field(default_factory=dict)

    def apply(self, message: ServerMessage) -> None:
        """Take what one message says."""
        match message:
            case SnapshotMessage(snapshot=snapshot):
                self.seq, self.state = snapshot.seq, snapshot.state
            case EventMessage(seq=seq, state=state):
                assert seq == self.seq + 1, f"event {seq} came after event {self.seq}"
                self.seq, self.state = seq, state
            case DecisionRequiredMessage():
                self.decision = message
            case PresenceMessage():
                self.presence = message
            case AckMessage() | ErrorMessage() if message.cmd_id is not None:
                self.answers.setdefault(message.cmd_id, []).append(message)
            case _:
                msg = f"an error that answers no command: {message}"
                raise AssertionError(msg)

    @property
    def over(self) -> bool:
        """Whether the match is over."""
        return self.state is not None and self.state.phase == "match_over"

    def owes(self) -> DecisionRequiredMessage | None:
        """Return the decision the client owes now, if it is current."""
        decision = self.decision
        if decision is None or decision.turn_id != self.seq or self.over:
            return None
        return decision


def an_answer(
    decision: DecisionRequiredMessage, *, double: bool = False
) -> CommandMessage:
    """Return what a simple player sends for ``decision``: it rolls (or doubles, when
    told to and it may), plays its first legal play, takes, accepts and is ready."""
    turn = decision.turn_id
    match decision.kind:
        case "turn" if double and "offer_double" in decision.actions:
            return OfferDoubleMessage(
                type="offer_double", cmd_id=command_id(), turn_id=turn
            )
        case "turn":
            return roll(turn)
        case "play":
            assert decision.graph is not None
            return submit_play(turn, decision.graph.plays[0].id)
        case "double":
            return RespondDoubleMessage(
                type="respond_double",
                cmd_id=command_id(),
                turn_id=turn,
                response="take",
            )
        case "resignation":
            return RespondResignMessage(
                type="respond_resign", cmd_id=command_id(), turn_id=turn, accept=True
            )
        case _:
            return ready(turn)


def play_to_the_end(
    peer: Peer, view: ClientView, *, double_once: bool = False, most: int = 10_000
) -> list[CommandMessage]:
    """Answer every decision the socket brings, once each, until the match is over and
    every command has its answer; return the commands sent.

    :param peer: A socket that has said ``hello``.
    :param view: What the client knows so far.
    :param double_once: Whether to double at the first chance.
    :param most: How many frames a match may take before the test gives up.
    """
    sent: list[CommandMessage] = []
    answered: set[int] = set()
    for _ in range(most):
        if view.over and all(command.cmd_id in view.answers for command in sent):
            return sent
        view.apply(peer.receive())
        decision = view.owes()
        if decision is not None and decision.turn_id not in answered:
            doubled = any(isinstance(command, OfferDoubleMessage) for command in sent)
            command = an_answer(decision, double=double_once and not doubled)
            peer.send(command)
            sent.append(command)
            answered.add(decision.turn_id)
    msg = f"the match did not end within {most} frames"
    raise AssertionError(msg)


# --------------------------------------------------------------------- long matches


def first_choice(state: MatchState) -> TurnAction:
    """Return what a player who never doubles nor resigns does: start, roll, play the
    first legal play."""
    match state.phase:
        case Phase.GAME_OVER:
            return StartNextGame()
        case Phase.TURN_START:
            return RollDice()
        case _:
            return ChoosePlay(play_id=PlayId(0))


async def play_on(
    harness: Harness,
    match_id: MatchId,
    *,
    until: int,
    comment: Comment | None = None,
) -> int:
    """Play Alice's hot-seat match through the use case until its log holds ``until``
    events or more, and return its version.

    Use a money session for long logs: it never ends by itself.

    :param harness: The harness whose database holds the match.
    :param match_id: A hot-seat match of Alice's.
    :param until: How many events the log must hold.
    :param comment: What every command says with it, if anything (BG-66).
    """
    state, version = await harness.current(match_id)
    while version < until:
        assert state.phase is not Phase.MATCH_OVER, "the match ended first"
        outcome = await harness.act(
            principal(ALICE), match_id, first_choice(state), comment=comment
        )
        state, version = outcome.state, outcome.version
    return version
