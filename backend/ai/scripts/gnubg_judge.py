r"""Judge recorded games with GNU Backgammon's networks: the equity each play gave away.

GNU Backgammon is GPL, so it is never one of this MIT project's dependencies. The
script loads ``gnubg-nn``, GNU Backgammon's neural evaluation built from the GNU
sources, only when it runs beside it, and installs nothing into the project (BG-92)::

    uv run --with gnubg-nn==1.1.0a11 python backend/ai/scripts/gnubg_judge.py \
        judgements.jsonl.gz RECORDS...

Each decision with a choice is valued as GNU Backgammon's "world class" analysis does:
every legal play at 0 ply, then the best ones (up to eight within 0.16 of the best) and
the play made, two rolls deep. A play's value is the cubeless money equity of the
position it leaves, for the side that made it, and its loss is the best value less its
own. The records are read and walked by the arena's own judging
(:func:`~backgammon_ai.arena.llm_report.judge_games`), so the judgements have the
champion judge's shape: one line per decision, with the bot, the play made, the best
play and the loss in points.
"""

import argparse
import gzip
import importlib
import json
import multiprocessing
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Final, Protocol, cast

from backgammon_ai.arena.llm_judge import Judgement, Valuation
from backgammon_ai.arena.llm_report import Game, judge_games, load_games
from backgammon_ai.decisions import DecisionRequest
from backgammon_ai.notation import play_notation
from backgammon_ai.search import Position, child

PACKAGE: Final = "gnubg_nn"
"""The module of the ``gnubg-nn`` package."""

PLIES: Final = 2
"""How deep the best plays and the play made are valued: two rolls."""

SCREEN: Final = 8
"""How many plays the 0-ply screen keeps at most."""

WITHIN: Final = 0.16
"""How far below the screen's best a play may be and still be kept."""

CHUNK: Final = 12
"""Games given to a worker at a time."""

type Chances = tuple[float, float, float, float, float]
"""The side on roll's chances: win, win a gammon, win a backgammon, lose a gammon, lose
a backgammon (a gammon's count includes the backgammons)."""

type Evaluate = Callable[[list[list[int]], int], Chances]
"""GNU Backgammon's evaluation: a board, its depth in plies, and the chances."""


class _Gnubg(Protocol):
    """The part of ``gnubg_nn`` the judge uses."""

    def probabilities(self, board: list[list[int]], plies: int, /) -> Chances:
        """Return the chances of the side on roll: ``board[1]`` is its row."""
        ...


def gnubg_evaluate() -> Evaluate:
    """Load ``gnubg_nn`` and return its evaluation."""
    module = cast("_Gnubg", importlib.import_module(PACKAGE))
    return module.probabilities


def row(counts: Sequence[int]) -> list[int]:
    """One side's row as GNU Backgammon reads it: its points 1 to 24, then its bar.

    >>> row([3, 2, *[0] * 23, 1])[:2], row([3, 2, *[0] * 23, 1])[24]
    ([2, 0], 1)

    :param counts: The side's 26 counts in its own numbering: 0 the tray, 25 the bar.
    """
    return [*counts[1:25], counts[25]]


def equity(chances: Chances) -> float:
    """Return the cubeless money equity of the side on roll.

    >>> equity((1.0, 1.0, 1.0, 0.0, 0.0)), equity((0.0, 0.0, 0.0, 1.0, 0.0))
    (3.0, -2.0)
    """
    win, gammon, backgammon, lose_gammon, lose_backgammon = chances
    return 2 * win - 1 + gammon - lose_gammon + backgammon - lose_backgammon


def won(position: Position) -> float | None:
    """Return what the side that just played has won, or ``None`` if the game goes on.

    ``position`` has that side's opponent on roll. A side wins when its last checker is
    off: a gammon if the opponent has borne off none, a backgammon if one of the
    opponent's checkers is also on the bar or in the winner's home board.
    """
    mover, loser = position.opponent, position.on_roll
    if sum(mover[1:]) > 0:
        return None
    if loser[0] > 0:
        return 1.0
    return 3.0 if loser[25] > 0 or sum(loser[19:25]) > 0 else 2.0


