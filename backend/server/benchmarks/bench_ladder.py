"""Time every rung of the bot ladder through the process pool, by deadline (BG-75).

The server seats each built-in bot as a :class:`~backgammon_ai.policy_agent.PolicyAgent`
in a process pool, with a deadline (``BG_BOT_DEADLINE``, 5 s) after which the heuristic
bot decides instead (ADR-012). This module builds those very seats from the catalogue
(:func:`~backgammon_server.infrastructure.catalogue.ladder_entries`, the settings'
tuning) over a real :class:`~backgammon_ai.pool.PolicyPool` whose workers load the
champion as the server's do, and asks each for its decision on :data:`POSITIONS`: the
five fixed positions of BG-56's pool test, three openings, a middle game with blots on
both sides and the heaviest position, where 5-2 gives White 40 plays.

For each rung it records every decision's time and whether the fallback played
(:func:`~backgammon_ai.fallbacks.watching_fallbacks`), at a concurrency: how many
decisions are in the pool at once. One decision at a time measures the bot; as many as
the pool has workers is the busiest the pool can be without a queue; more than that
queues decisions, whose time then includes the wait, as in the server.
"""

import asyncio
import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from backgammon_ai.decisions import DecisionRequest, pending_decision
from backgammon_ai.fallbacks import watching_fallbacks
from backgammon_ai.pool import PolicyPool
from backgammon_ai.td import ChampionPolicy, warm_champion
from backgammon_engine import (
    Board,
    CreateMatch,
    Cube,
    Dice,
    GameState,
    MatchDecider,
    MatchSettings,
    MatchState,
    Phase,
    SeatId,
    Side,
    StartGame,
    counts_from,
)
from backgammon_server.application.catalogue import SeatOptions
from backgammon_server.infrastructure.catalogue import (
    BotTuning,
    CatalogueEntry,
    ladder_entries,
)
from bench_errors import BenchmarkError
from bench_stats import Summary, summarise

__all__ = [
    "POSITIONS",
    "RungResult",
    "measure_ladder",
    "measure_rung",
    "warm_pool",
]

_DECIDER: Final = MatchDecider()
_FIVE_POINTS: Final = MatchSettings(length=5, crawford=True, jacoby=False)
_MONEY: Final = MatchSettings(length=None, crawford=False, jacoby=False)
_WARM_UP_DEADLINE: Final = 120.0


def _opening(dice: Dice) -> DecisionRequest:
    """Return White's request to play the opening roll ``dice``, which White wins."""
    created = _DECIDER.fold(
        _DECIDER.decide(
            None,
            CreateMatch(
                settings=_FIVE_POINTS, white=SeatId("white"), black=SeatId("black")
            ),
        ),
        None,
    )
    if created is None:
        msg = "a match was not created"
        raise BenchmarkError(msg)
    started = _DECIDER.fold(_DECIDER.decide(created, StartGame(opening=dice)), created)
    return _request(started)


def _to_play(
    white: dict[int, int], black: dict[int, int], dice: Dice
) -> DecisionRequest:
    """Return White's request to play ``dice`` in a money game on a hand-built board."""
    game = GameState(
        board=Board(white=counts_from(white), black=counts_from(black)),
        turn=Side.WHITE,
        cube=Cube(),
        dice=dice,
    )
    state = MatchState(
        settings=_MONEY,
        phase=Phase.AWAITING_PLAY,
        game=game,
        game_number=1,
        resignation=None,
    )
    return _request(state)


def _request(state: MatchState) -> DecisionRequest:
    """Return the request ``state`` awaits."""
    request = pending_decision(state)
    if request is None:
        msg = "a benchmark position awaits no decision"
        raise BenchmarkError(msg)
    return request


POSITIONS: Final[tuple[tuple[str, DecisionRequest], ...]] = (
    ("opening 6-1", _opening(Dice(6, 1))),
    ("opening 4-3", _opening(Dice(4, 3))),
    ("opening 5-3", _opening(Dice(5, 3))),
    (
        "middle game 6-4",
        _to_play(
            {24: 1, 18: 1, 13: 4, 9: 1, 8: 2, 6: 4, 5: 2},
            {24: 2, 13: 4, 9: 2, 8: 2, 6: 5},
            Dice(6, 4),
        ),
    ),
    (
        "heavy position 5-2",
        _to_play(
            {4: 2, 5: 2, 6: 2, 7: 3, 8: 2, 11: 1, 13: 2, 22: 1},
            {2: 2, 6: 4, 8: 3, 13: 5, 22: 1},
            Dice(5, 2),
        ),
    ),
)
"""BG-56's fixed positions: three openings, a middle game and the heaviest position."""


