"""Measure the server over loopback, and check it against its targets (BG-75).

Run it from the repository's root::

    make bench-server                 # the in-memory store, a few minutes
    make bench-server-check           # a short run against targets.json, with a verdict
    export BG_BENCH_DATABASE_URL=postgresql://backgammon@127.0.0.1:55432/backgammon
    make bench-server                 # PostgreSQL too (make db-up, make db-migrate)

``run`` starts the real server (:mod:`bench_serve`) as a process of its own and plays
guests against it with the protocol a browser speaks (:mod:`bench_guest`):

- **matches**: for each number of concurrent matches, each a guest against the Random
  bot with seeded dice and a fixed command mix, the commands' round trip (p50, p95,
  p99), the throughput, and the server's memory (:func:`bench_runs.run_matches`);
- **catch-up**: a reconnect that catches up 200 events, the bound of ADR-005, with the
  server idle and with matches in play (:func:`bench_runs.run_catch_up`);
- **ladder**: the decision time of every rung of the bot ladder over BG-56's five
  positions, through a process pool, against the 5 s deadline (:mod:`bench_ladder`).

It runs on the in-memory store and, when ``--database-url`` (or the environment's
``BG_BENCH_DATABASE_URL``) names a PostgreSQL database, on that too: the server
creates guests and matches there, so use a database made for the benchmark. No paid
model is ever seated. The figures move with the machine's load, which the header
prints; read them as ``.knowledge/05-operations/07-performance.md`` explains.

``check`` makes a shorter run at the recorded targets' load and prints a verdict for
each target: a figure passes within the target's limit plus a tolerance, and the
process exits 1 when any fails. It is local; no workflow runs it.
"""

import argparse
import asyncio
import os
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from bench_errors import BenchmarkError
from bench_ladder import RungResult, measure_ladder
from bench_report import (
    as_json,
    format_by_action,
    format_catch_up,
    format_ladder,
    format_matches,
    format_memory,
    machine,
)
from bench_runs import (
    CatchUpRun,
    MatchesRun,
    Store,
    run_catch_up,
    run_matches,
)
from bench_targets import (
    DEFAULT_TARGETS,
    Targets,
    figures_of,
    format_verdicts,
    judge,
    load_targets,
    parts_of,
    passed,
)

DEFAULT_PORT: Final = 8175
DEFAULT_SEED: Final = 75
DEFAULT_MATCHES: Final = (1, 10, 25, 50)
DEFAULT_LENGTH: Final = 3
DEFAULT_POOL_WORKERS: Final = 2
DEFAULT_PROBES: Final = 30
DEFAULT_LOADS: Final = (0, 25)
DEFAULT_REPETITIONS: Final = 5
DEFAULT_CONCURRENCIES: Final = (1, 2, 8)
PARTS: Final = ("matches", "catch-up", "ladder")
DATABASE_VARIABLE: Final = "BG_BENCH_DATABASE_URL"

CHECK_PROBES: Final = 10
CHECK_REPETITIONS: Final = 1

type Say = Callable[[str], None]
"""Tells the person running the benchmark what it is doing."""


@dataclass(frozen=True, slots=True)
class Plan:
    """What to measure.

    :param stores: The stores to run on.
    :param matches: The numbers of concurrent matches to play.
    :param length: The matches' length in points.
    :param think: Seconds each guest waits before each command, give or take half.
    :param pool_workers: ``BG_POOL_WORKERS`` of the server, and the ladder's pool.
    :param seed: The seed of the server's dice.
    :param port: The server's loopback port.
    :param probes: How many reconnects of each kind.
    :param loads: The matches in play while the catch-up is probed.
    :param repetitions: How many times each position is asked of each rung.
    :param concurrencies: The decisions in the pool at once.
    :param parts: Which measurements to make.
    :param bots: The ladder's catalogue ids to time; every rung when empty.
    """

    stores: tuple[Store, ...]
    matches: tuple[int, ...]
    length: int
    think: float
    pool_workers: int
    seed: int
    port: int
    probes: int
    loads: tuple[int, ...]
    repetitions: int
    concurrencies: tuple[int, ...]
    parts: frozenset[str]
    bots: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Results:
    """What a plan measured."""

    runs: tuple[MatchesRun, ...]
    catch_ups: tuple[CatchUpRun, ...]
    rungs: tuple[RungResult, ...]


