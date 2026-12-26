"""The application's values as table rows and back (spec BG-35, U010; BG-44, U006).

Rows are built here as PostgreSQL would hand them back: JSON columns through
``json.dumps`` and ``json.loads``, times in whatever zone the session uses.
"""

import json
from dataclasses import replace
from datetime import timedelta, timezone

import pytest
from server_builders import ALICE, BOB, NOW, RANDOM, SPECTATOR, a_user
from server_stores import every_event, states_of_every_phase

from backgammon_engine import Event, MatchState, Phase, Side
from backgammon_server.application.bot_tokens import BotToken
from backgammon_server.application.catalogue import Difficulty
from backgammon_server.application.commentary import Commentary
from backgammon_server.application.history import HistoryEntry
from backgammon_server.application.identity import Session, User
from backgammon_server.application.ids import (
    BotTokenId,
    CmdId,
    MatchId,
    TokenHash,
    UserId,
)
from backgammon_server.application.matches import MatchRecord, RecordedEvent, Seats
from backgammon_server.infrastructure.postgres.codec import (
    SNAPSHOT_SCHEMA_VERSION,
    encode_event,
    encode_state,
    gnubg_ids,
)
from backgammon_server.infrastructure.postgres.readers import CodecError
from backgammon_server.infrastructure.postgres.rows import (
    command_row,
    commentary_of,
    commentary_row,
    entry_of,
    event_row,
    history_result,
    history_rows,
    match_row,
    record_of,
    recorded_event_of,
    session_of,
    session_row,
    snapshot_of,
    token_of,
    token_row,
    user_of,
    user_row,
)

MATCH = MatchId("m-1")
EAST = timezone(timedelta(hours=9))
STATES = states_of_every_phase()
JSON_COLUMNS = frozenset({"snapshot", "payload"})


def stored(row: dict[str, object]) -> dict[str, object]:
    """Return ``row`` as the database gives it back: JSON columns loaded from text."""
    return {
        key: json.loads(json.dumps(value)) if key in JSON_COLUMNS else value
        for key, value in row.items()
    }


def a_record(state: MatchState, version: int = 3) -> MatchRecord:
    return MatchRecord(
        match_id=MATCH,
        seats=Seats(white=ALICE.id, black=RANDOM.id),
        state=state,
        version=version,
        created_at=NOW,
        updated_at=NOW + timedelta(minutes=5),
    )


# --------------------------------------------------------------------- users


@pytest.mark.parametrize(
    "user",
    [ALICE, BOB, RANDOM, SPECTATOR, a_user("bot-7", owner_id="olga")],
    ids=lambda user: user.id,
)
def test_a_user_reads_back_from_its_row(user: User) -> None:
    assert user_of(user_row(user)) == user


def test_a_users_row_holds_its_kind_and_sorted_roles_as_text() -> None:
    row = user_row(ALICE)

    assert row == {
        "id": "alice",
        "kind": "guest",
        "display_name": "Alice",
        "roles": ["player"],
        "owner_id": None,
        "created_at": NOW,
    }


@pytest.mark.parametrize(
    ("column", "value", "expected"),
    [
        ("kind", "wizard", "a users row.kind: expected one of"),
        ("roles", ["player", "dealer"], "a users row.roles: expected one of"),
        ("roles", "player", "a users row.roles: expected a list"),
        ("created_at", NOW.replace(tzinfo=None), "expected a time with its time zone"),
        ("owner_id", 7, "a users row.owner_id: expected text or null"),
    ],
)
def test_a_users_row_the_application_cannot_read_is_refused(
    column: str, value: object, expected: str
) -> None:
    row = {**user_row(ALICE), column: value}

    with pytest.raises(CodecError, match=expected):
        user_of(row)


def test_times_read_back_in_utc() -> None:
    row = {**user_row(ALICE), "created_at": NOW.astimezone(EAST)}

    user = user_of(row)

    assert user.created_at == NOW
    assert user.created_at.utcoffset() == timedelta(0)


# --------------------------------------------------------------------- sessions


