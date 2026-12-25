"""The Bot API's messages and bodies, and the union of the game commands (spec BG-50,
F001, F002, U001).

Every frame here is written by hand (``protocol_frames``), so the models are checked
against the wire rather than against themselves.
"""

import json
import uuid
from typing import Final, TypeAliasType, get_args

import pytest
from protocol_frames import (
    AWAITING_WHITES_OPENING,
    BOT_CLIENT_FRAMES,
    BOT_SERVER_FRAMES,
    CLIENT_FRAMES,
    COMMAND_ID,
    changed,
    without,
)
from pydantic import TypeAdapter, ValidationError

from backgammon_protocol.bot import (
    BotClientMessage,
    BotCommandMessage,
    BotDecision,
    BotDecisions,
    BotErrorMessage,
    BotHelloMessage,
    BotMatchRequest,
    BotServerMessage,
    parse_bot_client_message,
    parse_bot_server_message,
)
from backgammon_protocol.errors import InvalidMessageError
from backgammon_protocol.messages import CommandMessage, GameCommand

COMMANDS: Final = TypeAdapter[CommandMessage](CommandMessage)

TURN: Final = {
    **BOT_SERVER_FRAMES["decision"],
    "kind": "turn",
    "actions": ["roll", "offer_double", "offer_resign"],
    "plays": None,
}
"""A bot's turn starts: it may roll, double or resign."""


def tags_of(union: TypeAliasType) -> set[str]:
    """Return the ``type`` values of a union's members."""
    members = get_args(get_args(union.__value__)[0])
    return {get_args(member.model_fields["type"].annotation)[0] for member in members}


# --------------------------------------------------------------------- the commands


def test_the_command_union_holds_every_client_message_but_hello() -> None:
    assert tags_of(CommandMessage) == set(CLIENT_FRAMES) - {"hello"}


@pytest.mark.parametrize(
    "frame", [frame for name, frame in CLIENT_FRAMES.items() if name != "hello"]
)
def test_every_game_command_reads_as_a_command_message(
    frame: dict[str, object],
) -> None:
    command = COMMANDS.validate_json(json.dumps(frame))

    assert isinstance(command, GameCommand)
    assert json.loads(command.model_dump_json()) == frame


def test_hello_is_no_command() -> None:
    with pytest.raises(ValidationError):
        COMMANDS.validate_json(json.dumps(CLIENT_FRAMES["hello"]))


# --------------------------------------------------------------------- the unions


def test_the_bot_unions_hold_exactly_their_messages() -> None:
    assert tags_of(BotClientMessage) == set(BOT_CLIENT_FRAMES) == {"hello", "command"}
    assert tags_of(BotServerMessage) == set(BOT_SERVER_FRAMES)
    assert set(BOT_SERVER_FRAMES) == {"decision", "ack", "error"}


@pytest.mark.parametrize(
    "frame", list(BOT_CLIENT_FRAMES.values()), ids=list(BOT_CLIENT_FRAMES)
)
def test_every_bot_message_reads_and_writes_the_same_json(
    frame: dict[str, object],
) -> None:
    message = parse_bot_client_message(json.dumps(frame))

    assert message.type == frame["type"]
    assert json.loads(message.model_dump_json()) == frame
    assert parse_bot_client_message(json.dumps(frame).encode()) == message


@pytest.mark.parametrize(
    "frame", list(BOT_SERVER_FRAMES.values()), ids=list(BOT_SERVER_FRAMES)
)
def test_every_bot_server_message_reads_and_writes_the_same_json(
    frame: dict[str, object],
) -> None:
    message = parse_bot_server_message(json.dumps(frame))

    assert message.type == frame["type"]
    assert json.loads(message.model_dump_json()) == frame


def test_the_command_envelope_carries_a_browser_s_command_as_it_is() -> None:
    message = parse_bot_client_message(json.dumps(BOT_CLIENT_FRAMES["command"]))

    assert isinstance(message, BotCommandMessage)
    assert message.match_id == "m-0190a29b"
    assert message.command == COMMANDS.validate_json(
        json.dumps(CLIENT_FRAMES["submit_play"])
    )
    assert message.command.cmd_id == uuid.UUID(COMMAND_ID)


def test_a_bot_hello_names_its_version_and_no_seq() -> None:
    hello = parse_bot_client_message(json.dumps(BOT_CLIENT_FRAMES["hello"]))

    assert isinstance(hello, BotHelloMessage)
    assert set(BotHelloMessage.model_fields) == {"type", "protocol_version"}


@pytest.mark.parametrize("version", [1, 2, 99])
def test_a_bot_hello_reads_any_version_so_the_server_can_refuse_it(
    version: int,
) -> None:
    frame = changed(BOT_CLIENT_FRAMES["hello"], "protocol_version", version)

    hello = parse_bot_client_message(json.dumps(frame))

    assert isinstance(hello, BotHelloMessage)
    assert hello.protocol_version == version


def test_an_error_that_answers_no_frame_it_could_read_has_null_ids() -> None:
    frame = {
        "type": "error",
        "match_id": None,
        "cmd_id": None,
        "code": "INVALID_MESSAGE",
        "message": "not a valid bot message: the frame: Invalid JSON",
        "retry_after": None,
    }

    message = parse_bot_server_message(json.dumps(frame))

    assert isinstance(message, BotErrorMessage)
    assert json.loads(message.model_dump_json()) == frame


# --------------------------------------------------------------------- decisions


