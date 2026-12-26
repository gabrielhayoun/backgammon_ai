"""Results of the server benchmark, built by hand for its tests (BG-75).

The tests import this module as ``bench_builders``: they judge and print figures that
no server produced, so they need the result types filled in with chosen numbers.
"""

from bench_ladder import RungResult
from bench_process import Footprint
from bench_runs import CatchUpResult, CatchUpRun, Counters, MatchesRun
from bench_stats import Summary, summarise


def times(*milliseconds: float) -> Summary:
    """Return the summary of some times given in milliseconds."""
    return summarise(value / 1000 for value in milliseconds)


def matches_run(  # noqa: PLR0913
    *,
    store: str = "memory",
    matches: int = 25,
    p95_ms: float = 20.0,
    commands: int = 1000,
    wall: float = 1.0,
    baseline_mib: float = 100.0,
    peak_mib: float = 110.0,
    workers_mib: float = 100.0,
) -> MatchesRun:
    """Return a run whose round trips have the given 95th percentile (about)."""
    kib = 1024
    return MatchesRun(
        store=store,
        matches=matches,
        length=3,
        think=0.0,
        wall=wall,
        commands=commands,
        refused=0,
        round_trip=times(p95_ms, p95_ms, p95_ms),
        by_action={"roll": times(p95_ms), "submit_play": times(p95_ms)},
        replies=times(p95_ms * 2),
        baseline=Footprint(int(baseline_mib * kib), int(workers_mib * kib), 2),
        opened=Footprint(int((baseline_mib + 1) * kib), int(workers_mib * kib), 2),
        peak=Footprint(int(peak_mib * kib), int(workers_mib * kib), 2),
        end=Footprint(int(peak_mib * kib), int(workers_mib * kib), 2),
        driver_cpu=0.25,
        server_cpu=0.9,
        counters=Counters(
            bot_decisions=commands // 2, fallbacks=0, bot_seconds=1.0, commands=commands
        ),
    )


def catch_up_run(
    *, store: str = "memory", load: int = 25, catch_up_p95_ms: float = 30.0
) -> CatchUpRun:
    """Return a catch-up run whose 200-event reconnect has the given 95th percentile."""
    return CatchUpRun(
        store=store,
        load=load,
        probes=3,
        match_events=205,
        results=(
            CatchUpResult("nothing missed", 0, 0, 0.0, times(1), times(3), times(4)),
            CatchUpResult(
                "200 events",
                200,
                200,
                116.0,
                times(1),
                times(catch_up_p95_ms, catch_up_p95_ms, catch_up_p95_ms),
                times(catch_up_p95_ms + 1),
            ),
            CatchUpResult("snapshot", 205, 1, 0.7, times(1), times(0.5), times(2)),
        ),
    )


def rung(
    *,
    bot_id: str = "bot-td-2ply",
    concurrency: int = 2,
    fallbacks: int = 0,
    n: int = 10,
) -> RungResult:
    """Return a rung of the ladder with ``n`` decisions of about 600 ms."""
    return RungResult(
        bot_id=bot_id,
        concurrency=concurrency,
        deadline=5.0,
        times=tuple(0.6 for _ in range(n)),
        fallbacks=fallbacks,
        late=0,
    )