def test_a_session_reads_back_from_its_row() -> None:
    session = Session(
        token_hash=TokenHash("digest-1"),
        user_id=ALICE.id,
        created_at=NOW,
        expires_at=NOW + timedelta(days=30),
    )

    assert session_row(session) == {
        "token_hash": "digest-1",
        "user_id": "alice",
        "created_at": NOW,
        "expires_at": NOW + timedelta(days=30),
    }
    assert session_of(session_row(session)) == session


# --------------------------------------------------------------------- bot tokens


def test_a_bot_token_reads_back_from_its_row() -> None:
    live = BotToken(
        id=BotTokenId("t-1"),
        bot_id=ALICE.id,
        label=None,
        prefix="bgb_abcdefgh",
        token_hash=TokenHash("digest"),
        created_at=NOW,
    )
    used = live.with_use(NOW + timedelta(minutes=2)).with_revocation(
        NOW + timedelta(hours=1)
    )

    assert token_row(used) == {
        "id": "t-1",
        "bot_id": "alice",
        "label": None,
        "prefix": "bgb_abcdefgh",
        "token_hash": "digest",
        "created_at": NOW,
        "last_used_at": NOW + timedelta(minutes=2),
        "revoked_at": NOW + timedelta(hours=1),
    }
    assert token_of(token_row(live)) == live
    assert token_of(token_row(used)) == used
    assert token_of(token_row(replace(live, label="ci"))).label == "ci"


@pytest.mark.parametrize(
    ("column", "value", "expected"),
    [
        ("prefix", None, "bot_tokens row.prefix"),
        ("token_hash", 7, "bot_tokens row.token_hash"),
        ("created_at", "yesterday", "bot_tokens row.created_at"),
        ("last_used_at", "yesterday", "bot_tokens row.last_used_at"),
        ("revoked_at", 3, "bot_tokens row.revoked_at"),
    ],
)
def test_a_token_row_the_application_cannot_read_is_refused(
    column: str, value: object, expected: str
) -> None:
    row = {
        "id": "t-1",
        "bot_id": "alice",
        "label": None,
        "prefix": "bgb_abcdefgh",
        "token_hash": "digest",
        "created_at": NOW,
        "last_used_at": None,
        "revoked_at": None,
        column: value,
    }

    with pytest.raises(CodecError, match=expected):
        token_of(row)


# --------------------------------------------------------------------- matches


@pytest.mark.parametrize("phase", list(STATES))
def test_a_match_reads_back_from_its_row(phase: str) -> None:
    record = a_record(STATES[phase])
    row = stored(match_row(record))

    snapshot = snapshot_of(row)

    assert snapshot == (record.state, record.version)
    assert record_of(row, record.state, record.version) == record


def test_a_matches_row_holds_the_snapshot_its_version_and_the_gnubg_ids() -> None:
    record = a_record(STATES["AWAITING_PLAY"])
    ids = gnubg_ids(record.state)

    row = match_row(record)

    assert row == {
        "id": "m-1",
        "white_user_id": "alice",
        "black_user_id": "bot-random",
        "version": 3,
        "snapshot": encode_state(record.state),
        "snapshot_schema_version": SNAPSHOT_SCHEMA_VERSION,
        "gnubg_position_id": ids.position_id,
        "gnubg_match_id": ids.match_id,
        "finished": False,
        "created_at": NOW,
        "updated_at": NOW + timedelta(minutes=5),
        "white_difficulty": None,
        "black_difficulty": None,
        "exhibition_by": None,
    }
    assert ids.position_id is not None


@pytest.mark.parametrize("difficulty", ["easy", "medium", "hard"])
def test_a_seats_difficulty_reads_back_from_its_column(difficulty: Difficulty) -> None:
    seats = Seats(white=ALICE.id, black=UserId("bot-claude-opus-5-5"))
    record = replace(
        a_record(STATES["TURN_START"]),
        seats=replace(seats, black_difficulty=difficulty),
    )
    row = stored(match_row(record))

    assert (row["white_difficulty"], row["black_difficulty"]) == (None, difficulty)
    assert record_of(row, record.state, record.version) == record