@pytest.mark.parametrize(
    ("kind", "actions"),
    [
        ("turn", ["roll", "offer_double", "offer_resign"]),
        ("turn", ["roll", "offer_resign"]),
        ("double", ["respond_double"]),
        ("resignation", ["respond_resign"]),
        ("next_game", ["ready"]),
    ],
)
def test_a_decision_without_plays_lists_its_kind_s_actions(
    kind: str, actions: list[str]
) -> None:
    frame = {**TURN, "kind": kind, "actions": actions}

    decision = parse_bot_server_message(json.dumps(frame))

    assert isinstance(decision, BotDecision)
    assert json.loads(decision.model_dump_json()) == frame


@pytest.mark.parametrize(
    ("frame", "expected"),
    [
        (
            changed(BOT_SERVER_FRAMES["decision"], "plays", None),
            "a play decision lists the legal plays",
        ),
        (
            changed(BOT_SERVER_FRAMES["decision"], "plays", []),
            "a play decision lists the legal plays",
        ),
        (
            {**TURN, "plays": BOT_SERVER_FRAMES["decision"]["plays"]},
            "only a play decision lists plays",
        ),
        ({**TURN, "actions": ["roll", "ready"]}, "'ready'"),
        ({**TURN, "actions": ["roll", "roll"]}, "twice"),
        ({**TURN, "actions": ["offer_double"]}, "'roll'"),
        ({**TURN, "actions": []}, "at least 1"),
    ],
    ids=[
        "a-play-without-plays",
        "a-play-with-no-play",
        "a-turn-with-plays",
        "an-action-of-another-kind",
        "a-duplicate-action",
        "no-main-action",
        "no-action",
    ],
)
def test_an_inconsistent_decision_is_refused(
    frame: dict[str, object], expected: str
) -> None:
    with pytest.raises(InvalidMessageError, match=expected):
        parse_bot_server_message(json.dumps(frame))


# --------------------------------------------------------------------- refusals


def test_a_command_envelope_without_a_valid_command_keeps_its_readable_ids() -> None:
    frame = changed(BOT_CLIENT_FRAMES["command"], "command.play_id", -1)

    with pytest.raises(InvalidMessageError) as refused:
        parse_bot_client_message(json.dumps(frame))

    assert refused.value.cmd_id == uuid.UUID(COMMAND_ID)
    assert refused.value.match_id == "m-0190a29b"
    assert "not a valid bot message" in str(refused.value)


@pytest.mark.parametrize(
    "frame",
    [
        "not json",
        json.dumps({"type": "command", "command": CLIENT_FRAMES["roll"]}),
        json.dumps({**BOT_CLIENT_FRAMES["command"], "match_id": "not/an/id"}),
        json.dumps(without(BOT_CLIENT_FRAMES["command"], "command")),
        json.dumps(CLIENT_FRAMES["roll"]),
        json.dumps({**BOT_CLIENT_FRAMES["hello"], "last_seq": 0}),
    ],
    ids=[
        "not-json",
        "no-match-id",
        "a-match-id-that-is-no-identifier",
        "no-command",
        "a-bare-command",
        "a-browser-s-hello",
    ],
)
def test_a_frame_that_is_no_bot_message_is_refused(frame: str) -> None:
    with pytest.raises(InvalidMessageError, match="not a valid bot message"):
        parse_bot_client_message(frame)


def test_a_refused_frame_without_readable_ids_has_none() -> None:
    with pytest.raises(InvalidMessageError) as refused:
        parse_bot_client_message('{"type": "command", "match_id": 7}')

    assert (refused.value.cmd_id, refused.value.match_id) == (None, None)


def test_a_server_frame_that_is_no_bot_message_is_refused() -> None:
    with pytest.raises(InvalidMessageError, match="not a valid bot server message"):
        parse_bot_server_message(json.dumps({"type": "presence"}))


@pytest.mark.parametrize("retry_after", [0, -1, 1.5, "3"])
def test_a_retry_after_is_a_whole_number_of_seconds_from_one(
    retry_after: object,
) -> None:
    frame = changed(BOT_SERVER_FRAMES["error"], "retry_after", retry_after)

    with pytest.raises(InvalidMessageError):
        parse_bot_server_message(json.dumps(frame))


# --------------------------------------------------------------------- REST bodies


def test_the_decisions_body_lists_decisions_and_may_be_empty() -> None:
    body = {"decisions": [BOT_SERVER_FRAMES["decision"], TURN]}

    decisions = BotDecisions.model_validate_json(json.dumps(body))

    assert json.loads(decisions.model_dump_json()) == body
    assert BotDecisions.model_validate_json('{"decisions": []}').decisions == ()


@pytest.mark.parametrize(
    "match_format",
    [{"type": "match", "length": 3}, {"type": "money", "jacoby": True}],
)
def test_a_bot_match_request_names_a_built_in_bot_and_a_format(
    match_format: dict[str, object],
) -> None:
    body = {"opponent": "bot-random", "format": match_format}

    request = BotMatchRequest.model_validate(body)

    assert json.loads(request.model_dump_json()) == body


@pytest.mark.parametrize(
    "body",
    [
        {"opponent": "random bot", "format": {"type": "match", "length": 3}},
        {"opponent": "bot-random", "format": {"type": "match", "length": 0}},
        {"opponent": "bot-random"},
        {
            "opponent": "bot-random",
            "format": {"type": "money", "jacoby": False},
            "side": "white",
        },
    ],
    ids=["not-an-identifier", "no-length", "no-format", "an-unknown-field"],
)
def test_a_bot_match_request_is_strict(body: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        BotMatchRequest.model_validate(body)


def test_a_decision_s_state_is_a_whole_match_view() -> None:
    decision = parse_bot_server_message(json.dumps(BOT_SERVER_FRAMES["decision"]))

    assert isinstance(decision, BotDecision)
    assert json.loads(decision.state.model_dump_json()) == AWAITING_WHITES_OPENING
