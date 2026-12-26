"""The server's sockets: a reader, a sender, and the bounded queue between (BG-24).

:class:`SocketConnection` is what every socket of the server shares, whatever it
carries: it runs two tasks, and the queue between them.

- The **reader** takes the client's frames one at a time, up to
  :data:`MAX_FRAME_SIZE`, and hands each to the connection; a connection that sends a
  command through a match's session reads the next frame only once it has queued the
  command's answer.
- The **sender** drains the queue in order: ready messages as they are, and the
  connection's own items, which it turns into messages when it reaches them.

Listeners put deliveries on the queue and never wait. The queue is bounded: a client
too slow to keep up is closed with :attr:`CloseCode.TRY_AGAIN_LATER` (spec BG-24,
Q012). The connection ends when the client leaves, when the server stops, or on a
refusal that closes the socket, with one of the codes of :class:`CloseCode`.

Two connections extend it:

- :class:`Connection`, one participant's socket to its match (BG-24). ``hello`` joins
  the match's channel (the first time) and queues a catch-up from the client's
  ``last_seq``, the presence of the seats and the decisions the client owes; a game
  command goes through the match's session
  (:class:`~backgammon_server.application.MatchSessions`); its sender turns the
  catch-ups, the batches of events the match publishes and its pending decisions into
  messages through the connection's :class:`~backgammon_server.api.feed.MatchFeed`. It
  also serves a **watcher** of an exhibition (BG-67, ADR-017): a connection without a
  seat, whose ``hello`` is answered with a ``welcome`` before the same catch-up and
  presence, which owes no decision and builds no session, and whose commands are all
  refused with ``FORBIDDEN``, never applied;
- :class:`~backgammon_server.api.bot_connection.BotConnection`, an outside bot's socket
  to all its matches (BG-50).
"""

import asyncio
import contextlib
import logging
from abc import ABC, abstractmethod
from collections.abc import Coroutine, Mapping, Sequence
from dataclasses import dataclass
from enum import IntEnum
from types import MappingProxyType
from typing import Final, Protocol

from starlette.websockets import WebSocketDisconnect, WebSocketDisconnected

from backgammon_protocol import (
    PROTOCOL_VERSION,
    CommandMessage,
    HelloMessage,
    InvalidMessageError,
    PresenceMessage,
    WireModel,
    parse_client_message,
)
from backgammon_server.api.commands import (
    ack_message,
    error_message,
    hello_first_message,
    invalid_frame_message,
    turn_command,
    unsupported_version_message,
    watcher_command_message,
    welcome_message,
)
from backgammon_server.api.errors import refusal_for
from backgammon_server.api.feed import MatchFeed
from backgammon_server.application import (
    CatchUp,
    MatchId,
    MatchSessionClosedError,
    MatchSessions,
    Participation,
    PendingDecision,
    Principal,
    RecordedEvent,
    UserId,
)
from backgammon_server.application.logs import bind, event
from backgammon_server.application.metrics import NO_METRICS, Metrics, SocketKind

__all__ = [
    "ABNORMAL_CLOSE",
    "MAX_FRAME_SIZE",
    "SEND_QUEUE_LIMIT",
    "ChannelHub",
    "CloseCode",
    "Connection",
    "ConnectionPorts",
    "FrameSocket",
    "SocketConnection",
]

_LOGGER: Final = logging.getLogger(__name__)

MAX_FRAME_SIZE: Final = 4096
"""The longest frame a client may send, in characters, or bytes for a binary frame; its
longest message is under 200."""

ABNORMAL_CLOSE: Final = 1006
"""The code a ``socket.closed`` line carries when the task ended before any close was
recorded: the connection was cancelled (WebSocket's reserved "closed abnormally")."""

SEND_QUEUE_LIMIT: Final = 64
"""How many items a connection's queue holds before the connection is closed as too
slow: ready messages, batches of events, decisions and catch-ups."""


