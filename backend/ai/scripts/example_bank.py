r"""Write a bank of solved positions for the LLM players' ``examples`` (BG-91).

Every decision with a choice in the recorded games is ranked by an engine (a TD bot
at 0 or 1 ply), and its position, roll, best play, next best play and the equity
between them become a line of a gzipped JSON Lines file, which
``backgammon-arena ... --strategy examples --examples-bank PATH`` shows the model::

    uv run backgammon-arena roundrobin td-expert-deep-1ply td-expert-80-1ply --money \
        --duplicate --games 200 --seed 99 --record runs/bank-games
    uv run python backend/ai/scripts/example_bank.py runs/bank-games \
        --advisor td-expert-deep-1ply --out runs/td-expert-deep-bank.jsonl.gz

The games should not be the ones the bank is then tested on: a different seed, and
bots other than the LLM players.
"""

import argparse
import sys
import time
from pathlib import Path

from backgammon_ai.arena.llm_aids import ADVISOR_DEFAULT, EngineAdvisor, write_bank


def main(argv: list[str] | None = None) -> int:
    """Rank every choice in the records, write the bank, and say how many."""
    parser = argparse.ArgumentParser(
        description="Write a bank of solved positions for --strategy examples."
    )
    parser.add_argument("records", nargs="+", type=Path, help="record files or folders")
    parser.add_argument("--advisor", default=ADVISOR_DEFAULT, help="the ranking bot")
    parser.add_argument(
        "--out", type=Path, required=True, help="the .jsonl.gz to write"
    )
    arguments = parser.parse_args(argv)
    files = sorted(
        path
        for given in arguments.records
        for path in ([given] if given.is_file() else given.rglob("*.jsonl.gz"))
    )
    started = time.perf_counter()
    written = write_bank(files, EngineAdvisor(arguments.advisor), arguments.out)
    elapsed = time.perf_counter() - started
    sys.stdout.write(
        f"{written} positions from {len(files)} files ranked by {arguments.advisor} "
        f"in {elapsed:.0f} s: {arguments.out}\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
