"""The application's values as rows of the tables, and back (ADR-009).

Each ``*_row`` function gives the columns a value is written with, and each ``*_of``
function rebuilds the value from a row as the database hands it back, reading every
column through :mod:`~backgammon_server.infrastructure.postgres.readers`. Events and
snapshots go through the storage codec; a snapshot that cannot be read gives ``None``
(:func:`snapshot_of`), and the repository then rebuilds it from the log.
"""

from collections.abc import Mapping, Sequence

from backgammon_ai.decisions import CommentKind
from backgammon_engine import MatchState, Phase, Score, Side
from backgammon_server.application.bot_tokens import BotToken
from backgammon_server.application.catalogue import DIFFICULTIES, Difficulty
from backgammon_server.application.commentary import COMMENTARY_KINDS, Commentary
from backgammon_server.application.history import HistoryEntry
from backgammon_server.application.identity import Role, Session, User, UserKind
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
    decode_event,
    decode_state,
    encode_event,
    encode_state,
    gnubg_ids,
)
from backgammon_server.infrastructure.postgres.readers import (
    CodecError,
    as_bool,
    as_int,
    as_member,
    as_moment,
    as_optional_text,
    as_sequence,
    as_text,
    field,
)

__all__ = [
    "Row",
    "command_row",
    "commentary_of",
    "commentary_row",
    "entry_of",
    "event_row",
    "history_result",
    "history_rows",
    "match_row",
    "record_of",
    "recorded_event_of",
    "session_of",
    "session_row",
    "snapshot_of",
    "token_of",
    "token_row",
    "user_of",
    "user_row",
]

type Row = Mapping[str, object]
"""A row as the database hands it back, by column name."""


def user_row(user: User) -> dict[str, object]:
    """Return the ``users`` row of ``user``; its roles sorted by value.

    :param user: The user.
    """
    return {
        "id": user.id,
        "kind": user.kind.value,
        "display_name": user.display_name,
        "roles": sorted(role.value for role in user.roles),
        "owner_id": user.owner_id,
        "created_at": user.created_at,
    }


def user_of(row: Row) -> User:
    """Return the user a ``users`` row holds.

    :param row: The row.
    :raises CodecError: If a column cannot be read, such as a kind or a role the
        application does not define.
    """
    where = "a users row"
    owner_id = as_optional_text(field(row, "owner_id", where), f"{where}.owner_id")
    roles = as_sequence(field(row, "roles", where), f"{where}.roles")
    return User(
        id=UserId(as_text(field(row, "id", where), f"{where}.id")),
        kind=as_member(UserKind, field(row, "kind", where), f"{where}.kind"),
        display_name=as_text(
            field(row, "display_name", where), f"{where}.display_name"
        ),
        roles=frozenset(as_member(Role, role, f"{where}.roles") for role in roles),
        created_at=as_moment(field(row, "created_at", where), f"{where}.created_at"),
        owner_id=None if owner_id is None else UserId(owner_id),
    )


def session_row(session: Session) -> dict[str, object]:
    """Return the ``sessions`` row of ``session``.

    :param session: The session.
    """
    return {
        "token_hash": session.token_hash,
        "user_id": session.user_id,
        "created_at": session.created_at,
        "expires_at": session.expires_at,
    }


def session_of(row: Row) -> Session:
    """Return the session a ``sessions`` row holds.

    :param row: The row.
    :raises CodecError: If a column cannot be read.
    """
    where = "a sessions row"
    return Session(
        token_hash=TokenHash(
            as_text(field(row, "token_hash", where), f"{where}.token_hash")
        ),
        user_id=UserId(as_text(field(row, "user_id", where), f"{where}.user_id")),
        created_at=as_moment(field(row, "created_at", where), f"{where}.created_at"),
        expires_at=as_moment(field(row, "expires_at", where), f"{where}.expires_at"),
    )


def token_row(token: BotToken) -> dict[str, object]:
    """Return the ``bot_tokens`` row of ``token``: its hash, never a secret.

    :param token: The token.
    """
    return {
        "id": token.id,
        "bot_id": token.bot_id,
        "label": token.label,
        "prefix": token.prefix,
        "token_hash": token.token_hash,
        "created_at": token.created_at,
        "last_used_at": token.last_used_at,
        "revoked_at": token.revoked_at,
    }


def token_of(row: Row) -> BotToken:
    """Return the token a ``bot_tokens`` row holds.

    :param row: The row.
    :raises CodecError: If a column cannot be read.
    """
    where = "a bot_tokens row"
    label = as_optional_text(field(row, "label", where), f"{where}.label")
    last_used_at = field(row, "last_used_at", where)
    revoked_at = field(row, "revoked_at", where)
    return BotToken(
        id=BotTokenId(as_text(field(row, "id", where), f"{where}.id")),
        bot_id=UserId(as_text(field(row, "bot_id", where), f"{where}.bot_id")),
        label=label,
        prefix=as_text(field(row, "prefix", where), f"{where}.prefix"),
        token_hash=TokenHash(
            as_text(field(row, "token_hash", where), f"{where}.token_hash")
        ),
        created_at=as_moment(field(row, "created_at", where), f"{where}.created_at"),
        last_used_at=(
            None
            if last_used_at is None
            else as_moment(last_used_at, f"{where}.last_used_at")
        ),
        revoked_at=(
            None if revoked_at is None else as_moment(revoked_at, f"{where}.revoked_at")
        ),
    )


