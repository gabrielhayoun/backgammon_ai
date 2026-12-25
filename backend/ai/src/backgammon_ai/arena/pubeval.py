"""Points per game against PubEval: the second measure of the ratings report.

A rating says how a bot fares in matches to n points with the cube; the report also
gives its points per game against PubEval, the weakest bot with a known strength, in
single money games without the cube, with duplicate dice (BG-31, BG-55), because that
is the number the bot ladder and the gate of the champion speak (FR-209).

The games are cut into tasks of :data:`CHUNK_GAMES` games, each a
:class:`~backgammon_ai.arena.games.Series` with a seed of its own
(:func:`chunk_seed`), from the run's seed and the bot's name alone. Tasks are played
over worker processes and read in order, so the number of workers never shows in the
result: the pairs of every task are pooled, in order, and the interval is the normal
approximation over all the pairs (:func:`measure_pubeval`).
"""

import random
from dataclasses import dataclass
from functools import partial
from typing import Final

from backgammon_ai.arena.games import (
    GameRecord,
    Series,
    bot_source,
    play_series,
)
from backgammon_ai.arena.registry import REGISTRY, AgentBot, PolicyBot, Registry
from backgammon_ai.arena.report import summarize
from backgammon_ai.arena.roundrobin import choose_workers, ordered_results
from backgammon_ai.arena.seats import PolicySeat
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.ratings import PubEvalResult, Span

__all__ = [
    "CHUNK_GAMES",
    "DEFAULT_GAMES",
    "PUBEVAL",
    "PubEvalTask",
    "chunk_seed",
    "measure_pubeval",
    "play_task",
    "tasks_for",
]

PUBEVAL: Final = "pubeval"
"""The name of the bot every other bot is measured against."""

DEFAULT_GAMES: Final = 2_000
"""How many games each bot plays against PubEval unless told: 1,000 pairs."""

CHUNK_GAMES: Final = 100
"""How many games a task plays: 50 pairs, even so that no pair is cut."""

_SEED_BITS: Final = 31
"""A task's seed is a positive number of this many bits at most."""

_FEWEST_GAMES: Final = 4
"""A mean's interval needs two pairs, so four games, at least."""

_PLACES: Final = 3
"""Points per game and their interval are kept to this many decimals."""


@dataclass(frozen=True, slots=True, kw_only=True)
class PubEvalTask:
    """One task: a run of duplicate-dice games of a bot against PubEval.

    :param bot: The bot's name; it plays the first seat, PubEval the second.
    :param chunk: The task's number among the bot's tasks, from 0.
    :param series: The games to play, with the task's own seed.
    """

    bot: str
    chunk: int
    series: Series


def chunk_seed(seed: int, bot: str, chunk: int) -> int:
    """Return the seed of a bot's task: the run's seed, the name and the number alone.

    :param seed: The measurement's seed.
    :param bot: The bot's name.
    :param chunk: The task's number.
    :return: A positive number of 31 bits at most.

    >>> chunk_seed(1, "random", 0) == chunk_seed(1, "random", 0)
    True
    """
    source = random.Random(f"{seed}/pubeval/{bot}/{chunk}")  # noqa: S311 - reproducible
    return source.getrandbits(_SEED_BITS)


def tasks_for(bots: tuple[str, ...], games: int, seed: int) -> tuple[PubEvalTask, ...]:
    """Cut the games of every bot into tasks, the bots in the order given.

    :param bots: The bots to measure, each once, PubEval not among them.
    :param games: How many games each plays: even, and at least 4.
    :param seed: The measurement's seed.
    :return: The tasks, bot by bot, each of :data:`CHUNK_GAMES` games but the last of a
        bot, which holds the rest.
    :raises InvalidConfigurationError: If the games are odd or fewer than 4, a bot is
        listed twice, or PubEval is among the bots.
    """
    if games < _FEWEST_GAMES or games % 2:
        msg = f"PubEval games come in pairs, an even number of 4 or more, not {games}"
        raise InvalidConfigurationError(msg)
    if PUBEVAL in bots or len(set(bots)) != len(bots):
        msg = f"each bot is measured once, and {PUBEVAL} is the measure: {list(bots)}"
        raise InvalidConfigurationError(msg)
    tasks: list[PubEvalTask] = []
    for bot in bots:
        for chunk, start in enumerate(range(0, games, CHUNK_GAMES)):
            series = Series(
                games=min(CHUNK_GAMES, games - start),
                seed=chunk_seed(seed, bot, chunk),
                duplicate=True,
            )
            tasks.append(PubEvalTask(bot=bot, chunk=chunk, series=series))
    return tuple(tasks)


