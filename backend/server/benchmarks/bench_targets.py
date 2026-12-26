"""The server's performance targets, and the check that keeps them honest (BG-75).

``targets.json`` records the targets that answer PRD OQ-04: each is a name, a limit, a
direction (``max``: the figure must stay at or under it; ``min``: at or over it) and the
measurement it was set from. The limit is the measured figure with a margin, and
``.knowledge/05-operations/07-performance.md`` explains both.

:func:`figures_of` turns a run's results into the figures the targets name, and
:func:`judge` compares them with the limits, with a tolerance on top: a short run is
noisier than the long one that set the targets, so a figure may pass by that much. A
target whose figure was not measured (PostgreSQL, for a run without a database) is
skipped, never failed; a run that measured nothing at all does not pass.

>>> target = Target("command_p95_ms.memory", 20.0, "max", "ms", 5.0, "x")
>>> judge(Targets("d", 25, 2, 3, 0.25, (target,)), {"command_p95_ms.memory": 24.0})[
...     0
... ].ok
True
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal

from bench_errors import BenchmarkError
from bench_ladder import RungResult
from bench_runs import CATCH_UP_EVENTS, CatchUpRun, MatchesRun

__all__ = [
    "DEFAULT_TARGETS",
    "Target",
    "Targets",
    "Verdict",
    "figures_of",
    "format_verdicts",
    "judge",
    "load_targets",
    "parts_of",
    "passed",
]

DEFAULT_TARGETS: Final = Path(__file__).with_name("targets.json")
"""The recorded targets, next to the benchmark."""

type Direction = Literal["max", "min"]

_DIRECTIONS: Final = ("max", "min")


@dataclass(frozen=True, slots=True)
class Target:
    """One target.

    :param name: The figure's name, ``figure.store`` for a figure per store.
    :param limit: The most (``max``) or the least (``min``) the figure may be.
    :param direction: ``max`` or ``min``.
    :param unit: The figure's unit, for the table.
    :param measured: What the benchmark measured when the limit was set.
    :param basis: In words, how the limit follows from the measurement.
    :param tolerance: How far past its limit a short run's figure may be, as a fraction
        of it, for this target; the record's own when ``None``.
    """

    name: str
    limit: float
    direction: Direction
    unit: str
    measured: float
    basis: str
    tolerance: float | None = None


@dataclass(frozen=True, slots=True)
class Targets:
    """The recorded targets, and the set-up they were measured on.

    :param recorded: The day they were recorded.
    :param concurrent_matches: The matches played at once, which the per-run figures
        are read at.
    :param pool_workers: ``BG_POOL_WORKERS`` of the measured server.
    :param match_length: The matches' length in points.
    :param tolerance: How far past its limit a short run's figure may be.
    :param targets: The targets.
    """

    recorded: str
    concurrent_matches: int
    pool_workers: int
    match_length: int
    tolerance: float
    targets: tuple[Target, ...]


@dataclass(frozen=True, slots=True)
class Verdict:
    """A target judged against a figure.

    :param target: The target.
    :param figure: The measured figure; ``None`` when it was not measured.
    :param bound: The limit with the tolerance: what the figure is held to.
    :param ok: Whether the figure is within the bound; ``True`` when it was skipped.
    """

    target: Target
    figure: float | None
    bound: float
    ok: bool

    @property
    def skipped(self) -> bool:
        """Whether the figure was not measured."""
        return self.figure is None


def load_targets(path: Path = DEFAULT_TARGETS) -> Targets:
    """Read the recorded targets.

    :param path: The JSON file.
    :raises BenchmarkError: If the file is missing or is not a valid record.
    """
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
        setup = document["setup"]
        targets = tuple(
            Target(
                name=name,
                limit=float(entry["limit"]),
                direction=_direction(entry["direction"]),
                unit=str(entry["unit"]),
                measured=float(entry["measured"]),
                basis=str(entry["basis"]),
                tolerance=_optional(entry.get("tolerance")),
            )
            for name, entry in document["targets"].items()
        )
        return Targets(
            recorded=str(document["recorded"]),
            concurrent_matches=int(setup["concurrent_matches"]),
            pool_workers=int(setup["pool_workers"]),
            match_length=int(setup["match_length"]),
            tolerance=float(document["tolerance"]),
            targets=targets,
        )
    except (OSError, KeyError, TypeError, ValueError, AttributeError) as error:
        msg = f"{path}: not a record of targets ({error!r})"
        raise BenchmarkError(msg) from error


def _optional(value: object) -> float | None:
    """Return a number, or ``None`` for an absent one."""
    return None if value is None else float(value)  # type: ignore[arg-type]


def _direction(value: object) -> Direction:
    """Return a direction, or raise."""
    if value == "max":
        return "max"
    if value == "min":
        return "min"
    msg = f"a direction is one of {_DIRECTIONS}, not {value!r}"
    raise ValueError(msg)


def parts_of(targets: Targets) -> frozenset[str]:
    """Return the measurements the targets need: ``matches``, ``catch-up``, ``ladder``.

    A check makes only these: a record that names no catch-up target needs no catch-up
    run.
    """
    parts: set[str] = set()
    for target in targets.targets:
        if target.name.startswith("catch_up"):
            parts.add("catch-up")
        elif target.name.startswith(("decisions", "ladder")):
            parts.add("ladder")
        else:
            parts.add("matches")
    return frozenset(parts)


def judge(
    targets: Targets, figures: Mapping[str, float], *, tolerance: float | None = None
) -> tuple[Verdict, ...]:
    """Compare the figures with the targets' limits, with a tolerance.

    :param targets: The recorded targets.
    :param figures: What a run measured, by the targets' names.
    :param tolerance: How far past its limit a figure may be, as a fraction of it;
        a target's own, else the record's, unless given here.
    """
    verdicts: list[Verdict] = []
    for target in targets.targets:
        slack = tolerance
        if slack is None:
            slack = targets.tolerance if target.tolerance is None else target.tolerance
        figure = figures.get(target.name)
        bound = target.limit * (1 + slack if target.direction == "max" else 1 - slack)
        if figure is None:
            ok = True
        elif target.direction == "max":
            ok = figure <= bound
        else:
            ok = figure >= bound
        verdicts.append(Verdict(target, figure, bound, ok))
    return tuple(verdicts)


def passed(verdicts: Sequence[Verdict]) -> bool:
    """Say whether the run passes: nothing failed, and something was measured."""
    return all(verdict.ok for verdict in verdicts) and any(
        not verdict.skipped for verdict in verdicts
    )


def format_verdicts(verdicts: Sequence[Verdict]) -> str:
    """Write the verdicts as a table, and the overall verdict under it."""
    width = max((len(verdict.target.name) for verdict in verdicts), default=0)
    lines = [
        f"{'target':<{width}}  {'figure':>10}  {'limit':>10}  {'bound':>10}  verdict"
    ]
    for verdict in verdicts:
        target = verdict.target
        sign = "<=" if target.direction == "max" else ">="
        if verdict.figure is None:
            figure, word = "-", "skipped (not measured)"
        else:
            figure = f"{verdict.figure:.2f}"
            word = "pass" if verdict.ok else "FAIL"
        lines.append(
            f"{target.name:<{width}}  {figure:>10}  {sign}{target.limit:>8.2f}  "
            f"{verdict.bound:>10.2f}  {word} ({target.unit})"
        )
    lines.append("")
    lines.append("PASS" if passed(verdicts) else "FAIL")
    return "\n".join(lines)


def figures_of(
    *,
    targets: Targets,
    runs: Sequence[MatchesRun],
    catch_ups: Sequence[CatchUpRun],
    rungs: Sequence[RungResult],
) -> dict[str, float]:
    """Return the figures the targets name, from a run's results.

    A per-store figure comes from the run at the targets' number of concurrent
    matches; the catch-up's from the run probed under that load; the share of
    decisions without the fallback, and the slowest decision's share of its deadline,
    from every rung timed with no queue (at most as many decisions in the pool as it
    has workers).

    :param targets: The recorded targets, which say at what load to read.
    :param runs: The match runs.
    :param catch_ups: The catch-up runs.
    :param rungs: The ladder's results.
    """
    figures: dict[str, float] = {}
    for run in runs:
        if run.matches != targets.concurrent_matches:
            continue
        store = run.store
        figures[f"command_p95_ms.{store}"] = run.round_trip.milliseconds("p95")
        figures[f"commands_per_second.{store}"] = run.throughput
        figures[f"memory_per_match_mib.{store}"] = run.played_per_match_mib
        figures[f"server_rss_mib.{store}"] = run.peak.total_mib
    for catch_up in catch_ups:
        if catch_up.load != targets.concurrent_matches:
            continue
        for result in catch_up.results:
            if result.missed == CATCH_UP_EVENTS:
                figures[f"catch_up_200_p95_ms.{catch_up.store}"] = (
                    result.catch_up.milliseconds("p95")
                )
    queueless = [rung for rung in rungs if rung.concurrency <= targets.pool_workers]
    decisions = sum(rung.decisions for rung in queueless)
    if decisions:
        fallbacks = sum(rung.fallbacks for rung in queueless)
        figures["decisions_without_fallback"] = 1 - fallbacks / decisions
        figures["ladder_slowest_share_of_deadline"] = max(
            rung.summary.maximum / rung.deadline for rung in queueless
        )
    return figures
