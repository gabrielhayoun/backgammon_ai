"""The round-robin: every pair of a list of bots plays matches, over worker processes.

A :class:`RoundRobin` plays each pair of the listed bots, the earlier named first,
for the same number of matches. What a run holds depends on the seed alone:

- **Pairs.** A pair has its own seed (:func:`pair_seed`), from the run's seed and the
  two names, so adding a bot to the list changes no other pair's matches. A pair is
  a :class:`~backgammon_ai.arena.matches.MatchSeries` of that seed: the series
  command, run with the pair's seed, replays its matches.
- **Schedule.** The schedule goes round by round (:func:`schedule`): round ``r``
  holds unit ``r`` of every pair, the pairs in an order that the seed shuffles. The
  order is part of the result, since BG-59's ratings update match by match, and it
  gives a run cut short about the same number of matches in each pair.
- **Workers.** Each unit is a task. One worker plays the tasks in this process; more
  spawn worker processes (ADR-012), which resolve the bots' names in the built-in
  registry and build each unit's bots from the unit's sources, so what a worker
  computes depends on the task alone. Results are read in schedule order, whoever
  finishes first, so the number of workers never shows in the report.

:func:`standings` ranks the bots and :func:`format_round_robin` writes the report.

The settings may be a money session's (BG-83): each match is then a single game, a
unit is a game or a pair of games with duplicate dice, and the report speaks of games
and of the points each won, gammons and backgammons included. An LLM bot waits on the
network, so this is how a tournament plays many games at once.

LLM bots may play (BG-82), though a model cannot repeat from a seed: the dice and the
schedule do, the models' plays do not. A field with one runs its units on a pool of
threads instead of processes, since the work is waiting on the network and one
:class:`~backgammon_ai.arena.spend.SpendLedger` serves them all: no unit starts once the
largest so far would pass the cap, and every call asks the ledger first. With a record
folder, each pair's games are written, in schedule order, to one file of its own
(:mod:`~backgammon_ai.arena.recording`).
"""

import asyncio
import multiprocessing
import os
import random
import signal
import statistics
from collections import deque
from collections.abc import Callable, Generator, Sequence
from concurrent.futures import Future, ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass
from functools import partial
from itertools import combinations
from pathlib import Path
from typing import Final

from backgammon_ai.arena.errors import SpendLimitReachedError
from backgammon_ai.arena.instruments import Instruments
from backgammon_ai.arena.match_report import (
    MatchLog,
    Pairing,
    PlayedMatch,
    dice_text,
    summarize_matches,
    unit_means,
)
from backgammon_ai.arena.matches import (
    MatchRecord,
    MatchSeries,
    play_unit,
    unit_bot_source,
)
from backgammon_ai.arena.recording import (
    CallCollector,
    CorpusRef,
    GameTape,
    Line,
    RecordWriter,
    settings_to_json,
    strategy_header,
)
from backgammon_ai.arena.registry import REGISTRY, AgentBot, Registry, bot_seat
from backgammon_ai.arena.report import format_table, rules_text
from backgammon_ai.arena.seats import Seat
from backgammon_ai.arena.spend import SpendLedger
from backgammon_ai.arena.stats import Interval, mean_interval, wilson_interval
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_engine import MatchSettings

__all__ = [
    "LLM_WORKERS",
    "Fixture",
    "FixtureResult",
    "FixtureStoppedError",
    "RoundRobin",
    "RoundRobinResult",
    "Standing",
    "choose_thread_workers",
    "choose_workers",
    "format_round_robin",
    "ordered_results",
    "ordered_thread_results",
    "pair_seed",
    "play_fixture",
    "play_round_robin",
    "run_fixture",
    "schedule",
    "standings",
]

_START_METHOD: Final = "spawn"
"""Workers start from a fresh interpreter, the same way on every platform (ADR-012)."""

_PAIR_SEED_BITS: Final = 31
"""A pair's seed is a positive number of this many bits at most."""