def test_an_exhibitions_starter_reads_back_from_its_column() -> None:
    record = replace(a_record(STATES["TURN_START"]), exhibition_by=ALICE.id)
    row = stored(match_row(record))

    assert row["exhibition_by"] == ALICE.id
    assert record_of(row, record.state, record.version) == record


def test_a_difficulty_that_is_none_of_the_three_cannot_be_read() -> None:
    row = {**stored(match_row(a_record(STATES["TURN_START"]))), "white_difficulty": "x"}

    with pytest.raises(CodecError, match="white_difficulty"):
        record_of(row, STATES["TURN_START"], 3)


@pytest.mark.parametrize("phase", list(STATES))
def test_a_matches_row_is_finished_once_the_match_is_over(phase: str) -> None:
    state = STATES[phase]

    row = match_row(a_record(state))

    assert row["finished"] is (state.phase is Phase.MATCH_OVER)


@pytest.mark.parametrize(
    "change",
    [
        {"snapshot_schema_version": SNAPSHOT_SCHEMA_VERSION + 1},
        {"snapshot_schema_version": 0},
        {"snapshot": {"phase": "lunch"}},
        {"snapshot": [1, 2]},
    ],
    ids=["newer version", "older version", "malformed", "not an object"],
)
def test_a_snapshot_that_cannot_be_read_gives_none(change: dict[str, object]) -> None:
    row = {**stored(match_row(a_record(STATES["TURN_START"]))), **change}

    assert snapshot_of(row) is None


def test_a_record_takes_the_state_and_version_it_is_given() -> None:
    row = stored(match_row(a_record(STATES["TURN_START"], version=3)))

    record = record_of(row, STATES["MATCH_OVER"], 12)

    assert (record.state, record.version) == (STATES["MATCH_OVER"], 12)


# --------------------------------------------------------------------- events


@pytest.mark.parametrize("cmd_id", [None, CmdId("c-1")])
@pytest.mark.parametrize("event", every_event(), ids=lambda event: type(event).__name__)
def test_a_recorded_event_reads_back_from_its_row(
    event: Event, cmd_id: CmdId | None
) -> None:
    recorded = RecordedEvent(seq=7, event=event, cmd_id=cmd_id, recorded_at=NOW)

    row = stored(event_row(MATCH, recorded))

    assert recorded_event_of(row) == recorded


def test_an_events_row_holds_its_type_version_and_payload() -> None:
    recorded = RecordedEvent(
        seq=2, event=every_event()[5], cmd_id=CmdId("c-9"), recorded_at=NOW
    )
    encoded = encode_event(recorded.event)

    assert event_row(MATCH, recorded) == {
        "match_id": "m-1",
        "seq": 2,
        "event_type": encoded.event_type,
        "schema_version": encoded.schema_version,
        "payload": encoded.payload,
        "cmd_id": "c-9",
        "recorded_at": NOW,
    }


def test_a_commands_row_spans_its_first_and_last_event() -> None:
    events = tuple(
        RecordedEvent(seq=seq, event=event, cmd_id=CmdId("c-2"), recorded_at=NOW)
        for seq, event in zip((4, 5, 6), every_event()[4:7], strict=True)
    )

    assert command_row(MATCH, CmdId("c-2"), events) == {
        "match_id": "m-1",
        "cmd_id": "c-2",
        "first_seq": 4,
        "last_seq": 6,
    }


# --------------------------------------------------------------------- commentary


def said(kind: str = "comment", text: str = "Making my five-point.") -> Commentary:
    return Commentary(
        seq=4,
        author=UserId("bot-claude-opus-5-5"),
        side=Side.BLACK,
        kind=kind,  # type: ignore[arg-type]
        text=text,
    )


@pytest.mark.parametrize("kind", ["comment", "analysis", "notice"])
def test_a_line_of_commentary_reads_back_from_its_row(kind: str) -> None:
    line = said(kind)

    assert commentary_of(commentary_row(MATCH, line)) == line


