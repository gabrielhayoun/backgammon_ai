"""The analysis models and the replay frame's optional field (spec BG-64, U008)."""

import json
from typing import Final

import pytest
from match_builders import WHITE, create, run
from protocol_frames import SERVER_FRAMES
from pydantic import ValidationError

from backgammon_engine import Dice, OpeningRolled, StartGame
from backgammon_protocol.analysis import PositionAnalysis, SideChances
from backgammon_protocol.history import ReplayFrame
from backgammon_protocol.mappers import replay_frame

FRAME: Final[dict[str, object]] = {
    **{key: value for key, value in SERVER_FRAMES["event"].items() if key != "type"},
    "analysis": None,
}
"""A replay frame as a client receives it, with no analysis: ``null``."""

WHITE_CHANCES: Final[dict[str, object]] = {
    "win": 0.625,
    "gammon": 0.25,
    "backgammon": 0.0,
    "equity": 0.5,
}
BLACK_CHANCES: Final[dict[str, object]] = {
    "win": 0.375,
    "gammon": 0.125,
    "backgammon": 0.0,
    "equity": -0.5,
}
ANALYSIS: Final[dict[str, object]] = {"white": WHITE_CHANCES, "black": BLACK_CHANCES}


def test_an_analysis_reads_and_writes_the_same_json() -> None:
    analysis = PositionAnalysis.model_validate_json(json.dumps(ANALYSIS))

    assert analysis.white == SideChances(
        win=0.625, gammon=0.25, backgammon=0.0, equity=0.5
    )
    assert json.loads(analysis.model_dump_json()) == ANALYSIS


@pytest.mark.parametrize(
    "chances",
    [
        {**WHITE_CHANCES, "win": 1.0, "gammon": 1.0, "backgammon": 1.0, "equity": 3.0},
        {**WHITE_CHANCES, "win": 0.0, "gammon": 0.0, "equity": -3.0},
        {**WHITE_CHANCES, "win": 1, "gammon": 0, "backgammon": 0, "equity": 1},
    ],
    ids=["the-most", "the-least", "whole-numbers"],
)
def test_the_bounds_of_a_chance_and_of_an_equity_are_included(
    chances: dict[str, object],
) -> None:
    side = SideChances.model_validate_json(json.dumps(chances))

    assert side.win == chances["win"]


@pytest.mark.parametrize(
    "chances",
    [
        {**WHITE_CHANCES, "win": 1.01},
        {**WHITE_CHANCES, "win": -0.01},
        {**WHITE_CHANCES, "gammon": 1.5},
        {**WHITE_CHANCES, "backgammon": -1.0},
        {**WHITE_CHANCES, "equity": 3.01},
        {**WHITE_CHANCES, "equity": -3.01},
        {**WHITE_CHANCES, "win": "0.5"},
        {**WHITE_CHANCES, "extra": 1},
        {"win": 0.5, "gammon": 0.1, "backgammon": 0.0},
    ],
    ids=[
        "win-above-one",
        "win-below-zero",
        "gammon-above-one",
        "backgammon-below-zero",
        "equity-above-three",
        "equity-below-minus-three",
        "text-for-a-number",
        "an-extra-field",
        "no-equity",
    ],
)
def test_a_chance_outside_its_bounds_and_a_malformed_side_are_refused(
    chances: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        SideChances.model_validate_json(json.dumps(chances))


def test_an_analysis_names_both_sides() -> None:
    with pytest.raises(ValidationError):
        PositionAnalysis.model_validate_json(json.dumps({"white": WHITE_CHANCES}))


def test_a_frame_without_an_analysis_says_null_like_every_key_of_the_protocol() -> None:
    frame = ReplayFrame.model_validate_json(json.dumps(FRAME))
    without_the_key = {key: value for key, value in FRAME.items() if key != "analysis"}

    assert frame.analysis is None
    assert json.loads(frame.model_dump_json())["analysis"] is None
    with pytest.raises(ValidationError):
        ReplayFrame.model_validate_json(json.dumps(without_the_key))


def test_a_frame_may_carry_an_analysis() -> None:
    frame = ReplayFrame.model_validate_json(json.dumps({**FRAME, "analysis": ANALYSIS}))

    assert frame.analysis == PositionAnalysis.model_validate_json(json.dumps(ANALYSIS))


def test_the_mapper_gives_a_frame_the_analysis_it_is_handed() -> None:
    after = run(create(), StartGame(opening=Dice(6, 1)))
    event = OpeningRolled(dice=Dice(6, 1), opener=WHITE)
    analysis = PositionAnalysis.model_validate_json(json.dumps(ANALYSIS))

    assert replay_frame(4, event, after).analysis is None
    assert replay_frame(4, event, after, analysis).analysis == analysis