_FEWEST_UNITS: Final = 2
"""A mean's interval needs two units at least."""

_FEWEST_BOTS: Final = 2
"""A round-robin pits two bots at least."""

LLM_WORKERS: Final = 4
"""How many threads play a field with an LLM bot unless told: its units wait on the
network, so a few at once cost little CPU."""


@dataclass(frozen=True, slots=True, kw_only=True)
class RoundRobin:
    """What a round-robin plays: which bots, how many matches a pair, and the rules.

    :param names: The bots' names, in the order the pairs follow.
    :param matches: How many matches each pair plays.
    :param seed: The seed the whole run comes from.
    :param settings: The rules of every match.
    :param duplicate: Whether each pair's matches are played in pairs with duplicate
        dice.
    :raises InvalidConfigurationError: If fewer than two bots play, one is listed
        twice, or the matches cannot be played: none, an odd number with duplicate
        dice, or settings that are a money session's.
    """

    names: tuple[str, ...]
    matches: int
    seed: int
    settings: MatchSettings
    duplicate: bool = False

    def __post_init__(self) -> None:
        """Refuse a field of bots and a series that cannot be played."""
        if len(self.names) < _FEWEST_BOTS:
            msg = f"a round-robin needs at least two bots, not {len(self.names)}"
            raise InvalidConfigurationError(msg)
        if len(set(self.names)) != len(self.names):
            msg = "a bot is listed more than once: each bot plays each other bot"
            raise InvalidConfigurationError(msg)
        MatchSeries(
            matches=self.matches,
            seed=self.seed,
            duplicate=self.duplicate,
            settings=self.settings,
        )

    @property
    def pairs(self) -> tuple[tuple[str, str], ...]:
        """Every pair of bots, the earlier listed first, in the order listed."""
        return tuple(combinations(self.names, 2))

    @property
    def units(self) -> int:
        """The units each pair plays: its matches, or its pairs of matches."""
        return self.series(*self.pairs[0]).units

    def series(self, first: str, second: str) -> MatchSeries:
        """Return the series that a pair plays, from the pair's own seed.

        :param first: The first bot's name.
        :param second: The second bot's name.
        """
        return MatchSeries(
            matches=self.matches,
            seed=pair_seed(self.seed, first, second),
            duplicate=self.duplicate,
            settings=self.settings,
        )


def pair_seed(seed: int, first: str, second: str) -> int:
    """Return the seed of a pair's matches: the run's seed and the two names' alone.

    :param seed: The run's seed.
    :param first: The first bot's name.
    :param second: The second bot's name.
    :return: A positive number of 31 bits at most.

    >>> pair_seed(1, "random", "heuristic") == pair_seed(1, "random", "heuristic")
    True
    """
    source = random.Random(f"{seed}/pair/{first}/{second}")  # noqa: S311 - reproducible
    return source.getrandbits(_PAIR_SEED_BITS)


@dataclass(frozen=True, slots=True, kw_only=True)
class Fixture:
    """One task of a round-robin: a unit of one pair.

    :param first: The first bot's name.
    :param second: The second bot's name.
    :param unit: The unit's number in the pair's series, which is its round.
    :param series: The pair's series.
    """

    first: str
    second: str
    unit: int
    series: MatchSeries


def schedule(plan: RoundRobin) -> tuple[Fixture, ...]:
    """Return the schedule of a round-robin: round by round, pairs shuffled by the seed.

    :param plan: What the round-robin plays.
    :return: The fixtures in the order their matches are played and reported.
    """
    series = {pair: plan.series(*pair) for pair in plan.pairs}
    fixtures: list[Fixture] = []
    for unit in range(plan.units):
        pairs = list(plan.pairs)
        random.Random(f"{plan.seed}/schedule/{unit}").shuffle(pairs)  # noqa: S311
        fixtures += [
            Fixture(first=first, second=second, unit=unit, series=series[first, second])
            for first, second in pairs
        ]
    return tuple(fixtures)


