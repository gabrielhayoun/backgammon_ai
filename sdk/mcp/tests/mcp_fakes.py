"""In-memory fakes of the Bot API's port, for the MCP server's tests (Z303).

The tests import this module as ``mcp_fakes``. A :class:`FakeGateway` answers the port
as the platform does, as far as the tools can tell: it holds the details of the matches
a test scripts, refuses a command whose ``turn_id`` is not the decision's with
``STALE_TURN``, answers a command it has applied already with a duplicate ``ack``, and
lets a test inject the failures a network has. A :class:`FakeClock` stands in for the
clock and for ``asyncio.sleep``: time passes only when something waits.

Nothing here knows how the tools work. A test says what the world does (the opponent
moves, the connection drops) and checks what the model is told and what was sent.
"""

import asyncio
from collections import defaultdict, deque
from collections.abc import Callable
from uuid import UUID

from mcp_builders import MATCH, detail, page, snapshot, summary

from backgammon_bot import CommandRefusedError, ConnectionLostError
from backgammon_protocol import (
    BotAckMessage,
    BotDecision,
    BotMatchDetail,
    BotMatches,
    BotMatchRequest,
    CommandMessage,
    MatchSnapshot,
    UserView,
)

NEW_MATCH = "m-new00001"
"""The id of the match that ``start_match`` starts, unless a test scripts another."""
BUILT_IN = ("bot-random",)
"""The built-in bots the fake platform knows."""


class FakeClock:
    """The clock and the sleeper of a test: time moves when something waits."""

    def __init__(self) -> None:
        self.time = 1_000.0
        self.sleeps: list[float] = []
        """Every wait asked of ``sleep``, in order."""

    def now(self) -> float:
        """Return the time, in seconds."""
        return self.time

    async def sleep(self, seconds: float) -> None:
        """Let ``seconds`` pass without waiting, and give other tasks a turn."""
        self.sleeps.append(seconds)
        self.time += seconds
        await asyncio.sleep(0)


class FakeGateway:
    """The Bot API's routes in memory: matches, decisions, acks and faults.

    :param clock: The clock that a long poll's wait moves forward.
    """

    def __init__(self, clock: FakeClock | None = None) -> None:
        self.clock = clock or FakeClock()
        self.details: dict[str, BotMatchDetail] = {}
        """The matches, as the platform reads them now."""
        self.sent: list[tuple[str, CommandMessage]] = []
        """Every send, the ones that failed and the resends included."""
        self.applied: list[CommandMessage] = []
        """The commands the platform applied, each once."""
        self.polls: list[int] = []
        """The ``wait`` of every poll."""
        self.reads: list[str] = []
        """The match of every read of a detail."""
        self.pages = [page(summary(MATCH))]
        """The pages ``list_matches`` answers, in order."""
        self.listed: list[tuple[int, str | None]] = []
        """The ``limit`` and ``cursor`` of every listing."""
        self.after_command: dict[str, deque[BotMatchDetail]] = {}
        """What each match becomes after each applied command, in order."""
        self.faults: defaultdict[str, deque[Exception]] = defaultdict(deque)
        """Raised by the next calls of a route (``me``, ``list``, ``detail``, ``poll``
        ``start`` or ``send``), one each."""
        self.starts = [detail("turn", match_id=NEW_MATCH)]
        """The matches ``start_match`` starts, in order; the last one starts again."""
        self.started: list[BotMatchRequest] = []
        """Every request to start a match that named a built-in bot."""
        self.lose_answers = 0
        """How many next sends are applied, and then fail as a dropped connection."""
        self.on_poll: deque[Callable[[], None]] = deque()
        """What the world does while each poll waits, one each: the opponent moves."""
        self.running_polls = 0
        self.most_polls_at_once = 0
        self._acks: dict[UUID, BotAckMessage] = {}

    def put(self, detail: BotMatchDetail) -> None:
        """Make this the match as the platform reads it now."""
        self.details[detail.match_id] = detail

    def then(self, match_id: str, *details: BotMatchDetail) -> None:
        """Script what the match becomes after each command the platform applies."""
        self.after_command[match_id] = deque(details)

    def fail(self, route: str, *errors: Exception) -> None:
        """Make the next calls of a route raise these errors, one each."""
        self.faults[route].extend(errors)

    def _fail(self, route: str) -> None:
        if self.faults[route]:
            raise self.faults[route].popleft()

    async def me(self) -> UserView:
        """Answer the bot behind the token."""
        self._fail("me")
        return UserView(id="bot-mcp", display_name="MCP bot", kind="bot")

    async def list_matches(
        self, *, limit: int = 20, cursor: str | None = None
    ) -> BotMatches:
        """Answer the next scripted page."""
        self._fail("list")
        self.listed.append((limit, cursor))
        return self.pages.pop(0) if len(self.pages) > 1 else self.pages[0]

    async def start_match(self, request: BotMatchRequest) -> MatchSnapshot:
        """Start the next scripted match, or refuse an opponent that is not built in."""
        self._fail("start")
        if request.opponent not in BUILT_IN:
            msg = (
                f"no built-in bot has id {request.opponent}: a bot plays one of the "
                f"bots that decide in the server; the built-in bots are: "
                f"{', '.join(BUILT_IN)}"
            )
            raise CommandRefusedError("NOT_FOUND", msg)
        self.started.append(request)
        started = self.starts.pop(0) if len(self.starts) > 1 else self.starts[0]
        self.put(started)
        return snapshot(started.match_id)

    async def match_detail(self, match_id: str) -> BotMatchDetail:
        """Answer a match's detail; a match no test scripted is not found."""
        self.reads.append(match_id)
        self._fail("detail")
        if match_id not in self.details:
            raise CommandRefusedError("NOT_FOUND", "no such match")
        return self.details[match_id]

    async def poll(self, wait: int) -> tuple[BotDecision, ...]:
        """List what the bot owes; when nothing is, wait, and let the world move."""
        self.polls.append(wait)
        self.running_polls += 1
        self.most_polls_at_once = max(self.most_polls_at_once, self.running_polls)
        try:
            self._fail("poll")
            await asyncio.sleep(0)
            if self.on_poll:
                self.on_poll.popleft()()
            owed = self._owed()
            if not owed:
                self.clock.time += wait
            return owed
        finally:
            self.running_polls -= 1

    def _owed(self) -> tuple[BotDecision, ...]:
        return tuple(
            detail.decision
            for detail in self.details.values()
            if detail.decision is not None
        )

    async def send(self, match_id: str, command: CommandMessage) -> BotAckMessage:
        """Apply a command as the platform does: once, if it answers the decision."""
        self.sent.append((match_id, command))
        self._fail("send")
        if command.cmd_id in self._acks:
            return self._acks[command.cmd_id].model_copy(update={"duplicate": True})
        decision = self.details[match_id].decision
        if decision is None or decision.turn_id != command.turn_id:
            raise CommandRefusedError("STALE_TURN", "the decision has passed")
        self.applied.append(command)
        ack = BotAckMessage(
            type="ack", match_id=match_id, cmd_id=command.cmd_id, duplicate=False
        )
        self._acks[command.cmd_id] = ack
        script = self.after_command.get(match_id)
        if script:
            self.details[match_id] = script.popleft()
        if self.lose_answers:
            self.lose_answers -= 1
            msg = "the server did not answer (ReadTimeout)"
            raise ConnectionLostError(msg)
        return ack