@dataclass(frozen=True, slots=True)
class RungResult:
    """One rung of the ladder, over the positions, at a concurrency.

    :param bot_id: The bot's catalogue id.
    :param concurrency: How many decisions were in the pool at once.
    :param deadline: The deadline the seat decides within, in seconds.
    :param times: How long each decision took, in seconds.
    :param fallbacks: How many decisions the fallback made.
    :param late: How many decisions took longer than the deadline.
    """

    bot_id: str
    concurrency: int
    deadline: float
    times: tuple[float, ...]
    fallbacks: int
    late: int

    @property
    def summary(self) -> Summary:
        """The decision times."""
        return summarise(self.times)

    @property
    def decisions(self) -> int:
        """How many decisions were asked."""
        return len(self.times)


async def warm_pool(pool: PolicyPool, workers: int) -> None:
    """Start every worker, with the champion loaded, before anything is timed.

    A worker starts on its first decision and its start-up counts against that
    decision's deadline, so a measurement that includes it would time the start, not
    the bot. The server's first decisions pay it once, which the benchmark leaves out.
    """
    request = POSITIONS[0][1]
    await asyncio.gather(
        *(
            pool.decide(ChampionPolicy(1), request, deadline=_WARM_UP_DEADLINE)
            for _ in range(workers)
        )
    )


async def _decide(
    entry: CatalogueEntry,
    pool: PolicyPool,
    tuning: BotTuning,
    request: DecisionRequest,
    gate: asyncio.Semaphore,
) -> tuple[float, bool]:
    """Ask a fresh seat of ``entry`` for one decision; return its time and fallback."""
    agent = entry.seat(pool, tuning, SeatOptions())
    async with gate:
        with watching_fallbacks() as reasons:
            started = time.perf_counter()
            decision = await agent.decide(request)
            elapsed = time.perf_counter() - started
    if not request.allows(decision):
        msg = f"{entry.id} answered a decision the position does not allow"
        raise BenchmarkError(msg)
    return elapsed, bool(reasons)


async def measure_rung(  # noqa: PLR0913
    entry: CatalogueEntry,
    pool: PolicyPool,
    tuning: BotTuning,
    *,
    repetitions: int,
    concurrency: int,
    positions: Sequence[tuple[str, DecisionRequest]] = POSITIONS,
) -> RungResult:
    """Time one bot's decisions on the positions, ``repetitions`` times each.

    :param entry: The bot's catalogue entry.
    :param pool: The process pool, its workers started.
    :param tuning: The deadline and the budget the server's settings give.
    :param repetitions: How many times each position is asked.
    :param concurrency: How many decisions are in the pool at once.
    :param positions: The positions to ask; BG-56's five by default.
    """
    gate = asyncio.Semaphore(concurrency)
    requests = [request for _ in range(repetitions) for _, request in positions]
    outcomes = await asyncio.gather(
        *(_decide(entry, pool, tuning, request, gate) for request in requests)
    )
    times = tuple(elapsed for elapsed, _ in outcomes)
    return RungResult(
        bot_id=str(entry.id),
        concurrency=concurrency,
        deadline=tuning.deadline,
        times=times,
        fallbacks=sum(fell_back for _, fell_back in outcomes),
        late=sum(elapsed > tuning.deadline for elapsed in times),
    )


async def measure_ladder(
    *,
    workers: int,
    repetitions: int,
    concurrencies: Sequence[int],
    tuning: BotTuning | None = None,
    bots: Sequence[str] | None = None,
) -> list[RungResult]:
    """Time every rung of the ladder, at each concurrency, through a real pool.

    :param workers: The pool's worker processes (``BG_POOL_WORKERS``).
    :param repetitions: How many times each position is asked of each rung.
    :param concurrencies: The decisions in the pool at once; one pass each.
    :param tuning: The deadline and the budget; the benchmarks' defaults unless given.
    :param bots: The catalogue ids to time, in order; the whole ladder by default.
    :return: One result per rung and concurrency, rung by rung.
    """
    the_tuning = BotTuning() if tuning is None else tuning
    entries = [
        entry for entry in ladder_entries() if bots is None or str(entry.id) in bots
    ]
    results: list[RungResult] = []
    with PolicyPool(workers=workers, initializer=warm_champion) as pool:
        await warm_pool(pool, workers)
        for entry in entries:
            for concurrency in concurrencies:
                results.append(
                    await measure_rung(
                        entry,
                        pool,
                        the_tuning,
                        repetitions=repetitions,
                        concurrency=concurrency,
                    )
                )
    return results
