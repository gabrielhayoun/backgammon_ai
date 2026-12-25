"""The socket's mappings: frames to turn commands, outcomes and errors to answers.

Spec BG-24, U006 and U007: M006 and M007.
"""

from uuid import UUID

import pytest
from server_builders import created

import backgammon_engine as engine
from backgammon_protocol import (
    PROTOCOL_VERSION,
    WIN_LEVELS,
    AckMessage,
    CommandMessage,
    ErrorCode,
    ErrorMessage,
    InvalidMessageError,
    OfferDoubleMessage,
    OfferResignMessage,
    ReadyMessage,
    RespondDoubleMessage,
    RespondResignMessage,
    RollMessage,
    SubmitPlayMessage,
    parse_client_message,
)
from backgammon_server.api.commands import (
    ack_message,
    error_message,
    hello_first_message,
    invalid_frame_message,
    turn_command,
    unsupported_version_message,
)
from backgammon_server.api.errors import INTERNAL_ERROR_MESSAGE, refusal_for
from backgammon_server.application import (
    AnswerDouble,
    AnswerResignation,
    ChoosePlay,
    CmdId,
    Double,
    MatchId,
    MatchNotFoundError,
    NotAParticipantError,
    Resign,
    RoleRequiredError,
    RollDice,
    StaleTurnError,
    StartNextGame,
    TurnAction,
    TurnCommand,
    TurnId,
    TurnOutcome,
    UserNotFoundError,
)

MATCH = MatchId("m-1")
CMD = UUID("01a2a7ec-2200-7000-8000-000000000001")

COMMANDS: list[tuple[CommandMessage, TurnAction]] = [
    (RollMessage(type="roll", cmd_id=CMD, turn_id=7), RollDice()),
    (
        SubmitPlayMessage(type="submit_play", cmd_id=CMD, turn_id=7, play_id=4),
        ChoosePlay(play_id=engine.PlayId(4)),
    ),
    (OfferDoubleMessage(type="offer_double", cmd_id=CMD, turn_id=7), Double()),
    (
        RespondDoubleMessage(
            type="respond_double", cmd_id=CMD, turn_id=7, response="take"
        ),
        AnswerDouble(take=True),
    ),
    (
        RespondDoubleMessage(
            type="respond_double", cmd_id=CMD, turn_id=7, response="drop"
        ),
        AnswerDouble(take=False),
    ),
    (
        OfferResignMessage(type="offer_resign", cmd_id=CMD, turn_id=7, level="gammon"),
        Resign(level=engine.WinLevel.GAMMON),
    ),
    (
        RespondResignMessage(type="respond_resign", cmd_id=CMD, turn_id=7, accept=True),
        AnswerResignation(accept=True),
    ),
    (
        RespondResignMessage(
            type="respond_resign", cmd_id=CMD, turn_id=7, accept=False
        ),
        AnswerResignation(accept=False),
    ),
    (ReadyMessage(type="ready", cmd_id=CMD, turn_id=7), StartNextGame()),
]


@pytest.mark.parametrize(
    ("message", "action"),
    COMMANDS,
    ids=[f"{message.type}-{index}" for index, (message, _) in enumerate(COMMANDS)],
)
def test_each_game_command_is_one_turn_command(
    message: CommandMessage, action: TurnAction
) -> None:
    assert turn_command(MATCH, message) == TurnCommand(
        match_id=MATCH,
        cmd_id=CmdId("01a2a7ec-2200-7000-8000-000000000001"),
        turn_id=TurnId(7),
        action=action,
    )


@pytest.mark.parametrize("level", sorted(set(WIN_LEVELS.values())))
def test_every_level_of_the_wire_is_a_level_of_the_engine(level: str) -> None:
    message = parse_client_message(
        f'{{"type": "offer_resign", "cmd_id": "{CMD}", "turn_id": 1, '
        f'"level": "{level}"}}'
    )
    assert isinstance(message, OfferResignMessage)

    command = turn_command(MATCH, message)

    assert isinstance(command.action, Resign)
    assert WIN_LEVELS[command.action.level] == level


@pytest.mark.parametrize("duplicate", [False, True])
def test_an_outcome_is_acknowledged_with_its_command_id(duplicate: bool) -> None:
    outcome = TurnOutcome(
        match_id=MATCH,
        cmd_id=CmdId(str(CMD)),
        events=(),
        state=created(),
        version=1,
        duplicate=duplicate,
    )

    assert ack_message(CMD, outcome) == AckMessage(
        type="ack", cmd_id=CMD, duplicate=duplicate
    )


REFUSED: list[tuple[Exception, ErrorCode]] = [
    (StaleTurnError(current=TurnId(9), received=TurnId(7)), "STALE_TURN"),
    (engine.WrongPhaseError("no roll after rolling"), "WRONG_PHASE"),
    (engine.WrongSideError("Black may not roll now"), "WRONG_SIDE"),
    (engine.CrawfordCubeError("no double in the Crawford game"), "CUBE_UNAVAILABLE"),
    (engine.UnknownPlayError("no play 99"), "UNKNOWN_PLAY"),
    (RoleRequiredError("Eve needs the player role"), "FORBIDDEN"),
    (NotAParticipantError("Bob holds no seat in match m-1"), "FORBIDDEN"),
    (MatchNotFoundError("no match has id m-1"), "NOT_FOUND"),
]


@pytest.mark.parametrize(
    ("error", "code"), REFUSED, ids=[type(error).__name__ for error, _ in REFUSED]
)
def test_a_refused_command_gets_its_code_and_the_error_s_message(
    error: Exception, code: ErrorCode
) -> None:
    assert error_message(CMD, refusal_for(error)) == ErrorMessage(
        type="error", cmd_id=CMD, code=code, message=str(error)
    )


@pytest.mark.parametrize(
    "error",
    [UserNotFoundError("match m-1 seats user ghost"), RuntimeError("the store burns")],
    ids=["corrupt-data", "a-bug"],
)
def test_a_failure_is_an_internal_error_that_reveals_nothing(error: Exception) -> None:
    assert error_message(CMD, refusal_for(error)) == ErrorMessage(
        type="error", cmd_id=CMD, code="INTERNAL_ERROR", message=INTERNAL_ERROR_MESSAGE
    )


def test_an_invalid_frame_is_answered_with_its_readable_command_id() -> None:
    problem = "not a valid client message: turn_id: missing"
    error = InvalidMessageError(problem, cmd_id=CMD)

    assert invalid_frame_message(error) == ErrorMessage(
        type="error", cmd_id=CMD, code="INVALID_MESSAGE", message=problem
    )


def test_an_unreadable_frame_is_answered_without_a_command_id() -> None:
    error = InvalidMessageError("not a valid client message: the frame: invalid JSON")

    assert invalid_frame_message(error).cmd_id is None


def test_a_command_before_hello_is_an_invalid_message() -> None:
    answer = hello_first_message(CMD)

    assert (answer.cmd_id, answer.code) == (CMD, "INVALID_MESSAGE")
    assert "hello" in answer.message


def test_an_unsupported_version_is_refused_naming_both_versions() -> None:
    answer = unsupported_version_message(7)

    assert (answer.cmd_id, answer.code) == (None, "UNSUPPORTED_PROTOCOL_VERSION")
    assert f"version {PROTOCOL_VERSION}" in answer.message
    assert "not 7" in answer.message
