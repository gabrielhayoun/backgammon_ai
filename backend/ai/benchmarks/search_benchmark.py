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
takes many seconds a decision at 2 plies).

The same searches are timed on the committed TD champion (spec BG-56): the reference
and the fast search at 1 ply, checked against each other like the heuristic's, the fast
search at 2 plies with both filters, and, as ``td-single``, the fast search with the
champion valuing one position a call, which is how a position-at-a-time evaluation
would run: the ratio of its time to the batched search's is the batching gain, which
the benchmark prints. Each row gives a search's decision times,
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
    DEFAULT_TOP_K,
    Evaluator,
    Expectiminimax,
    FastExpectiminimax,
    Position,
    TranspositionTable,
    child,
    points_won,
)
from backgammon_ai.td import TDEvaluator, champion_evaluator, random_network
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
_ROW: Final = (
    "{:<10} {:<9} {:>5} {:>5} {:>9} {:>10} {:>9} {:>9} {:>11} {:>14} {:>14} {:>9}"
)
_EVALUATOR_ROW: Final = "{:<10} {:>5} {:>10} {:>12} {:>12}"


class CountingEvaluator(Evaluator):
    """An evaluator, counting its calls and the positions it values.

    :param inner: The evaluator that values the positions.
    :param unbatched: Whether to value one position a call, as a position-at-a-time
        evaluation would, which counts one call a position.
    """

    __slots__ = ("calls", "inner", "positions", "unbatched")

    def __init__(self, inner: Evaluator, *, unbatched: bool = False) -> None:
        """Start the counts at zero."""
        self.inner = inner
        self.unbatched = unbatched
        self.calls = 0
        self.positions = 0

    @override
    def evaluate(self, positions: Sequence[Position]) -> Sequence[float]:
        """Count the calls and the positions, and value them."""
        self.positions += len(positions)
        if self.unbatched:
            self.calls += len(positions)
            return [self.inner.evaluate([position])[0] for position in positions]
        self.calls += 1
        return self.inner.evaluate(positions)


@dataclass(frozen=True, slots=True)
class Contender:
    """An evaluator to time a search with, and the name its rows go by.

    :param name: ``heuristic``, ``td`` or ``td-single``.
    :param evaluator: The evaluator that values the positions.
    :param unbatched: Whether it values one position a call.
    """

    name: str
    evaluator: Evaluator
    unbatched: bool = False

    def counting(self) -> CountingEvaluator:
        """Return a counting evaluator over it, its counts at zero."""
        return CountingEvaluator(self.evaluator, unbatched=self.unbatched)


@dataclass(frozen=True, slots=True)
class Row:
    """One search's results on its share of the workload.

    :param evaluator: ``heuristic``, ``td`` (the champion) or ``td-single`` (the
        champion, valuing one position a call).
    :param search: ``reference`` or ``fast``.
    :param plies: The depth searched.
    :param top_k: The filter.
    :param seconds: Each decision's time, in the workload's order.
    :param positions: The positions the evaluator valued, over all the decisions.
    :param calls: The evaluator's calls, over all the decisions.
    :param hit_rate: The share of table lookups that found a value; ``None`` for the
        reference, which has no table.
    """

    evaluator: str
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
    workload: Sequence[Decision], plies: int, contender: Contender
) -> tuple[Row, list[Values]]:
    """Time the reference search on every decision; return its row and its values."""
    evaluator = contender.counting()
    search = Expectiminimax(evaluator)
    seconds: list[float] = []
    found: list[Values] = []
    for position, plays in workload:
        start = time.perf_counter()
        found.append(search.play_values(position, plays, plies=plies))
        seconds.append(time.perf_counter() - start)
    row = Row(
        evaluator=contender.name,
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
    workload: Sequence[Decision], plies: int, top_k: int, contender: Contender
) -> tuple[Row, list[Values]]:
    """Time the fast search on every decision, a new table each; return its row."""
    evaluator = contender.counting()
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
        evaluator=contender.name,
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
        f"games of the 0-ply bot (seed {options.seed}), {sampled}"
    )
    print(
        "Evaluators: heuristic; td, the committed champion; td-single, the committed "
        "champion valuing one position a call"
    )
    print()
    print(
        _ROW.format(
            "evaluator",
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
                row.evaluator,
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


def time_searches(
    workload: Sequence[Decision], options: Options, contender: Contender
) -> list[Row] | None:
    """Time the fast search at 0 plies, both searches at 1 ply and the fast one at 2.

    The 2-ply rows come only when ``options`` ask for a sample, top 8 then top 4.

    :return: The rows, in that order; ``None``, after saying so on standard error,
        when the two searches disagree on a decision at 1 ply.
    """
    zero, _ = time_fast(workload, 0, DEFAULT_TOP_K, contender)
    reference, expected = time_reference(workload, 1, contender)
    fast, found = time_fast(workload, 1, reference.top_k, contender)
    wrong = disagreements(found, expected)
    if wrong:
        print(
            f"the fast search disagrees with the reference on {wrong} of "
            f"{len(workload)} decisions with the {contender.name} evaluator: run the "
            "differential tests before timing it",
            file=sys.stderr,
        )
        return None
    rows = [zero, reference, fast]
    if options.every:
        sample = workload[:: options.every]
        rows.extend(time_fast(sample, 2, top_k, contender)[0] for top_k in (8, 4))
    return rows


def time_single(
    workload: Sequence[Decision], options: Options, champion: Evaluator
) -> list[Row]:
    """Time the fast search with ``evaluator`` valuing one position a call.

    At 1 ply on the whole workload, and with the top-4 filter at 2 plies on the sample
    when ``options`` ask for one.
    """
    single = Contender("td-single", champion, unbatched=True)
    rows = [time_fast(workload, 1, 8, single)[0]]
    if options.every:
        sample = workload[:: options.every]
        rows.append(time_fast(sample, 2, 4, single)[0])
    return rows


def batching_gain(single: Row, batched: Row) -> float:
    """Return how many times faster the batched search was than the single one."""
    return sum(single.seconds) / sum(batched.seconds)


def print_batching_gain(champion: Sequence[Row], single: Sequence[Row]) -> None:
    """Print how much batching saves the champion's search, at 1 ply and at 2 plies.

    :param champion: The champion's rows from :func:`time_searches`.
    :param single: The one-position-a-call rows from :func:`time_single`.
    """
    fast = [row for row in champion if row.search == "fast"]
    stated = f"{batching_gain(single[0], fast[1]):.1f} times at 1 ply"
    if len(single) > 1:
        stated += f", {batching_gain(single[1], fast[3]):.1f} times at 2 plies"
    print()
    print(f"Batching gain of the champion's search: {stated}")


def main(argv: Sequence[str] | None = None) -> int:
    """Run the benchmark and print its tables.

    :param argv: The command-line arguments, without the program's name.
    :return: The exit status: 0, or 1 when the fast search disagrees with the
        reference at 1 ply, with either evaluator.
    """
    options = parse_options(argv)
    workload = decisions(options.games, options.seed)
    champion = champion_evaluator()
    heuristic_rows = time_searches(
        workload, options, Contender("heuristic", HeuristicEvaluator())
    )
    champion_rows = time_searches(workload, options, Contender("td", champion))
    if heuristic_rows is None or champion_rows is None:
        return 1
    single_rows = time_single(workload, options, champion)
    print_table(options, workload, [*heuristic_rows, *champion_rows, *single_rows])
    print_batching_gain(champion_rows, single_rows)
    print_evaluators(evaluator_rows(workload))
    return 0


if __name__ == "__main__":
    sys.exit(main())
