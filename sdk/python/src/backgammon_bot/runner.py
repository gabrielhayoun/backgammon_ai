"""The runner: it plays a bot's matches, and keeps the rules a bot must not break.

A :class:`BotRunner` joins a :class:`~backgammon_bot.bot.Bot` to a
:class:`~backgammon_bot.ports.Transport` and keeps the promises that the Bot API's page
asks of a client (BG-51, F009 to F012; ``.knowledge/02-protocol/06-bot-api.md``):

- **Answer each decision once.** A server lists a decision again after a reconnect (the
  ``hello``) and a poll lists every pending one: the runner remembers the highest turn
  id it has seen for each match (:class:`SeenTurns`) and ignores the rest.
- **One command, one id.** Each command gets a new UUIDv7 ``cmd_id`` before it is first
  sent, and a command that may not have arrived (a lost connection, a timeout, a server
  that is stopping) is sent again *with the same id*: the server applies it once and
  answers a repeat with an ``ack`` marked as a duplicate.
- **Wait as told.** A refused call is repeated after the ``Retry-After`` the server
  gave; a lost connection is repeated after a backoff that grows while it lasts.
- **A stale answer is dropped.** ``STALE_TURN`` means the decision passed; the next one
  arrives by itself. Any other refusal means the bot or the SDK has a bug, and ends the
  run, as does an error the bot's own methods raise: a bug must be loud.

It serves matches the server sends (:meth:`BotRunner.run`, until stopped), or starts
some against a built-in bot and plays them out (:meth:`BotRunner.play_matches`). No
decision comes for a finished match, so the runner reads a match it started when nothing
has happened for it for a while, and reports it when its phase is ``match_over``.
"""

import asyncio
import logging
import random
from collections import OrderedDict
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import partial
from typing import Final, NoReturn
from uuid import UUID

from pydantic import ValidationError

from backgammon_bot.backoff import Backoff
from backgammon_bot.bot import Bot
from backgammon_bot.errors import (
    CommandRefusedError,
    ConnectionLostError,
    InvalidChoiceError,
    TooManyCallsError,
)
from backgammon_bot.ids import uuid7
from backgammon_bot.ports import BotApi, Transport
from backgammon_protocol import (
    BotDecision,
    BotMatchRequest,
    CommandMessage,
    MatchSnapshot,
    OfferDoubleMessage,
    ReadyMessage,
    RespondDoubleMessage,
    RespondResignMessage,
    RollMessage,
    Side,
    SubmitPlayMessage,
)

__all__ = ["BotRunner", "MatchResult", "SeenTurns", "Sleep"]

_LOGGER: Final = logging.getLogger("backgammon_bot")

type Sleep = Callable[[float], Awaitable[None]]
"""Waits for some seconds: ``asyncio.sleep`` by default, replaced by tests."""

_MATCH_OVER: Final = "match_over"
_STALE_TURN: Final = "STALE_TURN"


@dataclass(frozen=True, slots=True)
class MatchResult:
    """How a match the runner started ended.

    :param match_id: The match.
    :param side: The side the bot played.
    :param winner: The side that won the match.
    :param white_points: White's final score.
    :param black_points: Black's final score.
    """

    match_id: str
    side: Side
    winner: Side | None
    white_points: int
    black_points: int

    @property
    def won(self) -> bool:
        """Whether the bot won the match."""
        return self.winner == self.side


class SeenTurns:
    """The highest turn id seen for each match: how a decision is told from a repeat.

    A turn id only grows within a match, so a decision whose id is not above the last
    one seen is a repeat (a ``hello`` or a poll listed it again) or is stale. The table
    keeps the most recently used matches, so that a bot that runs for ever stays small.

    :param capacity: How many matches to remember.
    """

    __slots__ = ("_capacity", "_turns")

    def __init__(self, capacity: int = 1024) -> None:
        """Start with no match seen."""
        self._capacity = capacity
        self._turns: OrderedDict[str, int] = OrderedDict()

    def is_new(self, match_id: str, turn_id: int) -> bool:
        """Tell whether a decision is new, and remember it when it is.

        :param match_id: The decision's match.
        :param turn_id: The decision's turn id.
        """
        seen = self._turns.get(match_id)
        if seen is not None and turn_id <= seen:
            return False
        self._turns[match_id] = turn_id
        self._turns.move_to_end(match_id)
        while len(self._turns) > self._capacity:
            self._turns.popitem(last=False)
        return True

    def forget(self, match_id: str) -> None:
        """Forget a match, once it is over."""
        self._turns.pop(match_id, None)


