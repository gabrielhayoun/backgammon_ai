"""The engine's exception hierarchy: one root, and a class per kind of violation."""

import pytest

from backgammon_engine.errors import (
    CheckerCountError,
    DicePhaseError,
    EngineError,
    IllegalMoveError,
    InvalidBoardError,
    InvalidCubeError,
    InvalidDiceError,
    InvalidGraphError,
    InvalidMoveError,
    InvalidPointError,
    InvalidSettingsError,
    InvalidStateError,
    InvalidValueError,
    InvalidVariantError,
    NegativeCountError,
    SharedPointError,
    UnknownPlayError,
    UnknownVariantError,
)

VALUE_ERRORS = [
    InvalidValueError,
    InvalidPointError,
    InvalidBoardError,
    NegativeCountError,
    CheckerCountError,
    SharedPointError,
    InvalidDiceError,
    InvalidMoveError,
    InvalidCubeError,
    InvalidVariantError,
    InvalidSettingsError,
    InvalidStateError,
    DicePhaseError,
    InvalidGraphError,
]


@pytest.mark.parametrize(
    "error", [*VALUE_ERRORS, UnknownVariantError, UnknownPlayError, IllegalMoveError]
)
def test_every_engine_error_can_be_caught_as_an_engine_error(
    error: type[EngineError],
) -> None:
    with pytest.raises(EngineError, match="details"):
        raise error("details")


@pytest.mark.parametrize("error", VALUE_ERRORS)
def test_errors_raised_while_building_a_value_are_value_errors(
    error: type[InvalidValueError],
) -> None:
    assert issubclass(error, InvalidValueError)
    assert issubclass(error, ValueError)


@pytest.mark.parametrize("error", [UnknownVariantError, UnknownPlayError])
def test_an_unknown_name_or_id_is_a_lookup_error_not_a_value_error(
    error: type[EngineError],
) -> None:
    assert issubclass(error, LookupError)
    assert not issubclass(error, ValueError)


@pytest.mark.parametrize(
    "error", [NegativeCountError, CheckerCountError, SharedPointError]
)
def test_the_board_invariant_errors_are_board_errors(
    error: type[InvalidBoardError],
) -> None:
    assert issubclass(error, InvalidBoardError)


def test_dice_in_the_wrong_phase_is_a_state_error() -> None:
    assert issubclass(DicePhaseError, InvalidStateError)


def test_an_illegal_move_is_a_value_error_but_not_an_invalid_value() -> None:
    # A move that breaks the rules where it is played: the move itself is a valid
    # value, so the error is not one of the construction errors.
    assert issubclass(IllegalMoveError, ValueError)
    assert not issubclass(IllegalMoveError, InvalidValueError)
