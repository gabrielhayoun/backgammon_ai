"""The schema on PostgreSQL: its keys and checks, and the rows the store writes.

The first tests write rows with SQL, as a careless tool could, and find the schema's
keys and checks refusing them (spec BG-35, I005). The others write through the
repositories and read the rows back with SQL, or through the repositories under another
time zone, or make a statement fail (I006, I008).
"""

import json
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from datetime import UTC, timedelta
from typing import Any, Final

import psycopg
import pytest
from psycopg import errors as pg
from psycopg import sql
from psycopg.rows import dict_row
from server_builders import ALICE, BOB, DECIDER, NOW, a_user, created, run, run_async

from backgammon_engine import Dice, MatchCreated, MatchState, SeatId, StartGame
from backgammon_server.application.identity import Role, Session, UserKind
from backgammon_server.application.ids import CmdId, MatchId, TokenHash
from backgammon_server.application.matches import MatchRecord, Seats
from backgammon_server.infrastructure.postgres import PostgresDatabase, StorageError
from backgammon_server.infrastructure.postgres.codec import encode_state, gnubg_ids

MATCH: Final = MatchId("m-1")
CREATION: Final = MatchCreated(
    settings=created().settings, white=SeatId("alice"), black=SeatId("bob")
)

INSERT_MATCH: Final = (
    "INSERT INTO matches (id, white_user_id, black_user_id, version, snapshot, "
    "snapshot_schema_version, finished, created_at, updated_at) "
    "VALUES (%s, 'alice', 'bob', %s, '{}', 1, false, now(), now())"
)
INSERT_EVENT: Final = (
    "INSERT INTO match_events (match_id, seq, event_type, schema_version, payload, "
    "cmd_id, recorded_at) VALUES (%s, %s, 'TurnPassed', %s, '{}', %s, now())"
)
INSERT_COMMAND: Final = (
    "INSERT INTO match_commands (match_id, cmd_id, first_seq, last_seq) "
    "VALUES (%s, %s, %s, %s)"
)
INSERT_BOT_ROW: Final = (
    "INSERT INTO bot_tokens (id, bot_id, prefix, token_hash, created_at) "
    "VALUES (%s, 'bot-1', %s, %s, now())"
)

INSERT_SESSION: Final = (
    "INSERT INTO sessions (token_hash, user_id, created_at, expires_at) "
    "VALUES ('s-1', 'alice', %s, %s)"
)


@contextmanager
def connected(url: str) -> Iterator[psycopg.Connection[dict[str, Any]]]:
    """Connect to the database at ``url``, each statement its own transaction."""
    with psycopg.connect(url, autocommit=True, row_factory=dict_row) as connection:
        yield connection


@asynccontextmanager
async def opened(url: str) -> AsyncIterator[PostgresDatabase]:
    """Open the store over the database at ``url``; dispose of it after."""
    database = PostgresDatabase(url)
    try:
        yield database
    finally:
        await database.dispose()


def a_record(state: MatchState, version: int) -> MatchRecord:
    return MatchRecord(
        match_id=MATCH,
        seats=Seats(white=ALICE.id, black=BOB.id),
        state=state,
        version=version,
        created_at=NOW,
        updated_at=NOW,
    )


# --------------------------------------------------------------------- keys and checks


def test_a_seq_is_stored_once_per_match(database_url: str) -> None:
    with connected(database_url) as connection:
        for match_id in ("m-1", "m-2"):
            connection.execute(INSERT_MATCH, (match_id, 1))
            connection.execute(INSERT_EVENT, (match_id, 1, 1, None))

        with pytest.raises(pg.UniqueViolation) as raised:
            connection.execute(INSERT_EVENT, ("m-1", 1, 1, "c-1"))

    assert raised.value.diag.constraint_name == "pk_match_events"