class BotRunner:
    """Play a bot's decisions through a transport, until stopped or its matches end.

    :param bot: What decides.
    :param api: The Bot API's REST routes: the token's check, starting and reading
        matches.
    :param transport: How decisions come and commands go.
    :param backoff: The wait between attempts to reconnect or to repeat a call.
    :param idle_check: Seconds without news of a match it started before the runner
        reads the match, to see whether it is over.
    :param grace: Seconds that answers in flight get when the runner is stopped.
    :param sleep: Waits; ``asyncio.sleep``, but for tests.
    :param new_command_id: Makes a command's id; :func:`~backgammon_bot.ids.uuid7`, but
        for tests.
    :param jitter: Draws a number in ``[0, 1)`` for the backoff's jitter; but for tests.
    """

    def __init__(  # noqa: PLR0913 (the runner's knobs, all keyword-only and defaulted)
        self,
        bot: Bot,
        api: BotApi,
        transport: Transport,
        *,
        backoff: Backoff | None = None,
        idle_check: float = 1.0,
        grace: float = 5.0,
        sleep: Sleep = asyncio.sleep,
        new_command_id: Callable[[], UUID] = uuid7,
        jitter: Callable[[], float] | None = None,
    ) -> None:
        """Keep the collaborators; nothing runs until a play method is called."""
        self._bot = bot
        self._api = api
        self._transport = transport
        self._backoff = Backoff() if backoff is None else backoff
        self._idle_check = idle_check
        self._grace = grace
        self._sleep = sleep
        self._new_command_id = new_command_id
        self._jitter = random.Random().random if jitter is None else jitter  # noqa: S311
        self._seen = SeenTurns()
        self._answers: set[asyncio.Task[None]] = set()
        self._watchers: set[asyncio.Task[None]] = set()
        self._activity: dict[str, int] = {}
        self._finished: list[MatchResult] = []
        self._bot_id = ""
        self._halted = False
        self._stopping = False
        self._failures = 0
        self._failure: Exception | None = None
        self._wake = asyncio.Event()
        self._link_number = 0
        self._reconnected = asyncio.Event()

    # ------------------------------------------------------------------- the public API

    async def run(self) -> None:
        """Play every decision the server sends, until :meth:`stop` is called.

        It checks the token first (``GET /api/v1/bot/me``), so that a bad one fails at
        once, then connects, reconnects when the connection is lost, and answers.

        :raises TokenRejectedError: If the server does not accept the token, at the
            start or later.
        :raises UnsupportedVersionError: If the server does not speak the protocol
            version the SDK pins.
        :raises CommandRefusedError: If the server refused a command for a reason that
            repeating it cannot mend.
        :raises InvalidChoiceError: If the bot answered with something that is no
            choice.
        """
        async with self._serving():
            while not self._halted:
                await self._wake.wait()
                self._wake.clear()
        self._raise_failure()

    async def play_matches(
        self, request: BotMatchRequest, *, count: int = 1, concurrency: int = 1
    ) -> tuple[MatchResult, ...]:
        """Start matches against a built-in bot and play them until they are over.

        The runner answers every decision the server sends meanwhile, those of other
        matches too.

        :param request: The opponent, by its user id (``bot-random``), and the format.
        :param count: How many matches to play in all.
        :param concurrency: How many to have in progress at once; the server allows 10.
        :return: A result for each match, in the order they ended; fewer when
            :meth:`stop` was called first.
        :raises ValueError: If ``count`` or ``concurrency`` is below 1.
        :raises CommandRefusedError: As :meth:`run` does, or if the server refused to
            start a match (an opponent that is no built-in bot, too many matches).
        """
        if count < 1 or concurrency < 1:
            msg = "a runner plays at least one match, at least one at a time"
            raise ValueError(msg)
        results: list[MatchResult] = []
        started = 0
        async with self._serving():
            while len(results) < count and not self._halted:
                while started < count and started - len(results) < concurrency:
                    match = await self._repeating(
                        lambda: self._api.start_match(request)
                    )
                    _LOGGER.info("started match %s", match.match_id)
                    self._track(match.match_id)
                    started += 1
                await self._wake.wait()
                self._wake.clear()
                results.extend(self._finished)
                self._finished.clear()
        self._raise_failure()
        return tuple(results)

    def stop(self) -> None:
        """Ask the runner to stop.

        No new answer starts, the answers in flight get the grace period, the transport
        closes, and the running call returns.
        """
        self._stopping = True
        self._halt()

    # --------------------------------------------------------------------- the session

    @asynccontextmanager
    async def _serving(self) -> AsyncIterator[None]:
        """Check the token, run the pump, and clean up whatever happens."""
        self._halted = False
        self._stopping = False
        self._failure = None
        self._wake.clear()
        self._bot_id = (await self._api.me()).id
        pump = asyncio.create_task(self._guarded(self._pump))
        try:
            yield
        except BaseException:
            await self._wind_down(pump, grace=0.0)
            raise
        await self._wind_down(pump, grace=self._grace_after_ending())

    def _grace_after_ending(self) -> float:
        """Return the grace answers in flight get: only when the caller stopped the run.

        After a failure, or once the matches asked for are over, what is still in flight
        no longer matters: the commands that ended those matches were applied.
        """
        return self._grace if self._stopping and self._failure is None else 0.0

    async def _wind_down(self, pump: asyncio.Task[None], *, grace: float) -> None:
        """Stop receiving, give the answers in flight ``grace`` seconds, then end."""
        pump.cancel()
        await asyncio.gather(pump, return_exceptions=True)
        answers = tuple(self._answers)
        if answers and grace > 0:
            await asyncio.wait(answers, timeout=grace)
        leftovers = (*self._answers, *self._watchers)
        for task in leftovers:
            task.cancel()
        await asyncio.gather(*leftovers, return_exceptions=True)
        await self._transport.close()

    def _halt(self, failure: Exception | None = None) -> None:
        """End the run, remembering the first failure that did."""
        if failure is not None and self._failure is None:
            self._failure = failure
        self._halted = True
        self._wake.set()

    def _raise_failure(self) -> None:
        """Raise the failure that ended the run, if one did."""
        if self._failure is not None:
            raise self._failure

    async def _guarded(self, work: Callable[[], Awaitable[None]]) -> None:
        """Run a task of the session; its failure ends the run instead of vanishing."""
        try:
            await work()
        except Exception as failure:  # kept, and raised by the caller
            self._halt(failure)

    def _start(
        self, tasks: set[asyncio.Task[None]], work: Callable[[], Awaitable[None]]
    ) -> None:
        """Run ``work`` as a task of the session, in ``tasks`` until it ends."""
        task = asyncio.create_task(self._guarded(work))
        tasks.add(task)
        task.add_done_callback(tasks.discard)

    # --------------------------------------------------------------------- receiving

    async def _pump(self) -> None:
        """Keep a link to the server, and reconnect after the wait its breaking asks."""
        self._failures = 0
        while True:
            try:
                await self._link()
            except TooManyCallsError as limited:
                wait = self._limit_wait(limited, self._failures)
                _LOGGER.warning("the server asks the bot to wait: %s", limited)
            except ConnectionLostError as lost:
                wait = self._delay(self._failures)
                self._failures += 1
                _LOGGER.warning(
                    "the connection was lost (%s): retrying in %.1f s", lost, wait
                )
            await self._transport.close()
            await self._sleep(wait)

    async def _link(self) -> NoReturn:
        """Connect, then receive and hand out decisions until the link breaks."""
        await self._transport.connect()
        self._connected()
        while True:
            decisions = await self._transport.receive()
            self._failures = 0
            await self._take(decisions)

    async def _take(self, decisions: tuple[BotDecision, ...]) -> None:
        """Start an answer for each new decision; a long-poll waits for them first."""
        fresh = 0
        for decision in decisions:
            self._touch(decision.match_id)
            if self._seen.is_new(decision.match_id, decision.turn_id):
                fresh += 1
                self._start(self._answers, partial(self._answer, decision))
            else:
                _LOGGER.debug(
                    "ignoring decision %s of match %s: already seen",
                    decision.turn_id,
                    decision.match_id,
                )
        if self._transport.pushes_decisions:
            return
        # A poll lists every pending decision: asking again before the answers have
        # landed would only list them again, and spend the minute's calls on repeats.
        while self._answers:
            await asyncio.wait(tuple(self._answers))
        if decisions and not fresh:
            await self._sleep(self._idle_check)

    # --------------------------------------------------------------------- answering

    async def _answer(self, decision: BotDecision) -> None:
        """Ask the bot, then send its command until the server has answered it."""
        command = await self._command_for(decision)
        try:
            await self._repeating(
                lambda: self._transport.send(decision.match_id, command)
            )
        except CommandRefusedError as refused:
            if refused.code != _STALE_TURN:
                raise
            _LOGGER.info(
                "the decision %s of match %s had passed",
                decision.turn_id,
                decision.match_id,
            )
        self._touch(decision.match_id)

    async def _command_for(self, decision: BotDecision) -> CommandMessage:
        """Turn a decision into the command the bot answers it with."""
        turn_id = decision.turn_id
        cmd_id = self._new_command_id()
        try:
            match decision.kind:
                case "turn":
                    if (
                        "offer_double" in decision.actions
                        and await self._bot.offer_double(decision)
                    ):
                        return OfferDoubleMessage(
                            type="offer_double", cmd_id=cmd_id, turn_id=turn_id
                        )
                    return RollMessage(type="roll", cmd_id=cmd_id, turn_id=turn_id)
                case "play":
                    play = await self._bot.choose_play(decision)
                    if play not in (decision.plays or ()):
                        msg = f"the bot chose a play that is not legal here: {play}"
                        raise InvalidChoiceError(msg)
                    return SubmitPlayMessage(
                        type="submit_play",
                        cmd_id=cmd_id,
                        turn_id=turn_id,
                        play_id=play.id,
                    )
                case "double":
                    return RespondDoubleMessage(
                        type="respond_double",
                        cmd_id=cmd_id,
                        turn_id=turn_id,
                        response=await self._bot.respond_to_double(decision),
                    )
                case "resignation":
                    return RespondResignMessage(
                        type="respond_resign",
                        cmd_id=cmd_id,
                        turn_id=turn_id,
                        accept=await self._bot.respond_to_resignation(decision),
                    )
                case "next_game":  # pragma: no branch - every kind is matched above
                    await self._bot.next_game(decision)
                    return ReadyMessage(type="ready", cmd_id=cmd_id, turn_id=turn_id)
        except ValidationError as invalid:
            msg = f"no valid answer to a {decision.kind} decision: {invalid}"
            raise InvalidChoiceError(msg) from invalid

    async def _repeating[T](self, call: Callable[[], Awaitable[T]]) -> T:
        """Make a call, and again, as the server allows, until it answers.

        A lost connection waits the backoff; a limit waits what the server said. A
        refusal and every other error go to the caller.
        """
        failures = 0
        while True:
            link = self._link_number
            try:
                return await call()
            except TooManyCallsError as limited:
                await self._sleep(self._limit_wait(limited, failures))
            except ConnectionLostError as lost:
                wait = self._delay(failures)
                failures += 1
                _LOGGER.warning(
                    "a call failed (%s): trying again in %.1f s", lost, wait
                )
                await self._until_reconnected(link, wait)

    async def _until_reconnected(self, link: int, wait: float) -> None:
        """Wait out a backoff, or less: a new connection is the moment to send again.

        A command that met a lost connection is resent as soon as the pump has
        reconnected, ahead of any decision the new connection brings, not after a wait
        that was chosen before anyone knew how long the outage would last.

        :param link: The number of the connection the failed call used.
        :param wait: The backoff, in seconds.
        """
        if self._link_number != link:
            return
        pause = asyncio.ensure_future(self._sleep(wait))
        reconnected = asyncio.ensure_future(self._reconnected.wait())
        try:
            await asyncio.wait(
                (pause, reconnected), return_when=asyncio.FIRST_COMPLETED
            )
        finally:
            pause.cancel()
            reconnected.cancel()
            await asyncio.gather(pause, reconnected, return_exceptions=True)

    def _connected(self) -> None:
        """Note that a new connection is open, and wake the calls that wait for one."""
        self._link_number += 1
        opened, self._reconnected = self._reconnected, asyncio.Event()
        opened.set()

    def _delay(self, failures: int) -> float:
        """Return the backoff after ``failures`` failures in a row."""
        return self._backoff.delay(failures, self._jitter())

    def _limit_wait(self, limited: TooManyCallsError, failures: int) -> float:
        """Return how long a limit asks to wait: the server's word, else the backoff."""
        if limited.retry_after is not None:
            return limited.retry_after
        return self._delay(failures)

    # --------------------------------------------------------------------- matches

    def _track(self, match_id: str) -> None:
        """Watch a match the runner started, to tell when it is over."""
        self._activity[match_id] = 0
        self._start(self._watchers, partial(self._watch, match_id))

    def _touch(self, match_id: str) -> None:
        """Note that something happened in a match the runner watches."""
        if match_id in self._activity:
            self._activity[match_id] += 1

    async def _watch(self, match_id: str) -> None:
        """Read a match that has been quiet, until it is over, then report it."""
        while True:
            seen = self._activity[match_id]
            await self._sleep(self._idle_check)
            if self._activity[match_id] != seen:
                continue
            match = await self._repeating(lambda: self._api.match(match_id))
            if match.state.phase == _MATCH_OVER:
                self._report(match)
                return

    def _report(self, match: MatchSnapshot) -> None:
        """Record a finished match's result and wake the caller that waits for it."""
        side: Side = "white" if match.seats.white.id == self._bot_id else "black"
        score = match.state.score
        self._finished.append(
            MatchResult(
                match_id=match.match_id,
                side=side,
                winner=match.state.winner,
                white_points=score.white,
                black_points=score.black,
            )
        )
        del self._activity[match.match_id]
        self._seen.forget(match.match_id)
        _LOGGER.info("match %s is over", match.match_id)
        self._wake.set()
