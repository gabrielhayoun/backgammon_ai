"""The server benchmark's two measurements on a running server (BG-75).

:func:`run_matches` plays a number of matches at once, each a guest against the Random
bot, and reports the commands' round trips, the throughput and the memory.
:func:`run_catch_up` measures a reconnect that catches up 200 events, the bound of
ADR-005, with and without other matches in play. Both start their own server
(:func:`~bench_process.serving`), over the store they are given, play a first match
that starts the pool's workers, and read the server's memory before and after.

A match is played in four steps so that the memory has a meaning:

1. every guest and match is made, the sockets open and each guest has said ``hello``:
   the matches are *open*, idle, and their footprint is read;
2. a gate releases every guest at once, and the matches play, with the server's
   footprint read every quarter of a second (its *peak*);
3. when the last match is over and its socket closed, the footprint is read again: for
   the in-memory store, what the finished matches keep;
4. the server's own counters are scraped from ``/metrics``: the bot's decisions, the
   fallbacks, the commands.
"""

import asyncio
import time
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Final, Literal

import httpx2
from prometheus_client.parser import text_string_to_metric_families

from bench_errors import BenchmarkError
from bench_guest import (
    CommandMix,
    Gate,
    Guest,
    MatchOutcome,
    Samples,
    Site,
    hello,
    open_socket,
    play_match,
    start_guest,
    start_match,
)
from bench_process import BenchServer, Footprint, serving
from bench_stats import Summary, summarise

__all__ = [
    "CatchUpResult",
    "CatchUpRun",
    "Counters",
    "MatchesRun",
    "Store",
    "read_counters",
    "run_catch_up",
    "run_matches",
]

CATCH_UP_EVENTS: Final = 200
"""The most events a reconnect is caught up with, one by one (ADR-005)."""

_SETTLE: Final = 1.0
"""Seconds the server rests before its memory is read."""

_SAMPLE_EVERY: Final = 0.25
_TIMEOUT: Final = 60.0
_ENOUGH_EVENTS: Final = CATCH_UP_EVENTS + 1
_LONG_MATCH: Final = 7
"""Points of the match that is reconnected to: long enough to outlast its 200 events."""
_ATTEMPTS: Final = 5


@dataclass(frozen=True, slots=True)
class Store:
    """Where the server keeps its data.

    :param name: ``memory`` or ``postgresql``.
    :param database_url: ``BG_DATABASE_URL`` for PostgreSQL; none for memory.
    """

    name: Literal["memory", "postgresql"]
    database_url: str | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True)
class Counters:
    """What the server counted, from ``/metrics``.

    :param bot_decisions: How many decisions the built-in bots' agents made.
    :param fallbacks: How many of them the fallback made.
    :param bot_seconds: The time those decisions took together.
    :param commands: The commands applied, the bots' included.
    """

    bot_decisions: int
    fallbacks: int
    bot_seconds: float
    commands: int


def read_counters(text: str) -> Counters:
    """Read the server's counters from the text of ``GET /metrics``."""
    totals: dict[str, float] = defaultdict(float)
    for family in text_string_to_metric_families(text):
        for sample in family.samples:
            totals[sample.name] += sample.value
    return Counters(
        bot_decisions=int(totals["backgammon_bot_decision_seconds_count"]),
        fallbacks=int(totals["backgammon_bot_fallbacks_total"]),
        bot_seconds=totals["backgammon_bot_decision_seconds_sum"],
        commands=int(totals["backgammon_commands_total"]),
    )


async def _scrape(http: httpx2.AsyncClient, server: BenchServer) -> Counters:
    """Scrape the server's ``/metrics`` with its token."""
    answer = await http.get(
        "/metrics", headers={"Authorization": f"Bearer {server.token}"}
    )
    if answer.status_code != httpx2.codes.OK:
        msg = f"/metrics answered {answer.status_code}"
        raise BenchmarkError(msg)
    return read_counters(answer.text)


