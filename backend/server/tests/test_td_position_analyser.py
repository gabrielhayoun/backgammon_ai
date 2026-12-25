"""The adapter that asks the committed champion about positions (spec BG-64, U004).

These run the real network: the champion ships in ``backgammon_ai``, and a test that
used a stand-in would not say whether the chances the replay carries are the network's.
The oracle of the mapping is ``TDEvaluator.probabilities`` called directly, and of the
sides' relations the chances' own definitions.
"""

import asyncio
import logging
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from backgammon_ai.search import Position
from backgammon_ai.td import Probabilities, champion_evaluator
from backgammon_engine import (
    Board,
    Dice,
    Side,
    apply_play,
    flip,
    legal_plays,
    starting_board,
)
from backgammon_engine.points import counts_from
from backgammon_server.application.chances import (
    AnalysisPosition,
    PositionAnalysis,
    SideChances,
)
from backgammon_server.infrastructure.analysis import (
    TDPositionAnalyser,
    champion_analyser,
)

WHITE: Final = Side.WHITE
BLACK: Final = Side.BLACK
TOLERANCE: Final = 1e-9

ALMOST_OVER: Final = Board(
    white=counts_from({0: 14, 1: 1}), black=counts_from({13: 15})
)
"""White has borne off 14 checkers and has one left on its 1 point; Black has not
moved a checker out of its 13 point: White wins on its next roll, by a gammon."""


def analyse(positions: Sequence[AnalysisPosition]) -> Sequence[PositionAnalysis]:
    """Ask the champion's analyser, which must be there and must answer."""
    analyser = champion_analyser()
    assert analyser is not None
    analyses = asyncio.run(analyser.analyse(positions))
    assert analyses is not None
    return analyses


def about(position: AnalysisPosition) -> PositionAnalysis:
    """The champion's analysis of one position."""
    return analyse([position])[0]


def check_consistent(analysis: PositionAnalysis) -> None:
    """Assert the relations that hold between the two sides' chances."""
    white, black = analysis.white, analysis.black
    for side in (white, black):
        for chance in (side.win, side.gammon, side.backgammon):
            assert 0.0 <= chance <= 1.0
        assert side.backgammon <= side.gammon <= side.win
        assert -3.0 <= side.equity <= 3.0
    assert white.win + black.win == pytest.approx(1.0, abs=TOLERANCE)
    assert white.gammon <= white.win
    assert black.gammon <= black.win
    assert white.equity == pytest.approx(-black.equity, abs=TOLERANCE)
    assert white.equity == pytest.approx(
        2 * white.win - 1 + white.gammon + white.backgammon
        - black.gammon - black.backgammon,
        abs=TOLERANCE,
    )  # fmt: skip


# --------------------------------------------------------------------- the network


def test_the_champion_is_loaded_once_for_the_process() -> None:
    first = champion_analyser()
    second = champion_analyser()

    assert isinstance(first, TDPositionAnalyser)
    assert isinstance(second, TDPositionAnalyser)
    assert first is not second
    assert first.evaluator is second.evaluator is champion_evaluator()


def test_a_won_position_shows_a_win_of_one_and_a_lost_one_a_win_of_zero() -> None:
    won = about(AnalysisPosition(board=ALMOST_OVER, on_roll=WHITE))
    lost = about(AnalysisPosition(board=ALMOST_OVER, on_roll=BLACK))

    assert won.white.win == pytest.approx(1.0, abs=0.01)
    assert won.white.gammon > 0.9
    assert won.white.equity > 1.9
    assert won.black.win == pytest.approx(0.0, abs=0.01)
    assert lost.white.win == pytest.approx(1.0, abs=0.01)
    assert lost.black.win == pytest.approx(0.0, abs=0.01)
    check_consistent(won)
    check_consistent(lost)


def test_the_two_sides_views_of_a_position_are_complementary() -> None:
    start = AnalysisPosition(board=starting_board(), on_roll=WHITE)

    analysis = about(start)

    check_consistent(analysis)
    assert analysis.white.win > 0.45
    assert analysis.black.win == pytest.approx(1 - analysis.white.win, abs=TOLERANCE)


def test_a_position_and_its_mirror_with_the_other_side_on_roll_agree() -> None:
    board = apply_play(
        starting_board(), WHITE, legal_plays(starting_board(), WHITE, Dice(3, 1))[0]
    )

    white_on_roll = about(AnalysisPosition(board=board, on_roll=WHITE))
    mirrored = about(AnalysisPosition(board=flip(board), on_roll=BLACK))

    assert white_on_roll.white == mirrored.black
    assert white_on_roll.black == mirrored.white