async def collect(plan: Plan, say: Say) -> Results:
    """Make the measurements of a plan, one server at a time."""
    runs: list[MatchesRun] = []
    catch_ups: list[CatchUpRun] = []
    rungs: list[RungResult] = []
    for store in plan.stores:
        if "matches" in plan.parts:
            for matches in plan.matches:
                say(f"{store.name}: {matches} concurrent matches")
                runs.append(
                    await run_matches(
                        store,
                        matches=matches,
                        length=plan.length,
                        think=plan.think,
                        port=plan.port,
                        seed=plan.seed,
                        pool_workers=plan.pool_workers,
                    )
                )
        if "catch-up" in plan.parts:
            for load in plan.loads:
                say(f"{store.name}: catching up 200 events, {load} matches in play")
                catch_ups.append(
                    await run_catch_up(
                        store,
                        load=load,
                        probes=plan.probes,
                        length=plan.length,
                        port=plan.port,
                        seed=plan.seed,
                        pool_workers=plan.pool_workers,
                    )
                )
    if "ladder" in plan.parts:
        say("the ladder through the process pool")
        rungs.extend(
            await measure_ladder(
                workers=plan.pool_workers,
                repetitions=plan.repetitions,
                concurrencies=plan.concurrencies,
                bots=plan.bots or None,
            )
        )
    return Results(tuple(runs), tuple(catch_ups), tuple(rungs))


def numbers(text: str) -> tuple[int, ...]:
    """Read a comma-separated list of whole numbers, such as ``1,10,25``."""
    try:
        values = tuple(int(part) for part in text.split(",") if part.strip())
    except ValueError as error:
        msg = f"expected whole numbers separated by commas, not {text!r}"
        raise argparse.ArgumentTypeError(msg) from error
    if not values or any(value < 0 for value in values):
        msg = f"expected at least one number, none below 0, not {text!r}"
        raise argparse.ArgumentTypeError(msg)
    return values


