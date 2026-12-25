"""The Bot API's match reads: a bot's list and one match in detail (spec BG-60, U001).

Every body is written by hand, as a client receives it, so the models are checked
against the wire rather than against themselves.
"""

import json
from typing import Final

import pytest
from protocol_frames import (
    AWAITING_WHITES_OPENING,
    BOT_SERVER_FRAMES,
    SEATS,
    changed,
    without,
)
from pydantic import ValidationError

from backgammon_protocol.bot_matches import (
    BotMatchDetail,
    BotMatches,
    BotMatchSummary,
)
from backgammon_protocol.history import MAX_CURSOR_LENGTH, MAX_HISTORY_PAGE

PLAYED: Final[dict[str, object]] = {
    "match_id": "m-0190a29b",
    "side": "white",
    "opponent": SEATS["black"],
    "format": {"type": "match", "length": 3},
    "score": {"white": 1, "black": 0},
    "status": "in_progress",
    "owes_decision": True,
    "winner": None,
    "result": None,
    "started_at": "2026-12-25T12:00:00Z",
    "finished_at": None,
}
"""A match in progress, where the bot on White owes a decision."""

WON: Final[dict[str, object]] = {
    "match_id": "m-1",
    "side": "black",
    "opponent": SEATS["white"],
    "format": {"type": "money", "jacoby": False},
    "score": {"white": 0, "black": 1},
    "status": "finished",
    "owes_decision": False,
    "winner": "black",
    "result": "won",
    "started_at": "2026-12-25T10:00:00Z",
    "finished_at": "2026-12-25T10:30:00Z",
}
"""A finished match that the bot on Black won."""

DETAIL: Final[dict[str, object]] = {
    **PLAYED,
    "seq": 4,
    "state": AWAITING_WHITES_OPENING,
    "decision": BOT_SERVER_FRAMES["decision"],
}
"""The match in progress in detail: the decision it owes comes with it."""

FINISHED_DETAIL: Final[dict[str, object]] = {
    **WON,
    "seq": 40,
    "state": {**AWAITING_WHITES_OPENING, "phase": "match_over", "winner": "black"},
    "decision": None,
}


@pytest.mark.parametrize(
    ("model", "body"),
    [
        (BotMatchSummary, PLAYED),
        (BotMatchSummary, WON),
        (BotMatches, {"matches": [PLAYED, WON], "next_cursor": "MjAyNi0xMi0yNQ"}),
        (BotMatches, {"matches": [], "next_cursor": None}),
        (BotMatchDetail, DETAIL),
        (BotMatchDetail, FINISHED_DETAIL),
    ],
    ids=[
        "a-match-in-progress",
        "a-won-match",
        "a-page",
        "an-empty-page",
        "a-detail-with-a-decision",
        "a-finished-detail",
    ],
)
def test_a_body_reads_and_writes_the_same_json(
    model: type[BotMatchSummary | BotMatches | BotMatchDetail],
    body: dict[str, object],
) -> None:
    parsed = model.model_validate_json(json.dumps(body))

    assert json.loads(parsed.model_dump_json()) == body


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("side", "both"),
        ("status", "abandoned"),
        ("result", "drew"),
        ("owes_decision", "yes"),
        ("opponent", None),
        ("started_at", "2026-12-25T12:00:00"),
        ("score.white", -1),
        ("match_id", "m 1"),
        ("extra", True),
    ],
)
def test_a_summary_refuses_values_out_of_range(path: str, value: object) -> None:
    with pytest.raises(ValidationError):
        BotMatchSummary.model_validate_json(json.dumps(changed(PLAYED, path, value)))


@pytest.mark.parametrize(
    "body",
    [
        {**PLAYED, "status": "finished"},
        {**PLAYED, "winner": "white"},
        {**PLAYED, "result": "won"},
        {**WON, "winner": None},
        {**WON, "result": None},
        {**WON, "finished_at": None},
        {**WON, "owes_decision": True},
        {**PLAYED, "finished_at": "2026-12-25T12:30:00Z"},
    ],
    ids=[
        "finished-without-a-winner",
        "a-winner-while-played",
        "a-result-while-played",
        "finished-without-a-winner-again",
        "finished-without-a-result",
        "finished-without-an-end",
        "a-finished-match-owing-a-decision",
        "an-end-while-played",
    ],
)
def test_a_summary_must_agree_with_itself(body: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        BotMatchSummary.model_validate_json(json.dumps(body))


@pytest.mark.parametrize(
    "body",
    [
        {"matches": [], "next_cursor": ""},
        {"matches": [], "next_cursor": "x" * (MAX_CURSOR_LENGTH + 1)},
        {"matches": [PLAYED] * (MAX_HISTORY_PAGE + 1), "next_cursor": None},
        {"matches": []},
    ],
    ids=["empty-cursor", "long-cursor", "too-many-matches", "no-cursor-key"],
)
def test_a_page_is_bounded_and_always_says_its_cursor(body: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        BotMatches.model_validate_json(json.dumps(body))


@pytest.mark.parametrize(
    "body",
    [
        without(DETAIL, "decision"),
        without(DETAIL, "state"),
        changed(DETAIL, "seq", 0),
        changed(DETAIL, "decision.match_id", "m-other"),
        changed(DETAIL, "decision.side", "black"),
        {**DETAIL, "decision": None},
        {**FINISHED_DETAIL, "decision": BOT_SERVER_FRAMES["decision"]},
        {**FINISHED_DETAIL, "owes_decision": True},
    ],
    ids=[
        "no-decision-key",
        "no-state",
        "seq-zero",
        "a-decision-of-another-match",
        "a-decision-for-the-other-side",
        "owing-without-a-decision",
        "a-finished-match-with-a-decision",
        "a-finished-match-owing",
    ],
)
def test_a_detail_must_agree_with_its_decision(body: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        BotMatchDetail.model_validate_json(json.dumps(body))


def test_a_detail_that_owes_nothing_carries_no_decision() -> None:
    body = {**DETAIL, "owes_decision": False, "decision": None}

    detail = BotMatchDetail.model_validate_json(json.dumps(body))

    assert detail.decision is None
    assert detail.owes_decision is False