@pytest.mark.parametrize(
    ("second", "constraint"),
    [
        (("t-1", "bgb_other000", "digest-2"), "pk_bot_tokens"),
        (("t-2", "bgb_first000", "digest-2"), "uq_bot_tokens_prefix"),
        (("t-2", "bgb_other000", "digest-1"), "uq_bot_tokens_token_hash"),
    ],
)
def test_a_tokens_id_prefix_and_hash_are_each_stored_once(
    database_url: str, second: tuple[str, str, str], constraint: str
) -> None:
    with connected(database_url) as connection:
        connection.execute(INSERT_BOT_ROW, ("t-1", "bgb_first000", "digest-1"))

        with pytest.raises(pg.UniqueViolation) as raised:
            connection.execute(INSERT_BOT_ROW, second)

    assert raised.value.diag.constraint_name == constraint


def test_a_command_of_several_events_is_stored_once_per_match(
    database_url: str,
) -> None:
    with connected(database_url) as connection:
        for match_id in ("m-1", "m-2"):
            connection.execute(INSERT_MATCH, (match_id, 1))
        for seq in (1, 2, 3):
            connection.execute(INSERT_EVENT, ("m-1", seq, 1, "c-1"))
        connection.execute(INSERT_COMMAND, ("m-1", "c-1", 1, 3))
        connection.execute(INSERT_COMMAND, ("m-2", "c-1", 1, 1))

        with pytest.raises(pg.UniqueViolation) as raised:
            connection.execute(INSERT_COMMAND, ("m-1", "c-1", 4, 4))

    assert raised.value.diag.constraint_name == "pk_match_commands"


@pytest.mark.parametrize(
    ("statement", "values", "error", "constraint"),
    [
        (
            INSERT_EVENT,
            ("m-9", 1, 1, None),
            pg.ForeignKeyViolation,
            "fk_match_events_match_id_matches",
        ),
        (
            INSERT_COMMAND,
            ("m-9", "c-1", 1, 1),
            pg.ForeignKeyViolation,
            "fk_match_commands_match_id_matches",
        ),
        (INSERT_EVENT, ("m-1", 0, 1, None), pg.CheckViolation, "ck_match_events_seq"),
        (
            INSERT_EVENT,
            ("m-1", 1, 0, None),
            pg.CheckViolation,
            "ck_match_events_schema_version",
        ),
        (
            INSERT_COMMAND,
            ("m-1", "c-1", 3, 2),
            pg.CheckViolation,
            "ck_match_commands_seqs",
        ),
        (
            INSERT_COMMAND,
            ("m-1", "c-1", 0, 1),
            pg.CheckViolation,
            "ck_match_commands_seqs",
        ),
        (INSERT_MATCH, ("m-2", 0), pg.CheckViolation, "ck_matches_version"),
        (INSERT_SESSION, (NOW, NOW), pg.CheckViolation, "ck_sessions_window"),
    ],
    ids=[
        "event of an unknown match",
        "command of an unknown match",
        "seq 0",
        "schema version 0",
        "command ending before it starts",
        "command starting at 0",
        "match at version 0",
        "session expiring when created",
    ],
)
def test_the_schema_refuses_what_no_value_can_hold(
    database_url: str,
    statement: str,
    values: tuple[object, ...],
    error: type[psycopg.Error],
    constraint: str,
) -> None:
    with connected(database_url) as connection:
        connection.execute(INSERT_MATCH, ("m-1", 1))

        with pytest.raises(error) as raised:
            connection.execute(statement, values)

    assert raised.value.diag.constraint_name == constraint


# --------------------------------------------------------------------- stored rows


