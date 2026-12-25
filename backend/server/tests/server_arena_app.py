"""The real server around the arena, for the REST and socket tests (spec BG-67).

The tests import this module as ``server_arena_app``. An :class:`ArenaApp` is the
composition root's :func:`~backgammon_server.main.build_application` over an in-memory
database, with in-process agents for the Random and the Heuristic bots, seeded dice and
the arena's pace of the test; its app is wired as
:func:`~backgammon_server.main.create_app` wires it, with the watchers' bounds the test
chooses. Open it in a ``with`` block of ``TestClient``: the app, its sessions and every
socket then share one event loop. No test reaches the network.
"""

import asyncio
import random
import time
from collections.abc import AsyncIterator, Callable, Iterator, Mapping
from contextlib import asynccontextmanager, contextmanager
from typing import Final

import anyio
from fastapi import FastAPI
from fastapi.testclient import TestClient
from server_sessions import InstantAgent
from server_sockets import SocketClosedError
from starlette.testclient import WebSocketTestSession
from starlette.types import Message

from backgammon_ai.agent import Agent
from backgammon_ai.llm.client import LlmClient
from backgammon_ai.policies import HeuristicPolicy, RandomPolicy
from backgammon_protocol import (
    PROTOCOL_VERSION,
    EventMessage,
    HelloMessage,
    WatcherMessage,
    WireModel,
    parse_watcher_message,
)
from backgammon_server.api import (
    SessionCookie,
    create_api,
)
from backgammon_server.api.channels import (
    MAX_WATCHERS_PER_CLIENT,
    MAX_WATCHERS_PER_MATCH,
    MatchChannels,
)
from backgammon_server.api.paths import match_channel_path
from backgammon_server.api.sessions import SESSION_COOKIE_NAME
from backgammon_server.application import MatchId, MatchRecord, UserId
from backgammon_server.infrastructure.dice import SeededDiceSource
from backgammon_server.infrastructure.memory import InMemoryDatabase
from backgammon_server.infrastructure.ratings import Ratings
from backgammon_server.infrastructure.settings import DEVELOPMENT_ORIGINS, Settings
from backgammon_server.main import (
    RANDOM_BOT_ID,
    Application,
    build_application,
    shutdown_application,
    start_application,
)

HEURISTIC_BOT_ID: Final = UserId("bot-heuristic")
BROWSER: Final = DEVELOPMENT_ORIGINS[0]
"""The origin of the frontend's development server, which the app allows."""

ARENA: Final = "/api/v1/arena/matches"
SESSIONS: Final = "/api/v1/guest-sessions"

WAIT: Final = 30.0
"""Seconds a test waits for what must come: far more than it ever takes."""


def policy_agents() -> dict[UserId, Agent]:
    """Return in-process agents for the Random and the Heuristic bots."""
    return {
        RANDOM_BOT_ID: InstantAgent(RandomPolicy(random.Random(11))),  # noqa: S311
        HEURISTIC_BOT_ID: InstantAgent(HeuristicPolicy()),
    }


def an_exhibition(
    white: str = "bot-random",
    black: str = "bot-heuristic",
    *,
    length: int = 1,
    white_difficulty: str | None = None,
    black_difficulty: str | None = None,
) -> dict[str, object]:
    """Return the body of a request to start an exhibition."""
    return {
        "white": white,
        "black": black,
        "format": {"type": "match", "length": length},
        "white_difficulty": white_difficulty,
        "black_difficulty": black_difficulty,
    }


class ArenaApp:
    """The server and its app, over one in-memory database.

    :param settings: The settings; the arena's pace is 0 unless they say otherwise.
    :param agents: The agents of the bots that decide in the server; the Random and the
        Heuristic bots' by default.
    :param real_seats: Whether the seats are the catalogue's own, thinking in the pools,
        and not ``agents``.
    :param claude_client: A fake Claude client, which puts the Claude bots in the
        catalogue.
    :param watchers_per_match: The most watchers of one match.
    :param watchers_per_client: The most watchers of one address.
    :param watching: Whether the channels admit watchers at all.
    """

    def __init__(  # noqa: PLR0913 (the knobs of a test, all keyword-only)
        self,
        *,
        settings: Settings | None = None,
        agents: Mapping[UserId, Agent] | None = None,
        real_seats: bool = False,
        claude_client: LlmClient | None = None,
        watchers_per_match: int = MAX_WATCHERS_PER_MATCH,
        watchers_per_client: int = MAX_WATCHERS_PER_CLIENT,
        watching: bool = True,
    ) -> None:
        self.database = InMemoryDatabase()
        self.application: Application = build_application(
            database=self.database,
            ratings=Ratings(),
            dice=SeededDiceSource(3),
            settings=Settings(arena_pace=0) if settings is None else settings,
            agents=None if real_seats else agents or policy_agents(),
            claude_client=claude_client,
        )
        application = self.application
        self.channels = MatchChannels(
            application,
            allowed_origins=DEVELOPMENT_ORIGINS,
            watching=application.get_watching if watching else None,
            watchers_per_match=watchers_per_match,
            watchers_per_client=watchers_per_client,
        )
        application.events.add_listener(self.channels)
        application.decisions.add_listener(self.channels)
        self.app: FastAPI = create_api(
            application,
            session_cookie=SessionCookie(secure=False),
            random_bot_id=RANDOM_BOT_ID,
            allowed_origins=DEVELOPMENT_ORIGINS,
            channels=self.channels,
            arena=application,
            lifespan=self._lifespan,
        )

    def client(self) -> TestClient:
        """Return a test client of the app; open it in a ``with`` block."""
        return TestClient(self.app)

    @asynccontextmanager
    async def _lifespan(self, _app: FastAPI) -> AsyncIterator[None]:
        """Start the server, and serve; then close the channels and shut it down."""
        try:
            await start_application(self.application)
            yield
        finally:
            self.channels.close()
            await shutdown_application(self.application)

    def record(self, match_id: str) -> MatchRecord:
        """Read a match's committed row."""

        async def read() -> MatchRecord | None:
            async with self.database.unit_of_work() as uow:
                return await uow.matches.get(MatchId(match_id))

        record = asyncio.run(read())
        assert record is not None
        return record

    def events(self, match_id: str) -> int:
        """Count the events a match has recorded."""

        async def read() -> int:
            async with self.database.unit_of_work() as uow:
                return len(await uow.matches.events(MatchId(match_id)))

        return asyncio.run(read())


