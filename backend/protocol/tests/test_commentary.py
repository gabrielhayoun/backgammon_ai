"""What a bot says, on the wire: the line, its bounds and where it goes (BG-66)."""

import json
from typing import Final

import pytest
from match_builders import WHITE, create, run
from protocol_frames import SERVER_FRAMES
from pydantic import ValidationError

from backgammon_engine import Dice, OpeningRolled, StartGame
from backgammon_protocol import (
    MAX_COMMENTARY_LENGTH,
    MAX_EVENT_COMMENTARY,
    MAX_SNAPSHOT_COMMENTARY,
    CommentaryView,
    EventMessage,
    InvalidMessageError,
    ReplayFrame,
    SnapshotMessage,
    event_message,
    parse_server_message,
    parse_watcher_message,
    replay_frame,
)

LINE: Final[dict[str, object]] = {
    "seq": 4,
    "author": "bot-claude-opus-5-5",
    "side": "black",
    "kind": "comment",
    "text": "Making my five-point.",
}
EVENT: Final[dict[str, object]] = SERVER_FRAMES["event"]
SNAPSHOT: Final[dict[str, object]] = SERVER_FRAMES["snapshot"]
FRAME: Final[dict[str, object]] = {
    **{key: value for key, value in EVENT.items() if key != "type"},
    "analysis": None,
}


def line(**changes: object) -> dict[str, object]:
    return {**LINE, **changes}


def event_with(*lines: dict[str, object], seq: int = 4) -> str:
    return json.dumps({**EVENT, "seq": seq, "commentary": list(lines)})


# --------------------------------------------------------------------- the line


def test_a_line_reads_and_writes_the_same_json() -> None:
    parsed = CommentaryView.model_validate_json(json.dumps(LINE))

    assert (parsed.seq, parsed.author, parsed.side, parsed.kind) == (
        4,
        "bot-claude-opus-5-5",
        "black",
        "comment",
    )
    assert json.loads(parsed.model_dump_json()) == LINE


@pytest.mark.parametrize("kind", ["comment", "analysis", "notice"])
def test_every_kind_of_line_is_read(kind: str) -> None:
    assert CommentaryView.model_validate_json(json.dumps(line(kind=kind))).kind == kind


@pytest.mark.parametrize(
    "text",
    [
        "a",
        "a" * MAX_COMMENTARY_LENGTH,
        "<b>bold</b> & <script>alert(1)</script>",
        "[link](javascript:alert(1)) `code` # heading",
        "Café — dés ♟ 你好",
        "TD 2-ply: wins 61%, gammon 18%",
    ],
)
def test_plain_text_is_kept_exactly_as_it_is_never_read_as_markup(text: str) -> None:
    parsed = CommentaryView.model_validate_json(json.dumps(line(text=text)))

    assert parsed.text == text
    assert json.loads(parsed.model_dump_json())["text"] == text


@pytest.mark.parametrize(
    "text",
    [
        "",
        "a" * (MAX_COMMENTARY_LENGTH + 1),
        "two\nlines",
        "carriage\rreturn",
        "tab\tstop",
        "nul\x00byte",
        "bell\x07",
        "delete\x7f",
        "next line\u0085",
        "line\u2028separator",
        "paragraph\u2029separator",
        "zero\u200bwidth",
        "joiner\u200dhere",
        "bidi\u202eoverride",
        "isolate\u2066here",
        "mark\ufeff",
    ],
    ids=lambda text: repr(text)[:24],
)
def test_a_line_that_is_empty_too_long_or_holds_a_control_character_is_refused(
    text: str,
) -> None:
    with pytest.raises(ValidationError):
        CommentaryView.model_validate_json(json.dumps(line(text=text)))


