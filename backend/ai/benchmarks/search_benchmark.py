"""Time the search bots' decisions on a fixed, seeded workload of game positions.

Run it from the repository root::

    make bench-search
    uv run python backend/ai/benchmarks/search_benchmark.py --games 60 --every 50

It plays ``--games`` games of the 0-ply bot on the heuristic evaluator, with dice from
a random generator seeded with ``--seed``, and keeps every decision with more than one
play. It values each of them at 1 ply with the reference search and with the fast
search, and checks that both choose the same play with the same values before it
prints anything; it then values every ``--every``-th decision at 2 plies with the fast
search, with the top-8 and the top-4 filters (``--every 0`` skips them: the reference
takes many seconds a decision at 2 plies). Each row gives a search's decision times,
its decisions per second, how many positions the evaluator valued and in how many
calls, and, for the fast search, the share of its table's lookups that found a value.

A second table times the evaluators alone (spec BG-53, Q008): every unfinished
position the workload's plays lead to, valued by the heuristic evaluator and by the
TD network in batches of 300, about a chance node's batch at the last ply, and by the
network one position at a time. The network is drawn from a fixed seed, untrained:
any weights cost the same arithmetic.

The standard library is used, and numpy through the TD network. The decisions run
once each, with the garbage collector on, as they run in a game, so the times move
with the machine's load: the header prints the load average. The benchmark is not a
test, and ``make check`` never runs it. How to read the tables, and the recorded
results, are on the knowledge base's "n-ply Search" and "TD Network" pages,
``.knowledge/03-ai/08-search.md`` and ``.knowledge/03-ai/09-td-network.md``.
"""

import argparse
import math
import os
import platform
import random
import statistics
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final, override

from backgammon_ai.evaluators import HeuristicEvaluator
from backgammon_ai.search import (
    Evaluator,
    Expectiminimax,
    FastExpectiminimax,
    Position,
    TranspositionTable,
    child,
    points_won,
)
from backgammon_ai.td import TDEvaluator, random_network
from backgammon_engine import (
    DIE_FACES,
    OFF,
    Dice,
    Play,
    Side,
    apply_play,
    legal_plays,
    starting_board,
)

type Decision = tuple[Position, tuple[Play, ...]]
type Values = tuple[float | None, ...]

DEFAULT_GAMES: Final = 10
DEFAULT_SEED: Final = 2026
DEFAULT_EVERY: Final = 20
TOLERANCE: Final = 1e-12
"""The largest difference allowed between the two searches' values (spec BG-48)."""

EVALUATOR_BATCH: Final = 300
"""Positions per call in the evaluator table: about a chance node's batch at the last
ply (spec BG-48, Q001)."""

TD_SEED: Final = 53
"""The seed of the network the evaluator table times."""

_MILLISECONDS: Final = 1000
_MICROSECONDS: Final = 1_000_000
_PERCENTILE: Final = 0.99
_ROW: Final = "{:<10} {:>5} {:>5} {:>9} {:>10} {:>9} {:>9} {:>11} {:>12} {:>12} {:>9}"
_EVALUATOR_ROW: Final = "{:<10} {:>5} {:>10} {:>12} {:>12}"


class CountingEvaluator(Evaluator):
    """The heuristic evaluator, counting its calls and the positions it values."""

    __slots__ = ("calls", "inner", "positions")

    def __init__(self) -> None:
        """Start the counts at zero."""
        self.inner = HeuristicEvaluator()
        self.calls = 0
        self.positions = 0

    @override
    def evaluate(self, positions: Sequence[Position]) -> list[float]:
        """Count the call and its positions, and value them."""
        self.calls += 1
        self.positions += len(positions)
        return self.inner.evaluate(positions)


@dataclass(frozen=True, slots=True)
class Row:
    """One search's results on its share of the workload.

    :param search: ``reference`` or ``fast``.
    :param plies: The depth searched.
    :param top_k: The filter.
    :param seconds: Each decision's time, in the workload's order.
    :param positions: The positions the evaluator valued, over all the decisions.
    :param calls: The evaluator's calls, over all the decisions.
    :param hit_rate: The share of table lookups that found a value; ``None`` for the
        reference, which has no table.
    """

    search: str
    plies: int
    top_k: int
    seconds: tuple[float, ...]
    positions: int
    calls: int
    hit_rate: float | None


@dataclass(frozen=True, slots=True)
class EvaluatorRow:
    """One evaluator's time on the workload's positions, in batches of one size.

    :param evaluator: ``heuristic`` or ``td``.
    :param batch: The positions of each call; the last call may hold fewer.
    :param positions: The positions valued.
    :param seconds: The time all the calls took.
    """

    evaluator: str
    batch: int
    positions: int
    seconds: float


@dataclass(frozen=True, slots=True)
class Options:
    """The benchmark's options: the workload and the share searched at 2 plies.

    :param games: How many games of the 0-ply bot to collect decisions from.
    :param seed: The seed of the dice.
    :param every: Search every ``every``-th decision at 2 plies; 0 for none.
    """

    games: int
    seed: int
    every: int