def sign_in(client: TestClient) -> str:
    """Start a new guest session in ``client``, and return the guest's id."""
    client.cookies.clear()
    response = client.post(SESSIONS)
    assert response.status_code in {200, 201}, response.text
    return str(response.json()["id"])


def until_finished(client: TestClient, match_id: str) -> dict[str, object]:
    """Poll the arena's list until the exhibition has finished; return its line.

    :raises AssertionError: If it does not finish within :data:`WAIT` seconds.
    """
    deadline = time.monotonic() + WAIT
    while time.monotonic() < deadline:
        for line in client.get(ARENA).json()["matches"]:
            if line["match_id"] == match_id and line["status"] == "finished":
                return dict(line)
        time.sleep(0.02)
    msg = f"exhibition {match_id} did not finish within {WAIT} s"
    raise AssertionError(msg)


# --------------------------------------------------------------------- watchers


class Watcher:
    """A test's end of a watcher's socket: it sends messages and reads parsed frames.

    Every frame the server sends is read through the protocol's watcher parser, with a
    bounded wait, so that a frame that must come never hangs a failing test.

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

    def receive(self) -> WatcherMessage:
        """Read the next frame, which must be a valid watcher message.

        :raises SocketClosedError: If the server closed the socket instead.
        """
        raw = self._next()
        if raw["type"] == "websocket.close":
            raise SocketClosedError(raw.get("code", 1000), raw.get("reason") or "")
        return parse_watcher_message(raw["text"])

    def receive_until(
        self, last: Callable[[WatcherMessage], bool]
    ) -> list[WatcherMessage]:
        """Read frames up to the first for which ``last`` holds, that one included."""
        messages = [self.receive()]
        while not last(messages[-1]):
            messages.append(self.receive())
        return messages

    def closed(self) -> tuple[int, str]:
        """Read the close the server must send next: its code and its reason."""
        raw = self._next()
        assert raw["type"] == "websocket.close", f"expected a close, got {raw}"
        return raw.get("code", 1000), raw.get("reason") or ""

    def _next(self) -> Message:
        """Return the app's next ASGI message to the socket, waiting at most WAIT s."""
        socket = self.socket

        async def within() -> Message:
            with anyio.fail_after(WAIT):
                return await socket._send_rx.receive()

        return socket.portal.call(within)


@contextmanager
def watch(
    client: TestClient,
    match_id: str,
    *,
    cookie: bool = True,
    origin: str | None = BROWSER,
) -> Iterator[Watcher]:
    """Open a match's socket as a browser of the client's current guest would.

    :param client: The open test client, signed in.
    :param match_id: The match the path names.
    :param cookie: Whether the socket carries the client's session cookie.
    :param origin: The page's origin; ``None`` for a client that names none.
    """
    headers: dict[str, str] = {}
    session = client.cookies.get(SESSION_COOKIE_NAME)
    if cookie and session is not None:
        headers["cookie"] = f"{SESSION_COOKIE_NAME}={session}"
    if origin is not None:
        headers["origin"] = origin
    with client.websocket_connect(
        match_channel_path(match_id), headers=headers
    ) as socket:
        yield Watcher(socket)


def hello_frame(last_seq: int = 0) -> HelloMessage:
    """Return ``hello`` at the current protocol version."""
    return HelloMessage(
        type="hello", protocol_version=PROTOCOL_VERSION, last_seq=last_seq
    )


def is_event_of(kind: str) -> Callable[[WatcherMessage], bool]:
    """Return whether a message is an ``event`` of the engine's event ``kind``."""

    def check(message: WatcherMessage) -> bool:
        return isinstance(message, EventMessage) and message.event.type == kind

    return check