@run_async
async def test_a_command_is_stored_as_json_events_and_one_command_row(
    database_url: str,
) -> None:
    opening = StartGame(opening=Dice(3, 1))
    events = DECIDER.decide(created(), opening)
    after = run(created(), opening)
    async with opened(database_url) as database, database.unit_of_work() as uow:
        await uow.matches.add(a_record(created(), 1))
        await uow.matches.append(
            MATCH, (CREATION,), expected_version=0, cmd_id=None, recorded_at=NOW
        )
        await uow.matches.append(
            MATCH, events, expected_version=1, cmd_id=CmdId("c-1"), recorded_at=NOW
        )
        await uow.matches.update(a_record(after, 3))
        await uow.commit()

    with connected(database_url) as connection:
        match = connection.execute("SELECT * FROM matches").fetchone()
        log = connection.execute("SELECT * FROM match_events ORDER BY seq").fetchall()
        commands = connection.execute("SELECT * FROM match_commands").fetchall()

    ids = gnubg_ids(after)
    assert match is not None
    assert match["version"] == 3
    assert match["snapshot"] == json.loads(json.dumps(encode_state(after)))
    assert match["snapshot_schema_version"] == 1
    assert match["finished"] is False
    assert (match["gnubg_position_id"], match["gnubg_match_id"]) == (
        ids.position_id,
        ids.match_id,
    )
    assert [
        (row["seq"], row["event_type"], row["schema_version"], row["cmd_id"])
        for row in log
    ] == [
        (1, "MatchCreated", 1, None),
        (2, "GameStarted", 1, "c-1"),
        (3, "OpeningRolled", 1, "c-1"),
    ]
    assert log[2]["payload"] == {"dice": [3, 1], "opener": "white"}
    assert commands == [
        {"match_id": "m-1", "cmd_id": "c-1", "first_seq": 2, "last_seq": 3}
    ]


@run_async
async def test_users_of_every_kind_and_role_read_back_equal(database_url: str) -> None:
    users = [
        a_user(f"u-{kind.value}", kind=kind, roles=frozenset(Role)) for kind in UserKind
    ]
    users.append(a_user("u-without-roles", roles=frozenset(), owner_id="u-guest"))
    async with opened(database_url) as database:
        async with database.unit_of_work() as uow:
            for user in users:
                await uow.users.add(user)
            await uow.commit()

        async with database.unit_of_work() as uow:
            for user in users:
                assert await uow.users.get(user.id) == user


@run_async
async def test_times_read_back_in_utc_whatever_the_databases_time_zone(
    database_url: str,
) -> None:
    with connected(database_url) as connection:
        name = sql.Identifier(connection.info.dbname)
        connection.execute(
            sql.SQL("ALTER DATABASE {} SET timezone TO 'Asia/Tokyo'").format(name)
        )
    session = Session(
        token_hash=TokenHash("h-1"),
        user_id=ALICE.id,
        created_at=NOW,
        expires_at=NOW + timedelta(days=30),
    )
    async with opened(database_url) as database:
        async with database.unit_of_work() as uow:
            await uow.users.add(ALICE)
            await uow.sessions.add(session)
            await uow.commit()

        async with database.unit_of_work() as uow:
            user = await uow.users.get(ALICE.id)
            stored = await uow.sessions.get(session.token_hash)

    with connected(database_url) as connection:
        zone = connection.execute("SHOW timezone").fetchone()
    assert zone == {"TimeZone": "Asia/Tokyo"}
    assert user is not None
    assert stored == session
    for moment in (user.created_at, stored.created_at, stored.expires_at):
        assert moment.tzinfo is UTC


@run_async
async def test_a_failing_statement_never_shows_its_values(database_url: str) -> None:
    hidden = "s3cret-session"
    session = Session(
        token_hash=TokenHash(f"{hidden}\x00"),
        user_id=ALICE.id,
        created_at=NOW,
        expires_at=NOW + timedelta(days=1),
    )
    async with opened(database_url) as database, database.unit_of_work() as uow:
        with pytest.raises(StorageError) as raised:
            await uow.sessions.add(session)

    assert str(raised.value).startswith("the database failed: DataError:")
    assert hidden not in str(raised.value)
    assert hidden not in str(raised.value.__cause__)