def parse_options(argv: Sequence[str] | None = None) -> Options:
    """Read the options from the command line.

    :param argv: The arguments, without the program's name; the process's own
        arguments when omitted.
    :return: The options, with the defaults for those not given.
    """
    parser = argparse.ArgumentParser(
        description="Time the search on decisions from seeded games of the 0-ply bot."
    )
    parser.add_argument(
        "--games",
        type=whole_number(minimum=1),
        default=DEFAULT_GAMES,
        help="games to collect decisions from (default: %(default)s)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help="the seed of the dice (default: %(default)s)",
    )
    parser.add_argument(
        "--every",
        type=whole_number(minimum=0),
        default=DEFAULT_EVERY,
        help="search every N-th decision at 2 plies, 0 for none (default: %(default)s)",
    )
    namespace = parser.parse_args(argv)
    return Options(games=namespace.games, seed=namespace.seed, every=namespace.every)


def whole_number(*, minimum: int) -> Callable[[str], int]:
    """Return an :mod:`argparse` type: a whole number of at least ``minimum``."""

    def read(text: str) -> int:
        if not text.isdigit() or int(text) < minimum:
            msg = f"expected a whole number of at least {minimum}, not {text!r}"
            raise argparse.ArgumentTypeError(msg)
        return int(text)

    return read


def first_best(values: Values) -> int:
    """Return the play a search bot chooses: the highest value, the first of equals."""
    best_id = 0
    best: float | None = None
    for play_id, value in enumerate(values):
        if value is not None and (best is None or value > best):
            best_id, best = play_id, value
    return best_id


def decisions(games: int, seed: int) -> list[Decision]:
    """Return every decision with a choice in ``games`` seeded games of the 0-ply bot.

    Each game starts from the starting position, White to move, and both sides play
    the heuristic evaluator's 0-ply choice until one has borne off every checker.

    :param games: How many games to play.
    :param seed: The seed of the random generator that rolls the dice.
    :return: The position and the legal plays of every decision with a choice.
    """
    rng = random.Random(seed)  # noqa: S311 - a reproducible workload, not a secret
    search = FastExpectiminimax(HeuristicEvaluator())
    found: list[Decision] = []
    for _ in range(games):
        board, side = starting_board(), Side.WHITE
        while board.counts(side.opponent)[OFF] < board.variant.checkers_per_side:
            dice = Dice(rng.choice(DIE_FACES), rng.choice(DIE_FACES))
            plays = legal_plays(board, side, dice)
            position = Position(board.counts(side), board.counts(side.opponent))
            choice = 0
            if len(plays) > 1:
                found.append((position, plays))
                choice = first_best(search.play_values(position, plays, plies=0))
            board = apply_play(board, side, plays[choice])
            side = side.opponent
    return found


def time_reference(
    workload: Sequence[Decision], plies: int
) -> tuple[Row, list[Values]]:
    """Time the reference search on every decision; return its row and its values."""
    evaluator = CountingEvaluator()
    search = Expectiminimax(evaluator)
    seconds: list[float] = []
    found: list[Values] = []
    for position, plays in workload:
        start = time.perf_counter()
        found.append(search.play_values(position, plays, plies=plies))
        seconds.append(time.perf_counter() - start)
    row = Row(
        search="reference",
        plies=plies,
        top_k=search.top_k,
        seconds=tuple(seconds),
        positions=evaluator.positions,
        calls=evaluator.calls,
        hit_rate=None,
    )
    return row, found


def time_fast(
    workload: Sequence[Decision], plies: int, top_k: int
) -> tuple[Row, list[Values]]:
    """Time the fast search on every decision, a new table each; return its row."""
    evaluator = CountingEvaluator()
    search = FastExpectiminimax(evaluator, top_k=top_k)
    seconds: list[float] = []
    found: list[Values] = []
    lookups = hits = 0
    for position, plays in workload:
        start = time.perf_counter()
        table = TranspositionTable()
        found.append(search.play_values(position, plays, plies=plies, table=table))
        seconds.append(time.perf_counter() - start)
        lookups += table.lookups
        hits += table.hits
    row = Row(
        search="fast",
        plies=plies,
        top_k=top_k,
        seconds=tuple(seconds),
        positions=evaluator.positions,
        calls=evaluator.calls,
        hit_rate=hits / lookups if lookups else 0.0,
    )
    return row, found


def leaf_positions(workload: Sequence[Decision]) -> list[Position]:
    """Return the unfinished positions the workload's plays lead to, in order."""
    children = (child(position, play) for position, plays in workload for play in plays)
    return [after for after in children if not points_won(after)]