@dataclass(frozen=True, slots=True)
class MatchesRun:
    """The result of playing some matches at once on one server.

    :param store: ``memory`` or ``postgresql``.
    :param matches: How many matches were played at once.
    :param length: The matches' length in points.
    :param think: Seconds each guest waited before a command.
    :param wall: Seconds from the gate's release to the last match's end.
    :param commands: Commands answered with an ``ack``, repeats included.
    :param refused: Commands the server refused (a run with one fails, so it is 0).
    :param round_trip: Every command's round trip.
    :param by_action: The round trip of each command type.
    :param replies: A play's time to the guest's next decision, the bot's turn included.
    :param baseline: The footprint after the first match, before the others.
    :param opened: The footprint with every match open and idle.
    :param peak: The largest server and total footprints seen while they played.
    :param end: The footprint once every match is over and its socket closed.
    :param driver_cpu: The share of one processor the benchmark's own client used.
    :param server_cpu: The share of one processor the server process used.
    :param counters: The server's counters after the run, less those before it.
    """

    store: str
    matches: int
    length: int
    think: float
    wall: float
    commands: int
    refused: int
    round_trip: Summary
    by_action: dict[str, Summary]
    replies: Summary
    baseline: Footprint
    opened: Footprint
    peak: Footprint
    end: Footprint
    driver_cpu: float
    server_cpu: float
    counters: Counters

    @property
    def throughput(self) -> float:
        """Commands answered a second, over the time the matches played."""
        return self.commands / self.wall

    @property
    def open_per_match_mib(self) -> float:
        """The server process's growth a match costs while it is open, in MiB."""
        return (self.opened.server_mib - self.baseline.server_mib) / self.matches

    @property
    def played_per_match_mib(self) -> float:
        """The server process's peak growth a match costs while it plays, in MiB."""
        return (self.peak.server_mib - self.baseline.server_mib) / self.matches

    @property
    def kept_per_match_mib(self) -> float:
        """What a finished match still holds in the server process, in MiB."""
        return (self.end.server_mib - self.baseline.server_mib) / self.matches

    @property
    def fallback_share(self) -> float:
        """The share of the bot's decisions that the fallback made."""
        decisions = self.counters.bot_decisions
        return self.counters.fallbacks / decisions if decisions else 0.0


class _Peak:
    """The largest footprints seen while the matches play."""

    def __init__(self) -> None:
        """Start with nothing seen."""
        self.total: Footprint | None = None
        self.server_kib = 0

    def note(self, reading: Footprint) -> None:
        """Keep the reading if it is the largest total, and its server if largest."""
        if self.total is None or reading.total_kib > self.total.total_kib:
            self.total = reading
        self.server_kib = max(self.server_kib, reading.server_kib)

    def footprint(self) -> Footprint:
        """Return the largest server alone, with the workers of the largest total."""
        if self.total is None:
            msg = "no footprint was read while the matches played"
            raise BenchmarkError(msg)
        return Footprint(
            server_kib=self.server_kib,
            workers_kib=self.total.workers_kib,
            workers=self.total.workers,
        )


async def _sample_peak(server: BenchServer, peak: _Peak) -> None:
    """Read the footprint every quarter of a second, until cancelled."""
    while True:
        peak.note(await server.footprint())
        await asyncio.sleep(_SAMPLE_EVERY)


async def _first_match(site: Site, length: int) -> None:
    """Play one match to its end, which starts the pool's workers."""
    guest = await start_guest(site)
    match_id = await start_match(site, guest, length=length)
    await play_match(site, guest, match_id, samples=Samples())


