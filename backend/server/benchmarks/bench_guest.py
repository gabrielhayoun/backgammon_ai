"""A guest that plays a match on the real server, and times its commands (BG-75).

The benchmark's client speaks the protocol a browser speaks (see
``.knowledge/02-protocol/``): it makes a guest (``POST /api/v1/guest-sessions``),
starts a match against the Random bot (``POST /api/v1/matches``), opens the match's
WebSocket with the session cookie and the page's ``Origin``, says ``hello``, and
answers every ``decision_required`` with a command from a fixed mix
(:class:`CommandMix`):

- ``roll`` when the decision is a turn's start, and ``offer_double`` instead on every
  eighth turn where the cube may be turned (the Random bot always takes);
- ``submit_play`` with a leaf of the roll's graph, the play id rotating with the
  guest's command count, so that the plays differ without a policy;
- every tenth command sent again right after its ``ack``, which the server answers as a
  duplicate: the path of a client that lost an answer and sends the command again.

A command's **round trip** is the time from sending its frame to the ``ack`` that
carries its ``cmd_id``: the events come before the ``ack``, so it is the time a person
waits for the board to take their move. A play's **reply** is the time from sending it
to the guest's next decision, which includes the bot's whole turn in the process pool.
The client runs one command at a time, as the protocol has a connection do, and its
choices depend on nothing but the decision, so a seed of the server's dice names the
match's rolls.
"""

import asyncio
import random
import re
import secrets
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field, replace
from typing import Final

import httpx2
from websockets.asyncio.client import ClientConnection, connect

from backgammon_protocol import (
    AckMessage,
    CommandMessage,
    DecisionRequiredMessage,
    ErrorMessage,
    EventMessage,
    HelloMessage,
    OfferDoubleMessage,
    ReadyMessage,
    RespondDoubleMessage,
    RespondResignMessage,
    RollMessage,
    SubmitPlayMessage,
    parse_server_message,
)
from bench_errors import BenchmarkError

__all__ = [
    "PROTOCOL_VERSION",
    "CommandMix",
    "Gate",
    "Guest",
    "MatchOutcome",
    "Samples",
    "Site",
    "hello",
    "new_command_id",
    "open_socket",
    "play_match",
    "start_guest",
    "start_match",
]

PROTOCOL_VERSION: Final = 2
"""The protocol version ``hello`` names."""

OPPONENT: Final = "bot-random"
"""The bot every benchmark match is played against."""

MAX_MESSAGE: Final = 16 * 1024 * 1024
"""The largest frame the client accepts: a snapshot is far smaller."""

_COOKIE: Final = re.compile(r"bg_session=([^;]+)")
_MILLISECOND_BITS: Final = (1 << 48) - 1
_REQUEST_TIMEOUT: Final = 30.0
_IDLE_TIMEOUT: Final = 120.0
"""Seconds a match may be silent before the benchmark calls it stuck."""


def new_command_id() -> uuid.UUID:
    """Return a command id: a UUID of version 7."""
    milliseconds = int(time.time() * 1000) & _MILLISECOND_BITS
    value = (
        milliseconds << 80
        | 0x7 << 76
        | secrets.randbits(12) << 64
        | 0b10 << 62
        | secrets.randbits(62)
    )
    return uuid.UUID(int=value)


@dataclass(frozen=True, slots=True)
class Site:
    """Where the server is, and how a client reaches it.

    :param http: A client for its REST API, based at its URL.
    :param origin: The page origin the server admits.
    """

    http: httpx2.AsyncClient
    origin: str

    @property
    def socket_url(self) -> str:
        """The base of the match sockets: ``ws://`` and the server's host."""
        return str(self.http.base_url).replace("http://", "ws://", 1).rstrip("/")


