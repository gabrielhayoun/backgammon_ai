"""The ``backgammon-arena roundrobin`` command: every pair of several bots plays.

.. code-block:: text

    backgammon-arena roundrobin BOT BOT... [--matches N] [--length L | --money]
        [--cube] [--max-cube M] [--seed S] [--duplicate] [--workers K] [--json PATH]
        [--env-file PATH] [--record DIR] [--max-spend-usd N] [--spend-ledger PATH]
        [--strategy none|rag|primer]

Each pair of the listed bots plays N matches (20 by default) to L points (5 by
default), over K worker processes (one per processor by default). With ``--money``
each pair plays N single money games instead of matches (BG-83: the games of LLM bots
run in parallel, which the series command does not). The report goes to
standard output, and the same arguments and seed always print the same text, and
write the same JSON, whatever the number of workers. The timing goes to standard
error.

LLM bots may play (BG-82). A model cannot repeat from a seed, so the same arguments
give the same dice and the same schedule but not the same report, and the units of
the schedule run on K threads (four by default) instead of processes. ``--env-file``
loads the API keys from a dotenv file, ``--record DIR`` writes each pair's games to
``DIR/FIRST-vs-SECOND-NNN.jsonl.gz`` (:mod:`~backgammon_ai.arena.recording`), and
``--max-spend-usd`` and ``--spend-ledger`` guard the spend
(:mod:`~backgammon_ai.arena.spend`): no unit starts once the largest so far would pass
the cap, which counts the other runs of the same UTC day, and a match in progress stops
before the call that would. What was spent goes to standard error. The ``ratings``
command rates the log of such a run only with ``--pubeval-games 0``: it would otherwise
play the LLM bots against PubEval, which it refuses. ``--strategy rag`` or ``primer``
gives the LLM bots strategy notes to read (BG-86); it changes neither the dice nor the
schedule, so the games pair with those of the same seed played with ``none``, and the
records name the strategy. ``--strategy-corpus PATH`` (BG-90) makes ``rag`` look in a
folder of ``NN-topic.md`` sections outside the package, such as a book kept in the
git-ignored ``documents/`` folder; the records name it by its folder's name and a hash.

Ctrl-C stops the run and reports the matches finished, a prefix of the schedule,
with status 130, and the spend cap stops it the same way with status 3. The exit
status is 0 when the run ends and 2 for a usage error.
"""

import argparse
import time
from collections.abc import Sequence
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Final, TextIO

from backgammon_ai.arena.kit import make_ledger, spend_line, uses_llm
from backgammon_ai.arena.llm_bots import strategy_corpus_ref
from backgammon_ai.arena.match_report import matches_json
from backgammon_ai.arena.options import (
    MATCHES,
    Arguments,
    add_llm_options,
    add_options,
    draw_seed,
    load_env,
    positive,
    rules_from,
    save_json,
)
from backgammon_ai.arena.registry import REGISTRY, ROUND_ROBIN, Registry
from backgammon_ai.arena.roundrobin import (
    RoundRobin,
    format_round_robin,
    play_round_robin,
)
from backgammon_ai.errors import InvalidConfigurationError

__all__ = ["main"]

LENGTH: Final = 5
"""The length of a round-robin's matches unless told."""

SPEND_LIMIT: Final = 3
"""The exit status of a run that the spend cap stopped."""

_INTERRUPTED: Final = 130
"""The exit status after Ctrl-C, as shells report a process stopped by SIGINT."""

_USAGE_ERROR: Final = 2
"""The exit status of a usage error, as argparse's."""

_PROGRAM: Final = f"backgammon-arena {ROUND_ROBIN}"
"""How the command names itself in its errors."""


class _Arguments(Arguments):
    """The command's arguments, typed."""

    bots: list[str]
    workers: int | None
    money: bool


