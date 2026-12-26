"""Print the server benchmark's results as tables, and as JSON (BG-75).

The tables read like those of ``make bench`` and ``make bench-search``: a header that
says what ran, where and how busy the machine was, then one table for each
measurement. Times are in milliseconds, memory in MiB. :func:`machine` reads the
machine from the standard library and, for the processor's name, from ``sysctl`` on a
Mac; the load average is the one the system keeps, which is why the benchmark prints it
before every run: a figure taken on a busy machine is not the machine's.
"""

import contextlib
import dataclasses
import json
import os
import platform
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from bench_ladder import RungResult
from bench_runs import CatchUpRun, MatchesRun

__all__ = [
    "Machine",
    "as_json",
    "format_by_action",
    "format_catch_up",
    "format_ladder",
    "format_matches",
    "format_memory",
    "machine",
    "table",
]

_GIB: Final = 1024**3


@dataclass(frozen=True, slots=True)
class Machine:
    """The machine a run was made on, and how busy it was.

    :param description: Python, the system and the processor.
    :param processors: How many logical processors.
    :param memory_gib: The physical memory.
    :param load: The load average over 1, 5 and 15 minutes.
    """

    description: str
    processors: int
    memory_gib: float
    load: tuple[float, float, float]

    def header(self) -> str:
        """Write the machine in one line, the load last."""
        one, five, fifteen = self.load
        return (
            f"{self.description}; {self.processors} processors, "
            f"{self.memory_gib:.0f} GiB; "
            f"load average {one:.1f} {five:.1f} {fifteen:.1f}"
        )


def machine() -> Machine:
    """Read the machine and its load now."""
    brand = ""
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        brand = subprocess.run(
            ["sysctl", "-n", "machdep.cpu.brand_string"],  # noqa: S607
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        ).stdout.strip()
    processor = brand or platform.processor() or platform.machine()
    memory = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    return Machine(
        description=(
            f"CPython {platform.python_version()}, {platform.platform()} on {processor}"
        ),
        processors=os.cpu_count() or 1,
        memory_gib=memory / _GIB,
        load=os.getloadavg(),
    )


def table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    """Lay out rows under headers: the first column left, the others right-aligned."""
    columns = (
        list(zip(headers, *rows, strict=True)) if rows else [(h,) for h in headers]
    )
    widths = [max(len(cell) for cell in column) for column in columns]

    def line(cells: Sequence[str]) -> str:
        first, *others = (
            cell.ljust(width) if index == 0 else cell.rjust(width)
            for index, (cell, width) in enumerate(zip(cells, widths, strict=True))
        )
        return " ".join([first, *others])

    return "\n".join([line(headers), *(line(row) for row in rows)])


def _ms(value: float) -> str:
    """Write a time of milliseconds."""
    return f"{value:.2f}" if value < 100 else f"{value:.0f}"  # noqa: PLR2004


def format_matches(runs: Sequence[MatchesRun]) -> str:
    """Write the commands' round trips and the throughput, a row to a run."""
    rows = []
    for run in runs:
        trip = run.round_trip
        rows.append(
            [
                run.store,
                str(run.matches),
                f"{run.commands:,}",
                f"{run.wall:.1f}",
                f"{run.throughput:.0f}",
                *(_ms(trip.milliseconds(name)) for name in ("p50", "p95", "p99")),
                _ms(trip.milliseconds("maximum")),
                _ms(run.replies.milliseconds("p50")),
                _ms(run.replies.milliseconds("p95")),
                f"{run.server_cpu:.0%}",
                f"{run.driver_cpu:.0%}",
                str(run.counters.fallbacks),
            ]
        )
    headers = [
        *("store", "matches", "commands", "wall s", "cmd/s"),
        *(
            "p50 ms",
            "p95 ms",
            "p99 ms",
            "max ms",
            "turn p50",
            "turn p95",
            "srv cpu",
            "cli cpu",
            "fb",
        ),
    ]
    note = (
        "round trip (p50 to max): a command sent to its ack. turn: a play sent to the "
        "guest's next decision, the bot's turn in the pool included. srv cpu, cli cpu: "
        "the share of one processor the server process and the benchmark's own client "
        "used. fb: decisions the fallback made."
    )
    return f"{table(headers, rows)}\n\n{note}"