async def run_matches(  # noqa: PLR0913
    store: Store,
    *,
    matches: int,
    length: int,
    think: float,
    port: int,
    seed: int,
    pool_workers: int,
    mix: CommandMix | None = None,
) -> MatchesRun:
    """Play ``matches`` matches at once on a new server, and measure.

    :param store: The store the server keeps its data in.
    :param matches: How many matches are played at once, each by its own guest.
    :param length: The matches' length in points.
    :param think: Seconds each guest waits before each command, give or take half.
    :param port: The loopback port of the server.
    :param seed: The seed of the server's dice.
    :param pool_workers: ``BG_POOL_WORKERS``.
    :param mix: The commands the guests send.
    :raises BenchmarkError: If a command is refused, or a match does not finish.
    """
    async with (
        serving(
            port=port,
            seed=seed,
            pool_workers=pool_workers,
            database_url=store.database_url,
        ) as server,
        httpx2.AsyncClient(base_url=server.url, timeout=_TIMEOUT) as http,
    ):
        site = Site(http, server.origin)
        await _first_match(site, length)
        await asyncio.sleep(_SETTLE)
        baseline = await server.footprint()
        before = await _scrape(http, server)
        prepared = await asyncio.gather(
            *(_prepare(site, length) for _ in range(matches))
        )
        samples = Samples()
        gate = Gate(matches)
        players = [
            asyncio.create_task(
                play_match(
                    site,
                    guest,
                    match_id,
                    samples=samples,
                    mix=mix,
                    think=think,
                    seed=number,
                    gate=gate,
                )
            )
            for number, (guest, match_id) in enumerate(prepared)
        ]
        try:
            await _until_all_wait(gate, players)
            await asyncio.sleep(_SETTLE)
            opened = await server.footprint()
            peak = _Peak()
            sampler = asyncio.create_task(_sample_peak(server, peak))
            server_before = await server.cpu_seconds()
            cpu_before, started = time.process_time(), time.perf_counter()
            gate.release.set()
            await asyncio.gather(*players)
            wall = time.perf_counter() - started
            cpu = (time.process_time() - cpu_before) / wall
            server_cpu = ((await server.cpu_seconds()) - server_before) / wall
            sampler.cancel()
            await asyncio.gather(sampler, return_exceptions=True)
        finally:
            for player in players:
                player.cancel()
        await asyncio.sleep(_SETTLE)
        end = await server.footprint()
        after = await _scrape(http, server)
    return MatchesRun(
        store=store.name,
        matches=matches,
        length=length,
        think=think,
        wall=wall,
        commands=samples.commands,
        refused=samples.refused,
        round_trip=summarise(samples.every_round_trip()),
        by_action={
            name: summarise(times) for name, times in samples.round_trips.items()
        },
        replies=summarise(samples.replies),
        baseline=baseline,
        opened=opened,
        peak=peak.footprint(),
        end=end,
        driver_cpu=cpu,
        server_cpu=server_cpu,
        counters=Counters(
            bot_decisions=after.bot_decisions - before.bot_decisions,
            fallbacks=after.fallbacks - before.fallbacks,
            bot_seconds=after.bot_seconds - before.bot_seconds,
            commands=after.commands - before.commands,
        ),
    )


async def _prepare(site: Site, length: int) -> tuple[Guest, str]:
    """Make a guest and start its match."""
    guest = await start_guest(site)
    return guest, await start_match(site, guest, length=length)


async def _until_all_wait(
    gate: Gate, players: Sequence[asyncio.Task[MatchOutcome]]
) -> None:
    """Wait until every guest is at the gate, or one of them fails."""
    waiting = asyncio.create_task(gate.all_here.wait())
    done, _ = await asyncio.wait(
        [waiting, *players], return_when=asyncio.FIRST_COMPLETED, timeout=_TIMEOUT
    )
    if waiting not in done:
        waiting.cancel()
        for finished in done:
            finished.result()  # raises the guest's failure
        msg = "the matches did not all open in time"
        raise BenchmarkError(msg)


@dataclass(frozen=True, slots=True)
class CatchUpResult:
    """One kind of reconnect, probed several times.

    :param name: ``nothing missed``, ``200 events`` or ``snapshot``.
    :param missed: How many events the client had missed.
    :param messages: The frames the server sent between ``hello`` and ``presence``.
    :param kibibytes: Their size together.
    :param connect: Opening the socket, up to the handshake's end.
    :param catch_up: ``hello`` sent to ``presence`` received: the catch-up.
    :param ready: Starting to connect to the board's decision received.
    """

    name: str
    missed: int
    messages: int
    kibibytes: float
    connect: Summary
    catch_up: Summary
    ready: Summary


@dataclass(frozen=True, slots=True)
class CatchUpRun:
    """Reconnects of a match, on one server.

    :param store: ``memory`` or ``postgresql``.
    :param load: How many other matches were played while it was probed.
    :param probes: How many reconnects of each kind.
    :param match_events: The events of the match that was reconnected to.
    :param results: Each kind of reconnect.
    """

    store: str
    load: int
    probes: int
    match_events: int
    results: tuple[CatchUpResult, ...]


def _text(frame: str | bytes) -> str:
    """Return a frame as text."""
    return frame if isinstance(frame, str) else frame.decode()


async def _probe(
    site: Site, guest: Guest, match_id: str, last_seq: int
) -> tuple[float, float, float, int, int]:
    """Reconnect once: return the times and the size of what the server sent.

    The frames are counted, not read: the time is the server's and the network's, not
    the client's parsing, which a real client pays too but not in this figure.
    """
    started = time.perf_counter()
    async with open_socket(site, guest, match_id) as socket:
        connected = time.perf_counter()
        await socket.send(hello(last_seq))
        frames = size = 0
        text = _text(await asyncio.wait_for(socket.recv(), _TIMEOUT))
        while not text.startswith('{"type":"presence"'):
            frames += 1
            size += len(text)
            text = _text(await asyncio.wait_for(socket.recv(), _TIMEOUT))
        caught_up = time.perf_counter()
        text = _text(await asyncio.wait_for(socket.recv(), _TIMEOUT))
        while not text.startswith('{"type":"decision_required"'):
            text = _text(await asyncio.wait_for(socket.recv(), _TIMEOUT))
        ready = time.perf_counter()
    return connected - started, caught_up - connected, ready - started, frames, size