def main(
    argv: Sequence[str],
    *,
    registry: Registry,
    stdout: TextIO,
    stderr: TextIO,
) -> int:
    """Run the command, and return its exit status.

    :param argv: The arguments after ``roundrobin``.
    :param registry: The bots the contenders are chosen from. Worker processes know
        only the built-in ones, so any other registry plays with one worker.
    :param stdout: Where the report is written.
    :param stderr: Where usage errors and the timing are written.
    :return: 0 when the run ends, 2 for a usage error or a bot that cannot play, 130
        after Ctrl-C.
    """
    parser = _parser(registry)
    try:
        with redirect_stdout(stdout), redirect_stderr(stderr):
            arguments = parser.parse_args(argv, namespace=_Arguments())
            plan = _plan(arguments, parser)
    except SystemExit as stop:
        return int(stop.code or 0)
    failed = load_env(arguments, stderr, _PROGRAM)
    if failed is not None:
        return failed
    workers = arguments.workers
    if workers is None and registry is not REGISTRY:
        workers = 1
    started = time.perf_counter()
    ledger = None
    try:
        corpus = None
        if uses_llm(registry, plan.names):
            corpus = strategy_corpus_ref(
                arguments.strategy_corpus,
                arguments.strategy,
                advisor=arguments.advisor,
                bank=arguments.examples_bank,
            )
            ledger = make_ledger(arguments)
        result = play_round_robin(
            plan,
            registry=registry,
            workers=workers,
            record=None if arguments.record is None else Path(arguments.record),
            ledger=ledger,
            strategy=arguments.strategy,
            strategy_corpus=corpus,
        )
    except InvalidConfigurationError as error:
        stderr.write(f"{_PROGRAM}: error: {error}\n")
        return _USAGE_ERROR
    finally:
        if ledger is not None:
            ledger.close()
    elapsed = time.perf_counter() - started
    total = len(plan.pairs) * plan.matches
    played = len(result.log.played)
    if result.interrupted or result.spend_stop is not None:
        stdout.write(f"Stopped after {played:,} of {total:,} matches.\n")
    stdout.write(f"{format_round_robin(plan, result.log)}\n")
    status = _INTERRUPTED if result.interrupted else 0
    if result.spend_stop is not None:
        stderr.write(f"{_PROGRAM}: stopped by the spend cap: {result.spend_stop}\n")
        status = SPEND_LIMIT
    if arguments.json is not None:
        saved = save_json(arguments.json, matches_json(result.log), stderr, _PROGRAM)
        status = saved or status
    if played:
        stdout.flush()
        games = sum(len(match.record.games) for match in result.log.played)
        stderr.write(
            _timing(played, games, elapsed, result.workers, money=arguments.money)
        )
    if ledger is not None:
        stderr.write(spend_line(ledger, result.calls))
    return status


def _parser(registry: Registry) -> argparse.ArgumentParser:
    """Return the command's argument parser, whose help lists ``registry``'s bots."""
    parser = argparse.ArgumentParser(
        prog=_PROGRAM,
        description=(
            "Play every pair of the listed bots in matches to N points, over\n"
            "worker processes, and report each pair's results and a ranking, with\n"
            "their 95% intervals. The same seed gives the same report."
        ),
        epilog=_epilog(registry),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "bots",
        nargs="+",
        choices=registry.names,
        metavar="BOT",
        help="the bots to play: at least two, each listed once",
    )
    add_options(
        parser,
        games_help=f"how many matches each pair plays (default: {MATCHES}; even with "
        "--duplicate)",
    )
    parser.add_argument(
        "--workers",
        type=positive,
        metavar="K",
        help="how many processes play (default: one per processor, at most one per "
        "unit of the schedule); never changes the report; with an LLM bot, how many "
        "threads (default: 4)",
    )
    parser.add_argument(
        "--money",
        action="store_true",
        help="play single money games instead of matches: --matches counts games, "
        "and the dice, the records and the report speak of games",
    )
    add_llm_options(parser)
    return parser


def _epilog(registry: Registry) -> str:
    """List the bots to choose from, each with its summary."""
    width = max((len(bot.name) for bot in registry.bots), default=0)
    lines = [f"  {bot.name.ljust(width)}  {bot.summary}" for bot in registry.bots]
    return "\n".join(["bots:", *lines])


def _plan(arguments: _Arguments, parser: argparse.ArgumentParser) -> RoundRobin:
    """Return the round-robin the arguments ask for, with their defaults filled in.

    It exits through ``parser.error`` when the options do not go together.
    """
    if arguments.money and arguments.length is not None:
        parser.error("--money plays single games: it has no --length")
    length = None if arguments.money else arguments.length or LENGTH
    settings = rules_from(arguments, parser, length=length)
    try:
        return RoundRobin(
            names=tuple(arguments.bots),
            matches=MATCHES if arguments.games is None else arguments.games,
            seed=draw_seed(arguments.seed),
            settings=settings,
            duplicate=arguments.duplicate,
        )
    except InvalidConfigurationError as error:
        return parser.error(str(error))


def _timing(
    matches: int, games: int, seconds: float, workers: int, *, money: bool = False
) -> str:
    """Return the timing line: the matches, the seconds, the workers and the rate."""
    worker_noun = "worker" if workers == 1 else "workers"
    if money:
        noun = "game" if games == 1 else "games"
        return (
            f"{games:,} {noun} in {seconds:.1f} s with {workers} {worker_noun}: "
            f"{games / seconds:,.1f} games per second.\n"
        )
    noun = "match" if matches == 1 else "matches"
    games_noun = "game" if games == 1 else "games"
    return (
        f"{matches:,} {noun} ({games:,} {games_noun}) in {seconds:.1f} s with "
        f"{workers} {worker_noun}: {matches / seconds:,.1f} matches per second.\n"
    )