@dataclass(frozen=True, slots=True, kw_only=True)
class FixtureResult:
    """What playing one fixture produced.

    :param records: The records of its matches: one, or two with duplicate dice.
    :param sessions: The lines of each match's recording, in order; empty unless the
        fixture was asked to record.
    :param cost_usd: What its LLM calls cost, in US dollars.
    :param calls: How many LLM calls it made.
    """

    records: tuple[MatchRecord, ...]
    sessions: tuple[list[Line], ...] = ()
    cost_usd: float = 0.0
    calls: int = 0


class FixtureStoppedError(SpendLimitReachedError):
    """The spend guard stopped a fixture inside a match.

    :param message: What the guard said.
    :param pair: The two bots' names.
    :param sessions: The recording of the matches played so far, the last one
        incomplete.
    :param calls: How many LLM calls the fixture made before it stopped.
    """

    def __init__(
        self,
        message: str,
        *,
        pair: tuple[str, str],
        sessions: tuple[list[Line], ...],
        calls: int,
    ) -> None:
        """Keep the message, the pair, what was recorded and the calls made."""
        super().__init__(message)
        self.pair = pair
        self.sessions = sessions
        self.calls = calls


def run_fixture(  # noqa: PLR0913 (a unit's parts, all keyword-only)
    fixture: Fixture,
    registry: Registry,
    *,
    record: bool = False,
    ledger: SpendLedger | None = None,
    strategy: str = "none",
    strategy_corpus: CorpusRef | None = None,
) -> FixtureResult:
    """Play one fixture: its bots are built from the unit's sources, and nothing else.

    :param fixture: The unit to play.
    :param registry: Where the bots' names are resolved.
    :param record: Whether to record the matches.
    :param ledger: The run's ledger, which the LLM bots are charged to and stopped by;
        ``None`` when the run guards no spend.
    :param strategy: The strategy notes the LLM bots read (BG-86).
    :param strategy_corpus: The corpus ``rag`` looks in instead of the packaged notes
        (BG-90).
    :return: The records of its matches, their recordings if asked, and their cost.
    :raises UnknownBotError: If a name is not registered.
    :raises FixtureStoppedError: If the ledger stopped a match.
    """
    names = (fixture.first, fixture.second)
    bots = (registry.get(fixture.first), registry.get(fixture.second))
    seed = fixture.series.seed
    collector = CallCollector()
    instruments = Instruments(
        collector=collector,
        ledger=ledger,
        strategy=strategy,
        strategy_corpus=strategy_corpus,
    )
    sessions: list[list[Line]] = []

    def tape(index: int) -> GameTape:
        """Record match ``index``: the first bot is White in even matches."""
        white, black = names if index % 2 == 0 else names[::-1]
        return GameTape(
            {
                "index": index,
                "white": white,
                "black": black,
                "seed": seed,
                "pair": list(names),
            },
            collector=collector,
            sink=sessions.append,
            spent=(lambda: None) if ledger is None else (lambda: ledger.spent_usd),
        )

    with asyncio.Runner() as runner:

        def make(unit: int) -> tuple[Seat, Seat]:
            """Seat the pair's two bots, built from this unit's sources."""
            first, second = (
                bot_seat(
                    bot,
                    source=unit_bot_source(seed, unit, position),
                    runner=runner,
                    instruments=instruments,
                )
                for position, bot in enumerate(bots, start=1)
            )
            return first, second

        try:
            records = play_unit(
                make, fixture.series, fixture.unit, tapes=tape if record else None
            )
        except SpendLimitReachedError as error:
            if ledger is not None:
                ledger.unit_finished(collector.cost_usd)
            raise FixtureStoppedError(
                str(error), pair=names, sessions=tuple(sessions), calls=collector.count
            ) from error
    if ledger is not None:
        ledger.unit_finished(collector.cost_usd)
    return FixtureResult(
        records=records,
        sessions=tuple(sessions),
        cost_usd=collector.cost_usd,
        calls=collector.count,
    )