@dataclass(frozen=True, slots=True)
class Guest:
    """A guest the server knows, by its session cookie.

    :param cookie: The ``Cookie`` header's value that names its session.
    """

    cookie: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class CommandMix:
    """The fixed mix of commands a guest sends.

    :param double_every: Offer a double on every ``double_every``-th turn at which the
        cube may be turned; ``0`` never.
    :param duplicate_every: Send every ``duplicate_every``-th command a second time;
        ``0`` never.
    """

    double_every: int = 8
    duplicate_every: int = 10

    def doubles(self, turns: int) -> bool:
        """Say whether the ``turns``-th turn (from 1) offers a double."""
        return self.double_every > 0 and turns % self.double_every == 0

    def repeats(self, commands: int) -> bool:
        """Say whether the ``commands``-th command (from 1) is sent again."""
        return self.duplicate_every > 0 and commands % self.duplicate_every == 0


@dataclass(slots=True)
class Samples:
    """What the guests measured: times in seconds, and counts.

    :param round_trips: Each command's round trip, by the command's type; the second
        send of a command is under ``duplicate``.
    :param replies: Each play's time to the guest's next decision.
    :param refused: How many commands the server answered with an error.
    """

    round_trips: dict[str, list[float]] = field(
        default_factory=lambda: defaultdict(list)
    )
    replies: list[float] = field(default_factory=list)
    refused: int = 0

    @property
    def commands(self) -> int:
        """How many commands were answered with an ``ack``, repeats included."""
        return sum(len(times) for times in self.round_trips.values())

    def every_round_trip(self) -> list[float]:
        """Return the round trips of every command, whatever its type."""
        return [time_ for times in self.round_trips.values() for time_ in times]


@dataclass(frozen=True, slots=True)
class MatchOutcome:
    """How a match ended for the client that played it.

    :param match_id: The match.
    :param seq: The ``seq`` of the last event the client saw.
    :param finished: Whether the match was over; ``False`` when the client stopped at
        the ``seq`` it was asked to stop at.
    """

    match_id: str
    seq: int
    finished: bool


class Gate:
    """Holds the guests at their first decision until all of them are there.

    The benchmark reads the server's memory while every match is open and idle, then
    lets them all play at once.

    :param guests: How many guests wait.
    """

    def __init__(self, guests: int) -> None:
        """Wait for ``guests`` arrivals."""
        self._expected = guests
        self._arrived = 0
        self.all_here = asyncio.Event()
        self.release = asyncio.Event()

    async def wait(self) -> None:
        """Arrive, and wait until :attr:`release` is set."""
        self._arrived += 1
        if self._arrived >= self._expected:
            self.all_here.set()
        await self.release.wait()


async def start_guest(site: Site) -> Guest:
    """Make a guest: ``POST /api/v1/guest-sessions``, and keep its session cookie.

    :raises BenchmarkError: If the server refuses.
    """
    response = await site.http.post(
        "/api/v1/guest-sessions", headers={"Origin": site.origin}
    )
    found = _COOKIE.search(response.headers.get("set-cookie", ""))
    if response.status_code != httpx2.codes.CREATED or found is None:
        msg = f"a guest was refused: {response.status_code} {response.text[:200]}"
        raise BenchmarkError(msg)
    return Guest(cookie=f"bg_session={found.group(1)}")


async def start_match(site: Site, guest: Guest, *, length: int) -> str:
    """Start a match to ``length`` points against the Random bot.

    :return: The match's id.
    :raises BenchmarkError: If the server refuses.
    """
    response = await site.http.post(
        "/api/v1/matches",
        json={
            "opponent": OPPONENT,
            "format": {"type": "match", "length": length},
            "difficulty": None,
        },
        headers={"Origin": site.origin, "Cookie": guest.cookie},
    )
    if response.status_code != httpx2.codes.CREATED:
        msg = f"a match was refused: {response.status_code} {response.text[:200]}"
        raise BenchmarkError(msg)
    match_id: str = response.json()["match_id"]
    return match_id


def open_socket(site: Site, guest: Guest, match_id: str) -> connect:
    """Return the connection to a match's socket, as a browser opens it.

    Use it as ``async with``: it carries the cookie and the page's ``Origin``.
    """
    return connect(
        f"{site.socket_url}/ws/matches/{match_id}",
        additional_headers={"Cookie": guest.cookie},
        origin=site.origin,  # type: ignore[arg-type]
        max_size=MAX_MESSAGE,
        open_timeout=_REQUEST_TIMEOUT,
    )