@pytest.mark.parametrize(
    "change",
    [
        {"kind": "shout"},
        {"side": "green"},
        {"seq": 0},
        {"seq": -1},
        {"author": ""},
        {"author": "bot with spaces"},
        {"extra": True},
    ],
    ids=["kind", "side", "seq-0", "seq-negative", "author", "author-text", "extra"],
)
def test_a_line_with_an_unknown_kind_side_place_or_key_is_refused(
    change: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        CommentaryView.model_validate_json(json.dumps(line(**change)))


@pytest.mark.parametrize("key", ["seq", "author", "side", "kind", "text"])
def test_every_key_of_a_line_is_required(key: str) -> None:
    body = {name: value for name, value in LINE.items() if name != key}

    with pytest.raises(ValidationError):
        CommentaryView.model_validate_json(json.dumps(body))


# ------------------------------------------------------------------ the event message


def test_an_event_carries_the_lines_said_with_it() -> None:
    parsed = parse_server_message(event_with(LINE))

    assert isinstance(parsed, EventMessage)
    assert [item.text for item in parsed.commentary] == ["Making my five-point."]
    assert json.loads(parsed.model_dump_json())["commentary"] == [LINE]


def test_an_event_says_nothing_by_an_empty_list_the_key_is_always_written() -> None:
    parsed = parse_server_message(json.dumps(EVENT))

    assert isinstance(parsed, EventMessage)
    assert parsed.commentary == ()
    assert json.loads(parsed.model_dump_json())["commentary"] == []
    without = {key: value for key, value in EVENT.items() if key != "commentary"}
    with pytest.raises(ValidationError):
        EventMessage.model_validate_json(json.dumps(without))


def test_an_event_may_carry_one_line_of_each_kind() -> None:
    lines = [line(kind=kind) for kind in ("comment", "analysis", "notice")]

    parsed = parse_server_message(event_with(*lines))

    assert isinstance(parsed, EventMessage)
    assert len(parsed.commentary) == MAX_EVENT_COMMENTARY


def test_an_event_does_not_carry_more_lines_than_a_seat_can_say() -> None:
    lines = [line(kind="comment")] * (MAX_EVENT_COMMENTARY + 1)

    with pytest.raises(InvalidMessageError):
        parse_server_message(event_with(*lines))


def test_an_event_refuses_a_line_that_belongs_to_another_event() -> None:
    with pytest.raises(InvalidMessageError, match="names event 3"):
        parse_server_message(event_with(line(seq=3)))


def test_a_watcher_reads_the_commentary_of_the_events_it_is_sent() -> None:
    parsed = parse_watcher_message(event_with(LINE))

    assert isinstance(parsed, EventMessage)
    assert parsed.commentary[0].author == "bot-claude-opus-5-5"


# --------------------------------------------------------------------- the snapshot


def snapshot_with(*lines: dict[str, object]) -> str:
    return json.dumps({**SNAPSHOT, "commentary": list(lines)})


def test_a_snapshot_carries_the_most_recent_lines_oldest_first() -> None:
    older, newer = line(seq=2, text="Opening."), line(seq=4)

    parsed = parse_server_message(snapshot_with(older, newer))

    assert isinstance(parsed, SnapshotMessage)
    assert [item.seq for item in parsed.commentary] == [2, 4]


def test_a_snapshot_says_nothing_by_an_empty_list_the_key_is_always_written() -> None:
    parsed = parse_server_message(json.dumps(SNAPSHOT))

    assert isinstance(parsed, SnapshotMessage)
    assert parsed.commentary == ()
    without = {key: value for key, value in SNAPSHOT.items() if key != "commentary"}
    with pytest.raises(ValidationError):
        SnapshotMessage.model_validate_json(json.dumps(without))


def test_a_snapshot_carries_at_most_the_last_twenty_lines() -> None:
    lines = [line(seq=1 + index % 4) for index in range(MAX_SNAPSHOT_COMMENTARY)]
    lines.sort(key=lambda item: item["seq"])  # type: ignore[arg-type, return-value]

    parse_server_message(snapshot_with(*lines))
    with pytest.raises(InvalidMessageError):
        parse_server_message(snapshot_with(*lines, line(seq=4)))


def test_a_snapshot_refuses_a_line_from_after_the_match_it_shows() -> None:
    with pytest.raises(InvalidMessageError, match="comes after the match's event 4"):
        parse_server_message(snapshot_with(line(seq=5)))


def test_a_snapshot_refuses_lines_out_of_the_order_of_the_log() -> None:
    with pytest.raises(InvalidMessageError, match="in the order of the log"):
        parse_server_message(snapshot_with(line(seq=4), line(seq=2)))


# --------------------------------------------------------------------- the replay frame


def test_a_replay_frame_carries_what_was_said_with_its_event() -> None:
    body = {**FRAME, "commentary": [LINE]}

    parsed = ReplayFrame.model_validate_json(json.dumps(body))

    assert parsed.commentary[0].text == "Making my five-point."
    assert json.loads(parsed.model_dump_json()) == body


def test_a_replay_frame_refuses_a_line_of_another_event() -> None:
    with pytest.raises(ValidationError, match="names event 3"):
        ReplayFrame.model_validate_json(
            json.dumps({**FRAME, "commentary": [line(seq=3)]})
        )


def test_a_replay_frame_always_writes_its_commentary() -> None:
    without = {key: value for key, value in FRAME.items() if key != "commentary"}

    with pytest.raises(ValidationError):
        ReplayFrame.model_validate_json(json.dumps(without))


# --------------------------------------------------------------------- the mappers


def test_the_mappers_carry_the_commentary_they_are_given() -> None:
    after = run(create(), StartGame(opening=Dice(6, 1)))
    opened = OpeningRolled(dice=Dice(6, 1), opener=WHITE)
    said = (CommentaryView.model_validate_json(json.dumps(line())),)

    message = event_message(4, opened, after, said)
    frame = replay_frame(4, opened, after, None, said)

    assert message.commentary == frame.commentary == said


def test_the_mappers_say_nothing_by_default() -> None:
    after = run(create(), StartGame(opening=Dice(6, 1)))
    opened = OpeningRolled(dice=Dice(6, 1), opener=WHITE)

    assert event_message(4, opened, after).commentary == ()
    assert replay_frame(4, opened, after).commentary == ()