def play_fixture(fixture: Fixture, registry: Registry) -> tuple[MatchRecord, ...]:
    """Play one fixture without a record or a ledger, and return its matches.

    :param fixture: The unit to play.
    :param registry: Where the bots' names are resolved.
    :return: The records of its matches: one, or two with duplicate dice.
    """
    return run_fixture(fixture, registry).records


def _play_in_worker(fixture: Fixture) -> tuple[MatchRecord, ...]:
    """Play a fixture in a worker process, with the built-in bots."""
    return play_fixture(fixture, REGISTRY)


def _run_in_worker(fixture: Fixture, *, record: bool) -> FixtureResult:
    """Play a fixture in a worker process, with the built-in bots, and record it."""
    return run_fixture(fixture, REGISTRY, record=record)


def _ignore_interrupts() -> None:
    """Start a worker deaf to Ctrl-C: the parent stops the run and reports it."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)


def choose_workers(requested: int | None, tasks: int) -> int:
    """Return how many workers to use: those asked for, or the processors available.

    :param requested: The workers asked for; ``None`` for as many as the processors
        this process may use.
    :param tasks: How many tasks there are to share: more workers than tasks idle.
    :return: At least one, and at most ``tasks``.
    :raises InvalidConfigurationError: If fewer than one worker is asked for.
    """
    if requested is not None and requested < 1:
        msg = f"a round-robin needs at least one worker, not {requested}"
        raise InvalidConfigurationError(msg)
    available = requested if requested is not None else (os.process_cpu_count() or 1)
    return max(1, min(available, tasks))


@dataclass(frozen=True, slots=True, kw_only=True)
class RoundRobinResult:
    """What a round-robin played.

    :param plan: What it was to play.
    :param log: The matches it played, in schedule order: all of them, or the
        matches of the units finished before Ctrl-C or the spend cap.
    :param interrupted: Whether Ctrl-C stopped the run.
    :param workers: How many processes, or threads with an LLM bot, played it.
    :param spend_stop: Why the spend cap stopped the run, if it did.
    :param calls: How many LLM calls the finished units made.
    """

    plan: RoundRobin
    log: MatchLog
    interrupted: bool
    workers: int
    spend_stop: str | None = None
    calls: int = 0


def choose_thread_workers(requested: int | None, tasks: int) -> int:
    """Return how many threads play a field with an LLM bot.

    :param requested: The workers asked for; ``None`` for :data:`LLM_WORKERS`.
    :param tasks: How many tasks there are to share.
    :return: At least one, and at most ``tasks``.
    :raises InvalidConfigurationError: If fewer than one worker is asked for.
    """
    if requested is not None and requested < 1:
        msg = f"a round-robin needs at least one worker, not {requested}"
        raise InvalidConfigurationError(msg)
    return max(1, min(LLM_WORKERS if requested is None else requested, tasks))


def play_round_robin(  # noqa: PLR0913 (a run's parts, all keyword-only)
    plan: RoundRobin,
    *,
    registry: Registry = REGISTRY,
    workers: int | None = 1,
    record: Path | None = None,
    ledger: SpendLedger | None = None,
    strategy: str = "none",
    strategy_corpus: CorpusRef | None = None,
) -> RoundRobinResult:
    """Play a round-robin, and return its matches in schedule order.

    Ctrl-C and the spend cap stop the run and keep the units finished, a prefix of the
    schedule.

    :param plan: What to play.
    :param registry: Where the bots' names are resolved.
    :param workers: How many processes play; 1 plays in this process, and ``None``
        uses as many as the processors this process may use. Worker processes know
        only the built-in bots. A field with an LLM bot is played by threads instead,
        :data:`LLM_WORKERS` by default, with any registry.
    :param record: The folder to write each pair's games to, if any.
    :param ledger: The run's ledger, which the LLM bots are charged to and stopped by;
        a unit is scheduled only while it has room.
    :param strategy: The strategy notes the LLM bots read (BG-86): ``none``, ``rag`` or
        ``primer``. It changes neither the dice nor the schedule, and the records
        note it unless it is ``none``; a run without an LLM bot ignores it.
    :param strategy_corpus: The corpus ``rag`` looks in instead of the packaged notes
        (BG-90); the records name it by its label and digest.
    :return: The plan, the log, whether the run was interrupted and why the cap
        stopped it, if it did.
    :raises UnknownBotError: If a name is not registered.
    :raises InvalidConfigurationError: If ``workers`` is below one, or if more than
        one worker is asked for with a registry that is not the built-in one and no
        LLM bot to play it.
    """
    llm = any(isinstance(registry.get(name), AgentBot) for name in plan.names)
    fixtures = schedule(plan)
    count = _worker_count(workers, len(fixtures), registry=registry, llm=llm)
    writers = (
        {}
        if record is None
        else {
            pair: _pair_writer(
                plan,
                pair,
                record,
                # A pair of policies reads no notes: its header names no strategy.
                strategy
                if any(isinstance(registry.get(name), AgentBot) for name in pair)
                else "none",
                strategy_corpus,
            )
            for pair in plan.pairs
        }
    )
    results = _play_all(
        fixtures,
        registry,
        count,
        llm=llm,
        record=record is not None,
        ledger=ledger,
        strategy=strategy,
        strategy_corpus=strategy_corpus,
    )
    units: list[tuple[MatchRecord, ...]] = []
    calls = 0
    interrupted = False
    spend_stop: str | None = None
    try:
        with closing(results):
            for fixture, result in zip(fixtures, results, strict=False):
                units.append(result.records)
                calls += result.calls
                for lines in result.sessions:
                    writers[fixture.first, fixture.second].write(lines)
    except KeyboardInterrupt:
        interrupted = True
    except FixtureStoppedError as error:
        spend_stop = str(error)
        calls += error.calls
        for lines in error.sessions:
            writers[error.pair].write(lines)
    finally:
        if ledger is not None:
            ledger.halt()
        for writer in writers.values():
            writer.close()
    if (
        spend_stop is None
        and ledger is not None
        and not interrupted
        and len(units) < len(fixtures)
    ):
        spend_stop = ledger.no_room()
    return RoundRobinResult(
        plan=plan,
        log=_log(plan, fixtures, units),
        interrupted=interrupted,
        workers=count,
        spend_stop=spend_stop,
        calls=calls,
    )


def _worker_count(
    workers: int | None, tasks: int, *, registry: Registry, llm: bool
) -> int:
    """Return how many workers play: threads with an LLM bot, else processes.

    :raises InvalidConfigurationError: If fewer than one is asked for, or processes
        are asked for with a registry they do not know.
    """
    if llm:
        return choose_thread_workers(workers, tasks)
    count = choose_workers(workers, tasks)
    if count > 1 and registry is not REGISTRY:
        msg = (
            "worker processes know the built-in bots only: play a registry of "
            "your own with one worker"
        )
        raise InvalidConfigurationError(msg)
    return count


def _log(
    plan: RoundRobin,
    fixtures: tuple[Fixture, ...],
    units: list[tuple[MatchRecord, ...]],
) -> MatchLog:
    """Return the log of the matches of the units that finished, in schedule order."""
    played: list[PlayedMatch] = []
    for fixture, records in zip(fixtures, units, strict=False):
        for record in records:
            played.append(
                PlayedMatch(
                    order=len(played),
                    first=fixture.first,
                    second=fixture.second,
                    record=record,
                )
            )
    return MatchLog(
        seed=plan.seed,
        settings=plan.settings,
        duplicate=plan.duplicate,
        matches=plan.matches,
        pairings=tuple(
            Pairing(first=first, second=second, seed=plan.series(first, second).seed)
            for first, second in plan.pairs
        ),
        played=tuple(played),
    )


def _pair_writer(
    plan: RoundRobin,
    pair: tuple[str, str],
    folder: Path,
    strategy: str,
    strategy_corpus: CorpusRef | None,
) -> RecordWriter:
    """Return the writer of a pair's recording: one file series of its own."""
    first, second = pair
    return RecordWriter(
        folder,
        f"{first}-vs-{second}",
        {
            "kind": "roundrobin",
            "bots": [first, second],
            "seed": plan.series(first, second).seed,
            "run_seed": plan.seed,
            "duplicate": plan.duplicate,
            "settings": settings_to_json(plan.settings),
            **strategy_header(strategy, strategy_corpus),
        },
    )