def parse_arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    """Read the command line."""
    parser = argparse.ArgumentParser(
        description="Measure the server over loopback, and check its targets."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (
        ("run", "make the whole measurement and print its tables"),
        ("check", "make a short run and compare it with the recorded targets"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument(
            "--database-url",
            default=os.environ.get(DATABASE_VARIABLE),
            help=f"a PostgreSQL URL to run on too (default: {DATABASE_VARIABLE})",
        )
        command.add_argument("--port", type=int, default=DEFAULT_PORT)
        command.add_argument("--seed", type=int, default=DEFAULT_SEED)
    run = commands.choices["run"]
    run.add_argument("--matches", type=numbers, default=DEFAULT_MATCHES)
    run.add_argument("--length", type=int, default=DEFAULT_LENGTH)
    run.add_argument(
        "--think", type=float, default=0.0, help="seconds before a command"
    )
    run.add_argument("--pool-workers", type=int, default=DEFAULT_POOL_WORKERS)
    run.add_argument("--probes", type=int, default=DEFAULT_PROBES)
    run.add_argument("--catch-up-load", type=numbers, default=DEFAULT_LOADS)
    run.add_argument("--ladder-repetitions", type=int, default=DEFAULT_REPETITIONS)
    run.add_argument(
        "--ladder-concurrency", type=numbers, default=DEFAULT_CONCURRENCIES
    )
    run.add_argument(
        "--ladder-bots",
        default="",
        help="catalogue ids to time, comma-separated (default: every rung)",
    )
    run.add_argument(
        "--parts",
        default=",".join(PARTS),
        help=f"what to measure, from {', '.join(PARTS)} (default: all)",
    )
    run.add_argument("--json", type=Path, help="also write the results to this file")
    check = commands.choices["check"]
    check.add_argument("--targets", type=Path, default=DEFAULT_TARGETS)
    check.add_argument("--tolerance", type=float, help="the record's unless given")
    return parser.parse_args(argv)


def stores_of(database_url: str | None) -> tuple[Store, ...]:
    """Return the stores to run on: memory, and PostgreSQL when a URL is given."""
    stores = [Store("memory")]
    if database_url:
        stores.append(Store("postgresql", database_url))
    return tuple(stores)


def plan_for_run(arguments: argparse.Namespace) -> Plan:
    """Make the plan of ``run`` from its arguments.

    :raises BenchmarkError: If ``--parts`` names something that is not a part.
    """
    parts = frozenset(part.strip() for part in arguments.parts.split(","))
    if not parts <= set(PARTS):
        msg = f"--parts: expected some of {', '.join(PARTS)}, not {arguments.parts!r}"
        raise BenchmarkError(msg)
    return Plan(
        stores=stores_of(arguments.database_url),
        matches=arguments.matches,
        length=arguments.length,
        think=arguments.think,
        pool_workers=arguments.pool_workers,
        seed=arguments.seed,
        port=arguments.port,
        probes=arguments.probes,
        loads=arguments.catch_up_load,
        repetitions=arguments.ladder_repetitions,
        concurrencies=arguments.ladder_concurrency,
        parts=parts,
        bots=tuple(bot for bot in arguments.ladder_bots.split(",") if bot),
    )


def plan_for_check(arguments: argparse.Namespace, targets: Targets) -> Plan:
    """Make the short plan of ``check``: the targets' load, a few probes, one pass.

    Only the measurements that the recorded targets name are made.
    """
    return Plan(
        stores=stores_of(arguments.database_url),
        matches=(targets.concurrent_matches,),
        length=targets.match_length,
        think=0.0,
        pool_workers=targets.pool_workers,
        seed=arguments.seed,
        port=arguments.port,
        probes=CHECK_PROBES,
        loads=(targets.concurrent_matches,),
        repetitions=CHECK_REPETITIONS,
        concurrencies=(targets.pool_workers,),
        parts=parts_of(targets),
    )


def header(plan: Plan, title: str) -> str:
    """Write what is about to run, and on what machine at what load."""
    stores = ", ".join(store.name for store in plan.stores)
    return (
        f"{title}: {machine().header()}\n"
        f"Server: one uvicorn worker over loopback, production settings with the "
        f"metrics on, {plan.pool_workers} pool workers, seeded dice "
        f"(seed {plan.seed}); stores: {stores}.\n"
        f"Matches: {plan.length} points, a guest against the Random bot, "
        f"{plan.think:g} s between commands."
    )


def say(message: str) -> None:
    """Tell the person running the benchmark what is happening, on standard error."""
    print(f"... {message}", file=sys.stderr, flush=True)


def print_results(results: Results) -> None:
    """Print each measurement's table."""
    if results.runs:
        print(f"\nCommands, by concurrent matches\n{format_matches(results.runs)}")
        print(f"\nRound trip by command\n{format_by_action(results.runs)}")
        print(f"\nMemory\n{format_memory(results.runs)}")
    if results.catch_ups:
        print(
            f"\nReconnect: catching up 200 events\n{format_catch_up(results.catch_ups)}"
        )
    if results.rungs:
        print(f"\nThe ladder through the pool\n{format_ladder(results.rungs)}")


def run_command(arguments: argparse.Namespace) -> int:
    """Make the whole measurement and print its tables."""
    plan = plan_for_run(arguments)
    print(header(plan, "Server benchmark"))
    results = asyncio.run(collect(plan, say))
    print_results(results)
    if arguments.json is not None:
        arguments.json.write_text(
            as_json(
                where=machine(),
                runs=results.runs,
                catch_ups=results.catch_ups,
                rungs=results.rungs,
            ),
            encoding="utf-8",
        )
        print(f"\nwrote {arguments.json}")
    return 0


def check_command(arguments: argparse.Namespace) -> int:
    """Make a short run, and print the verdict on the recorded targets."""
    targets = load_targets(arguments.targets)
    plan = plan_for_check(arguments, targets)
    print(header(plan, "Server benchmark check"))
    print(f"Targets recorded {targets.recorded} ({arguments.targets}).")
    results = asyncio.run(collect(plan, say))
    figures = figures_of(
        targets=targets,
        runs=results.runs,
        catch_ups=results.catch_ups,
        rungs=results.rungs,
    )
    verdicts = judge(targets, figures, tolerance=arguments.tolerance)
    print()
    print(format_verdicts(verdicts))
    return 0 if passed(verdicts) else 1


def main(argv: Sequence[str] | None = None) -> int:
    """Run the benchmark; the exit status is 0, or 1 when ``check`` fails, or 2."""
    arguments = parse_arguments(argv)
    try:
        if arguments.command == "run":
            return run_command(arguments)
        return check_command(arguments)
    except BenchmarkError as error:
        print(f"server_benchmark: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