class GnubgJudge:
    """Values a decision's plays with GNU Backgammon's networks.

    :param evaluate: GNU Backgammon's evaluation (:func:`gnubg_evaluate`), or a
        stand-in in the tests.
    :param plies: How deep the best plays and the play made are valued.
    """

    __slots__ = ("evaluate", "plies")

    def __init__(self, evaluate: Evaluate, *, plies: int = PLIES) -> None:
        """Keep the evaluation and the depth."""
        self.evaluate = evaluate
        self.plies = plies

    def mover_equity(self, position: Position, plies: int) -> float:
        """Return the equity of the side that just played, ``plies`` deep.

        :param position: The position after the play, its opponent on roll.
        :param plies: The depth of the evaluation.
        """
        result = won(position)
        if result is not None:
            return result
        board = [row(position.opponent), row(position.on_roll)]
        return -equity(self.evaluate(board, plies))

    def value(self, request: DecisionRequest, chosen: int) -> Valuation:
        """Value the plays of ``request`` and say how far ``chosen`` fell short.

        :param request: The decision: a play request, with its legal plays.
        :param chosen: The id of the play made.
        :return: The best play's value, and the loss of the one made.
        """
        board = request.game.board
        side = request.side
        position = Position(
            on_roll=board.counts(side), opponent=board.counts(side.opponent)
        )
        plays = request.plays
        after = [child(position, play) for play in plays]
        screen = [self.mover_equity(next_position, 0) for next_position in after]
        top = max(screen)
        near = sorted(
            (index for index, value in enumerate(screen) if value >= top - WITHIN),
            key=lambda index: -screen[index],
        )
        kept = sorted({*near[:SCREEN], chosen})
        values = {index: self.mover_equity(after[index], self.plies) for index in kept}
        best = max(kept, key=values.__getitem__)
        return Valuation(
            plays=len(plays),
            loss=max(0.0, values[best] - values[chosen]),
            best=play_notation(plays[best]),
            equity=values[best],
        )


def judgement_line(item: Judgement) -> dict[str, object]:
    """Return one judgement as a JSON object: the decision, the plays and the loss."""
    value = item.valuation
    return {
        "game": item.game,
        "step": item.step,
        "bot": item.bot,
        "chosen": item.chosen,
        "best": value.best,
        "loss": round(value.loss, 6),
        "equity": round(value.equity, 6),
        "plays": value.plays,
        "fallback": item.fallback,
    }


def judge_chunk(
    games: Sequence[Game], evaluate: Evaluate | None = None
) -> list[dict[str, object]]:
    """Judge some games, with GNU Backgammon unless another evaluation is given."""
    judge = GnubgJudge(evaluate if evaluate is not None else gnubg_evaluate())
    return [judgement_line(item) for item in judge_games(games, judge)]


def judge_records(
    paths: Sequence[Path], *, evaluate: Evaluate | None = None, workers: int = 1
) -> list[dict[str, object]]:
    """Judge every complete game of the records, in game and step order.

    :param paths: Record files or folders.
    :param evaluate: The evaluation, GNU Backgammon's by default; a stand-in only works
        with one worker, since the workers load their own.
    :param workers: How many processes judge.
    :return: One JSON object per decision with a choice.
    """
    games = [game for game in load_games(paths) if game.complete]
    chunks = [games[start : start + CHUNK] for start in range(0, len(games), CHUNK)]
    lines: list[dict[str, object]] = []
    if workers <= 1:
        for chunk in chunks:
            lines += judge_chunk(chunk, evaluate)
    else:
        started = time.perf_counter()
        context = multiprocessing.get_context("spawn")
        with context.Pool(workers) as pool:
            for done, part in enumerate(pool.imap_unordered(judge_chunk, chunks), 1):
                lines += part
                sys.stdout.write(
                    f"{done}/{len(chunks)} chunks, {len(lines)} plays, "
                    f"{time.perf_counter() - started:.0f} s\n"
                )
                sys.stdout.flush()
    return sorted(lines, key=lambda line: (str(line["game"]), int(str(line["step"]))))


def main(argv: list[str] | None = None) -> int:
    """Judge the records with GNU Backgammon and write the judgements."""
    parser = argparse.ArgumentParser(
        description="Judge recorded games with GNU Backgammon's networks."
    )
    parser.add_argument("out", type=Path, help="the .jsonl.gz to write")
    parser.add_argument("records", nargs="+", type=Path, help="record files or folders")
    parser.add_argument("--workers", type=int, default=4, help="judging processes")
    arguments = parser.parse_args(argv)
    lines = judge_records(arguments.records, workers=arguments.workers)
    with gzip.open(arguments.out, "wt", encoding="utf-8") as file:
        file.writelines(json.dumps(line) + "\n" for line in lines)
    sys.stdout.write(f"{len(lines)} plays judged: {arguments.out}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