def _play_all(  # noqa: PLR0913 (a run's parts, all keyword-only)
    fixtures: tuple[Fixture, ...],
    registry: Registry,
    workers: int,
    *,
    llm: bool,
    record: bool,
    ledger: SpendLedger | None,
    strategy: str,
    strategy_corpus: CorpusRef | None,
) -> Generator[FixtureResult]:
    """Yield each fixture's result in schedule order: threads for LLM bots, else not."""
    if llm:
        work = partial(
            run_fixture,
            registry=registry,
            record=record,
            ledger=ledger,
            strategy=strategy,
            strategy_corpus=strategy_corpus,
        )
        return ordered_thread_results(
            work,
            fixtures,
            workers,
            more=None if ledger is None else ledger.can_start,
        )
    if workers == 1:
        work = partial(run_fixture, registry=registry, record=record)
        return ordered_results(work, fixtures, 1)
    return ordered_results(partial(_run_in_worker, record=record), fixtures, workers)


def ordered_thread_results[Task, Result](
    work: Callable[[Task], Result],
    tasks: Sequence[Task],
    workers: int,
    *,
    more: Callable[[], bool] | None = None,
) -> Generator[Result]:
    """Yield ``work(task)`` for each task, in order, from a pool of threads.

    Like :func:`ordered_results`, but the tasks are started one by one as threads are
    free, never more than ``workers`` ahead of the results read, so a caller that
    stops reading, or ``more``, which is asked before each task starts, stops what
    has not started. A thread's error is raised when its result is reached.

    :param work: What a task needs done.
    :param tasks: The tasks, in order.
    :param workers: How many threads work, at least 1.
    :param more: Asked before each task starts: when it says no, no further task does.
    :return: The results, in the order of the tasks.
    """
    waiting: deque[Future[Result]] = deque()
    pending = iter(tasks)
    more_tasks = True
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while True:
            while more_tasks and len(waiting) < workers:
                task = next(pending, None)
                if task is None or (more is not None and not more()):
                    more_tasks = False
                else:
                    waiting.append(pool.submit(work, task))
            if not waiting:
                return
            yield waiting.popleft().result()


