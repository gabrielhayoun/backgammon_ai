"""Time the decisions of the TD models' bots at 0 and 1 ply (BG-88, Q004).

Run it from the repository root, with one BLAS thread so that the time is one
processor's::

    VECLIB_MAXIMUM_THREADS=1 uv run python backend/ai/benchmarks/td_models_speed.py \
        --models td-raw-80 td-raw-160 td-expert-80 td-expert-160 td-expert-deep

It plays ``--games`` seeded games of the champion's 0-ply bot against itself and keeps
every decision with more than one legal play: real positions with their dice. It takes
``--positions`` of them, evenly spread, and times ``choose_play`` of each model's bot
at 0 and at 1 ply on every one, in this process (the call a pool worker makes for the
server's seat, without the pool's round trip), once each, with the garbage collector
on, after one untimed pass over the same decisions. A model is a name of the
committed models (``td-raw-80`` is the champion), or ``NAME=FOLDER`` for a folder
that holds a model that has passed a gate. The header prints the load average: the
times move with it.

The numbers are on the knowledge base's page
``.knowledge/03-ai/20-td-variants-results.md``.
The benchmark is not a test, and ``make check`` never runs it.
"""

import argparse
import gc
import os
import platform
import random
import statistics
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from backgammon_ai.arena import PolicySeat, dice_roller, play_game
from backgammon_ai.decisions import Decision, DecisionRequest
from backgammon_ai.model_names import model_folder
from backgammon_ai.policy import Policy
from backgammon_ai.td import td_policy
from backgammon_engine import Command, Event

__all__ = ["main", "sample_positions"]

PLIES: Final = (0, 1)
"""The depths timed: the server's seats at 0 and 1 ply."""


class _Collector:
    """A tape that keeps every request with more than one play."""

    __slots__ = ("requests",)

    def __init__(self) -> None:
        """Start with no request."""
        self.requests: list[DecisionRequest] = []

    def step(
        self,
        request: DecisionRequest | None,
        decision: Decision | None,
        command: Command,
        events: Sequence[Event],
    ) -> None:
        """Keep the request of the step if it is a choice between plays."""
        del decision, command, events
        if request is not None and len(request.plays) > 1:
            self.requests.append(request)

    def finish(self, *, complete: bool) -> None:
        """Hear the end of the game; nothing to do."""
        del complete


def sample_positions(games: int, positions: int, seed: int) -> list[DecisionRequest]:
    """Return ``positions`` decisions of seeded games of the champion's 0-ply bot.

    :param games: How many games to play.
    :param positions: How many decisions to keep, evenly spread over the games.
    :param seed: The seed of the dice.
    :raises SystemExit: If the games hold fewer decisions than asked for.
    """
    seat = PolicySeat(td_policy(0))
    source = random.Random(seed)  # noqa: S311 (a workload, not a secret)
    collector = _Collector()
    for _ in range(games):
        play_game(seat, seat, roll=dice_roller(source), tape=collector)
    found = collector.requests
    if len(found) < positions:
        msg = f"{games} games hold {len(found)} decisions, fewer than {positions}"
        raise SystemExit(msg)
    step = len(found) / positions
    return [found[int(index * step)] for index in range(positions)]


def _policy(name: str, folder: Path | None, plies: int) -> Policy:
    """Return the bot of the model ``name`` (in ``folder``, if given) at ``plies``."""
    return td_policy(plies, folder=model_folder(name) if folder is None else folder)


def _time(policy: Policy, requests: Sequence[DecisionRequest]) -> list[float]:
    """Return the milliseconds of each ``choose_play`` over the requests.

    One untimed pass comes first, so that the caches and the allocator are warm
    whichever model is timed first.
    """
    for request in requests:
        policy.choose_play(request)
    times: list[float] = []
    for request in requests:
        started = time.perf_counter()
        policy.choose_play(request)
        times.append((time.perf_counter() - started) * 1000)
    return times


def main(argv: Sequence[str] | None = None) -> int:
    """Time the models given on the command line and print one row for each.

    :param argv: The arguments; the process's by default.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--models", nargs="+", required=True, metavar="NAME[=FOLDER]")
    parser.add_argument("--games", type=int, default=12)
    parser.add_argument("--positions", type=int, default=300)
    parser.add_argument("--seed", type=int, default=7)
    arguments = parser.parse_args(argv)
    requests = sample_positions(arguments.games, arguments.positions, arguments.seed)
    plays = statistics.mean(len(request.plays) for request in requests)
    print(
        f"{platform.platform()}, {os.cpu_count()} processors, Python "
        f"{platform.python_version()}, load average "
        f"{', '.join(f'{load:.2f}' for load in os.getloadavg())}, "
        f"BLAS threads {os.environ.get('VECLIB_MAXIMUM_THREADS', 'unset')}"
    )
    print(
        f"{len(requests)} decisions of seeded games (seed {arguments.seed}), "
        f"{plays:.1f} legal plays on average\n"
    )
    print(
        f"{'model':<16}{'plies':>6}{'median ms':>11}{'mean ms':>9}{'p95 ms':>9}"
        f"{'decisions/s':>13}"
    )
    gc.collect()
    for spec in arguments.models:
        name, _, folder = spec.partition("=")
        for plies in PLIES:
            times = sorted(
                _time(_policy(name, Path(folder) if folder else None, plies), requests)
            )
            mean = statistics.mean(times)
            print(
                f"{name:<16}{plies:>6}{statistics.median(times):>11.3f}{mean:>9.3f}"
                f"{times[int(len(times) * 0.95)]:>9.3f}{1000 / mean:>13.1f}"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
