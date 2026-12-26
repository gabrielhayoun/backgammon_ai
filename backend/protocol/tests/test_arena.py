"""The arena's bodies and the watcher's messages (spec BG-67, U001).

Every body is written by hand, as a client receives it, so the models are checked
against the wire rather than against themselves.
"""

import json
from typing import Final

import pytest
from protocol_frames import (
    AWAITING_WHITES_OPENING,
    SEATS,
    changed,
    without,
)
from pydantic import ValidationError

from backgammon_protocol import (
    InvalidMessageError,
    parse_server_message,
    parse_watcher_message,
)
from backgammon_protocol.arena import (
    MAX_EXHIBITIONS_PAGE,
    Exhibitions,
    ExhibitionSummary,
    StartExhibitionRequest,
    WelcomeMessage,
)

BOTS: Final[dict[str, object]] = {
    "white": {"id": "bot-random", "display_name": "Random", "kind": "bot"},
    "black": {"id": "bot-heuristic", "display_name": "Heuristic", "kind": "bot"},
}

WELCOME: Final[dict[str, object]] = {
    "type": "welcome",
    "role": "watcher",
    "perspective": "white",
    **BOTS,
}

PLAYED: Final[dict[str, object]] = {
    "match_id": "m-0190a29b",
    **BOTS,
    "white_difficulty": None,
    "black_difficulty": None,
    "format": {"type": "match", "length": 3},
    "score": {"white": 1, "black": 0},
    "status": "in_progress",
    "winner": None,
    "paid": False,
    "started_at": "2026-12-25T12:00:00Z",
    "finished_at": None,
}

OVER: Final[dict[str, object]] = changed(
    changed(changed(PLAYED, "status", "finished"), "winner", "white"),
    "finished_at",
    "2026-12-25T12:05:00Z",
)

REQUEST: Final[dict[str, object]] = {
    "white": "bot-claude-opus-5-5",
    "black": "bot-claude-haiku-5-5",
    "format": {"type": "match", "length": 3},
    "white_difficulty": "hard",
    "black_difficulty": None,
}


def dumped(data: object) -> str:
    return json.dumps(data)


# --------------------------------------------------------------------- the watcher


def test_a_welcome_names_the_role_the_perspective_and_both_players() -> None:
    message = parse_watcher_message(dumped(WELCOME))

    assert isinstance(message, WelcomeMessage)
    assert (message.role, message.perspective) == ("watcher", "white")
    assert (message.white.id, message.black.id) == ("bot-random", "bot-heuristic")
    assert json.loads(message.model_dump_json()) == WELCOME


def test_a_watcher_reads_the_presence_of_the_players_union() -> None:
    presence = {"type": "presence", "white": "online", "black": "online"}

    assert parse_watcher_message(dumped(presence)).type == "presence"


def test_a_watcher_is_never_acknowledged_and_never_asked_to_decide() -> None:
    ack = {
        "type": "ack",
        "cmd_id": "01940b2e-6a00-7123-8456-0123456789ab",
        "duplicate": False,
    }

    with pytest.raises(InvalidMessageError, match="not a valid watcher message"):
        parse_watcher_message(dumped(ack))


def test_a_watcher_reads_the_snapshots_events_and_errors_of_the_players_union() -> None:
    snapshot = {
        "type": "snapshot",
        "snapshot": {
            "match_id": "m-0190a29b",
            "seq": 4,
            "seats": SEATS,
            "state": AWAITING_WHITES_OPENING,
        },
        "commentary": [],
    }
    error = {
        "type": "error",
        "cmd_id": "01940b2e-6a00-7123-8456-0123456789ab",
        "code": "FORBIDDEN",
        "message": "a watcher cannot act",
    }

    assert parse_watcher_message(dumped(snapshot)).type == "snapshot"
    assert parse_watcher_message(dumped(error)).type == "error"
    assert parse_server_message(dumped(error)).type == "error"


def test_a_welcome_is_not_a_message_players_receive() -> None:
    with pytest.raises(InvalidMessageError):
        parse_server_message(dumped(WELCOME))


@pytest.mark.parametrize(
    "bad",
    [
        changed(WELCOME, "role", "player"),
        changed(WELCOME, "perspective", "blue"),
        without(WELCOME, "black"),
        {**WELCOME, "extra": 1},
    ],
    ids=["role", "perspective", "missing", "extra"],
)
def test_a_welcome_with_another_role_or_shape_is_refused(
    bad: dict[str, object],
) -> None:
    with pytest.raises(InvalidMessageError):
        parse_watcher_message(dumped(bad))


# --------------------------------------------------------------------- the bodies


def test_a_request_names_two_bots_a_format_and_both_difficulties() -> None:
    request = StartExhibitionRequest.model_validate_json(dumped(REQUEST))

    assert (request.white, request.black) == (
        "bot-claude-opus-5-5",
        "bot-claude-haiku-5-5",
    )
    assert (request.white_difficulty, request.black_difficulty) == ("hard", None)


@pytest.mark.parametrize(
    "key", ["white", "black", "format", "white_difficulty", "black_difficulty"]
)
def test_every_key_of_a_request_is_required(key: str) -> None:
    with pytest.raises(ValidationError):
        StartExhibitionRequest.model_validate_json(dumped(without(REQUEST, key)))


def test_a_difficulty_is_one_of_the_three() -> None:
    with pytest.raises(ValidationError):
        StartExhibitionRequest.model_validate_json(
            dumped(changed(REQUEST, "white_difficulty", "brutal"))
        )


def test_a_line_in_progress_and_a_finished_one_read_back_as_written() -> None:
    for body in (PLAYED, OVER):
        line = ExhibitionSummary.model_validate_json(dumped(body))
        assert json.loads(line.model_dump_json()) == body


@pytest.mark.parametrize(
    "bad",
    [
        changed(PLAYED, "winner", "white"),
        changed(PLAYED, "finished_at", "2026-12-25T12:05:00Z"),
        changed(OVER, "winner", None),
        changed(OVER, "finished_at", None),
    ],
    ids=["winner-too-soon", "end-too-soon", "no-winner", "no-end"],
)
def test_a_line_that_disagrees_about_whether_the_match_is_over_is_refused(
    bad: dict[str, object],
) -> None:
    with pytest.raises(ValidationError, match=r"finished match|match in progress"):
        ExhibitionSummary.model_validate_json(dumped(bad))


def test_a_list_holds_at_most_one_page() -> None:
    assert (
        len(
            Exhibitions.model_validate_json(dumped({"matches": [PLAYED, OVER]})).matches
        )
        == 2
    )
    with pytest.raises(ValidationError):
        Exhibitions.model_validate_json(
            dumped({"matches": [PLAYED] * (MAX_EXHIBITIONS_PAGE + 1)})
        )
