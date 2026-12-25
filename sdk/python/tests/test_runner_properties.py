"""Whatever goes wrong, a decision is answered once and a command applied once (U006).

A fake server plays a match of a few decisions for the runner and breaks things as a
list of faults says: a command lost before it reaches the server, a command applied
whose answer is lost, a refused call, a dropped connection. Whatever the faults, the
match must end, the server must apply each command once however many times it was sent,
never see two different commands for one decision, and always see the same ``cmd_id``
when a command is sent again (Y414, Q005).
"""

import asyncio
from collections import defaultdict, deque
from typing import Final
from uuid import UUID

from hypothesis import given
from hypothesis import strategies as st
from sdk_builders import ack, decision, snapshot
from sdk_fakes import BOT_ID, ScriptedBot, Sleeper

from backgammon_bot.backoff import Backoff
from backgammon_bot.errors import (
    CommandRefusedError,
    ConnectionLostError,
    TooManyCallsError,
)
from backgammon_bot.runner import BotRunner
from backgammon_protocol import (
    BotAckMessage,
    BotDecision,
    BotMatchRequest,
    CommandMessage,
    MatchSnapshot,
    MatchToPoints,
    UserView,
)

FAULTS: Final = ("none", "lost_before", "lost_after", "limited", "drop")
REQUEST: Final = BotMatchRequest(
    opponent="bot-random", format=MatchToPoints(type="match", length=1)
)
MATCH_ID: Final = "m-1"


class FaultyMatch:
    """A server that plays a match of ``length`` decisions, and breaks as it is told.

    It is both the transport and the REST side the runner is given.

    :param length: How many decisions the bot owes before the match is over.
    :param faults: What happens to each command it receives, in order; none after.
    :param pushes: Whether it pushes decisions, as a socket does, or lists them when
        polled.
    """

    def __init__(self, length: int, faults: list[str], *, pushes: bool) -> None:
        self.length = length
        self._faults = deque(faults)
        self._pushes = pushes
        self.turn = 1
        """The turn id of the decision the bot owes; ``length + 1`` once it is over."""
        self.applied: dict[UUID, int] = {}
        """The turn each applied command answered."""
        self.ids_by_turn: dict[int, set[UUID]] = defaultdict(set)
        """Every ``cmd_id`` ever sent for each turn."""
        self.stale = 0
        """Commands that came for a decision that had passed."""
        self._up = not pushes
        self._inbox: asyncio.Queue[tuple[BotDecision, ...]] = asyncio.Queue()

    @property
    def pushes_decisions(self) -> bool:
        return self._pushes

    def _pending(self) -> tuple[BotDecision, ...]:
        if self.turn > self.length:
            return ()
        return (decision("turn", match_id=MATCH_ID, turn_id=self.turn),)

    # -------------------------------------------------------------------- the transport

    async def connect(self) -> None:
        self._up = True
        self._inbox = asyncio.Queue()
        if self._pushes and self._pending():
            self._inbox.put_nowait(self._pending())  # the hello lists what is owed

    async def receive(self) -> tuple[BotDecision, ...]:
        if self._pushes:
            batch = await self._inbox.get()
            if not self._up:
                raise ConnectionLostError("the link dropped")
            return batch
        await asyncio.sleep(0)  # a poll takes a moment
        if not self._up:
            raise ConnectionLostError("the link dropped")
        return self._pending()

    async def send(self, match_id: str, command: CommandMessage) -> BotAckMessage:
        self.ids_by_turn[command.turn_id].add(command.cmd_id)
        if not self._up:
            raise ConnectionLostError("no link")
        fault = self._faults.popleft() if self._faults else "none"
        if fault == "lost_before":
            raise ConnectionLostError("lost on the way")
        if fault == "limited":
            raise TooManyCallsError("slow down", retry_after=1)
        duplicate = self._apply(command)
        if fault == "lost_after":
            raise ConnectionLostError("the answer was lost")
        if fault == "drop":
            if self._pushes:  # a poll has no connection to drop: it is a lost answer
                self._up = False
                self._inbox.put_nowait(())  # wakes a receive, which finds it down
            raise ConnectionLostError("the link dropped")
        return ack(match_id, command.cmd_id, duplicate=duplicate)

    async def close(self) -> None:
        self._up = not self._pushes

    def _apply(self, command: CommandMessage) -> bool:
        """Apply a command once; return whether it had been applied already."""
        if command.cmd_id in self.applied:
            return True
        if command.turn_id != self.turn:
            self.stale += 1
            raise CommandRefusedError("STALE_TURN", "the decision has passed")
        self.applied[command.cmd_id] = command.turn_id
        self.turn += 1
        if self._pushes and self._pending() and self._up:
            self._inbox.put_nowait(self._pending())
        return False

    # -------------------------------------------------------------------- the REST side

    async def me(self) -> UserView:
        return UserView(id=BOT_ID, display_name="Sparring Partner", kind="bot")

    async def start_match(
        self,
        request: BotMatchRequest,  # noqa: ARG002
    ) -> MatchSnapshot:
        return snapshot(MATCH_ID, bot_id=BOT_ID)

    async def match(self, match_id: str) -> MatchSnapshot:
        if self.turn > self.length:
            return snapshot(
                match_id, phase="match_over", winner="white", white=1, bot_id=BOT_ID
            )
        return snapshot(match_id, bot_id=BOT_ID)


@given(
    length=st.integers(min_value=1, max_value=6),
    faults=st.lists(st.sampled_from(FAULTS), max_size=30),
    pushes=st.booleans(),
)
def test_a_match_ends_and_every_command_is_applied_once_whatever_goes_wrong(
    length: int, faults: list[str], pushes: bool
) -> None:
    server = FaultyMatch(length, faults, pushes=pushes)
    runner = BotRunner(
        ScriptedBot(),
        server,
        server,
        backoff=Backoff(initial=0.5, maximum=2.0, jitter=0.0),
        idle_check=0.0,
        sleep=Sleeper(),
        jitter=lambda: 0.0,
    )

    results = asyncio.run(asyncio.wait_for(runner.play_matches(REQUEST), timeout=20))

    assert [r.match_id for r in results] == [MATCH_ID]
    assert server.turn == length + 1
    assert sorted(server.applied.values()) == list(range(1, length + 1))
    assert server.stale == 0
    assert all(len(ids) == 1 for ids in server.ids_by_turn.values())
