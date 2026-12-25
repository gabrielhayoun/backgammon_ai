"""The bot socket transport: one WebSocket for every match of the bot (BG-51, F008).

``/ws/bot`` pushes each decision the bot owes as it arises, and takes the bot's commands
in an envelope that names the match. The bot opens it with its Bearer token, says
``hello`` with the protocol version it speaks, and the server answers with every
decision the bot owes, then each new one.

A command's ``ack`` and the decision it leads to (a roll leads to the bot's own play)
come in either order, so one task reads the socket and sorts what it reads: a decision
goes to the queue that :meth:`SocketTransport.receive` reads, an ``ack`` or an ``error``
that names a ``cmd_id`` settles the :meth:`SocketTransport.send` that waits for it. When
the socket closes, its close code becomes the error that every wait gets, as the Bot API
page of the protocol chapter lists them:

==========  ==============================================  ===========================
Close code  Meaning                                         Error
==========  ==============================================  ===========================
4401        no valid token: missing, unknown or revoked     ``TokenRejectedError``
4426        the server does not speak the version           ``UnsupportedVersionError``
4429        the handshake passed the token's rate           ``TooManyCallsError``
1009        a frame was too long: a bug                     ``ProtocolViolationError``
others      1011 failure, 1012 stopping, 1013 behind, drop  ``ConnectionLostError``
==========  ==============================================  ===========================

The token travels in the upgrade request's ``Authorization`` header and is kept in a
private slot: it is in no URL, no message and no ``repr`` (N002).
"""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import suppress
from typing import Final, Protocol

from websockets.asyncio.client import connect
from websockets.exceptions import (
    ConnectionClosed,
    InvalidStatus,
    InvalidURI,
    WebSocketException,
)

from backgammon_bot.bearer import bearer_header
from backgammon_bot.errors import (
    BotSdkError,
    CommandRefusedError,
    ConnectionLostError,
    InvalidServerUrlError,
    ProtocolViolationError,
    TokenRejectedError,
    TooManyCallsError,
    UnsupportedVersionError,
)
from backgammon_protocol import (
    BotAckMessage,
    BotCommandMessage,
    BotDecision,
    BotErrorMessage,
    BotHelloMessage,
    CommandId,
    CommandMessage,
    InvalidMessageError,
    parse_bot_server_message,
)

__all__ = ["ACK_TIMEOUT", "PROTOCOL_VERSION", "SocketTransport"]

PROTOCOL_VERSION: Final = 2
"""The protocol version the SDK speaks, pinned: ``hello`` names it, and a server that
speaks another closes the socket with 4426. A test fails when the protocol's own version
moves, so that a bump is a decision about the SDK, not an accident (BG-51, Q008)."""

ACK_TIMEOUT: Final = 30.0
"""Seconds a command waits for its answer before the connection is called lost.
A resend of the same ``cmd_id`` is safe on any socket."""

_OPEN_TIMEOUT: Final = 10.0
_CLOSE_UNSUPPORTED_DATA: Final = 1002

_ABNORMAL: Final = 1006
"""The code of a connection that ended without a close frame."""


class _Ended:
    """The mark that the socket is over, after the last decision it brought."""


_ENDED: Final = _Ended()


class Connection(Protocol):
    """The part of a WebSocket connection the transport uses.

    ``websockets``' client connection is one; a test's fake may be another.
    """

    @property
    def close_code(self) -> int | None:
        """The code of the close that ended the connection, once it has."""

    async def send(self, message: str) -> None:
        """Send a text frame."""

    async def close(self, code: int = 1000, reason: str = "") -> None:
        """Close the connection with a close frame."""

    def __aiter__(self) -> AsyncIterator[str | bytes]:
        """Iterate over the frames received, until the connection closes."""


type Connector = Callable[[str, Mapping[str, str], float], Awaitable[Connection]]
"""Opens a connection to a URL with headers, within a number of seconds."""


async def open_websocket(
    url: str, headers: Mapping[str, str], seconds: float
) -> Connection:
    """Open a WebSocket with the ``websockets`` library: the transport's connector."""
    return await connect(url, additional_headers=headers, open_timeout=seconds)


