"""Both message unions, their parse functions and the version (spec BG-19, M003, M004).

Every frame here is written by hand (``protocol_frames``), so the models are checked
against the wire rather than against themselves.
"""

import json
import uuid
from typing import Final, TypeAliasType, get_args

import pytest
from protocol_frames import (
    CLIENT_FRAMES,
    COMMAND_ID,
    DEAD_END_GRAPH,
    SERVER_FRAMES,
    changed,
    without,
)

from backgammon_protocol.errors import InvalidMessageError
from backgammon_protocol.messages import (
    DECISION_ACTIONS,
    PROTOCOL_VERSION,
    ClientMessage,
    GameCommand,
    HelloMessage,
    ServerMessage,
    parse_client_message,
    parse_server_message,
)
from backgammon_protocol.vocabulary import COMMAND_TYPES

TURN: Final = {
    "type": "decision_required",
    "turn_id": 7,
    "side": "black",
    "kind": "turn",
    "actions": ["roll", "offer_double", "offer_resign"],
    "graph": None,
    "deadline": None,
}
"""Black's turn starts: it may roll, double or resign."""


def tags_of(union: TypeAliasType) -> set[str]:
    """Return the ``type`` values of a union's members."""
    members = get_args(get_args(union.__value__)[0])
    return {get_args(member.model_fields["type"].annotation)[0] for member in members}


# --------------------------------------------------------------------- the unions


def test_the_client_union_holds_exactly_the_eight_client_messages() -> None:
    assert tags_of(ClientMessage) == set(CLIENT_FRAMES)
    assert len(CLIENT_FRAMES) == 8


def test_the_server_union_holds_exactly_the_six_server_messages() -> None:
    assert tags_of(ServerMessage) == set(SERVER_FRAMES)
    assert len(SERVER_FRAMES) == 6


@pytest.mark.parametrize("frame", list(CLIENT_FRAMES.values()), ids=list(CLIENT_FRAMES))
def test_every_client_message_reads_and_writes_the_same_json(
    frame: dict[str, object],
) -> None:
    message = parse_client_message(json.dumps(frame))

    assert message.type == frame["type"]
    assert json.loads(message.model_dump_json()) == frame
    assert parse_client_message(json.dumps(frame).encode()) == message


@pytest.mark.parametrize("frame", list(SERVER_FRAMES.values()), ids=list(SERVER_FRAMES))
def test_every_server_message_reads_and_writes_the_same_json(
    frame: dict[str, object],
) -> None:
    message = parse_server_message(json.dumps(frame))

    assert message.type == frame["type"]
    assert json.loads(message.model_dump_json()) == frame


@pytest.mark.parametrize(
    "frame", [frame for name, frame in CLIENT_FRAMES.items() if name != "hello"]
)
def test_every_game_command_carries_a_command_id_and_a_turn_id(
    frame: dict[str, object],
) -> None:
    message = parse_client_message(json.dumps(frame))

    assert isinstance(message, GameCommand)
    assert message.cmd_id == uuid.UUID(COMMAND_ID)
    assert message.turn_id == frame["turn_id"]


def test_hello_is_not_a_game_command() -> None:
    hello = parse_client_message(json.dumps(CLIENT_FRAMES["hello"]))

    assert isinstance(hello, HelloMessage)
    assert not issubclass(HelloMessage, GameCommand)
    assert set(HelloMessage.model_fields) == {"type", "protocol_version", "last_seq"}


def test_an_error_that_answers_no_command_has_a_null_command_id() -> None:
    frame = {
        "type": "error",
        "cmd_id": None,
        "code": "INVALID_MESSAGE",
        "message": "not a valid client message: the frame: Invalid JSON",
    }

    assert (
        json.loads(parse_server_message(json.dumps(frame)).model_dump_json()) == frame
    )


# --------------------------------------------------------------------- refusals


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param("{", "Invalid JSON", id="not-json"),
        pytest.param("[]", "Input should be an object", id="an-array"),
        pytest.param(
            json.dumps(without(CLIENT_FRAMES["roll"], "type")),
            "Unable to extract tag",
            id="no-type",
        ),
        pytest.param(
            json.dumps(changed(CLIENT_FRAMES["roll"], "type", "rol")),
            "'hello', 'roll', 'submit_play'",
            id="unknown-type",
        ),
        pytest.param(
            json.dumps(changed(CLIENT_FRAMES["roll"], "type", 3)),
            "expected tags",
            id="numeric-type",
        ),
        pytest.param(
            json.dumps(SERVER_FRAMES["ack"]), "expected tags", id="a-server-message"
        ),
    ],
)
def test_a_frame_that_is_no_client_message_is_refused(text: str, expected: str) -> None:
    with pytest.raises(
        InvalidMessageError, match="not a valid client message"
    ) as caught:
        parse_client_message(text)

    assert expected in str(caught.value)


def test_a_client_message_sent_to_a_client_is_refused() -> None:
    with pytest.raises(InvalidMessageError, match="not a valid server message"):
        parse_server_message(json.dumps(CLIENT_FRAMES["roll"]))