def test_the_side_on_roll_gets_the_networks_chances_and_the_other_their_flip() -> None:
    board = apply_play(
        starting_board(), WHITE, legal_plays(starting_board(), WHITE, Dice(6, 1))[0]
    )
    evaluator = champion_evaluator()
    [theirs] = evaluator.probabilities(
        [Position(board.counts(BLACK), board.counts(WHITE))]
    )
    [mine] = evaluator.probabilities(
        [Position(board.counts(WHITE), board.counts(BLACK))]
    )

    black_on_roll = about(AnalysisPosition(board=board, on_roll=BLACK))
    white_on_roll = about(AnalysisPosition(board=board, on_roll=WHITE))

    assert black_on_roll.black == SideChances(
        win=theirs.win,
        gammon=theirs.win_gammon,
        backgammon=theirs.win_backgammon,
        equity=theirs.equity,
    )
    flipped = theirs.flipped()
    assert black_on_roll.white == SideChances(
        win=flipped.win,
        gammon=flipped.win_gammon,
        backgammon=flipped.win_backgammon,
        equity=flipped.equity,
    )
    assert white_on_roll.white.win == mine.win
    assert white_on_roll.white.equity == mine.equity


def test_a_position_has_the_same_chances_alone_and_in_a_batch() -> None:
    board = starting_board()
    positions = [
        AnalysisPosition(board=board, on_roll=WHITE),
        AnalysisPosition(board=ALMOST_OVER, on_roll=WHITE),
        AnalysisPosition(board=flip(board), on_roll=BLACK),
    ]

    together = analyse(positions)

    assert len(together) == 3
    for position, analysis in zip(positions, together, strict=True):
        alone = about(position)
        for side in (WHITE, BLACK):
            for field in ("win", "gammon", "backgammon", "equity"):
                assert getattr(analysis.of(side), field) == pytest.approx(
                    getattr(alone.of(side), field), abs=1e-12
                )


def test_an_empty_batch_is_answered_without_asking_the_network() -> None:
    assert analyse([]) == ()


# --------------------------------------------------------------------- generated play


@st.composite
def positions_reached_by_play(draw: st.DrawFn) -> list[AnalysisPosition]:
    """Positions of a game played from the start by generated dice and choices."""
    board = starting_board()
    side = WHITE
    reached: list[AnalysisPosition] = []
    turns = draw(st.integers(min_value=0, max_value=80))
    for _ in range(turns):
        reached.append(AnalysisPosition(board=board, on_roll=side))
        dice = Dice(draw(st.integers(1, 6)), draw(st.integers(1, 6)))  # type: ignore[arg-type]
        plays = legal_plays(board, side, dice)
        board = apply_play(board, side, plays[draw(st.integers(0, len(plays) - 1))])
        if board.counts(side)[0] == board.variant.checkers_per_side:
            break
        side = side.opponent
    reached.append(AnalysisPosition(board=board, on_roll=side))
    return reached


@given(positions_reached_by_play())
def test_the_chances_of_positions_reached_by_play_are_consistent(
    positions: list[AnalysisPosition],
) -> None:
    unfinished = [
        position
        for position in positions
        if all(
            position.board.counts(side)[0] < position.board.variant.checkers_per_side
            for side in Side
        )
    ]

    for analysis in analyse(unfinished) if unfinished else ():
        check_consistent(analysis)


# --------------------------------------------------------------------- when it fails


class FailingEvaluator:
    """An evaluator whose network breaks."""

    def probabilities(self, positions: Sequence[Position]) -> list[Probabilities]:  # noqa: ARG002
        msg = "the network broke"
        raise ArithmeticError(msg)


def test_a_failing_network_answers_none_and_logs_the_cause(
    caplog: pytest.LogCaptureFixture,
) -> None:
    analyser = TDPositionAnalyser(FailingEvaluator())
    start = AnalysisPosition(board=starting_board(), on_roll=WHITE)

    with caplog.at_level(logging.ERROR):
        answer = asyncio.run(analyser.analyse([start]))

    assert answer is None
    assert "the network broke" in caplog.text


def test_a_champion_that_cannot_be_loaded_is_no_analyser_and_a_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING):
        analyser = champion_analyser(tmp_path)

    assert analyser is None
    assert str(tmp_path) in caplog.text
    assert "no analysis" in caplog.text


# --------------------------------------------------------------------- how long


def test_a_page_of_five_hundred_positions_is_analysed_well_inside_the_budget() -> None:
    board = starting_board()
    positions = [AnalysisPosition(board=board, on_roll=WHITE)] * 250 + [
        AnalysisPosition(board=ALMOST_OVER, on_roll=WHITE)
    ] * 250
    analyse(positions[:1])
    started = time.perf_counter()

    analyses = analyse(positions)

    assert len(analyses) == 500
    assert time.perf_counter() - started < 0.5
