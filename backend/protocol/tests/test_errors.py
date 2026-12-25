"""The protocol's errors: one hierarchy, rooted in ``ProtocolError`` (BG-19, F018)."""

import uuid

import pytest

from backgammon_protocol.errors import (
    InvalidMessageError,
    NoDecisionError,
    ProtocolError,
)

COMMAND = uuid.UUID("01940b2e-6a00-7000-8000-000000000001")


@pytest.mark.parametrize("error", [InvalidMessageError, NoDecisionError])
def test_each_error_is_a_protocol_error_and_a_value_error(
    error: type[ProtocolError],
) -> None:
    assert issubclass(error, ProtocolError)
    assert issubclass(error, ValueError)


def test_an_invalid_message_carries_its_command_id_when_it_has_one() -> None:
    error = InvalidMessageError("not a client message", cmd_id=COMMAND)

    assert error.cmd_id == COMMAND
    assert str(error) == "not a client message"


def test_an_invalid_message_has_no_command_id_by_default() -> None:
    assert InvalidMessageError("not JSON").cmd_id is None


def test_an_invalid_message_carries_its_match_id_when_it_has_one() -> None:
    error = InvalidMessageError("not a bot message", cmd_id=COMMAND, match_id="m-1")

    assert (error.cmd_id, error.match_id) == (COMMAND, "m-1")
    assert InvalidMessageError("not JSON").match_id is None
