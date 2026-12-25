"""A real server for the SDK's end-to-end tests, served in the test's own event loop.

The tests import this module as ``sdk_server``. :func:`serving` builds the platform as
the composition root does (``build_application``: the real use cases, match sessions,
buses, rate limiter and the Random bot in its process pool, over an in-memory database),
puts the real app over it (``create_app`` with development settings) and serves it with
uvicorn on a free local port. The SDK then talks to it over real sockets, with the real
``httpx2`` and ``websockets``; nothing of the Bot API is faked.

The operator's use cases (``build_operator``) register the bot and issue its token over
the same store: the ``backgammon-bots`` command needs PostgreSQL, but it only calls
these.

A :class:`LossyProxy` stands between the SDK and the server, and cuts a connection on
cue: after the server has answered a command, before the bot hears.
"""

import asyncio
import socket
from collections import Counter
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from types import TracebackType
from typing import Final, Self

import anyio
import uvicorn

from backgammon_bot import Transport
from backgammon_protocol import BotAckMessage, BotDecision, CommandMessage
from backgammon_server.application import MatchId
from backgammon_server.infrastructure.dice import SeededDiceSource
from backgammon_server.main import (
    Application,
    Operator,
    build_application,
    build_operator,
    create_app,
)

DEVELOPMENT: Final = {"BG_ENV": "development", "BG_COOKIE_SECURE": "false"}
HOST: Final = "127.0.0.1"
START_TIMEOUT: Final = 30.0


@dataclass(frozen=True, slots=True)
class IssuedBot:
    """A bot the operator registered, and the token it issued.

    :param bot_id: The bot's user id.
    :param token: Its Bearer token, kept out of the ``repr``.
    """

    bot_id: str
    token: str = field(repr=False)


class LiveServer:
    """The running server, and the operator's hands on it.

    :param application: The wired application.
    :param operator: The operator's use cases over the same store.
    :param port: The port uvicorn listens on.
    """

    def __init__(self, application: Application, operator: Operator, port: int) -> None:
        self.application = application
        self.operator = operator
        self.port = port

    @property
    def url(self) -> str:
        """The server's base URL, which a ``BotClient`` takes."""
        return f"http://{HOST}:{self.port}"

    async def issue(self, name: str = "Sparring Partner") -> IssuedBot:
        """Register a bot and issue it a token, as ``backgammon-bots`` does."""
        bot = await self.operator.register_bot.execute(name)
        issued = await self.operator.issue_bot_token.execute(bot.id)
        return IssuedBot(bot_id=bot.id, token=issued.secret)

    async def revoke(self, token: str) -> None:
        """Revoke a token by its display prefix, as ``backgammon-bots revoke`` does."""
        await self.operator.revoke_bot_token.execute(token[:12])

    async def commands_applied(self, match_id: str) -> Counter[str]:
        """Count the events of a match's log by the command that caused each."""
        async with self.application.database.unit_of_work() as uow:
            log = await uow.matches.events(MatchId(match_id))
        return Counter(str(item.cmd_id) for item in log if item.cmd_id is not None)


@asynccontextmanager
async def serving(*, seed: int = 7) -> AsyncIterator[LiveServer]:
    """Serve the real app on a free local port until the block ends.

    :param seed: The seed of the dice, so that the same seed rolls the same dice.
    """
    application = build_application(dice=SeededDiceSource(seed))
    app = create_app(DEVELOPMENT, application=application)
    operator = build_operator(database=application.database)
    listener = socket.socket()
    listener.bind((HOST, 0))
    port = int(listener.getsockname()[1])
    config = uvicorn.Config(app, log_config=None, log_level="warning", lifespan="on")
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve(sockets=[listener]))
    try:
        with anyio.fail_after(START_TIMEOUT):
            while not server.started:
                if task.done():
                    await task  # the server failed to start: say why
                await asyncio.sleep(0.01)
        yield LiveServer(application, operator, port)
    finally:
        server.should_exit = True
        await task
        listener.close()


class LossyProxy:
    """A TCP proxy to the server that loses one answer on cue.

    :meth:`lose_next_answer` arms it: the next thing the SDK sends is forwarded, so the
    server applies it; the first thing the server answers after that is dropped, and
    both connections are aborted. The SDK has sent a command and hears nothing: a lost
    connection in the middle of a turn.

    :param target_port: The server's port.
    """

    def __init__(self, target_port: int) -> None:
        self._target = target_port
        self._armed = False
        self._server: asyncio.Server | None = None
        self._writers: set[asyncio.StreamWriter] = set()
        self.cuts = 0
        """How many connections were cut."""

    async def __aenter__(self) -> Self:
        """Start listening on a free local port."""
        self._server = await asyncio.start_server(self._handle, HOST, 0)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Stop listening and drop what is open."""
        assert self._server is not None
        self._server.close()
        for writer in tuple(self._writers):
            writer.transport.abort()
        await self._server.wait_closed()

    @property
    def url(self) -> str:
        """The proxy's base URL, which a ``BotClient`` takes for the server's."""
        assert self._server is not None
        port = self._server.sockets[0].getsockname()[1]
        return f"http://{HOST}:{port}"

    def lose_next_answer(self) -> None:
        """Cut the connection after the next thing the SDK sends is answered."""
        self._armed = True

    async def _handle(
        self, client_reader: asyncio.StreamReader, client_writer: asyncio.StreamWriter
    ) -> None:
        """Forward one connection, both ways, until it ends or is cut."""
        server_reader, server_writer = await asyncio.open_connection(HOST, self._target)
        self._writers |= {client_writer, server_writer}
        cut = asyncio.Event()

        async def upstream() -> None:
            while chunk := await client_reader.read(65536):
                if self._armed:  # before forwarding: the answer may come at once
                    self._armed = False
                    cut.set()
                server_writer.write(chunk)
                await server_writer.drain()

        async def downstream() -> None:
            while chunk := await server_reader.read(65536):
                if cut.is_set():
                    self.cuts += 1
                    break
                client_writer.write(chunk)
                await client_writer.drain()

        pumps = (asyncio.create_task(upstream()), asyncio.create_task(downstream()))
        await asyncio.wait(pumps, return_when=asyncio.FIRST_COMPLETED)
        for pump in pumps:
            pump.cancel()
        await asyncio.gather(*pumps, return_exceptions=True)
        for writer in (client_writer, server_writer):
            writer.transport.abort()
            self._writers.discard(writer)


class RecordingTransport:
    """A transport that records what crosses it, and otherwise is the one it wraps.

    :param inner: The real transport.
    """

    def __init__(self, inner: Transport) -> None:
        self._inner = inner
        self.attempts: Counter[str] = Counter()
        """How many times each ``cmd_id`` was sent."""
        self.acks: list[BotAckMessage] = []
        """Every ``ack`` that came back."""

    @property
    def pushes_decisions(self) -> bool:
        return self._inner.pushes_decisions

    async def connect(self) -> None:
        await self._inner.connect()

    async def receive(self) -> tuple[BotDecision, ...]:
        return await self._inner.receive()

    async def send(self, match_id: str, command: CommandMessage) -> BotAckMessage:
        self.attempts[str(command.cmd_id)] += 1
        answer = await self._inner.send(match_id, command)
        self.acks.append(answer)
        return answer

    async def close(self) -> None:
        await self._inner.close()
