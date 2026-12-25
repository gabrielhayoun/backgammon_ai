"""A scripted bot socket, for the socket transport's tests: a real WebSocket server.

The tests import this module as ``sdk_socket``. A :class:`ScriptedSocket` listens on a
local port with the ``websockets`` library, so the transport under test speaks real
frames, real closes and real handshakes; the *script*, a coroutine a test passes in,
plays the server's side of one connection through a :class:`Session`. The server records
the handshake's headers and every frame a client sent, so that a test can say what the
transport sent.
"""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from types import TracebackType
from typing import Final, Self

from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.datastructures import Headers
from websockets.exceptions import ConnectionClosedError
from websockets.http11 import Request, Response

from backgammon_bot.socket_transport import Connection, Connector
from backgammon_protocol import WireModel

HELLO_TIMEOUT: Final = 5.0


class Session:
    """The server's end of one connection, as a script sees it.

    :param connection: The accepted connection.
    :param frames: Where every frame the client sends is recorded.
    """

    def __init__(self, connection: ServerConnection, frames: list[str]) -> None:
        self._connection = connection
        self._frames = frames

    async def recv(self) -> str:
        """Read the client's next frame, and record it."""
        frame = await self._connection.recv()
        text = frame if isinstance(frame, str) else frame.decode()
        self._frames.append(text)
        return text

    async def say(self, *messages: WireModel) -> None:
        """Send messages to the client, written as the protocol writes them."""
        for message in messages:
            await self._connection.send(message.model_dump_json())

    async def say_text(self, text: str) -> None:
        """Send a text frame as it is."""
        await self._connection.send(text)

    async def close(self, code: int, reason: str = "") -> None:
        """Close the socket with a close frame."""
        await self._connection.close(code, reason)

    def drop(self) -> None:
        """Drop the TCP connection without a close frame, as a crashed server does."""
        self._connection.transport.abort()

    async def until_closed(self) -> None:
        """Wait until the client has closed the connection."""
        await self._connection.wait_closed()


type Script = Callable[[Session], Awaitable[None]]
type Gate = Callable[[ServerConnection, Request], Response | None]


class ScriptedSocket:
    """A bot socket whose server side a test scripts.

    :param script: Plays the server's side of each connection that opens.
    :param gate: Called with each handshake's connection and request before it is
        upgraded; returns a response to refuse the handshake with (the connection's
        ``respond`` makes one), or ``None`` to let it through.
    """

    def __init__(self, script: Script, *, gate: Gate | None = None) -> None:
        self._script = script
        self._gate = gate
        self._server: Server | None = None
        self.headers: list[Headers] = []
        """The headers of each handshake that was upgraded."""
        self.received: list[str] = []
        """Every frame a client sent, in order, across connections."""
        self.connections = 0
        """How many connections opened."""

    async def __aenter__(self) -> Self:
        """Start listening on a free local port."""
        self._server = await serve(
            self._serve, "127.0.0.1", 0, process_request=self._process
        )
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Stop listening and close what is open."""
        assert self._server is not None
        self._server.close()
        await self._server.wait_closed()

    @property
    def url(self) -> str:
        """Where the socket is."""
        assert self._server is not None
        port = next(iter(self._server.sockets)).getsockname()[1]
        return f"ws://127.0.0.1:{port}/ws/bot"

    def _process(
        self, connection: ServerConnection, request: Request
    ) -> Response | None:
        """Refuse the handshake if the gate says so; otherwise record it."""
        refusal = None if self._gate is None else self._gate(connection, request)
        if refusal is None:
            self.headers.append(request.headers)
        return refusal

    async def _serve(self, connection: ServerConnection) -> None:
        """Run the script on a new connection."""
        self.connections += 1
        await self._script(Session(connection, self.received))


class BrokenConnection:
    """A connection that closes under the transport's feet: a write after ``ok_sends``.

    It stands in for the moment, between the server's close and the reader noticing it,
    when a write meets a closed socket, which a real server cannot be made to hit on
    cue.

    :param ok_sends: How many frames it takes before every write fails.
    """

    close_code: int | None = 1006

    def __init__(self, ok_sends: int = 0) -> None:
        self.sent: list[str] = []
        self._ok_sends = ok_sends
        self._frames: tuple[str, ...] = ()
        self._closed = asyncio.Event()

    async def send(self, message: str) -> None:
        """Take the frame, or fail as a closed connection does."""
        if len(self.sent) >= self._ok_sends:
            self._closed.set()
            raise ConnectionClosedError(None, None)
        self.sent.append(message)

    async def close(
        self,
        code: int = 1000,  # noqa: ARG002
        reason: str = "",  # noqa: ARG002
    ) -> None:
        """Close the connection."""
        self._closed.set()

    def __aiter__(self) -> AsyncIterator[str | bytes]:
        """Wait for the close; no frame ever comes."""
        return self._until_closed()

    async def _until_closed(self) -> AsyncIterator[str | bytes]:
        await self._closed.wait()
        for frame in self._frames:
            yield frame


def broken_connector(connection: BrokenConnection) -> Connector:
    """Return a connector that opens ``connection`` whatever it is asked."""

    async def connector(
        _url: str, _headers: Mapping[str, str], _seconds: float
    ) -> Connection:
        return connection

    return connector
