"""The API's refusals: every error to a status, a stable code and a message (U002)."""

import dataclasses
from http import HTTPStatus
from typing import get_args

import pytest

import backgammon_engine as engine
from backgammon_protocol import ErrorCode, ErrorResponse
from backgammon_server.api.errors import (
    INTERNAL_ERROR_MESSAGE,
    Refusal,
    code_for_status,
    refusal_for,
)
from backgammon_server.application import (
    ApplicationError,
    AuthenticationError,
    BotNotFoundError,
    ConflictError,
    DuplicateCommandError,
    DuplicateIdError,
    MatchNotFoundError,
    NotAParticipantError,
    NotFoundError,
    PermissionDeniedError,
    RoleRequiredError,
    SessionExpiredError,
    SessionNotFoundError,
    StaleTurnError,
    TurnId,
    UserNotFoundError,
    VersionConflictError,
)

REFUSALS: list[tuple[Exception, int, ErrorCode]] = [
    (AuthenticationError("no session cookie"), 401, "NOT_AUTHENTICATED"),
    (SessionNotFoundError("no session matches this id"), 401, "NOT_AUTHENTICATED"),
    (SessionExpiredError("the session expired"), 401, "NOT_AUTHENTICATED"),
    (PermissionDeniedError("not allowed"), 403, "FORBIDDEN"),
    (RoleRequiredError("Eve needs the player role"), 403, "FORBIDDEN"),
    (NotAParticipantError("Bob holds no seat in match m-1"), 403, "FORBIDDEN"),
    (MatchNotFoundError("no match has id m-9"), 404, "NOT_FOUND"),
    (NotFoundError("nothing here"), 404, "NOT_FOUND"),
    (BotNotFoundError("no bot has id bot-x"), 422, "NOT_FOUND"),
    (StaleTurnError(current=TurnId(3), received=TurnId(2)), 409, "STALE_TURN"),
    (engine.WrongPhaseError("no roll after rolling"), 409, "WRONG_PHASE"),
    (engine.WrongSideError("Black may not roll now"), 409, "WRONG_SIDE"),
    (engine.CubeUnavailableError("no cube"), 409, "CUBE_UNAVAILABLE"),
    (engine.CrawfordCubeError("the Crawford game"), 409, "CUBE_UNAVAILABLE"),
    (engine.CubeOwnerError("the opponent owns it"), 409, "CUBE_UNAVAILABLE"),
    (engine.CubeLimitError("the cube is at 64"), 409, "CUBE_UNAVAILABLE"),
    (engine.UnknownPlayError("no play 99"), 422, "UNKNOWN_PLAY"),
]

FAILURES: list[Exception] = [
    UserNotFoundError("match m-1 seats user u-9, who does not exist"),
    ConflictError("conflict"),
    VersionConflictError("version 3 is not 4"),
    DuplicateCommandError("cmd c-1 is recorded"),
    DuplicateIdError("user u-1 exists"),
    ApplicationError("an application error nobody maps"),
    engine.EngineError("an engine error"),
    engine.InvalidBoardError("16 checkers"),
    engine.IllegalMoveError("the point is closed"),
    RuntimeError("the dice source is broken"),
    KeyError("secret internals"),
]

FAILURE = Refusal(
    status=HTTPStatus.INTERNAL_SERVER_ERROR,
    error=ErrorResponse(code="INTERNAL_ERROR", message=INTERNAL_ERROR_MESSAGE),
)


def name(value: object) -> str:
    return type(value).__name__


@pytest.mark.parametrize(("error", "status", "code"), REFUSALS, ids=name)
def test_an_expected_refusal_keeps_the_error_s_own_message(
    error: Exception, status: int, code: ErrorCode
) -> None:
    refusal = refusal_for(error)

    assert refusal == Refusal(
        status=HTTPStatus(status), error=ErrorResponse(code=code, message=str(error))
    )
    assert not refusal.is_failure


@pytest.mark.parametrize("error", FAILURES, ids=name)
def test_a_failure_is_an_internal_error_that_reveals_nothing(error: Exception) -> None:
    refusal = refusal_for(error)

    assert refusal == FAILURE
    assert refusal.is_failure
    assert str(error) not in refusal.error.message


def test_the_failure_message_says_that_the_failure_was_logged() -> None:
    assert INTERNAL_ERROR_MESSAGE.endswith("the failure has been logged")


def test_a_refusal_without_a_message_still_says_what_refused_it() -> None:
    refusal = refusal_for(engine.WrongPhaseError())

    assert refusal.error.code == "WRONG_PHASE"
    assert refusal.error.message == "the request was refused: WrongPhaseError"


def test_every_code_but_the_framework_s_comes_from_an_error() -> None:
    codes = {code for _error, _status, code in REFUSALS} | {"INTERNAL_ERROR"}

    assert codes == set(get_args(ErrorCode.__value__)) - {
        "INVALID_MESSAGE",
        "UNSUPPORTED_PROTOCOL_VERSION",
    }


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (400, "INVALID_MESSAGE"),
        (401, "NOT_AUTHENTICATED"),
        (403, "FORBIDDEN"),
        (404, "NOT_FOUND"),
        (405, "INVALID_MESSAGE"),
        (415, "INVALID_MESSAGE"),
        (500, "INTERNAL_ERROR"),
        (503, "INTERNAL_ERROR"),
    ],
)
def test_a_framework_status_has_the_code_of_its_meaning(
    status: int, code: ErrorCode
) -> None:
    assert code_for_status(status) == code


def test_a_refusal_is_a_frozen_value() -> None:
    field = "status"

    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(FAILURE, field, 200)