class SocketTransport:
    """Receive decisions and send commands over the bot socket.

    :param url: The socket's address, ``ws://host:port/ws/bot`` or ``wss://``.
    :param token: The bot token, sent in the ``Authorization`` header.
    :param ack_timeout: Seconds a command waits for its ``ack`` or ``error``.
    :param open_timeout: Seconds the opening handshake may take.
    :param connector: Opens the WebSocket; the ``websockets`` library's by default, and
        a test's fake when a test must make the connection fail at a chosen moment.
    :raises TokenRejectedError: If the token is empty or cannot be a header's value.
    """

    __slots__ = (
        "_ack_timeout",
        "_connector",
        "_failure",
        "_headers",
        "_open_timeout",
        "_pending",
        "_queue",
        "_reader",
        "_socket",
        "_url",
    )

    def __init__(
        self,
        url: str,
        token: str,
        *,
        ack_timeout: float = ACK_TIMEOUT,
        open_timeout: float = _OPEN_TIMEOUT,
        connector: Connector = open_websocket,
    ) -> None:
        """Check the token; open nothing until :meth:`connect`."""
        self._url = url
        self._connector = connector
        self._headers = bearer_header(token)
        self._ack_timeout = ack_timeout
        self._open_timeout = open_timeout
        self._socket: Connection | None = None
        self._reader: asyncio.Task[None] | None = None
        self._queue: asyncio.Queue[tuple[BotDecision, ...] | BotSdkError | _Ended] = (
            asyncio.Queue()
        )
        self._pending: dict[CommandId, asyncio.Future[BotAckMessage]] = {}
        self._failure: BotSdkError | None = None

    def __repr__(self) -> str:
        """Name the socket's address, never the token."""
        return f"{type(self).__name__}(url={self._url!r})"

    @property
    def pushes_decisions(self) -> bool:
        """Always true: the server sends each decision as it arises."""
        return True

    # --------------------------------------------------------------------- connection

    async def connect(self) -> None:
        """Open the socket and say ``hello``; a socket already open is closed first.

        The server accepts the upgrade and then closes a socket it refuses, so a refusal
        (a revoked token, a version it does not speak) arrives from :meth:`receive`, not
        from here.

        :raises ConnectionLostError: If the server cannot be reached.
        :raises InvalidServerUrlError: If the address is not a ``ws://`` or ``wss://``
            URL.
        :raises TokenRejectedError: If a proxy in front of the server refused the token
            with 401.
        :raises TooManyCallsError: If the handshake was refused with 429.
        """
        await self.close()
        socket = await self._open()
        self._queue = asyncio.Queue()
        self._pending = {}
        self._failure = None
        self._socket = socket
        self._reader = asyncio.create_task(self._read(socket))
        hello = BotHelloMessage(type="hello", protocol_version=PROTOCOL_VERSION)
        with suppress(ConnectionClosed):  # the reader ends with the close's meaning
            await socket.send(hello.model_dump_json())

    async def receive(self) -> tuple[BotDecision, ...]:
        """Wait for the next decision.

        Decisions that arrived before a close are delivered before the close's error,
        which every later call raises again.

        :raises ConnectionLostError: If the socket is not open, was closed by the
            transport, or closed with a code that asks for a reconnect.
        :raises TokenRejectedError: If it closed with 4401.
        :raises UnsupportedVersionError: If it closed with 4426.
        :raises TooManyCallsError: If it closed with 4429, or refused the ``hello`` as
            too many calls.
        :raises ProtocolViolationError: If the server sent a frame this SDK cannot read.
        """
        if self._socket is None:
            raise _not_open()
        item = await self._queue.get()
        if isinstance(item, _Ended):
            self._queue.put_nowait(_ENDED)
            raise self._failure or _not_open()
        if isinstance(item, BotSdkError):
            raise item
        return item

    async def send(self, match_id: str, command: CommandMessage) -> BotAckMessage:
        """Send a command in its envelope and wait for its ``ack``.

        :raises CommandRefusedError: If the server answered with an ``error``.
        :raises TooManyCallsError: If the token's rate is spent: the server says when to
            send it again.
        :raises ConnectionLostError: If the socket is not open, closed before the
            answer, or no answer came within the timeout: send it again, with the same
            ``cmd_id``.
        """
        socket = self._socket
        if socket is None or self._failure is not None:
            raise self._failure or _not_open()
        waiter: asyncio.Future[BotAckMessage] = (
            asyncio.get_running_loop().create_future()
        )
        self._pending[command.cmd_id] = waiter
        envelope = BotCommandMessage(type="command", match_id=match_id, command=command)
        try:
            try:
                await socket.send(envelope.model_dump_json())
            except ConnectionClosed as closed:
                msg = "the socket closed while the command was being sent"
                raise ConnectionLostError(msg) from closed
            try:
                async with asyncio.timeout(self._ack_timeout):
                    return await waiter
            except TimeoutError as timeout:
                msg = f"no answer to the command within {self._ack_timeout:g} seconds"
                raise ConnectionLostError(msg) from timeout
        finally:
            self._pending.pop(command.cmd_id, None)

    async def close(self) -> None:
        """Close the socket and end every wait; calling it again does nothing."""
        socket, reader = self._socket, self._reader
        self._socket = self._reader = None
        if socket is None or reader is None:
            return
        self._end(ConnectionLostError("the socket was closed by the bot"))
        await socket.close()
        reader.cancel()
        await asyncio.gather(reader, return_exceptions=True)

    # --------------------------------------------------------------------- the reader

    async def _open(self) -> Connection:
        """Open the WebSocket, or raise the SDK's error for why it cannot be."""
        try:
            return await self._connector(self._url, self._headers, self._open_timeout)
        except InvalidURI as invalid:
            msg = (
                f"the socket's address must be a ws:// or wss:// URL, not {self._url!r}"
            )
            raise InvalidServerUrlError(msg) from invalid
        except InvalidStatus as refused:
            raise _handshake_refusal(refused) from refused
        except (OSError, TimeoutError, WebSocketException) as failed:
            msg = f"cannot open {self._url} ({type(failed).__name__})"
            raise ConnectionLostError(msg) from failed

    async def _read(self, socket: Connection) -> None:
        """Sort every frame the server sends, until the socket closes."""
        stop: BotSdkError | None = None
        with suppress(ConnectionClosed):  # an abnormal close: the code below says which
            async for frame in socket:
                stop = self._dispatch(frame)
                if stop is not None:
                    await socket.close(_CLOSE_UNSUPPORTED_DATA, "unreadable frame")
                    break
        self._end(stop or _closed_by_server(socket.close_code))

    def _dispatch(self, frame: str | bytes) -> BotSdkError | None:
        """Handle one frame; return an error when the server's frame cannot be read."""
        try:
            message = parse_bot_server_message(frame)
        except InvalidMessageError as invalid:
            msg = f"the server sent a frame that is no bot server message: {invalid}"
            return ProtocolViolationError(msg)
        if isinstance(message, BotDecision):
            self._queue.put_nowait((message,))
        elif isinstance(message, BotAckMessage):
            waiter = self._pending.pop(message.cmd_id, None)
            if waiter is not None:
                with suppress(asyncio.InvalidStateError):  # a send that gave up
                    waiter.set_result(message)
        else:
            self._refuse(message)
        return None

    def _refuse(self, message: BotErrorMessage) -> None:
        """Hand an ``error`` to the command it names, or to whoever waits."""
        error = _error_from(message)
        if message.cmd_id is None:
            self._queue.put_nowait(error)
            return
        waiter = self._pending.pop(message.cmd_id, None)
        if waiter is not None:
            with suppress(asyncio.InvalidStateError):  # a send that gave up
                waiter.set_exception(error)

    def _end(self, failure: BotSdkError) -> None:
        """Record why the socket is over, and end every wait with it."""
        if self._failure is not None:
            return
        self._failure = failure
        self._queue.put_nowait(_ENDED)
        for waiter in self._pending.values():
            with suppress(asyncio.InvalidStateError):  # a send that gave up
                waiter.set_exception(failure)