def test_a_commentary_row_holds_the_key_the_side_the_kind_and_the_line() -> None:
    assert commentary_row(MATCH, said("notice", "Claude is resting.")) == {
        "match_id": "m-1",
        "seq": 4,
        "author": "bot-claude-opus-5-5",
        "kind": "notice",
        "side": "black",
        "text": "Claude is resting.",
    }


@pytest.mark.parametrize(
    ("column", "value", "message"),
    [
        ("kind", "shout", "expected one of 'comment', 'analysis', 'notice'"),
        ("side", "green", "expected one of 'white', 'black'"),
        ("text", "two\nlines", "plain line"),
        ("text", "", "plain line"),
        ("seq", 0, "from 1"),
        ("author", None, "author"),
    ],
)
def test_a_commentary_row_that_cannot_be_read_is_a_codec_error(
    column: str, value: object, message: str
) -> None:
    row = commentary_row(MATCH, said())
    row[column] = value

    with pytest.raises(CodecError, match=message):
        commentary_of(row)


def test_a_commentary_row_that_lacks_a_column_is_a_codec_error() -> None:
    row = commentary_row(MATCH, said())
    del row["side"]

    with pytest.raises(CodecError, match="side"):
        commentary_of(row)


# --------------------------------------------------------------------- history


def test_a_match_has_one_history_row_for_each_user_holding_a_seat() -> None:
    record = a_record(STATES["five-point match"])

    rows = history_rows(record)

    assert [row["user_id"] for row in rows] == ["alice", "bot-random"]
    assert {row["match_id"] for row in rows} == {"m-1"}
    assert rows[0] == {
        "match_id": "m-1",
        "user_id": "alice",
        "white_user_id": "alice",
        "black_user_id": "bot-random",
        "length": 5,
        "jacoby": False,
        "white_score": 0,
        "black_score": 0,
        "winner": None,
        "started_at": NOW,
        "updated_at": NOW + timedelta(minutes=5),
    }


def test_a_hot_seat_match_has_a_single_history_row() -> None:
    record = MatchRecord(
        match_id=MATCH,
        seats=Seats(white=ALICE.id, black=ALICE.id),
        state=STATES["money game with Jacoby"],
        version=3,
        created_at=NOW,
        updated_at=NOW,
    )

    (row,) = history_rows(record)

    assert (row["user_id"], row["length"], row["jacoby"]) == ("alice", None, True)


def test_a_finished_matchs_history_row_holds_the_score_and_the_winner() -> None:
    record = a_record(STATES["MATCH_OVER"])
    winner = record.state.winner
    assert winner is not None

    (row, _) = history_rows(record)

    assert row["winner"] == winner.value
    assert (row["white_score"], row["black_score"]) == (
        record.state.score.white,
        record.state.score.black,
    )


def test_a_history_result_holds_what_changes_with_the_match() -> None:
    record = a_record(STATES["MATCH_OVER"])

    assert history_result(record) == {
        "white_score": record.state.score.white,
        "black_score": record.state.score.black,
        "winner": None if record.state.winner is None else record.state.winner.value,
        "updated_at": NOW + timedelta(minutes=5),
    }


@pytest.mark.parametrize("phase", list(STATES))
def test_a_history_entry_reads_back_from_its_row(phase: str) -> None:
    record = a_record(STATES[phase])

    for row in history_rows(record):
        assert entry_of(row) == HistoryEntry.of(record)


def test_an_entry_reads_a_time_in_utc_whatever_the_zone_it_was_stored_in() -> None:
    (row, _) = history_rows(a_record(STATES["TURN_START"]))
    row = {**row, "started_at": NOW.astimezone(EAST)}

    assert entry_of(row).started_at == NOW


@pytest.mark.parametrize(
    "change",
    [
        {"winner": "both"},
        {"white_score": "3"},
        {"jacoby": 1},
        {"length": "5"},
        {"started_at": "2026-12-24"},
        {"match_id": None},
    ],
    ids=["winner", "score", "flag", "length", "time", "id"],
)
def test_a_history_row_the_application_cannot_read_is_refused(
    change: dict[str, object],
) -> None:
    (row, _) = history_rows(a_record(STATES["TURN_START"]))

    with pytest.raises(CodecError):
        entry_of({**row, **change})