def match_row(record: MatchRecord) -> dict[str, object]:
    """Return the ``matches`` row of ``record``: its snapshot and GNUBG IDs included.

    ``finished`` is derived from the snapshot, like the IDs: true once the match is
    over, so that the unfinished matches can be listed without reading snapshots.

    :param record: The match's row, as the application holds it.
    """
    ids = gnubg_ids(record.state)
    return {
        "id": record.match_id,
        "white_user_id": record.seats.white,
        "black_user_id": record.seats.black,
        "version": record.version,
        "snapshot": encode_state(record.state),
        "snapshot_schema_version": SNAPSHOT_SCHEMA_VERSION,
        "gnubg_position_id": ids.position_id,
        "gnubg_match_id": ids.match_id,
        "finished": record.state.phase is Phase.MATCH_OVER,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
        "white_difficulty": record.seats.white_difficulty,
        "black_difficulty": record.seats.black_difficulty,
        "exhibition_by": record.exhibition_by,
    }


def snapshot_of(row: Row) -> tuple[MatchState, int] | None:
    """Return a ``matches`` row's snapshot and its version, if it can be read.

    :param row: The row.
    :return: The state and the version it was folded to; ``None`` when the snapshot
        is of another schema version or cannot be decoded, so that the caller rebuilds
        it from the log.
    :raises CodecError: If the version column itself cannot be read.
    """
    where = "a matches row"
    version = as_int(field(row, "version", where), f"{where}.version")
    schema = field(row, "snapshot_schema_version", where)
    if schema != SNAPSHOT_SCHEMA_VERSION:
        return None
    try:
        state = decode_state(field(row, "snapshot", where))
    except CodecError:
        return None
    return state, version


def record_of(row: Row, state: MatchState, version: int) -> MatchRecord:
    """Return the match a ``matches`` row holds, with its snapshot read or rebuilt.

    :param row: The row.
    :param state: The match's state at ``version``.
    :param version: The ``seq`` of the last event folded into ``state``.
    :raises CodecError: If a column cannot be read.
    """
    where = "a matches row"
    exhibition_by = as_optional_text(
        field(row, "exhibition_by", where), f"{where}.exhibition_by"
    )
    return MatchRecord(
        match_id=MatchId(as_text(field(row, "id", where), f"{where}.id")),
        seats=Seats(
            white=UserId(
                as_text(field(row, "white_user_id", where), f"{where}.white_user_id")
            ),
            black=UserId(
                as_text(field(row, "black_user_id", where), f"{where}.black_user_id")
            ),
            white_difficulty=_difficulty_of(row, "white_difficulty", where),
            black_difficulty=_difficulty_of(row, "black_difficulty", where),
        ),
        state=state,
        version=version,
        created_at=as_moment(field(row, "created_at", where), f"{where}.created_at"),
        updated_at=as_moment(field(row, "updated_at", where), f"{where}.updated_at"),
        exhibition_by=None if exhibition_by is None else UserId(exhibition_by),
    )


def _difficulty_of(row: Row, column: str, where: str) -> Difficulty | None:
    """Return a seat's difficulty from its column: one of the three, or null."""
    value = as_optional_text(field(row, column, where), f"{where}.{column}")
    for difficulty in DIFFICULTIES:
        if difficulty == value:
            return difficulty
    if value is None:
        return None
    msg = f"{where}.{column}: expected easy, medium, hard or null, not {value!r}"
    raise CodecError(msg)


def history_rows(record: MatchRecord) -> list[dict[str, object]]:
    """Return the ``match_history`` rows of ``record``: one for each seat's user.

    A hot-seat match, whose two seats hold one user, has one row.

    :param record: The match's row, as the application holds it.
    """
    entry = HistoryEntry.of(record)
    users = dict.fromkeys((record.seats.white, record.seats.black))
    return [
        {
            "match_id": entry.match_id,
            "user_id": user_id,
            "white_user_id": entry.seats.white,
            "black_user_id": entry.seats.black,
            "length": entry.length,
            "jacoby": entry.jacoby,
            "started_at": entry.started_at,
            **history_result(record),
        }
        for user_id in users
    ]


def history_result(record: MatchRecord) -> dict[str, object]:
    """Return the columns of a ``match_history`` row that follow the match.

    :param record: The match's row, as the application holds it.
    """
    entry = HistoryEntry.of(record)
    return {
        "white_score": entry.score.white,
        "black_score": entry.score.black,
        "winner": None if entry.winner is None else entry.winner.value,
        "updated_at": entry.updated_at,
    }