def time_evaluator(
    name: str, evaluator: Evaluator, positions: Sequence[Position], batch: int
) -> EvaluatorRow:
    """Time ``evaluator`` on ``positions``, ``batch`` of them a call; return its row."""
    calls = [
        positions[start : start + batch] for start in range(0, len(positions), batch)
    ]
    start = time.perf_counter()
    for call in calls:
        evaluator.evaluate(call)
    seconds = time.perf_counter() - start
    return EvaluatorRow(
        evaluator=name, batch=batch, positions=len(positions), seconds=seconds
    )


def evaluator_rows(workload: Sequence[Decision]) -> list[EvaluatorRow]:
    """Time the heuristic and the network in batches, and the network one by one."""
    positions = leaf_positions(workload)
    network = TDEvaluator(random_network(TD_SEED))
    return [
        time_evaluator("heuristic", HeuristicEvaluator(), positions, EVALUATOR_BATCH),
        time_evaluator("td", network, positions, 1),
        time_evaluator("td", network, positions, EVALUATOR_BATCH),
    ]


def disagreements(found: Sequence[Values], expected: Sequence[Values]) -> int:
    """Count the decisions where two searches' choices or values differ."""
    wrong = 0
    for mine, right in zip(found, expected, strict=True):
        same_values = all(
            (value is None) == (exact is None)
            and (
                value is None
                or exact is None
                or math.isclose(value, exact, rel_tol=TOLERANCE, abs_tol=TOLERANCE)
            )
            for value, exact in zip(mine, right, strict=True)
        )
        wrong += not same_values or first_best(mine) != first_best(right)
    return wrong


def print_evaluators(rows: Sequence[EvaluatorRow]) -> None:
    """Print the evaluator table: positions per second, by evaluator and batch."""
    print()
    print(
        "Evaluators: the unfinished positions the workload's plays lead to; the TD "
        f"network drawn from seed {TD_SEED}, untrained"
    )
    print()
    print(
        _EVALUATOR_ROW.format(
            "evaluator", "batch", "positions", "positions/s", "us/position"
        )
    )
    for row in rows:
        print(
            _EVALUATOR_ROW.format(
                row.evaluator,
                row.batch,
                f"{row.positions:,}",
                f"{row.positions / row.seconds:,.0f}",
                f"{row.seconds / row.positions * _MICROSECONDS:.1f}",
            )
        )


def print_table(
    options: Options, workload: Sequence[Decision], rows: Sequence[Row]
) -> None:
    """Print the header and one row per search and depth."""
    load = os.getloadavg()[0]
    print(
        f"Search benchmark: {platform.python_implementation()} "
        f"{platform.python_version()}, {platform.platform(terse=True)} on "
        f"{platform.machine()}; load average {load:.1f}"
    )
    sampled = f"every {options.every}th at 2 plies" if options.every else "no 2 plies"
    print(
        f"Workload: {len(workload):,} decisions with a choice from {options.games} "
        f"games of the 0-ply bot (seed {options.seed}), {sampled}; the heuristic "
        "evaluator"
    )
    print()
    print(
        _ROW.format(
            "search",
            "plies",
            "top-k",
            "decisions",
            "median ms",
            "p99 ms",
            "max ms",
            "decisions/s",
            "evals/decision",
            "calls/decision",
            "hit rate",
        )
    )
    for row in rows:
        ordered = sorted(row.seconds)
        count = len(ordered)
        p99 = ordered[min(count - 1, int(_PERCENTILE * count))]
        print(
            _ROW.format(
                row.search,
                row.plies,
                row.top_k,
                f"{count:,}",
                f"{statistics.median(ordered) * _MILLISECONDS:.1f}",
                f"{p99 * _MILLISECONDS:.1f}",
                f"{ordered[-1] * _MILLISECONDS:.1f}",
                f"{count / sum(ordered):.1f}",
                f"{row.positions / count:,.0f}",
                f"{row.calls / count:,.1f}",
                "-" if row.hit_rate is None else f"{row.hit_rate:.1%}",
            )
        )


def main(argv: Sequence[str] | None = None) -> int:
    """Run the benchmark and print its table.

    :param argv: The command-line arguments, without the program's name.
    :return: The exit status: 0, or 1 when the fast search disagrees with the
        reference at 1 ply.
    """
    options = parse_options(argv)
    workload = decisions(options.games, options.seed)
    reference, expected = time_reference(workload, plies=1)
    fast, found = time_fast(workload, plies=1, top_k=reference.top_k)
    wrong = disagreements(found, expected)
    if wrong:
        print(
            f"the fast search disagrees with the reference on {wrong} of "
            f"{len(workload)} decisions: run the differential tests before timing it",
            file=sys.stderr,
        )
        return 1
    rows = [reference, fast]
    if options.every:
        sample = workload[:: options.every]
        rows.extend(time_fast(sample, plies=2, top_k=top_k)[0] for top_k in (8, 4))
    print_table(options, workload, rows)
    print_evaluators(evaluator_rows(workload))
    return 0


if __name__ == "__main__":
    sys.exit(main())