class CloseCode(IntEnum):
    """How the server closes a socket, and why (spec BG-24, M001; BG-50, M002).

    The application's refusals are 4000 plus the status REST gives the same refusal, and
    4426 (426 Upgrade Required) for an unsupported protocol version; the conditions of
    the transport have the codes registered for them. A page whose origin is not allowed
    never gets a match's socket: its handshake fails with HTTP 403.
    """

    MESSAGE_TOO_BIG = 1009
    """A frame was longer than :data:`MAX_FRAME_SIZE`."""

    INTERNAL_ERROR = 1011
    """The server failed; the client reconnects with a backoff."""

    SERVICE_RESTART = 1012
    """The server is stopping; the client reconnects with a backoff, and sends its
    unanswered commands again."""

    TRY_AGAIN_LATER = 1013
    """The connection fell too far behind; the client reconnects and catches up."""

    NOT_AUTHENTICATED = 4401
    """No session cookie, or an unknown or expired session; on the bot socket, no valid
    bot token."""

    FORBIDDEN = 4403
    """The principal holds no seat in the match."""

    NOT_FOUND = 4404
    """No match has this id."""

    UNSUPPORTED_PROTOCOL_VERSION = 4426
    """``hello`` named a protocol version the server does not speak."""

    LIMIT_REACHED = 4429
    """The bot socket's handshake passed its token's rate (BG-50): reconnect later."""

    @property
    def reason(self) -> str:
        """The close frame's reason: a fixed text, well under the 123 bytes allowed."""
        return _REASONS[self]


_REASONS: Final[Mapping[CloseCode, str]] = MappingProxyType(
    {
        CloseCode.MESSAGE_TOO_BIG: "the frame is too big",
        CloseCode.INTERNAL_ERROR: "the server failed: reconnect",
        CloseCode.SERVICE_RESTART: "the server is restarting: reconnect",
        CloseCode.TRY_AGAIN_LATER: "too far behind: reconnect and catch up",
        CloseCode.NOT_AUTHENTICATED: "no valid session: start one, then reconnect",
        CloseCode.FORBIDDEN: "you hold no seat in this match",
        CloseCode.NOT_FOUND: "no such match",
        CloseCode.UNSUPPORTED_PROTOCOL_VERSION: "unsupported protocol version",
        CloseCode.LIMIT_REACHED: "too many calls with this token: reconnect later",
    }
)


class FrameSocket(Protocol):
    """What a connection needs of its socket; Starlette's ``WebSocket`` has it."""

    async def receive(self) -> Mapping[str, object]:
        """Return the next ASGI message: a frame, or the client's disconnection."""

    async def send_text(self, data: str) -> None:
        """Send one text frame."""

    async def close(self, code: int = 1000, reason: str | None = None) -> None:
        """Close the socket with a code and a reason."""


class ChannelHub(Protocol):
    """What a connection needs of the channels of the matches."""

    def join(self, connection: "Connection") -> PresenceMessage:
        """Let the connection receive its match's events, decisions and presence.

        :return: The presence of the match's seats now, the connection counted.
        """

    def leave(self, connection: "Connection") -> None:
        """Stop delivering to the connection; it may never have joined."""


@dataclass(frozen=True, slots=True)
class _Ready:
    """A message to send as it is: an answer, or the presence."""

    message: WireModel


@dataclass(frozen=True, slots=True)
class _Close:
    """Close the socket once everything queued before has been sent."""

    code: CloseCode