def hello(last_seq: int) -> str:
    """Return the ``hello`` frame of a client that has applied up to ``last_seq``."""
    return HelloMessage(
        type="hello", protocol_version=PROTOCOL_VERSION, last_seq=last_seq
    ).model_dump_json()


@dataclass(slots=True)
class _Sent:
    """A command that was sent, and the times it is measured by."""

    cmd_id: uuid.UUID
    frame: str
    action: str
    turn_id: int
    started: float = 0.0
    duplicate: bool = False
    acked: bool = False
    replied: bool = False


def choose(
    decision: DecisionRequiredMessage, *, turns: int, commands: int, mix: CommandMix
) -> CommandMessage:
    """Return the command that answers a decision.

    :param decision: The decision the guest owes.
    :param turns: How many turns the guest has started, this one included.
    :param commands: How many commands the guest has sent before this one.
    :param mix: The mix.
    :raises BenchmarkError: If a play decision has no graph.
    """
    cmd_id, turn_id = new_command_id(), decision.turn_id
    match decision.kind:
        case "turn":
            if "offer_double" in decision.actions and mix.doubles(turns):
                return OfferDoubleMessage(
                    type="offer_double", cmd_id=cmd_id, turn_id=turn_id
                )
            return RollMessage(type="roll", cmd_id=cmd_id, turn_id=turn_id)
        case "play":
            if decision.graph is None:
                msg = "a play decision came without its graph"
                raise BenchmarkError(msg)
            plays = decision.graph.plays
            return SubmitPlayMessage(
                type="submit_play",
                cmd_id=cmd_id,
                turn_id=turn_id,
                play_id=plays[commands % len(plays)].id,
            )
        case "double":
            return RespondDoubleMessage(
                type="respond_double", cmd_id=cmd_id, turn_id=turn_id, response="take"
            )
        case "resignation":
            return RespondResignMessage(
                type="respond_resign", cmd_id=cmd_id, turn_id=turn_id, accept=False
            )
        case "next_game":
            return ReadyMessage(type="ready", cmd_id=cmd_id, turn_id=turn_id)