def ordered_results[Task, Result](
    work: Callable[[Task], Result], tasks: Sequence[Task], workers: int
) -> Generator[Result]:
    """Yield ``work(task)`` for each task, in the order of the tasks.

    One worker runs the tasks in this process. More spawn worker processes (ADR-012),
    which run ``work`` on the tasks as they are free; the results are still read in
    the order of the tasks, whoever finishes first, so the number of workers never
    shows in what is yielded. The results are yielded as they come, so a caller that
    is interrupted keeps those it has read.

    :param work: What a task needs done: a function defined at the top level of a
        module when more than one worker runs it, so that it can be sent to them.
    :param tasks: The tasks, in order.
    :param workers: How many processes work, at least 1.
    :return: The results, in the order of the tasks.
    """
    if workers == 1:
        for task in tasks:
            yield work(task)
        return
    context = multiprocessing.get_context(_START_METHOD)
    pool = ProcessPoolExecutor(
        max_workers=workers, mp_context=context, initializer=_ignore_interrupts
    )
    try:
        futures = [pool.submit(work, task) for task in tasks]
        for future in futures:
            yield future.result()
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class Standing:
    """One bot's results over all its matches.

    :param name: The bot's name.
    :param matches: The matches it played, against every opponent.
    :param wins: The matches it won.
    :param win_rate: Its share of them.
    :param win_interval: Its Wilson interval, at 95%.
    :param points_per_match: Its points per match: +1 for each match won, -1 for each
        lost, averaged; in money games, its points per game: the points won less the
        points lost, a gammon counting 2.
    :param points_interval: Its interval at 95%, over the independent units: the
        matches, or the pairs of matches with duplicate dice; ``None`` with fewer than
        two.
    """

    name: str
    matches: int
    wins: int
    win_rate: float
    win_interval: Interval
    points_per_match: float
    points_interval: Interval | None