class SocketConnection[Item](ABC):
    """A socket served by a reader and a sender, with a bounded queue between.

    A subclass reads frames (:meth:`_handle`), turns its own queue items into messages
    (:meth:`_render`), forgets itself where it was registered (:meth:`_leave`) and
    names itself in logs (:meth:`_label`); it may run watchers beside the two tasks
    (:meth:`_watchers`).

    :param socket: The accepted socket.
    :param queue_limit: How many items the queue holds.
    :param metrics: Counts the socket open, and closed with its code (BG-74).
    """

    __slots__ = (
        "_abort_code",
        "_aborted",
        "_closed_with",
        "_closing",
        "_metrics",
        "_outbox",
        "_socket",
    )

    def __init__(
        self,
        socket: FrameSocket,
        *,
        queue_limit: int,
        metrics: Metrics = NO_METRICS,
    ) -> None:
        """Keep the socket; nothing runs until :meth:`serve`."""
        self._socket = socket
        self._metrics = metrics
        self._outbox: asyncio.Queue[Item | _Ready | _Close] = asyncio.Queue(
            maxsize=queue_limit
        )
        self._aborted = asyncio.Event()
        self._abort_code: CloseCode | None = None
        self._closed_with: tuple[int, str] | None = None
        self._closing = False

    def abort(self, code: CloseCode) -> None:
        """Stop the connection at once, and close its socket with ``code``.

        Nothing more is sent. Aborting again changes nothing: the first code stands.

        :param code: Why.
        """
        if self._abort_code is None:
            self._abort_code = code
        self._aborted.set()

    async def serve(self) -> None:
        """Serve the socket until the client leaves or the connection must end.

        It ends when the client disconnects, when the connection aborts (the server
        stops, the queue overflows, a frame is too big), when the sender has closed the
        socket after a queued close, or when one of its tasks fails, which is logged
        and closes the socket with :attr:`CloseCode.INTERNAL_ERROR`.

        Two lines frame it: ``socket.connected`` as it starts, and ``socket.closed`` as
        it ends, with the close code and who ended it, even when the server cancels the
        task (BG-73).
        """
        label = self._label()
        _LOGGER.info(
            "%s connected",
            label,
            extra=event("socket.connected", kind=self._kind(), user_id=self._user()),
        )
        self._metrics.socket_opened(self._kind())
        try:
            await self._run(label)
        finally:
            code, reason = self._closed_with or (ABNORMAL_CLOSE, "cancelled")
            self._metrics.socket_closed(self._kind(), code)
            _LOGGER.info(
                "%s closed with %d (%s)",
                label,
                code,
                reason,
                extra=event(
                    "socket.closed",
                    kind=self._kind(),
                    user_id=self._user(),
                    code=code,
                    reason=reason,
                ),
            )

    async def _run(self, label: str) -> None:
        """Run the reader, the sender and the watchers until one of them ends."""
        reader = asyncio.create_task(self._read(), name=f"reader of {label}")
        sender = asyncio.create_task(self._send(), name=f"sender of {label}")
        watchers = tuple(
            asyncio.create_task(watcher, name=f"watcher of {label}")
            for watcher in self._watchers()
        )
        aborted = asyncio.create_task(self._aborted.wait())
        tasks = (reader, sender, *watchers, aborted)
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            # Synchronous, so that the connection is forgotten even when the server
            # cancels this task: it awaits nothing.
            finished = [task for task in (reader, sender, *watchers) if task.done()]
            for task in tasks:
                task.cancel()
            self._leave()
        # asyncio.wait, not gather: a cancellation of this task stays its own.
        await asyncio.wait(tasks)
        failure = _failure(finished)
        if failure is not None:
            _LOGGER.error(
                "%s failed",
                label,
                exc_info=failure,
                extra=event("socket.failed", kind=self._kind(), user_id=self._user()),
            )
            self._record_close(CloseCode.INTERNAL_ERROR, "failed")
            await self._close(CloseCode.INTERNAL_ERROR)
        elif self._abort_code is not None:
            self._record_close(self._abort_code, "server_closed")
            await self._close(self._abort_code)

    # --------------------------------------------------------------------- hooks

    @abstractmethod
    async def _handle(self, frame: str | bytes) -> bool:
        """Answer one frame; tell whether to read the next."""

    @abstractmethod
    async def _render(self, item: Item) -> Sequence[WireModel]:
        """Return the messages one of the connection's own queue items stands for."""

    @abstractmethod
    def _leave(self) -> None:
        """Be forgotten where the connection was registered; never awaits."""

    @abstractmethod
    def _label(self) -> str:
        """Name the connection in logs and in its tasks' names."""

    @abstractmethod
    def _kind(self) -> SocketKind:
        """Say what the socket is: ``player``, ``watcher`` or ``bot``."""

    @abstractmethod
    def _user(self) -> str:
        """Return the user the socket serves, for the ``socket.*`` events."""

    def _watchers(self) -> tuple[Coroutine[object, object, None], ...]:
        """Return the coroutines to run beside the reader and the sender; none here."""
        return ()

    def _reason(self, code: CloseCode) -> str:
        """Return the reason the socket closes with for ``code``."""
        return code.reason

    # --------------------------------------------------------------------- helpers

    def _say(self, message: WireModel) -> None:
        """Queue a message to send as it is."""
        self._put(_Ready(message))

    def _close_after_queued(self, code: CloseCode) -> None:
        """Close the socket with ``code`` once what is queued has been sent.

        The frames that still arrive meanwhile are ignored.
        """
        self._put(_Close(code))
        self._closing = True

    def _record_close(self, code: int, reason: str) -> None:
        """Remember how the socket closed and who closed it; the first answer stands."""
        if self._closed_with is None:
            self._closed_with = (code, reason)

    def _put(self, item: Item | _Ready | _Close) -> None:
        """Queue an item, or close the connection if its queue is full."""
        if self._aborted.is_set():
            return
        try:
            self._outbox.put_nowait(item)
        except asyncio.QueueFull:
            _LOGGER.warning(
                "%s fell %d items behind; it is closed, and catches up when it "
                "reconnects",
                self._label(),
                self._outbox.maxsize,
                extra=event(
                    "socket.slow",
                    kind=self._kind(),
                    user_id=self._user(),
                    limit=self._outbox.maxsize,
                ),
            )
            self.abort(CloseCode.TRY_AGAIN_LATER)

    async def _read(self) -> None:
        """Take the client's frames one at a time, until it leaves or must stop.

        Once a close is queued, the frames that still arrive are ignored: the sender
        closes the socket when it has sent what came before.
        """
        while True:
            message = await self._socket.receive()
            if message["type"] == "websocket.disconnect":
                code = message.get("code")
                client_code = code if isinstance(code, int) else 1005
                self._record_close(client_code, "client_left")
                return
            if self._closing:
                continue
            frame = _frame(message)
            if len(frame) > MAX_FRAME_SIZE:
                self.abort(CloseCode.MESSAGE_TOO_BIG)
                return
            if not await self._handle(frame):
                return

    async def _send(self) -> None:
        """Send what the queue holds, in order, until a close request."""
        while True:
            item = await self._outbox.get()
            if isinstance(item, _Close):
                self._record_close(item.code, "server_closed")
                await self._socket.close(item.code, self._reason(item.code))
                return
            messages: Sequence[WireModel]
            if isinstance(item, _Ready):
                messages = (item.message,)
            else:
                messages = await self._render(item)
            for message in messages:
                await self._socket.send_text(message.model_dump_json())

    async def _close(self, code: CloseCode) -> None:
        """Close the socket with ``code``; a client that has gone needs nothing."""
        with contextlib.suppress(WebSocketDisconnect, WebSocketDisconnected):
            await self._socket.close(code, self._reason(code))