@pytest.mark.parametrize(
    "frame",
    [
        changed(CLIENT_FRAMES["roll"], "turn_id", "7"),
        changed(CLIENT_FRAMES["roll"], "turn_id", 7.0),
        changed(CLIENT_FRAMES["roll"], "turn_id", -1),
        changed(CLIENT_FRAMES["submit_play"], "play_id", 5.5),
        changed(CLIENT_FRAMES["submit_play"], "play_id", -1),
        changed(CLIENT_FRAMES["respond_resign"], "accept", "false"),
        changed(CLIENT_FRAMES["respond_resign"], "accept", 0),
        changed(CLIENT_FRAMES["respond_double"], "response", "beaver"),
        changed(CLIENT_FRAMES["offer_resign"], "level", "triple"),
        changed(CLIENT_FRAMES["roll"], "side", "white"),
        changed(CLIENT_FRAMES["hello"], "cmd_id", COMMAND_ID),
        without(CLIENT_FRAMES["ready"], "turn_id"),
        without(CLIENT_FRAMES["ready"], "cmd_id"),
    ],
    ids=[
        "turn-id-as-text",
        "turn-id-as-float",
        "negative-turn-id",
        "fractional-play-id",
        "negative-play-id",
        "accept-as-text",
        "accept-as-number",
        "a-beaver",
        "an-unknown-level",
        "an-extra-field",
        "a-hello-with-a-command-id",
        "no-turn-id",
        "no-command-id",
    ],
)
def test_a_client_message_is_read_strictly(frame: dict[str, object]) -> None:
    with pytest.raises(InvalidMessageError):
        parse_client_message(json.dumps(frame))


@pytest.mark.parametrize(
    "frame",
    [
        changed(SERVER_FRAMES["decision_required"], "deadline", "2026-12-24T12:00:30"),
        changed(SERVER_FRAMES["event"], "seq", 0),
        changed(SERVER_FRAMES["ack"], "duplicate", "no"),
        changed(SERVER_FRAMES["error"], "code", "TEAPOT"),
        changed(SERVER_FRAMES["error"], "message", ""),
        changed(SERVER_FRAMES["presence"], "white", "away"),
    ],
    ids=[
        "a-naive-deadline",
        "seq-zero",
        "duplicate-as-text",
        "an-unknown-code",
        "an-empty-message",
        "an-unknown-presence",
    ],
)
def test_a_server_message_is_read_strictly(frame: dict[str, object]) -> None:
    with pytest.raises(InvalidMessageError):
        parse_server_message(json.dumps(frame))


# --------------------------------------------------------------------- the command id


def test_a_refused_command_keeps_its_command_id() -> None:
    frame = changed(CLIENT_FRAMES["submit_play"], "play_id", -1)

    with pytest.raises(InvalidMessageError) as caught:
        parse_client_message(json.dumps(frame))

    assert caught.value.cmd_id == uuid.UUID(COMMAND_ID)


@pytest.mark.parametrize(
    "text",
    [
        "{",
        "[]",
        json.dumps(changed(CLIENT_FRAMES["roll"], "cmd_id", str(uuid.uuid4()))),
        json.dumps(changed(CLIENT_FRAMES["roll"], "cmd_id", 17)),
        json.dumps(without(CLIENT_FRAMES["roll"], "cmd_id")),
        "[" * 100_000 + "]" * 100_000,
    ],
    ids=["not-json", "an-array", "a-uuid4", "a-number", "none", "deeply-nested"],
)
def test_a_refused_frame_without_a_valid_command_id_has_none(text: str) -> None:
    with pytest.raises(InvalidMessageError) as caught:
        parse_client_message(text)

    assert caught.value.cmd_id is None


def test_the_error_is_raised_from_pydantics() -> None:
    with pytest.raises(InvalidMessageError) as caught:
        parse_client_message("{")

    assert caught.value.__cause__ is not None


# --------------------------------------------------------------------- decisions


def test_each_kind_of_decision_lists_its_actions_in_canonical_order() -> None:
    for kind, actions in DECISION_ACTIONS.items():
        assert list(actions) == sorted(actions, key=COMMAND_TYPES.index), kind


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
def test_a_decision_without_a_graph_lists_its_kinds_actions(
    kind: str, actions: list[str]
) -> None:
    frame = {**TURN, "kind": kind, "actions": actions}

    assert (
        json.loads(parse_server_message(json.dumps(frame)).model_dump_json()) == frame
    )


@pytest.mark.parametrize(
    ("frame", "expected"),
    [
        (
            changed(SERVER_FRAMES["decision_required"], "graph", None),
            "a play decision carries the graph",
        ),
        ({**TURN, "graph": DEAD_END_GRAPH}, "only a play decision carries a graph"),
        ({**TURN, "actions": ["roll", "ready"]}, "'ready'"),
        ({**TURN, "actions": ["roll", "roll"]}, "twice"),
        ({**TURN, "actions": ["offer_double", "offer_resign"]}, "'roll'"),
        ({**TURN, "actions": []}, "at least 1"),
    ],
    ids=[
        "a-play-without-a-graph",
        "a-turn-with-a-graph",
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
        parse_server_message(json.dumps(frame))


# --------------------------------------------------------------------- hello


def test_the_protocol_is_at_its_second_version() -> None:
    # 2 since the Bot API added LIMIT_REACHED to the error codes (BG-50, Q003).
    assert PROTOCOL_VERSION == 2


@pytest.mark.parametrize("version", [1, 2, 99])
def test_hello_reads_any_version_so_the_server_can_refuse_it_explicitly(
    version: int,
) -> None:
    frame = changed(CLIENT_FRAMES["hello"], "protocol_version", version)
    hello = parse_client_message(json.dumps(frame))

    assert isinstance(hello, HelloMessage)
    assert hello.protocol_version == version


@pytest.mark.parametrize(("key", "value"), [("protocol_version", 0), ("last_seq", -1)])
def test_hello_refuses_a_version_or_a_seq_out_of_range(key: str, value: int) -> None:
    with pytest.raises(InvalidMessageError):
        parse_client_message(json.dumps(changed(CLIENT_FRAMES["hello"], key, value)))
