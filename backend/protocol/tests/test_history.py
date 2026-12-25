"""The history and replay bodies, and the replay frame's mapper (spec BG-44, M002-M005).

The bodies are written by hand, as a client receives them, and each must read into the
models and write back to the same JSON. The frame's expected JSON is the live ``event``
frame of ``protocol_frames`` without its ``type``: the mapper is never its own oracle.
"""

import json
from typing import Final

import pytest
from match_builders import WHITE, create, run
from protocol_frames import AWAITING_WHITES_OPENING, SEATS, SERVER_FRAMES, changed
from pydantic import ValidationError

from backgammon_engine import Dice, OpeningRolled, StartGame
from backgammon_protocol.history import (
    MAX_CURSOR_LENGTH,
    MAX_HISTORY_PAGE,
    MAX_REPLAY_PAGE,
    MatchHistory,
    MatchReplay,
    MatchSummary,
    ReplayFrame,
)
from backgammon_protocol.mappers import replay_frame

SCORE: Final[dict[str, object]] = {"white": 3, "black": 1}

FRAME: Final[dict[str, object]] = {
    **{key: value for key, value in SERVER_FRAMES["event"].items() if key != "type"},
    "analysis": None,
}
"""The live ``event`` frame without its ``type``, and with the ``analysis`` that the
server always writes (``null`` here, BG-64): a replay frame."""

WON: Final[dict[str, object]] = {
    "match_id": "m-1",
    "seats": SEATS,
    "opponent": SEATS["black"],
    "format": {"type": "match", "length": 3},
    "score": {"white": 3, "black": 1},
    "status": "finished",
    "winner": "white",
    "result": "won",
    "started_at": "2026-12-24T12:00:00Z",
    "finished_at": "2026-12-24T12:30:00Z",
}
"""A finished match of the guest on White against the Random bot."""

HOT_SEAT_IN_PROGRESS: Final[dict[str, object]] = {
    "match_id": "m-2",
    "seats": {"white": SEATS["white"], "black": SEATS["white"]},
    "opponent": None,
    "format": {"type": "money", "jacoby": True},
    "score": {"white": 0, "black": 0},
    "status": "in_progress",
    "winner": None,
    "result": None,
    "started_at": "2026-12-24T13:00:00Z",
    "finished_at": None,
}
"""A money session in hot-seat, still being played."""

HISTORY: Final[dict[str, object]] = {
    "matches": [HOT_SEAT_IN_PROGRESS, WON],
    "next_cursor": "MjAyNi0xMi0yNFQxMjowMDowMCswMDowMHxtLTE",
}

REPLAY: Final[dict[str, object]] = {
    "match_id": "m-1",
    "seats": SEATS,
    "settings": AWAITING_WHITES_OPENING["settings"],
    "status": "in_progress",
    "version": 9,
    "frames": [FRAME],
    "next_after": 4,
}


@pytest.mark.parametrize(
    ("model", "body"),
    [
        (MatchSummary, WON),
        (MatchSummary, HOT_SEAT_IN_PROGRESS),
        (MatchHistory, HISTORY),
        (MatchHistory, {"matches": [], "next_cursor": None}),
        (ReplayFrame, FRAME),
        (MatchReplay, REPLAY),
        (MatchReplay, {**REPLAY, "frames": [], "next_after": None}),
    ],
    ids=[
        "a-won-match",
        "a-hot-seat-money-session",
        "a-page",
        "the-last-page-is-empty",
        "a-frame",
        "a-replay-page",
        "a-replay-past-the-end",
    ],
)
def test_a_body_reads_and_writes_the_same_json(
    model: type[MatchSummary | MatchHistory | ReplayFrame | MatchReplay],
    body: dict[str, object],
) -> None:
    parsed = model.model_validate_json(json.dumps(body))

    assert json.loads(parsed.model_dump_json()) == body


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("status", "abandoned"),
        ("result", "drew"),
        ("winner", "both"),
        ("started_at", "2026-12-24T12:00:00"),
        ("started_at", "yesterday"),
        ("finished_at", "2026-12-24"),
        ("format.length", 0),
        ("score.white", -1),
        ("match_id", "m 1"),
        ("extra", True),
    ],
)
def test_a_summary_refuses_values_out_of_range(path: str, value: object) -> None:
    with pytest.raises(ValidationError):
        MatchSummary.model_validate_json(json.dumps(changed(WON, path, value)))


@pytest.mark.parametrize(
    "body",
    [
        {**HISTORY, "next_cursor": ""},
        {**HISTORY, "next_cursor": "x" * (MAX_CURSOR_LENGTH + 1)},
        {**HISTORY, "matches": [WON] * (MAX_HISTORY_PAGE + 1)},
        {"matches": []},
    ],
    ids=["empty-cursor", "long-cursor", "too-many-matches", "no-cursor-key"],
)
def test_a_history_page_is_bounded_and_always_says_its_cursor(
    body: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        MatchHistory.model_validate_json(json.dumps(body))


@pytest.mark.parametrize(
    "body",
    [
        {**REPLAY, "frames": [FRAME] * (MAX_REPLAY_PAGE + 1)},
        {**REPLAY, "version": 0},
        {**REPLAY, "next_after": 0},
        {**REPLAY, "status": "paused"},
        {**REPLAY, "frames": [{**FRAME, "type": "event"}]},
        {**REPLAY, "frames": [{**FRAME, "seq": 0}]},
    ],
    ids=[
        "too-many-frames",
        "version-zero",
        "next-after-zero",
        "unknown-status",
        "frame-with-a-type",
        "frame-seq-zero",
    ],
)
def test_a_replay_is_bounded_and_its_frames_are_strict(
    body: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        MatchReplay.model_validate_json(json.dumps(body))


def test_the_page_limits_are_the_ones_the_application_and_the_routes_enforce() -> None:
    assert (MAX_HISTORY_PAGE, MAX_REPLAY_PAGE) == (100, 500)


def test_a_frame_is_the_live_event_without_its_type() -> None:
    after = run(create(), StartGame(opening=Dice(6, 1)))
    expected = ReplayFrame.model_validate_json(json.dumps(FRAME))

    assert replay_frame(4, OpeningRolled(dice=Dice(6, 1), opener=WHITE), after) == (
        expected
    )
