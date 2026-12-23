"""Time the move generators on a fixed, seeded workload of game positions.

Run it from the repository root::

    make bench
    uv run python backend/engine/benchmarks/movegen_benchmark.py --games 50 --repeat 7

It plays ``--games`` random games from the starting position with a seeded random
generator, so every run times the same positions and rolls: each turn rolls two dice
and plays one of the legal plays at random, until a side has borne off every
checker. It checks that the reference generator, the fast generator and the
legal-move graph, whose leaves are the plays, return the same plays for every one of
them, then times each and prints one row per generator. The ``graph`` row is the
cost of building the graph the server sends on every roll.

Only the standard library is used: :mod:`timeit` keeps the best of ``--repeat`` runs,
with the garbage collector paused, which is the most stable estimate on a busy
machine. The benchmark is not a test, and ``make check`` never runs it. How to read
the table, and the recorded baseline, are on the knowledge base's "Fast Move
Generation" page, ``.knowledge/01-game-domain/03-fast-move-generation.md``.
"""

import argparse
import platform
import random
import sys
import timeit
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final

from backgammon_engine import (
    DIE_FACES,
    OFF,
    Board,
    Dice,
    Play,
    Side,
    __version__,
    apply_play,
    legal_plays,
    play_graph,
    reference_plays,
    starting_board,
)

type Generator = Callable[[Board, Side, Dice], tuple[Play, ...]]
type Scenario = tuple[Board, Side, Dice]


def graph_plays(board: Board, side: Side, dice: Dice) -> tuple[Play, ...]:
    """Build the legal-move graph of a roll and return its plays, the leaves' plays.

    The whole graph is built, so timing this function times :func:`play_graph`.
    """
    return play_graph(board, side, dice).plays


GENERATORS: Final[dict[str, Generator]] = {
    "reference": reference_plays,
    "fast": legal_plays,
    "graph": graph_plays,
}
"""The generators to time, by name; the first one is the baseline of the speed-up."""

DEFAULT_GAMES: Final = 20
DEFAULT_SEED: Final = 2026
DEFAULT_REPEAT: Final = 5

_MICROSECONDS: Final = 1_000_000
_ROW: Final = "{:<10} {:>11} {:>15} {:>12} {:>10} {:>9}"


@dataclass(frozen=True, slots=True)
class Options:
    """The benchmark's options: the workload, and how many timed runs to compare.

    :param games: How many random games to play.
    :param seed: The seed of the random generator that rolls the dice and picks the
        plays.
    :param repeat: How many timed runs per generator; the fastest one counts.
    """

    games: int
    seed: int
    repeat: int


def parse_options(argv: Sequence[str] | None = None) -> Options:
    """Read the options from the command line.

    :param argv: The arguments, without the program's name; the process's own
        arguments when omitted.
    :return: The options, with the defaults for those not given.
    """
    parser = argparse.ArgumentParser(
        description="Time the move generators on a seeded workload of random games."
    )
    parser.add_argument(
        "--games",
        type=positive_int,
        default=DEFAULT_GAMES,
        help="how many random games to play (default: %(default)s)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help="the seed of the dice and of the plays picked (default: %(default)s)",
    )
    parser.add_argument(
        "--repeat",
        type=positive_int,
        default=DEFAULT_REPEAT,
        help="timed runs per generator, the fastest counts (default: %(default)s)",
    )
    namespace = parser.parse_args(argv)
    return Options(games=namespace.games, seed=namespace.seed, repeat=namespace.repeat)


def positive_int(text: str) -> int:
    """Read a whole number of at least 1, for :mod:`argparse`.

    :raises argparse.ArgumentTypeError: If ``text`` is not such a number.
    """
    if not text.isdigit() or int(text) < 1:
        msg = f"expected a whole number of at least 1, not {text!r}"
        raise argparse.ArgumentTypeError(msg)
    return int(text)