@dataclass(frozen=True, slots=True)
class _Reconnect:
    """A kind of reconnect to probe: what the client says it has seen."""

    name: str
    last_seq: int
    missed: int


async def _probes(
    site: Site, guest: Guest, match_id: str, kind: _Reconnect, probes: int
) -> CatchUpResult:
    """Probe one kind of reconnect ``probes`` times."""
    readings = []
    for _ in range(probes):
        readings.append(await _probe(site, guest, match_id, kind.last_seq))
        await asyncio.sleep(0.02)
    return CatchUpResult(
        name=kind.name,
        missed=kind.missed,
        messages=readings[0][3],
        kibibytes=readings[0][4] / 1024,
        connect=summarise(reading[0] for reading in readings),
        catch_up=summarise(reading[1] for reading in readings),
        ready=summarise(reading[2] for reading in readings),
    )


async def run_catch_up(  # noqa: PLR0913
    store: Store,
    *,
    load: int,
    probes: int,
    length: int,
    port: int,
    seed: int,
    pool_workers: int,
) -> CatchUpRun:
    """Measure a reconnect that catches up 200 events, on a new server.

    A guest plays a long match to its first decision at ``seq`` 201 or later: the log
    then holds more events than a reconnect catches up one by one, and the match rests,
    awaiting the guest. New sockets of the same guest say ``hello`` with the
    ``seq`` that misses 200 events, with the current one (nothing missed) and with 0
    (more than 200 missed: the server sends one snapshot).

    :param store: The store the server keeps its data in.
    :param load: How many other matches are played at once while the probes run.
    :param probes: How many reconnects of each kind.
    :param length: The matches' length in points.
    :param port: The loopback port of the server.
    :param seed: The seed of the server's dice.
    :param pool_workers: ``BG_POOL_WORKERS``.
    :raises BenchmarkError: If no match lasts 201 events.
    """
    async with (
        serving(
            port=port,
            seed=seed,
            pool_workers=pool_workers,
            database_url=store.database_url,
        ) as server,
        httpx2.AsyncClient(base_url=server.url, timeout=_TIMEOUT) as http,
    ):
        site = Site(http, server.origin)
        await _first_match(site, length)
        guest, match_id, seq = await _resting_match(site)
        noise = [asyncio.create_task(_keep_playing(site, length)) for _ in range(load)]
        try:
            await asyncio.sleep(_SETTLE if load else 0)
            latest = seq
            kinds = (
                _Reconnect("nothing missed", last_seq=latest, missed=0),
                _Reconnect(
                    "200 events",
                    last_seq=latest - CATCH_UP_EVENTS,
                    missed=CATCH_UP_EVENTS,
                ),
                _Reconnect("snapshot", last_seq=0, missed=latest),
            )
            results = tuple(
                [await _probes(site, guest, match_id, kind, probes) for kind in kinds]
            )
        finally:
            for task in noise:
                task.cancel()
            await asyncio.gather(*noise, return_exceptions=True)
    return CatchUpRun(
        store=store.name,
        load=load,
        probes=probes,
        match_events=seq,
        results=results,
    )


async def _resting_match(site: Site) -> tuple[Guest, str, int]:
    """Play a long match to a decision after its 200th event, and leave it at rest.

    :return: The guest, the match, and the ``seq`` of the decision it rests at.
    :raises BenchmarkError: If match after match ends before that.
    """
    for _ in range(_ATTEMPTS):
        guest = await start_guest(site)
        match_id = await start_match(site, guest, length=_LONG_MATCH)
        outcome = await play_match(
            site, guest, match_id, samples=Samples(), stop_at_seq=_ENOUGH_EVENTS
        )
        if not outcome.finished:
            return guest, match_id, outcome.seq
    msg = f"{_ATTEMPTS} matches in a row ended before {_ENOUGH_EVENTS} events"
    raise BenchmarkError(msg)


async def _keep_playing(site: Site, length: int) -> None:
    """Play match after match, as background load, until cancelled."""
    samples = Samples()
    while True:
        guest, match_id = await _prepare(site, length)
        await play_match(site, guest, match_id, samples=samples)