def entry_of(row: Row) -> HistoryEntry:
    """Return the history entry a ``match_history`` row holds.

    :param row: The row.
    :raises CodecError: If a column cannot be read.
    """
    where = "a match_history row"
    length = field(row, "length", where)
    winner = field(row, "winner", where)
    return HistoryEntry(
        match_id=MatchId(as_text(field(row, "match_id", where), f"{where}.match_id")),
        seats=Seats(
            white=UserId(
                as_text(field(row, "white_user_id", where), f"{where}.white_user_id")
            ),
            black=UserId(
                as_text(field(row, "black_user_id", where), f"{where}.black_user_id")
            ),
        ),
        length=None if length is None else as_int(length, f"{where}.length"),
        jacoby=as_bool(field(row, "jacoby", where), f"{where}.jacoby"),
        score=Score(
            white=as_int(field(row, "white_score", where), f"{where}.white_score"),
            black=as_int(field(row, "black_score", where), f"{where}.black_score"),
        ),
        winner=None if winner is None else as_member(Side, winner, f"{where}.winner"),
        started_at=as_moment(field(row, "started_at", where), f"{where}.started_at"),
        updated_at=as_moment(field(row, "updated_at", where), f"{where}.updated_at"),
    )


def event_row(match_id: MatchId, recorded: RecordedEvent) -> dict[str, object]:
    """Return the ``match_events`` row of an event of ``match_id``.

    :param match_id: The match.
    :param recorded: The event, as the log holds it.
    """
    encoded = encode_event(recorded.event)
    return {
        "match_id": match_id,
        "seq": recorded.seq,
        "event_type": encoded.event_type,
        "schema_version": encoded.schema_version,
        "payload": encoded.payload,
        "cmd_id": recorded.cmd_id,
        "recorded_at": recorded.recorded_at,
    }


def recorded_event_of(row: Row) -> RecordedEvent:
    """Return the event a ``match_events`` row holds.

    :param row: The row.
    :raises CodecError: If a column or the payload cannot be read.
    """
    where = "a match_events row"
    cmd_id = as_optional_text(field(row, "cmd_id", where), f"{where}.cmd_id")
    return RecordedEvent(
        seq=as_int(field(row, "seq", where), f"{where}.seq"),
        event=decode_event(
            as_text(field(row, "event_type", where), f"{where}.event_type"),
            as_int(field(row, "schema_version", where), f"{where}.schema_version"),
            field(row, "payload", where),
        ),
        cmd_id=None if cmd_id is None else CmdId(cmd_id),
        recorded_at=as_moment(field(row, "recorded_at", where), f"{where}.recorded_at"),
    )


def commentary_row(match_id: MatchId, line: Commentary) -> dict[str, object]:
    """Return the ``match_commentary`` row of a line said with an event of ``match_id``.

    :param match_id: The match.
    :param line: The line, with the ``seq`` of its event.
    """
    return {
        "match_id": match_id,
        "seq": line.seq,
        "author": line.author,
        "kind": line.kind,
        "side": line.side.value,
        "text": line.text,
    }


def commentary_of(row: Row) -> Commentary:
    """Return the line a ``match_commentary`` row holds.

    :param row: The row.
    :raises CodecError: If a column cannot be read, or the text is not a plain line.
    """
    where = "a match_commentary row"
    kind = _kind_of(as_text(field(row, "kind", where), f"{where}.kind"), where)
    try:
        return Commentary(
            seq=as_int(field(row, "seq", where), f"{where}.seq"),
            author=UserId(as_text(field(row, "author", where), f"{where}.author")),
            side=as_member(Side, field(row, "side", where), f"{where}.side"),
            kind=kind,
            text=as_text(field(row, "text", where), f"{where}.text"),
        )
    except ValueError as error:
        msg = f"{where}: {error}"
        raise CodecError(msg) from error


def _kind_of(value: str, where: str) -> CommentKind:
    """Return the kind of line ``value`` names.

    :raises CodecError: If it is none of them; the message lists them.
    """
    for kind in COMMENTARY_KINDS:
        if kind == value:
            return kind
    known = ", ".join(repr(kind) for kind in COMMENTARY_KINDS)
    msg = f"{where}.kind: expected one of {known}, not {value!r}"
    raise CodecError(msg)


def command_row(
    match_id: MatchId, cmd_id: CmdId, events: Sequence[RecordedEvent]
) -> dict[str, object]:
    """Return the ``match_commands`` row of a command and the events it recorded.

    :param match_id: The match.
    :param cmd_id: The command.
    :param events: Its events, in order; at least one.
    """
    return {
        "match_id": match_id,
        "cmd_id": cmd_id,
        "first_seq": events[0].seq,
        "last_seq": events[-1].seq,
    }