def random_games(games: int, seed: int) -> list[Scenario]:
    """Return every position and roll of ``games`` random games.

    Each game starts from the starting position, with White to move. Each turn rolls
    two dice and plays one of the legal plays, picked at random, until the side to
    move has borne off every checker. The reference generator lists the plays, so the
    workload does not depend on the generator being measured.

    :param games: How many games to play.
    :param seed: The seed of the random generator that rolls and picks.
    :return: The board, the side to move and its roll, for every turn of every game.
    """
    rng = random.Random(seed)  # noqa: S311 - a reproducible workload, not a secret
    scenarios: list[Scenario] = []
    for _ in range(games):
        board, side = starting_board(), Side.WHITE
        while True:
            dice = Dice(rng.choice(DIE_FACES), rng.choice(DIE_FACES))
            scenarios.append((board, side, dice))
            play = rng.choice(reference_plays(board, side, dice))
            board = apply_play(board, side, play)
            if board.counts(side)[OFF] == board.variant.checkers_per_side:
                break
            side = side.opponent
    return scenarios


def best_time(
    generator: Generator, scenarios: Sequence[Scenario], repeat: int
) -> float:
    """Return how long the fastest of ``repeat`` runs over ``scenarios`` took.

    :param generator: The move generator to time.
    :param scenarios: The positions and rolls of one run.
    :param repeat: How many runs to time.
    :return: The fastest run's time, in seconds.
    """

    def run() -> None:
        for board, side, dice in scenarios:
            generator(board, side, dice)

    return min(timeit.repeat(run, number=1, repeat=repeat))


def run_once(scenarios: Sequence[Scenario]) -> dict[str, list[tuple[Play, ...]]]:
    """Return every generator's plays for every scenario, without timing them.

    The answers show whether the generators agree before they are compared, and the
    run warms each generator up.

    :param scenarios: The positions and rolls.
    :return: Each generator's plays, by name, in the order of ``scenarios``.
    """
    return {
        name: [generator(board, side, dice) for board, side, dice in scenarios]
        for name, generator in GENERATORS.items()
    }


def print_table(options: Options, scenarios: Sequence[Scenario], plays: int) -> None:
    """Time each generator and print the table, one row per generator.

    :param options: The workload's options, shown in the header.
    :param scenarios: The positions and rolls to time.
    :param plays: How many plays the generators find over all the scenarios.
    """
    doubles = [scenario for scenario in scenarios if scenario[2].is_double]
    others = [scenario for scenario in scenarios if not scenario[2].is_double]
    print(
        f"Move generation benchmark: backgammon-engine {__version__}, "
        f"{platform.python_implementation()} {platform.python_version()}, "
        f"{platform.platform(terse=True)} on {platform.machine()}"
    )
    print(
        f"Workload: {len(scenarios):,} positions and rolls ({len(doubles):,} doubles) "
        f"with {plays:,} plays, from {options.games} random games (seed "
        f"{options.seed}); best of {options.repeat} runs"
    )
    print()
    columns = ("all us/pos", "doubles us/pos", "positions/s", "plays/s", "speed-up")
    print(_ROW.format("generator", *columns))
    baseline = 0.0
    for name, generator in GENERATORS.items():
        doubles_time = best_time(generator, doubles, options.repeat)
        total = best_time(generator, others, options.repeat) + doubles_time
        baseline = baseline or total
        per_double = doubles_time / len(doubles) if doubles else 0.0
        print(
            _ROW.format(
                name,
                f"{total / len(scenarios) * _MICROSECONDS:.1f}",
                f"{per_double * _MICROSECONDS:.1f}" if doubles else "-",
                f"{len(scenarios) / total:,.0f}",
                f"{plays / total:,.0f}",
                f"{baseline / total:.1f}x",
            )
        )


def main(argv: Sequence[str] | None = None) -> int:
    """Run the benchmark and print its table.

    :param argv: The command-line arguments, without the program's name.
    :return: The exit status: 0, or 1 when a generator disagrees with the reference.
    """
    options = parse_options(argv)
    scenarios = random_games(options.games, options.seed)
    answers = run_once(scenarios)
    reference, expected = next(iter(answers.items()))
    for name, found in answers.items():
        wrong = sum(mine != right for mine, right in zip(found, expected, strict=True))
        if wrong:
            print(
                f"{name} disagrees with {reference} on {wrong} of {len(scenarios)} "
                "positions: run the differential tests before timing it",
                file=sys.stderr,
            )
            return 1
    print_table(options, scenarios, sum(len(plays) for plays in expected))
    return 0


if __name__ == "__main__":
    sys.exit(main())