def _policy_bot(registry: Registry, name: str) -> PolicyBot:
    """Return the policy bot registered as ``name``.

    :raises UnknownBotError: If no bot has that name.
    :raises InvalidConfigurationError: If it is an agent, which cannot repeat.
    """
    bot = registry.get(name)
    if isinstance(bot, AgentBot):
        msg = f"{name} is an agent that asks a remote model: it cannot repeat"
        raise InvalidConfigurationError(msg)
    return bot


def play_task(task: PubEvalTask, registry: Registry) -> tuple[GameRecord, ...]:
    """Play a task's games: the bot against PubEval, from the task's seed.

    :param task: What to play.
    :param registry: Where the names are resolved.
    :return: The records of its games, in order.
    """
    bots = (_policy_bot(registry, task.bot), _policy_bot(registry, PUBEVAL))
    first, second = (
        PolicySeat(bot.build(bot_source(task.series.seed, position)))
        for position, bot in enumerate(bots, start=1)
    )
    return tuple(play_series(first, second, task.series))


def _play_in_worker(task: PubEvalTask) -> tuple[GameRecord, ...]:
    """Play a task in a worker process, with the built-in bots."""
    return play_task(task, REGISTRY)


def measure_pubeval(
    bots: tuple[str, ...],
    games: int,
    seed: int,
    *,
    registry: Registry = REGISTRY,
    workers: int | None = 1,
) -> dict[str, PubEvalResult]:
    """Measure each bot's points per game against PubEval.

    The games of a bot are pooled over its tasks in order, and the result is the same
    whatever the number of workers.

    :param bots: The bots to measure, PubEval not among them.
    :param games: How many games each plays: even, and at least 4.
    :param seed: The measurement's seed.
    :param registry: Where the names are resolved.
    :param workers: How many processes play; 1 plays in this process, and ``None``
        uses as many as the processors this process may use. Worker processes know
        only the built-in bots.
    :return: Each bot's result: its wins, its points per game and their 95% interval
        over the pairs.
    :raises UnknownBotError: If a name is not registered.
    :raises InvalidConfigurationError: If the games or the bots cannot be played, if
        a bot is an agent, if ``workers`` is below one, or if more than one worker is
        asked for with a registry that is not the built-in one.
    """
    tasks = tasks_for(bots, games, seed)
    for name in (*bots, PUBEVAL):
        _policy_bot(registry, name)
    count = choose_workers(workers, len(tasks))
    if count > 1 and registry is not REGISTRY:
        msg = (
            "worker processes know the built-in bots only: play a registry of "
            "your own with one worker"
        )
        raise InvalidConfigurationError(msg)
    work = _play_in_worker if count > 1 else partial(play_task, registry=registry)
    records: dict[str, list[GameRecord]] = {bot: [] for bot in bots}
    played = ordered_results(work, tasks, count)
    for task, chunk in zip(tasks, played, strict=True):
        records[task.bot] += chunk
    series = Series(games=games, seed=seed, duplicate=True)
    results: dict[str, PubEvalResult] = {}
    for bot, bot_records in records.items():
        summary = summarize(bot_records, series)
        assert summary.points_interval is not None  # noqa: S101 - 2 pairs at least
        results[bot] = PubEvalResult(
            games=summary.games,
            wins=summary.first.wins,
            seed=seed,
            points_per_game=round(summary.points_per_game, _PLACES),
            interval=Span(
                low=round(summary.points_interval.low, _PLACES),
                high=round(summary.points_interval.high, _PLACES),
            ),
        )
    return results