def standings(log: MatchLog) -> tuple[Standing, ...]:
    """Rank the bots of a log by their share of the matches they won, best first.

    Equal shares keep the order the bots were listed in. A bot with no match is left
    out.

    :param log: What a run played.
    :return: One standing per bot that played, in rank order.
    """
    results: dict[str, list[float]] = {name: [] for name in log.bots}
    units: dict[str, list[float]] = {name: [] for name in log.bots}
    for pairing in log.pairings:
        records = _records_of(log, pairing)
        mine = [_result(record, money=_is_money(log.settings)) for record in records]
        theirs = [-value for value in mine]
        results[pairing.first] += mine
        results[pairing.second] += theirs
        units[pairing.first] += unit_means(mine, duplicate=log.duplicate)
        units[pairing.second] += unit_means(theirs, duplicate=log.duplicate)
    ranked = [
        _standing(name, results[name], units[name])
        for name in log.bots
        if results[name]
    ]
    return tuple(sorted(ranked, key=lambda standing: -standing.win_rate))


def _is_money(settings: MatchSettings) -> bool:
    """Whether the matches are single money games: a session with no length."""
    return settings.length is None


def _result(record: MatchRecord, *, money: bool) -> float:
    """Return the first bot's result: the points of a money game, else +1 or -1."""
    return float(record.margin if money else record.first_result)


def _records_of(log: MatchLog, pairing: Pairing) -> list[MatchRecord]:
    """Return the records of a pair's matches, in the order of their index."""
    return sorted(
        (
            played.record
            for played in log.played
            if (played.first, played.second) == (pairing.first, pairing.second)
        ),
        key=lambda record: record.index,
    )


def _standing(name: str, results: list[float], units: list[float]) -> Standing:
    """Return a bot's standing from its match results and independent units."""
    wins = sum(result > 0 for result in results)
    return Standing(
        name=name,
        matches=len(results),
        wins=wins,
        win_rate=wins / len(results),
        win_interval=wilson_interval(wins, len(results)),
        points_per_match=statistics.fmean(results),
        points_interval=mean_interval(units) if len(units) >= _FEWEST_UNITS else None,
    )


def format_round_robin(plan: RoundRobin, log: MatchLog) -> str:
    """Write the report of a round-robin as plain text, for people.

    :param plan: What the round-robin was to play.
    :param log: What it played.
    :return: The report, without a final newline.
    """
    money = _is_money(plan.settings)
    unit = "game" if money else "match"
    played = "games" if money else "matches"
    pair_count = _count(len(plan.pairs), "pair")
    if money:
        size = f"{_count(plan.matches, 'game')} for each of {pair_count}"
    else:
        points = _count(plan.settings.length or 0, "point")
        size = (
            f"{_count(plan.matches, 'match', 'es')} to {points} for each of "
            f"{pair_count}"
        )
    head = [
        f"Round-robin of {_listed(plan.names)}: {size}, from seed {plan.seed}.",
        f"{rules_text(plan.settings)}; in each pair the first-named bot plays White "
        f"in even {played} and Black in odd ones.",
        _dice_text(plan.duplicate, money=money),
        "Each round plays every pair once, in an order the seed shuffles.",
        "",
    ]
    if not log.played:
        return "\n".join([*head, f"No {unit} was completed."])
    lines = [
        *head,
        "Results by pair, from the first-named bot's side",
        *format_table(_pair_rows(plan, log), left={0, 3, 5}),
        "",
        f"Ranking by share of {played} won, all pairs pooled",
        *format_table(_ranking_rows(log), left={1, 4, 6}),
        "",
        *_notes(played, money=money),
    ]
    return "\n".join(lines)


