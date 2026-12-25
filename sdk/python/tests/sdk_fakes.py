"""In-memory fakes of the ports, for the runner's tests (Z303: fakes, not mocks).

The tests import this module as ``sdk_fakes``. A :class:`FakeTransport` is a transport
whose decisions a test feeds and whose failures it scripts; a :class:`FakeApi` is the
REST side, with matches whose phases a test scripts; a :class:`Sleeper` stands in for
``asyncio.sleep`` and records every wait; a :class:`ScriptedBot` is a bot that records
the decisions it was asked about. None of them knows how the runner works: they answer
the ports as a server would.
"""

import asyncio
from collections import deque
from collections.abc import Callable
from typing import Final, Literal
from uuid import UUID

import anyio
from sdk_builders import ack, snapshot

from backgammon_bot.bot import Bot
from backgammon_protocol import (
    BotAckMessage,
    BotDecision,
    BotMatchRequest,
    CommandMessage,
    MatchSnapshot,
    PlayView,
    UserView,
)

WAIT: Final = 5.0
"""Seconds a test waits for something that must happen: far more than it ever takes."""

BOT_ID: Final = "bot-sparring"


async def until(condition: Callable[[], bool]) -> None:
    """Wait until ``condition`` holds, yielding to the loop; fail after WAIT seconds."""
    with anyio.fail_after(WAIT):
        while not condition():  # noqa: ASYNC110 - a condition has no event to wait on
            await asyncio.sleep(0)


class Sleeper:
    """A stand-in for ``asyncio.sleep`` that does not wait, and records each wait.

    :param pause: Yields to the event loop this many times for each wait, so that other
        tasks run, as they do while a real sleep lasts.
    """

    def __init__(self, pause: int = 1) -> None:
        self.waits: list[float] = []
        self._pause = pause

    async def __call__(self, seconds: float) -> None:
        """Record the wait and give the other tasks a turn."""
        self.waits.append(seconds)
        for _ in range(self._pause):
            await asyncio.sleep(0)


class ScriptedBot(Bot):
    """A bot that chooses what a test tells it to, and records what it was asked."""

    def __init__(
        self,
        *,
        double: bool = False,
        take: Literal["take", "drop"] = "take",
        accept: bool = True,
        choose: Callable[[BotDecision], PlayView] | None = None,
    ) -> None:
        self.asked: list[tuple[str, BotDecision]] = []
        self.double = double
        self.take = take
        self.accept = accept
        self.choose = choose
        self.gate: asyncio.Event | None = None
        """When set, ``choose_play`` waits for it: a slow bot."""

    async def choose_play(self, decision: BotDecision) -> PlayView:
        self.asked.append(("choose_play", decision))
        if self.gate is not None:
            await self.gate.wait()
        if self.choose is not None:
            return self.choose(decision)
        assert decision.plays
        return decision.plays[0]

    async def offer_double(self, decision: BotDecision) -> bool:
        self.asked.append(("offer_double", decision))
        return self.double

    async def respond_to_double(self, decision: BotDecision) -> Literal["take", "drop"]:
        self.asked.append(("respond_to_double", decision))
        return self.take

    async def respond_to_resignation(self, decision: BotDecision) -> bool:
        self.asked.append(("respond_to_resignation", decision))
        return self.accept

    async def next_game(self, decision: BotDecision) -> None:
        self.asked.append(("next_game", decision))


class FakeTransport:
    """A transport whose decisions a test feeds and whose faults it scripts.

    :param pushes: Whether it pushes decisions, as a socket does, or must be polled.
    """

    def __init__(self, *, pushes: bool = True) -> None:
        self._pushes = pushes
        self._inbox: asyncio.Queue[tuple[BotDecision, ...] | Exception] = (
            asyncio.Queue()
        )
        self.sent: list[tuple[str, CommandMessage]] = []
        """Every send, retries included."""
        self.connects = 0
        self.closes = 0
        self.receives = 0
        self.connect_faults: deque[Exception] = deque()
        """Raised by the next calls to ``connect``, one each."""
        self.send_faults: deque[Exception | None] = deque()
        """Applied to the next sends, one each: an error to raise, or ``None``."""

    @property
    def pushes_decisions(self) -> bool:
        return self._pushes

    def feed(self, *decisions: BotDecision) -> None:
        """Make the next ``receive`` return these decisions."""
        self._inbox.put_nowait(decisions)

    def fail_receive(self, error: Exception) -> None:
        """Make the next ``receive`` raise."""
        self._inbox.put_nowait(error)

    async def connect(self) -> None:
        self.connects += 1
        if self.connect_faults:
            raise self.connect_faults.popleft()

    async def receive(self) -> tuple[BotDecision, ...]:
        self.receives += 1
        item = await self._inbox.get()
        if isinstance(item, Exception):
            raise item
        return item

    async def send(self, match_id: str, command: CommandMessage) -> BotAckMessage:
        self.sent.append((match_id, command))
        fault = self.send_faults.popleft() if self.send_faults else None
        if fault is not None:
            raise fault
        return ack(match_id, command.cmd_id)

    async def close(self) -> None:
        self.closes += 1

    def commands(self) -> list[CommandMessage]:
        """Return the commands sent, in order."""
        return [command for _, command in self.sent]

    def ids(self) -> list[UUID]:
        """Return the ``cmd_id`` of every send, in order."""
        return [command.cmd_id for _, command in self.sent]


class FakeApi:
    """The REST side: the token's owner, and matches whose phases a test scripts.

    :param bot_id: The bot's user id.
    """

    def __init__(self, bot_id: str = BOT_ID) -> None:
        self.bot_id = bot_id
        self.me_error: Exception | None = None
        self.started: list[BotMatchRequest] = []
        self.reads: list[str] = []
        self.start_faults: deque[Exception] = deque()
        self.read_faults: deque[Exception] = deque()
        self._over: dict[str, MatchSnapshot] = {}
        self._counter = 0
        self.side = "white"

    async def me(self) -> UserView:
        if self.me_error is not None:
            raise self.me_error
        return UserView(id=self.bot_id, display_name="Sparring Partner", kind="bot")

    async def start_match(self, request: BotMatchRequest) -> MatchSnapshot:
        self.started.append(request)
        if self.start_faults:
            raise self.start_faults.popleft()
        self._counter += 1
        return snapshot(f"m-{self._counter}", bot_id=self.bot_id, bot_side=self.side)

    async def match(self, match_id: str) -> MatchSnapshot:
        self.reads.append(match_id)
        if self.read_faults:
            raise self.read_faults.popleft()
        return self._over.get(
            match_id, snapshot(match_id, bot_id=self.bot_id, bot_side=self.side)
        )

    def end(
        self, match_id: str, *, winner: str = "white", white: int = 3, black: int = 1
    ) -> None:
        """Make the match read as over, with this result."""
        self._over[match_id] = snapshot(
            match_id,
            phase="match_over",
            winner=winner,
            white=white,
            black=black,
            bot_id=self.bot_id,
            bot_side=self.side,
        )


class GatedSleeper:
    """A stand-in for ``asyncio.sleep`` that waits until a test lets each wait go."""

    def __init__(self) -> None:
        self.calls: list[tuple[float, asyncio.Future[None]]] = []
        """Every wait asked for, in order, with the gate that ends it."""

    async def __call__(self, seconds: float) -> None:
        """Wait until the test releases this wait."""
        gate: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        self.calls.append((seconds, gate))
        await gate

    def release(self, index: int) -> None:
        """End the ``index``-th wait asked for."""
        self.calls[index][1].set_result(None)