def _not_open() -> ConnectionLostError:
    """Return the error for using a socket that is not open."""
    return ConnectionLostError("the bot socket is not open: connect it first")


def _handshake_refusal(refused: InvalidStatus) -> BotSdkError:
    """Map an HTTP refusal of the upgrade, from a proxy or a gateway, to an error."""
    status = refused.response.status_code
    if status == 401:  # noqa: PLR2004 - HTTP's own number
        return TokenRejectedError()
    if status == 429:  # noqa: PLR2004
        wait = refused.response.headers.get("Retry-After", "")
        return TooManyCallsError(
            "the socket's handshake was refused as too many calls",
            retry_after=float(wait) if wait.isdecimal() else None,
        )
    return ConnectionLostError(f"the socket's handshake was refused with HTTP {status}")


def _closed_by_server(code: int | None) -> BotSdkError:
    """Return the error a close code means (M002)."""
    match code:
        case 4401:
            return TokenRejectedError()
        case 4426:
            return UnsupportedVersionError(
                f"the server does not speak protocol version {PROTOCOL_VERSION}: "
                "upgrade the SDK"
            )
        case 4429:
            return TooManyCallsError(
                "the server refused the socket's handshake as too many calls"
            )
        case 1009:
            return ProtocolViolationError(
                "the server found a frame the bot sent too long"
            )
        case _:
            return ConnectionLostError(
                f"the socket closed with code {_ABNORMAL if code is None else code}"
            )


def _error_from(message: BotErrorMessage) -> BotSdkError:
    """Return the SDK's error for an ``error`` frame of the socket."""
    match message.code:
        case "LIMIT_REACHED":
            return TooManyCallsError(message.message, retry_after=message.retry_after)
        case "UNSUPPORTED_PROTOCOL_VERSION":
            return UnsupportedVersionError(message.message)
        case "NOT_AUTHENTICATED":
            return TokenRejectedError()
        case "INTERNAL_ERROR":
            return ConnectionLostError(message.message)
        case _ if message.cmd_id is None:
            return ProtocolViolationError(
                f"the server refused a frame: {message.code}: {message.message}"
            )
        case _:
            return CommandRefusedError(message.code, message.message)
