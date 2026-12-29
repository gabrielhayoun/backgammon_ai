"""The GNU Backgammon judge's arithmetic and choices, with a stand-in (BG-92).

GNU Backgammon itself is never installed into the project, so these tests give the
judge a stand-in that prefers made points; the real run is recorded in the BG-92 report.
"""

import gzip
import json
from pathlib import Path

import pytest
from ai_test_matches import awaiting_play
from ai_test_tournament import heuristic_policy, play_lines, random_policy, write_record
from gnubg_judge import (
    PLIES,
    Chances,
    GnubgJudge,
    equity,
    judge_records,
    main,
    row,
    won,
)

from backgammon_ai.decisions import DecisionRequest, pending_decision
from backgammon_ai.notation import play_notation
from backgammon_ai.search import Position


def made_points(board: list[list[int]], plies: int) -> Chances:
    """A stand-in for GNU Backgammon: the side not on roll gains 0.01 a made point."""
    del plies
    made = sum(1 for count in board[0][:24] if count >= 2)
    return (0.5 - 0.01 * made, 0.0, 0.0, 0.0, 0.0)


def counts(points: dict[int, int], off: int = 0) -> tuple[int, ...]:
    """One side's 26 counts: the tray, points 1 to 24 and the bar (25)."""
    slots = [0] * 26
    slots[0] = off
    for point, count in points.items():
        slots[point] = count
    return tuple(slots)


def opening() -> DecisionRequest:
    """White's opening 6-1, awaiting its play."""
    request = pending_decision(awaiting_play())
    assert request is not None
    return request


def test_equity_counts_the_wins_gammons_and_backgammons_both_ways() -> None:
    assert equity((0.6, 0.2, 0.01, 0.1, 0.005)) == pytest.approx(0.305)
    assert equity((1.0, 1.0, 1.0, 0.0, 0.0)) == 3.0
    assert equity((0.0, 0.0, 0.0, 1.0, 1.0)) == -3.0


def test_a_row_is_the_points_then_the_bar_without_the_tray() -> None:
    side = counts({1: 2, 24: 3}, off=4)
    side = (*side[:25], 1)
    assert row(side) == [2, *[0] * 22, 3, 1]


def test_the_last_checker_off_wins_one_two_or_three_points() -> None:
    done = counts({}, off=15)
    assert won(Position(on_roll=counts({6: 14}, off=1), opponent=done)) == 1.0
    assert won(Position(on_roll=counts({6: 15}), opponent=done)) == 2.0
    assert won(Position(on_roll=counts({6: 14, 20: 1}), opponent=done)) == 3.0
    assert won(Position(on_roll=(*counts({6: 14})[:25], 1), opponent=done)) == 3.0
    assert won(Position(on_roll=done, opponent=counts({1: 1}, off=14))) is None


def test_the_judge_finds_the_best_play_and_charges_the_one_made() -> None:
    request = opening()
    names = [play_notation(play) for play in request.plays]
    best = names.index("13/7 8/7")
    worst = names.index("24/18 24/23")
    judge = GnubgJudge(made_points)
    valued = judge.value(request, worst)
    assert valued.best == "13/7 8/7"
    assert valued.equity == pytest.approx(0.10)
    assert valued.loss == pytest.approx(0.04)
    assert judge.value(request, best).loss == 0.0
    assert valued.plays == len(request.plays)


def test_the_play_made_is_valued_deep_even_when_the_screen_drops_it() -> None:
    depths: list[int] = []

    def harsh(board: list[list[int]], plies: int) -> Chances:
        depths.append(plies)
        broken = board[0][23] < 2  # the side that played left its 24-point
        return (0.9 if broken else 0.5, 0.0, 0.0, 0.0, 0.0)

    request = opening()
    names = [play_notation(play) for play in request.plays]
    worst = names.index("24/18 24/23")
    valued = GnubgJudge(harsh).value(request, worst)
    kept = 1 + min(8, sum(1 for name in names if "24/" not in name))
    assert depths.count(0) == len(request.plays)
    assert depths.count(PLIES) == kept
    assert valued.loss == pytest.approx(0.8)


def test_a_record_is_judged_once_per_choice_and_written(tmp_path: Path) -> None:
    session = play_lines(
        heuristic_policy(), random_policy(5), seed=5, names=("heuristic", "random")
    )
    records = write_record(
        tmp_path / "rec", "heuristic-vs-random", [session], bots=("heuristic", "random")
    )
    lines = judge_records(records, evaluate=made_points)
    choices = [line for line in session if line.get("kind") == "play"]
    unforced = [line for line in choices if not line.get("forced")]
    assert len(lines) == len(unforced) > 10
    assert {line["bot"] for line in lines} == {"heuristic", "random"}
    assert all(float(str(line["loss"])) >= 0 for line in lines)
    out = tmp_path / "judged.jsonl.gz"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("gnubg_judge.gnubg_evaluate", lambda: made_points)
        assert main([str(out), str(records[0]), "--workers", "1"]) == 0
    written = [
        json.loads(text) for text in gzip.decompress(out.read_bytes()).splitlines()
    ]
    assert written == lines