def format_by_action(runs: Sequence[MatchesRun]) -> str:
    """Write each command type's p50 and p95, a row to a run and type."""
    rows = [
        [
            run.store,
            str(run.matches),
            name,
            f"{summary.count:,}",
            _ms(summary.milliseconds("p50")),
            _ms(summary.milliseconds("p95")),
        ]
        for run in runs
        for name, summary in sorted(run.by_action.items())
    ]
    headers = ["store", "matches", "command", "count", "p50 ms", "p95 ms"]
    return table(headers, rows)


def format_memory(runs: Sequence[MatchesRun]) -> str:
    """Write the memory of each run: the server alone, its workers, a match's share."""
    rows = [
        [
            run.store,
            str(run.matches),
            f"{run.baseline.server_mib:.1f}",
            f"{run.opened.server_mib:.1f}",
            f"{run.peak.server_mib:.1f}",
            f"{run.end.server_mib:.1f}",
            f"{run.open_per_match_mib:.3f}",
            f"{run.played_per_match_mib:.3f}",
            f"{run.kept_per_match_mib:.3f}",
            f"{run.peak.workers_mib:.1f}",
            f"{run.peak.total_mib:.1f}",
        ]
        for run in runs
    ]
    headers = [
        *("store", "matches", "base", "open", "peak", "end"),
        *("open/m", "play/m", "kept/m", "workers", "whole"),
    ]
    note = (
        "MiB of resident memory. base, open, peak, end: the server process after its "
        "first match, with every match open and idle, at its largest while they play, "
        "and after they finish. /m: the growth over base per match (open; at the peak; "
        "kept once finished). workers: the pools' worker processes at the peak. whole: "
        "server and workers at the peak."
    )
    return f"{table(headers, rows)}\n\n{note}"


def format_catch_up(runs: Sequence[CatchUpRun]) -> str:
    """Write each kind of reconnect, a row to a run and kind."""
    rows = [
        [
            run.store,
            str(run.load),
            result.name,
            str(result.messages),
            f"{result.kibibytes:.1f}",
            _ms(result.connect.milliseconds("p50")),
            *(_ms(result.catch_up.milliseconds(n)) for n in ("p50", "p95", "maximum")),
            _ms(result.ready.milliseconds("p50")),
            _ms(result.ready.milliseconds("p95")),
        ]
        for run in runs
        for result in run.results
    ]
    headers = [
        *("store", "load", "reconnect", "frames", "KiB", "connect"),
        *("catch p50", "catch p95", "catch max", "ready p50", "ready p95"),
    ]
    note = (
        "ms. load: other matches in play. connect: the socket's opening. catch: hello "
        "sent to presence received, the server's catch-up. ready: starting to connect "
        "to the guest's decision received."
    )
    return f"{table(headers, rows)}\n\n{note}"


def format_ladder(rungs: Sequence[RungResult]) -> str:
    """Write each rung at each concurrency against its deadline."""
    rows = []
    for rung in rungs:
        summary = rung.summary
        rows.append(
            [
                rung.bot_id,
                str(rung.concurrency),
                str(rung.decisions),
                _ms(summary.milliseconds("p50")),
                _ms(summary.milliseconds("p95")),
                _ms(summary.milliseconds("maximum")),
                f"{rung.deadline:.1f}",
                f"{summary.maximum / rung.deadline:.1%}",
                str(rung.fallbacks),
                str(rung.late),
            ]
        )
    headers = [
        *("bot", "conc", "n", "p50 ms", "p95 ms", "max ms"),
        *("deadline s", "max/deadline", "fallbacks", "late"),
    ]
    note = (
        "Decisions on BG-56's five positions through the process pool. conc: decisions "
        "in the pool at once. fallbacks: decisions the heuristic bot made after the "
        "deadline or a failure. late: decisions that took longer than the deadline."
    )
    return f"{table(headers, rows)}\n\n{note}"


def as_json(
    *,
    where: Machine,
    runs: Sequence[MatchesRun],
    catch_ups: Sequence[CatchUpRun],
    rungs: Sequence[RungResult],
) -> str:
    """Write the whole report as JSON, so that the numbers can be kept and compared."""
    document = {
        "machine": dataclasses.asdict(where),
        "python": sys.version,
        "matches": [dataclasses.asdict(run) for run in runs],
        "catch_up": [dataclasses.asdict(run) for run in catch_ups],
        "ladder": [dataclasses.asdict(rung) for rung in rungs],
    }
    return json.dumps(document, indent=2)