# --------------------------------------------------------------------- the match's


@dataclass(frozen=True, slots=True)
class _CatchUp:
    """A catch-up from the client's last ``seq``."""

    after: int


@dataclass(frozen=True, slots=True)
class _Published:
    """The events a command of the match committed."""

    events: tuple[RecordedEvent, ...]


@dataclass(frozen=True, slots=True)
class _Decision:
    """A decision the connection's principal owes its match."""

    decision: PendingDecision


@dataclass(frozen=True, slots=True, kw_only=True)
class ConnectionPorts:
    """What every connection of a match uses.

    :param hub: The channels of the matches, which a connection joins at ``hello``.
    :param sessions: The match sessions every command goes through.
    :param catch_up: Reads what a client missed.
    :param queue_limit: How many items a connection's queue holds.
    :param metrics: Counts the sockets and the commands they refuse (BG-74).
    """

    hub: ChannelHub
    sessions: MatchSessions
    catch_up: CatchUp
    queue_limit: int = SEND_QUEUE_LIMIT
    metrics: Metrics = NO_METRICS


class Connection(SocketConnection[_CatchUp | _Published | _Decision]):
    """One participant's socket to its match, served by a reader and a sender.

    :param socket: The accepted socket.
    :param principal: Who the socket serves.
    :param participation: Its place in the match: the match, its sides, the players.
    :param ports: The hub, the sessions and the catch-up it uses.
    """

    __slots__ = ("_feed", "_joined", "_ports", "_principal", "participation")

    def __init__(
        self,
        socket: FrameSocket,
        *,
        principal: Principal,
        participation: Participation,
        ports: ConnectionPorts,
    ) -> None:
        """Keep the collaborators; nothing runs until :meth:`serve`."""
        super().__init__(socket, queue_limit=ports.queue_limit, metrics=ports.metrics)
        self._principal = principal
        self.participation = participation
        self._ports = ports
        self._feed = MatchFeed(
            catch_up=ports.catch_up,
            principal=principal,
            match_id=participation.match_id,
        )
        self._joined = False

    @property
    def match_id(self) -> MatchId:
        """The connection's match."""
        return self.participation.match_id

    @property
    def watching(self) -> bool:
        """Whether the connection only watches: it holds no seat in the match."""
        return self.participation.is_watcher

    @property
    def user_id(self) -> UserId:
        """The user the connection serves."""
        return self._principal.user_id

    def deliver_events(self, events: tuple[RecordedEvent, ...]) -> None:
        """Queue a batch of events the match committed; never waits.

        :param events: The batch, in order.
        """
        self._put(_Published(events))

    def deliver_decision(self, decision: PendingDecision) -> None:
        """Queue a decision the connection's principal owes; never waits.

        :param decision: The decision.
        """
        self._put(_Decision(decision))

    def deliver_presence(self, presence: PresenceMessage) -> None:
        """Queue the presence of the match's seats, which has just changed.

        :param presence: The presence now.
        """
        self._say(presence)

    # --------------------------------------------------------------------- reader

    async def _handle(self, frame: str | bytes) -> bool:
        """Answer one frame; tell whether to read the next."""
        try:
            message = parse_client_message(frame)
        except InvalidMessageError as error:
            self._say(invalid_frame_message(error))
            return True
        if isinstance(message, HelloMessage):
            return await self._hello(message)
        return await self._command(message)

    async def _hello(self, hello: HelloMessage) -> bool:
        """Catch the client up, then tell it the presence and what it owes."""
        if hello.protocol_version != PROTOCOL_VERSION:
            self._say(unsupported_version_message(hello.protocol_version))
            self._close_after_queued(CloseCode.UNSUPPORTED_PROTOCOL_VERSION)
            return True
        presence = self._ports.hub.join(self)
        self._joined = True
        if self.watching:
            self._say(welcome_message(self.participation))
        self._put(_CatchUp(hello.last_seq))
        self._say(presence)
        if self.watching:
            return True  # a watcher owes no decision, and builds no session
        try:
            decisions = await self._ports.sessions.pending_decisions(
                self._principal, self.match_id
            )
        except MatchSessionClosedError:
            self.abort(CloseCode.SERVICE_RESTART)
            return False
        for decision in decisions:
            self._put(_Decision(decision))
        return True

    async def _command(self, command: CommandMessage) -> bool:
        """Send a game command through the match's session, and queue its answer."""
        if not self._joined:
            self._say(hello_first_message(command.cmd_id))
            return True
        if self.watching:
            self._say(watcher_command_message(command.cmd_id))
            return True
        with bind(command_id=str(command.cmd_id)):
            return await self._submit(command)

    async def _submit(self, command: CommandMessage) -> bool:
        """Send the command through the session, inside the command's correlation."""
        try:
            outcome = await self._ports.sessions.submit(
                self._principal, turn_command(self.match_id, command)
            )
        except MatchSessionClosedError:
            self.abort(CloseCode.SERVICE_RESTART)
            return False
        except Exception as error:  # every refusal goes back to the command's sender
            refusal = refusal_for(error)
            self._ports.metrics.command_refused(refusal.error.code)
            if refusal.is_failure:
                _LOGGER.error(
                    "match %s: a command of %s failed",
                    self.match_id,
                    self.user_id,
                    exc_info=error,
                    extra=event("command.failed", user_id=self.user_id),
                )
            else:
                _LOGGER.info(
                    "match %s: a command of %s was refused: %s",
                    self.match_id,
                    self.user_id,
                    refusal.error.code,
                    extra=event(
                        "command.refused",
                        user_id=self.user_id,
                        error_code=refusal.error.code,
                    ),
                )
            self._say(error_message(command.cmd_id, refusal))
            return True
        self._say(ack_message(command.cmd_id, outcome))
        return True

    # --------------------------------------------------------------------- sender

    async def _render(self, item: _CatchUp | _Published | _Decision) -> list[WireModel]:
        """Return the messages an item of the queue stands for now."""
        messages: list[WireModel] = []
        match item:
            case _CatchUp(after=after):
                messages += await self._feed.catch_up(after)
            case _Published(events=events):
                messages += await self._feed.events(events)
            case _:
                messages += await self._feed.decision(item.decision)
        return messages

    # --------------------------------------------------------------------- hooks

    def _leave(self) -> None:
        """Let the hub forget the connection."""
        self._ports.hub.leave(self)

    def _label(self) -> str:
        """Name the connection: its match and its user."""
        return f"match {self.match_id}: the connection of {self.user_id}"

    def _kind(self) -> SocketKind:
        """Say whether the socket plays or only watches."""
        return "watcher" if self.watching else "player"

    def _user(self) -> str:
        """Return the user the socket serves."""
        return self.user_id


def _frame(message: Mapping[str, object]) -> str | bytes:
    """Return a received frame's payload: its text, or its bytes."""
    text = message.get("text")
    if isinstance(text, str):
        return text
    data = message.get("bytes")
    return data if isinstance(data, bytes) else b""


def _failure(finished: list[asyncio.Task[None]]) -> BaseException | None:
    """Return what made a task of the connection fail, if one did.

    :param finished: The reader, the sender and the watchers, if they ended by
        themselves.
    :return: The first one's exception; a client that left while the sender wrote to
        it is no failure.
    """
    for task in finished:
        error = task.exception()
        if error is not None and not isinstance(error, WebSocketDisconnect):
            return error
    return None