class _Player:
    """One guest's side of a match: what it has seen, and what it does next."""

    def __init__(  # noqa: PLR0913
        self,
        socket: ClientConnection,
        *,
        match_id: str,
        samples: Samples,
        mix: CommandMix,
        think: float,
        seed: int,
        gate: Gate | None,
        stop_at_seq: int | None,
        command_limit: int | None,
    ) -> None:
        """Keep the socket, the options and the recorder; nothing is sent yet."""
        self.socket = socket
        self.match_id = match_id
        self.samples = samples
        self.mix = mix
        self.think = think
        self.pace = random.Random(seed)  # noqa: S311 (a reproducible pace)
        self.gate = gate
        self.stop_at_seq = stop_at_seq
        self.command_limit = command_limit
        self.commands = 0
        self.turns = 0
        self.seq = 0
        self.answered_turn = -1
        self.sent: _Sent | None = None
        self.pending: DecisionRequiredMessage | None = None

    async def run(self) -> MatchOutcome:
        """Say hello, then read and answer until the match is over or a stop is due."""
        await self.socket.send(hello(0))
        while True:
            try:
                raw = await asyncio.wait_for(self.socket.recv(), _IDLE_TIMEOUT)
            except TimeoutError as error:
                msg = f"match {self.match_id}: nothing for {_IDLE_TIMEOUT:.0f} s"
                raise BenchmarkError(msg) from error
            arrived = time.perf_counter()
            message = parse_server_message(raw)
            if isinstance(message, EventMessage):
                self.seq = message.seq
                if message.state.phase == "match_over":
                    return MatchOutcome(self.match_id, self.seq, finished=True)
            else:
                await self._take(message, arrived)
            outcome = await self._act()
            if outcome is not None:
                return outcome

    async def _take(self, message: object, arrived: float) -> None:
        """Note a decision, an answer or a refusal; other messages say nothing to do."""
        sent = self.sent
        if isinstance(message, DecisionRequiredMessage):
            self.pending = message
            if sent and not sent.replied and message.turn_id > sent.turn_id:
                sent.replied = True
                if sent.action == "submit_play" and not sent.duplicate:
                    self.samples.replies.append(arrived - sent.started)
        elif isinstance(message, AckMessage) and sent and message.cmd_id == sent.cmd_id:
            sent.acked = True
            name = "duplicate" if sent.duplicate else sent.action
            self.samples.round_trips[name].append(arrived - sent.started)
            if message.duplicate != sent.duplicate:
                msg = f"match {self.match_id}: a command's duplicate flag is wrong"
                raise BenchmarkError(msg)
            if not sent.duplicate and self.mix.repeats(self.commands):
                await self._send(replace(sent, duplicate=True, acked=False))
        elif isinstance(message, ErrorMessage):
            self.samples.refused += 1
            msg = f"match {self.match_id}: {message.code}: {message.message}"
            raise BenchmarkError(msg)

    async def _act(self) -> MatchOutcome | None:
        """Answer the decision the guest owes, unless it must wait or stop."""
        decision = self.pending
        if (self.sent is not None and not self.sent.acked) or decision is None:
            return None
        if decision.turn_id <= self.answered_turn:
            return None
        if self.stop_at_seq is not None and decision.turn_id >= self.stop_at_seq:
            return MatchOutcome(self.match_id, decision.turn_id, finished=False)
        if self.gate is not None:
            gate, self.gate = self.gate, None
            await gate.wait()
        if self.command_limit is not None and self.commands >= self.command_limit:
            return MatchOutcome(self.match_id, self.seq, finished=False)
        if self.think > 0:
            await asyncio.sleep(self.think * self.pace.uniform(0.5, 1.5))
        if decision.kind == "turn":
            self.turns += 1
        command = choose(
            decision, turns=self.turns, commands=self.commands, mix=self.mix
        )
        self.commands += 1
        self.answered_turn = decision.turn_id
        await self._send(
            _Sent(
                command.cmd_id,
                command.model_dump_json(),
                command.type,
                decision.turn_id,
            )
        )
        return None

    async def _send(self, sent: _Sent) -> None:
        """Send a command's frame, and start the clock of its round trip."""
        self.sent = sent
        sent.started = time.perf_counter()
        await self.socket.send(sent.frame)


async def play_match(  # noqa: PLR0913
    site: Site,
    guest: Guest,
    match_id: str,
    *,
    samples: Samples,
    mix: CommandMix | None = None,
    think: float = 0.0,
    seed: int = 0,
    gate: Gate | None = None,
    stop_at_seq: int | None = None,
    command_limit: int | None = None,
) -> MatchOutcome:
    """Play a match on its socket until it is over, or until a stop is asked for.

    :param site: The server.
    :param guest: The guest that holds White's seat.
    :param match_id: The match.
    :param samples: Where the times are recorded.
    :param mix: The commands to send; :class:`CommandMix`'s defaults unless given.
    :param think: Seconds to wait before each command, as a person would: each wait
        is drawn between half and one and a half times this, from a generator seeded
        with ``seed``, so that guests released together do not stay in step.
    :param seed: The seed of that generator: the guest's own number, so that a run
        repeats.
    :param gate: Where to wait, at the first decision, for the other guests.
    :param stop_at_seq: Stop, answering nothing, at the first decision at or after this
        ``seq``; the match is then at rest, awaiting this guest.
    :param command_limit: Stop after this many commands (a smoke test's), whatever
        the match; ``None`` plays the match out.
    :raises BenchmarkError: If the server answers a command with an error, or says
        nothing for too long.
    """
    async with open_socket(site, guest, match_id) as socket:
        player = _Player(
            socket,
            match_id=match_id,
            samples=samples,
            mix=CommandMix() if mix is None else mix,
            think=think,
            seed=seed,
            gate=gate,
            stop_at_seq=stop_at_seq,
            command_limit=command_limit,
        )
        return await player.run()