def _dice_text(duplicate: bool, *, money: bool) -> str:
    """Say how the dice are drawn: as the matches' sentence, or the games'."""
    if not money:
        return dice_text(duplicate=duplicate)
    if duplicate:
        return "Each pair of games has the same dice, with the sides swapped."
    return "Each game has its own dice."


def _notes(played: str, *, money: bool) -> list[str]:
    """Return the notes that end the report: what its intervals are."""
    if money:
        points = (
            "Points per game: the points each bot won less the points it lost, a "
            "gammon counting 2 and a backgammon 3"
        )
        unit_of = "the games, or over the pairs of games with duplicate dice"
    else:
        points = "Points per match: +1 for a match won, -1 for one lost"
        unit_of = "the matches, or over the pairs of matches with duplicate dice"
    return [
        f"Win-rate intervals: Wilson score over the {played}. {points}; its "
        f"intervals are the normal approximation over {unit_of}.",
        "A ranking row pools a bot's "
        f"{played} against every opponent. Bots whose intervals overlap are not "
        "separated by this run.",
    ]


def _pair_rows(plan: RoundRobin, log: MatchLog) -> list[tuple[str, ...]]:
    """Return the pair table: a header, then a row for each pair with matches."""
    money = _is_money(plan.settings)
    rows: list[tuple[str, ...]] = [
        (
            "Pair",
            "Games won" if money else "Matches won",
            "Win rate",
            "95% interval",
            "Points per game" if money else "Points per match",
            "95% interval",
            "Games",
        )
    ]
    for pairing in log.pairings:
        records = _records_of(log, pairing)
        if not records:
            continue
        summary = summarize_matches(records, duplicate=plan.duplicate)
        low, high = summary.win_interval.low, summary.win_interval.high
        points = summary.margin_per_match if money else summary.points_per_match
        interval = summary.margin_interval if money else summary.points_interval
        rows.append(
            (
                f"{pairing.first} v {pairing.second}",
                f"{summary.first_wins:,} of {summary.matches:,}",
                f"{summary.win_rate:.1%}",
                f"{low:.1%} to {high:.1%}",
                f"{points:+.3f}",
                _interval_text(interval),
                f"{summary.games:,}",
            )
        )
    return rows


def _ranking_rows(log: MatchLog) -> list[tuple[str, ...]]:
    """Return the ranking table: a header, then a row for each bot that played."""
    money = _is_money(log.settings)
    rows: list[tuple[str, ...]] = [
        (
            "#",
            "Bot",
            "Games won" if money else "Matches won",
            "Win rate",
            "95% interval",
            "Points per game" if money else "Points per match",
            "95% interval",
        )
    ]
    for rank, standing in enumerate(standings(log), start=1):
        low, high = standing.win_interval.low, standing.win_interval.high
        rows.append(
            (
                str(rank),
                standing.name,
                f"{standing.wins:,} of {standing.matches:,}",
                f"{standing.win_rate:.1%}",
                f"{low:.1%} to {high:.1%}",
                f"{standing.points_per_match:+.3f}",
                _interval_text(standing.points_interval),
            )
        )
    return rows


def _interval_text(interval: Interval | None) -> str:
    """Write an interval, or ``n/a`` when a run was too short to have one."""
    if interval is None:
        return "n/a"
    return f"{interval.low:+.3f} to {interval.high:+.3f}"


def _listed(names: tuple[str, ...]) -> str:
    """Join names for a sentence: ``a and b``, ``a, b and c``."""
    return f"{', '.join(names[:-1])} and {names[-1]}"


def _count(number: int, noun: str, plural: str = "s") -> str:
    """Write a count with its noun: ``1 pair``, ``3 pairs``."""
    return f"{number:,} {noun}" if number == 1 else f"{number:,} {noun}{plural}"
