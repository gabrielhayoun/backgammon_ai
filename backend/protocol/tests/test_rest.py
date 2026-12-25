"""The REST bodies of the playable slice (spec BG-19, M010, Q013)."""

import json
from typing import Final

import pytest
from protocol_frames import changed, without
from pydantic import ValidationError

from backgammon_engine import DEFAULT_MAX_CUBE
from backgammon_protocol.rest import (
    MAX_MATCH_LENGTH,
    CreateMatchRequest,
    ErrorResponse,
    HealthResponse,
    MatchToPoints,
    MoneySession,
)

AGAINST_RANDOM: Final[dict[str, object]] = {
    "opponent": "random",
    "format": {"type": "match", "length": 5},
    "difficulty": None,
}
HOT_SEAT_MONEY: Final[dict[str, object]] = {
    "opponent": "hot_seat",
    "format": {"type": "money", "jacoby": True},
    "difficulty": None,
}
AGAINST_CLAUDE_HARD: Final[dict[str, object]] = {
    "opponent": "bot-claude-opus-5-5",
    "format": {"type": "match", "length": 3},
    "difficulty": "hard",
}
"""A match against a bot with levels, at the hardest (spec BG-65)."""


@pytest.mark.parametrize(
    ("body", "format_type"),
    [
        (AGAINST_RANDOM, MatchToPoints),
        (HOT_SEAT_MONEY, MoneySession),
        (AGAINST_CLAUDE_HARD, MatchToPoints),
    ],
    ids=["a-match-against-random", "a-hot-seat-money-session", "claude-at-hard"],
)
def test_a_request_to_start_a_match_reads_and_writes_the_same_json(
    body: dict[str, object], format_type: type[MatchToPoints | MoneySession]
) -> None:
    request = CreateMatchRequest.model_validate_json(json.dumps(body))

    assert isinstance(request.format, format_type)
    assert json.loads(request.model_dump_json()) == body


@pytest.mark.parametrize(
    "opponent", ["random", "hot_seat", "bot-td-1ply", "bot-heuristic-1ply", "b" * 64]
)
def test_the_opponent_is_hot_seat_random_or_the_id_of_a_catalogue_bot(
    opponent: str,
) -> None:
    body = changed(AGAINST_RANDOM, "opponent", opponent)

    request = CreateMatchRequest.model_validate_json(json.dumps(body))

    assert request.opponent == opponent


@pytest.mark.parametrize("difficulty", ["brutal", "HARD", 2])
def test_a_difficulty_is_easy_medium_or_hard(difficulty: object) -> None:
    body = changed(AGAINST_CLAUDE_HARD, "difficulty", difficulty)

    with pytest.raises(ValidationError):
        CreateMatchRequest.model_validate_json(json.dumps(body))


def test_the_difficulty_is_sent_even_when_it_is_null() -> None:
    with pytest.raises(ValidationError):
        CreateMatchRequest.model_validate_json(
            json.dumps(without(AGAINST_RANDOM, "difficulty"))
        )


def test_a_request_body_also_validates_as_fastapi_reads_it() -> None:
    decoded = json.loads(json.dumps(AGAINST_RANDOM))

    assert CreateMatchRequest.model_validate(decoded) == (
        CreateMatchRequest.model_validate_json(json.dumps(AGAINST_RANDOM))
    )


def test_a_match_is_at_most_as_long_as_the_default_maximum_cube() -> None:
    assert MAX_MATCH_LENGTH == DEFAULT_MAX_CUBE


@pytest.mark.parametrize(
    "body",
    [
        changed(AGAINST_RANDOM, "format.length", 0),
        changed(AGAINST_RANDOM, "format.length", MAX_MATCH_LENGTH + 1),
        changed(AGAINST_RANDOM, "format.jacoby", True),
        changed(AGAINST_RANDOM, "format.type", "tournament"),
        changed(AGAINST_RANDOM, "opponent", "not a bot!"),
        changed(AGAINST_RANDOM, "opponent", ""),
        changed(AGAINST_RANDOM, "opponent", "b" * 65),
        changed(HOT_SEAT_MONEY, "format.length", 5),
        {"opponent": "random", "format": {"length": 5}},
        {"opponent": "random", "format": {"type": "money"}},
        without(AGAINST_RANDOM, "opponent"),
    ],
    ids=[
        "length-zero",
        "length-65",
        "jacoby-in-a-match",
        "unknown-format",
        "opponent-with-bad-characters",
        "empty-opponent",
        "opponent-too-long",
        "length-in-money",
        "format-without-type",
        "money-without-jacoby",
        "no-opponent",
    ],
)
def test_an_invalid_request_to_start_a_match_is_refused(
    body: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        CreateMatchRequest.model_validate_json(json.dumps(body))


def test_the_health_check_reports_ok_only() -> None:
    health = HealthResponse.model_validate_json('{"status": "ok"}')

    assert health.model_dump_json() == '{"status":"ok"}'
    with pytest.raises(ValidationError):
        HealthResponse.model_validate_json('{"status": "down"}')


def test_an_error_response_carries_a_code_and_a_message() -> None:
    body = {"code": "NOT_FOUND", "message": "no match has the id m-1"}
    response = ErrorResponse.model_validate_json(json.dumps(body))

    assert json.loads(response.model_dump_json()) == body


@pytest.mark.parametrize(
    "body",
    [
        {"code": "TEAPOT", "message": "I am a teapot"},
        {"code": "NOT_FOUND", "message": ""},
        {"code": "NOT_FOUND"},
    ],
    ids=["unknown-code", "empty-message", "no-message"],
)
def test_an_invalid_error_response_is_refused(body: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ErrorResponse.model_validate_json(json.dumps(body))
