"""Engine errors to wire error codes (spec BG-19, U017, M009, Q009)."""

import pytest
from match_builders import WHITE, opened

from backgammon_engine import (
    CrawfordCubeError,
    CubeLimitError,
    CubeOwnerError,
    CubeUnavailableError,
    Dice,
    EngineError,
    IllegalMoveError,
    InvalidStateError,
    MatchDecider,
    Roll,
    UnknownPlayError,
    WrongPhaseError,
    WrongSideError,
)
from backgammon_protocol.mappers import error_code


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (WrongPhaseError("roll is not accepted in AWAITING_PLAY"), "WRONG_PHASE"),
        (WrongSideError("it is Black's turn"), "WRONG_SIDE"),
        (UnknownPlayError("no legal play has id 12"), "UNKNOWN_PLAY"),
        (CubeUnavailableError("the cube is not available"), "CUBE_UNAVAILABLE"),
        (
            CrawfordCubeError("nobody may double in the Crawford game"),
            "CUBE_UNAVAILABLE",
        ),
        (CubeOwnerError("White owns the cube"), "CUBE_UNAVAILABLE"),
        (CubeLimitError("the cube is at its maximum"), "CUBE_UNAVAILABLE"),
        (InvalidStateError("a state the decider never produces"), "INTERNAL_ERROR"),
        (IllegalMoveError("13/12 is not a move of node 0"), "INTERNAL_ERROR"),
    ],
    ids=lambda value: type(value).__name__ if isinstance(value, EngineError) else value,
)
def test_each_engine_error_has_its_code(error: EngineError, code: str) -> None:
    assert error_code(error) == code


def test_the_deciders_own_refusal_maps_to_its_code() -> None:
    with pytest.raises(WrongPhaseError) as caught:
        MatchDecider().decide(opened(), Roll(side=WHITE, dice=Dice(5, 2)))

    assert error_code(caught.value) == "WRONG_PHASE"
