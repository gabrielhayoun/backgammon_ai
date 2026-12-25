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
Bots that ask a remote model are refused: a model cannot repeat from a seed.
"""

import multiprocessing
import os
import random
import signal
import statistics
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import partial
from itertools import combinations
from typing import Final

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
from backgammon_ai.arena.registry import REGISTRY, AgentBot, PolicyBot, Registry
from backgammon_ai.arena.report import format_table, rules_text
from backgammon_ai.arena.seats import PolicySeat, Seat
from backgammon_ai.arena.stats import Interval, mean_interval, wilson_interval
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_engine import MatchSettings

__all__ = [
    "Fixture",
    "RoundRobin",
    "RoundRobinResult",
    "Standing",
    "choose_workers",
    "format_round_robin",
    "ordered_results",
    "pair_seed",
    "play_fixture",
    "play_round_robin",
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


def _policy_bot(registry: Registry, name: str) -> PolicyBot:
    """Return the policy bot registered as ``name``.

    :raises UnknownBotError: If no bot has that name.
    :raises InvalidConfigurationError: If the bot is an agent, which asks a remote
        model and so cannot repeat from a seed.
    """
    bot = registry.get(name)
    if isinstance(bot, AgentBot):
        msg = (
            f"{name} is an agent that asks a remote model, whose matches cannot repeat "
            "from a seed: a round-robin plays policy bots only"
        )
        raise InvalidConfigurationError(msg)
    return bot


def play_fixture(fixture: Fixture, registry: Registry) -> tuple[MatchRecord, ...]:
    """Play one fixture: its bots are built from the unit's sources, and nothing else.

    :param fixture: The unit to play.
    :param registry: Where the bots' names are resolved.
    :return: The records of its matches: one, or two with duplicate dice.
    """
    bots = (_policy_bot(registry, fixture.first), _policy_bot(registry, fixture.second))
    seed = fixture.series.seed

    def make(unit: int) -> tuple[Seat, Seat]:
        """Seat the pair's two bots, built from this unit's sources."""
        first, second = (
            PolicySeat(bot.build(unit_bot_source(seed, unit, position)))
            for position, bot in enumerate(bots, start=1)
        )
        return first, second

    return play_unit(make, fixture.series, fixture.unit)


def _play_in_worker(fixture: Fixture) -> tuple[MatchRecord, ...]:
    """Play a fixture in a worker process, with the built-in bots."""
    return play_fixture(fixture, REGISTRY)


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
        matches of the units finished before Ctrl-C.
    :param interrupted: Whether Ctrl-C stopped the run.
    :param workers: How many processes played it.
    """

    plan: RoundRobin
    log: MatchLog
    interrupted: bool
    workers: int


def play_round_robin(
    plan: RoundRobin, *, registry: Registry = REGISTRY, workers: int | None = 1
) -> RoundRobinResult:
    """Play a round-robin, and return its matches in schedule order.

    Ctrl-C stops the run and keeps the units finished, a prefix of the schedule.

    :param plan: What to play.
    :param registry: Where the bots' names are resolved.
    :param workers: How many processes play; 1 plays in this process, and ``None``
        uses as many as the processors this process may use. Worker processes know
        only the built-in bots.
    :return: The plan, the log and whether the run was interrupted.
    :raises UnknownBotError: If a name is not registered.
    :raises InvalidConfigurationError: If a bot is an agent, if ``workers`` is below
        one, or if more than one worker is asked for with a registry that is not the
        built-in one.
    """
    for name in plan.names:
        _policy_bot(registry, name)
    fixtures = schedule(plan)
    count = choose_workers(workers, len(fixtures))
    if count > 1 and registry is not REGISTRY:
        msg = (
            "worker processes know the built-in bots only: play a registry of "
            "your own with one worker"
        )
        raise InvalidConfigurationError(msg)
    units: list[tuple[MatchRecord, ...]] = []
    interrupted = False
    try:
        units.extend(_play_all(fixtures, registry, count))
    except KeyboardInterrupt:
        interrupted = True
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
    log = MatchLog(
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
    return RoundRobinResult(plan=plan, log=log, interrupted=interrupted, workers=count)


def _play_all(
    fixtures: tuple[Fixture, ...], registry: Registry, workers: int
) -> Iterator[tuple[MatchRecord, ...]]:
    """Yield each fixture's records in schedule order, from one process or several."""
    if workers == 1:
        return ordered_results(partial(play_fixture, registry=registry), fixtures, 1)
    return ordered_results(_play_in_worker, fixtures, workers)


def ordered_results[Task, Result](
    work: Callable[[Task], Result], tasks: Sequence[Task], workers: int
) -> Iterator[Result]:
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
        lost, averaged.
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
        mine = [float(record.first_result) for record in records]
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
    length = plan.settings.length or 0
    head = [
        f"Round-robin of {_listed(plan.names)}: {_count(plan.matches, 'match', 'es')} "
        f"to {_count(length, 'point')} for each of {_count(len(plan.pairs), 'pair')}, "
        f"from seed {plan.seed}.",
        f"{rules_text(plan.settings)}; in each pair the first-named bot plays White "
        "in even matches and Black in odd ones.",
        dice_text(duplicate=plan.duplicate),
        "Each round plays every pair once, in an order the seed shuffles.",
        "",
    ]
    if not log.played:
        return "\n".join([*head, "No match was completed."])
    lines = [
        *head,
        "Results by pair, from the first-named bot's side",
        *format_table(_pair_rows(plan, log), left={0, 3, 5}),
        "",
        "Ranking by share of matches won, all pairs pooled",
        *format_table(_ranking_rows(log), left={1, 4, 6}),
        "",
        "Win-rate intervals: Wilson score over the matches. Points per match: +1 for "
        "a match won, -1 for one lost; its intervals are the normal approximation "
        "over the matches, or over the pairs of matches with duplicate dice.",
        "A ranking row pools a bot's matches against every opponent. Bots whose "
        "intervals overlap are not separated by this run.",
    ]
    return "\n".join(lines)


def _pair_rows(plan: RoundRobin, log: MatchLog) -> list[tuple[str, ...]]:
    """Return the pair table: a header, then a row for each pair with matches."""
    rows: list[tuple[str, ...]] = [
        (
            "Pair",
            "Matches won",
            "Win rate",
            "95% interval",
            "Points per match",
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
        rows.append(
            (
                f"{pairing.first} v {pairing.second}",
                f"{summary.first_wins:,} of {summary.matches:,}",
                f"{summary.win_rate:.1%}",
                f"{low:.1%} to {high:.1%}",
                f"{summary.points_per_match:+.3f}",
                _interval_text(summary.points_interval),
                f"{summary.games:,}",
            )
        )
    return rows


def _ranking_rows(log: MatchLog) -> list[tuple[str, ...]]:
    """Return the ranking table: a header, then a row for each bot that played."""
    rows: list[tuple[str, ...]] = [
        (
            "#",
            "Bot",
            "Matches won",
            "Win rate",
            "95% interval",
            "Points per match",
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
