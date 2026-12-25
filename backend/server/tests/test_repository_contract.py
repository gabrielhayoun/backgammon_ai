"""The repository contract suite: what every store behind the ports must do.

The suite runs once per backend of ``server_stores.BACKENDS``: the in-memory store now,
PostgreSQL from M3 (spec BG-21, Q019). It uses the ports only. A store may refuse a
write when it is made or when its unit of work commits, so the tests that expect a
refusal run the writes and the commit together, through :func:`write_and_commit`.
"""

from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import datetime, timedelta

import pytest
from server_builders import ALICE, BOB, NOW, a_user, created, run_async
from server_stores import BACKENDS, StoreBackend, every_event, states_of_every_phase

from backgammon_engine import Event, MatchCreated, MatchState, SeatId
from backgammon_server.application.errors import (
    ConflictError,
    DuplicateCommandError,
    DuplicateIdError,
    MatchNotFoundError,
    SessionNotFoundError,
    VersionConflictError,
)
from backgammon_server.application.history import HistoryCursor, HistoryEntry
from backgammon_server.application.identity import (
    RemovedGuests,
    Session,
    User,
    UserKind,
)
from backgammon_server.application.ids import CmdId, MatchId, TokenHash, UserId
from backgammon_server.application.matches import MatchRecord, RecordedEvent, Seats
from backgammon_server.application.ports import UnitOfWork, UnitOfWorkFactory

type Write = Callable[[UnitOfWork], Awaitable[object]]
"""A write made through a unit of work's repositories."""

MATCH = MatchId("m-1")
OTHER_MATCH = MatchId("m-2")
LATER = NOW + timedelta(minutes=1)
CREATION: Event = MatchCreated(
    settings=created().settings, white=SeatId("alice"), black=SeatId("bob")
)
STATES = states_of_every_phase()


@pytest.fixture(params=BACKENDS, ids=lambda backend: backend.name)
def store(request: pytest.FixtureRequest) -> StoreBackend:
    backend: StoreBackend = request.param
    return backend


# --------------------------------------------------------------------- helpers


def a_record(
    match_id: MatchId = MATCH, state: MatchState | None = None, version: int = 1
) -> MatchRecord:
    return MatchRecord(
        match_id=match_id,
        seats=Seats(white=ALICE.id, black=BOB.id),
        state=created() if state is None else state,
        version=version,
        created_at=NOW,
        updated_at=NOW,
    )


def a_session(hashed: str = "h-1") -> Session:
    return Session(
        token_hash=TokenHash(hashed),
        user_id=ALICE.id,
        created_at=NOW,
        expires_at=NOW + timedelta(days=30),
    )


def appending(
    events: tuple[Event, ...],
    *,
    after: int,
    cmd_id: str | None = None,
    match_id: MatchId = MATCH,
) -> Write:
    """Return the write that appends ``events`` after version ``after``."""

    async def append(uow: UnitOfWork) -> tuple[RecordedEvent, ...]:
        return await uow.matches.append(
            match_id,
            events,
            expected_version=after,
            cmd_id=None if cmd_id is None else CmdId(cmd_id),
            recorded_at=LATER,
        )

    return append


def starting(match_id: MatchId = MATCH) -> tuple[Write, Write]:
    """Return the writes that create a match, as ``StartMatch`` makes them."""

    async def add(uow: UnitOfWork) -> None:
        await uow.matches.add(a_record(match_id))

    return add, appending((CREATION,), after=0, match_id=match_id)


async def write_and_commit(uow: UnitOfWork, *writes: Write) -> None:
    """Make the writes through ``uow``, then commit it."""
    for write in writes:
        await write(uow)
    await uow.commit()


async def commit_writes(unit_of_work: UnitOfWorkFactory, *writes: Write) -> None:
    """Make the writes in a new unit of work, and commit it."""
    async with unit_of_work() as uow:
        await write_and_commit(uow, *writes)


async def log(
    unit_of_work: UnitOfWorkFactory, match_id: MatchId = MATCH
) -> tuple[RecordedEvent, ...]:
    """Read a match's whole committed log."""
    async with unit_of_work() as uow:
        return await uow.matches.events(match_id)


def seqs(events: tuple[RecordedEvent, ...]) -> list[int]:
    return [event.seq for event in events]


def cmd_ids(events: tuple[RecordedEvent, ...]) -> list[str | None]:
    return [event.cmd_id for event in events]


# --------------------------------------------------------------------- users


@run_async
async def test_a_user_reads_back_as_it_was_stored(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, lambda uow: uow.users.add(ALICE))

        async with unit_of_work() as uow:
            assert await uow.users.get(ALICE.id) == ALICE
            assert await uow.users.get(UserId("nobody")) is None


@run_async
async def test_a_user_id_is_stored_once(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, lambda uow: uow.users.add(ALICE))

        with pytest.raises(DuplicateIdError):
            await commit_writes(unit_of_work, lambda uow: uow.users.add(ALICE))
        with pytest.raises(DuplicateIdError):
            await commit_writes(
                unit_of_work,
                lambda uow: uow.users.add(BOB),
                lambda uow: uow.users.add(BOB),
            )


# --------------------------------------------------------------------- sessions


@run_async
async def test_a_session_reads_back_as_it_was_stored(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, lambda uow: uow.sessions.add(a_session()))

        async with unit_of_work() as uow:
            assert await uow.sessions.get(TokenHash("h-1")) == a_session()
            assert await uow.sessions.get(TokenHash("nope")) is None


@run_async
async def test_a_session_hash_is_stored_once(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, lambda uow: uow.sessions.add(a_session()))

        with pytest.raises(DuplicateIdError):
            await commit_writes(unit_of_work, lambda uow: uow.sessions.add(a_session()))
        with pytest.raises(DuplicateIdError):
            await commit_writes(
                unit_of_work,
                lambda uow: uow.sessions.add(a_session("h-2")),
                lambda uow: uow.sessions.add(a_session("h-2")),
            )


@run_async
async def test_an_extension_moves_a_sessions_expiry_later_in_its_own_unit_of_work_first(
    store: StoreBackend,
) -> None:
    later = NOW + timedelta(days=40)
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, lambda uow: uow.sessions.add(a_session()))

        async with unit_of_work() as uow, unit_of_work() as other:
            await uow.sessions.extend(TokenHash("h-1"), expires_at=later)

            own = await uow.sessions.get(TokenHash("h-1"))
            assert own == replace(a_session(), expires_at=later)
            assert await other.sessions.get(TokenHash("h-1")) == a_session()
            await uow.commit()

        async with unit_of_work() as uow:
            kept = await uow.sessions.get(TokenHash("h-1"))
            assert kept == replace(a_session(), expires_at=later)
            assert kept is not None
            assert kept.created_at == NOW


@run_async
async def test_an_extension_never_shortens_a_session(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, lambda uow: uow.sessions.add(a_session()))

        async with unit_of_work() as uow:
            sooner = NOW + timedelta(days=5)
            await uow.sessions.extend(TokenHash("h-1"), expires_at=sooner)

            assert await uow.sessions.get(TokenHash("h-1")) == a_session()
            await uow.commit()

        async with unit_of_work() as uow:
            assert await uow.sessions.get(TokenHash("h-1")) == a_session()


@run_async
async def test_two_extensions_that_race_leave_the_later_whoever_commits_last(
    store: StoreBackend,
) -> None:
    sooner, later = NOW + timedelta(days=35), NOW + timedelta(days=40)
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, lambda uow: uow.sessions.add(a_session()))

        async with unit_of_work() as first, unit_of_work() as second:
            await first.sessions.extend(TokenHash("h-1"), expires_at=later)
            await second.sessions.extend(TokenHash("h-1"), expires_at=sooner)
            await first.commit()
            await second.commit()

        async with unit_of_work() as uow:
            kept = await uow.sessions.get(TokenHash("h-1"))
            assert kept == replace(a_session(), expires_at=later)


@run_async
async def test_a_staged_extension_is_dropped_by_a_rollback(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, lambda uow: uow.sessions.add(a_session()))

        async with unit_of_work() as uow:
            later = NOW + timedelta(days=40)
            await uow.sessions.extend(TokenHash("h-1"), expires_at=later)
            await uow.rollback()

            assert await uow.sessions.get(TokenHash("h-1")) == a_session()


@run_async
async def test_a_session_staged_in_the_same_unit_of_work_can_be_extended(
    store: StoreBackend,
) -> None:
    later = NOW + timedelta(days=40)
    async with store.open() as unit_of_work:
        async with unit_of_work() as uow:
            await uow.sessions.add(a_session())
            await uow.sessions.extend(TokenHash("h-1"), expires_at=later)
            await uow.commit()

        async with unit_of_work() as uow:
            assert await uow.sessions.get(TokenHash("h-1")) == replace(
                a_session(), expires_at=later
            )


@run_async
async def test_an_unknown_session_cannot_be_extended(store: StoreBackend) -> None:
    async with store.open() as unit_of_work, unit_of_work() as uow:
        with pytest.raises(SessionNotFoundError) as refused:
            await uow.sessions.extend(
                TokenHash("secret-hash"), expires_at=NOW + timedelta(days=40)
            )

    assert "secret-hash" not in str(refused.value)


# --------------------------------------------------------------------- the clean-up

CUTOFF = NOW - timedelta(days=30)
"""Sessions that expired before this are old enough to forget."""


def a_guest_session(user: User, token_hash: str, *, expires_at: datetime) -> Session:
    """Return a session of ``user`` that expires at ``expires_at``."""
    return Session(
        token_hash=TokenHash(token_hash),
        user_id=user.id,
        created_at=expires_at - timedelta(days=30),
        expires_at=expires_at,
    )


IDLE = a_user("idle")
NEVER_HAD_ONE = a_user("never-had-a-session")
RECENT = a_user("recent")
LIVE = a_user("live")
MIXED = a_user("mixed")
A_BOT = a_user("bot-idle", kind=UserKind.BOT)
EVERYONE = (ALICE, BOB, IDLE, NEVER_HAD_ONE, RECENT, LIVE, MIXED, A_BOT)


async def populate(unit_of_work: UnitOfWorkFactory) -> None:
    """Store guests that are, and are not, idle, a bot, and a match of Alice and Bob.

    Alice and Bob hold the match, and their only sessions expired long ago, so they
    are what the clean-up must keep.
    """
    expired_long_ago = CUTOFF - timedelta(days=60)
    sessions = (
        a_guest_session(ALICE, "h-alice", expires_at=expired_long_ago),
        a_guest_session(BOB, "h-bob", expires_at=expired_long_ago),
        a_guest_session(IDLE, "h-idle", expires_at=expired_long_ago),
        a_guest_session(RECENT, "h-recent", expires_at=CUTOFF + timedelta(days=1)),
        a_guest_session(LIVE, "h-live", expires_at=NOW + timedelta(days=3)),
        a_guest_session(MIXED, "h-mixed-old", expires_at=expired_long_ago),
        a_guest_session(MIXED, "h-mixed-new", expires_at=NOW + timedelta(days=1)),
    )

    async def store_all(uow: UnitOfWork) -> None:
        for user in EVERYONE:
            await uow.users.add(user)
        for session in sessions:
            await uow.sessions.add(session)
        for write in starting():
            await write(uow)

    await commit_writes(unit_of_work, store_all)


async def who_is_left(unit_of_work: UnitOfWorkFactory) -> list[str]:
    """Return the ids of the users the store holds, sorted."""
    async with unit_of_work() as uow:
        found = [await uow.users.get(user.id) for user in EVERYONE]
    return sorted(user.id for user in found if user is not None)


@run_async
async def test_the_clean_up_removes_the_guests_that_never_played_and_are_long_gone(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await populate(unit_of_work)

        async with unit_of_work() as uow:
            removed = await uow.users.remove_idle_guests(session_expired_before=CUTOFF)
            await uow.commit()

        assert removed == RemovedGuests(guests=2, sessions=1)
        assert await who_is_left(unit_of_work) == [
            "alice",
            "bob",
            "bot-idle",
            "live",
            "mixed",
            "recent",
        ]


@run_async
async def test_the_clean_up_keeps_what_a_history_or_a_replay_needs(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await populate(unit_of_work)

        async with unit_of_work() as uow:
            await uow.users.remove_idle_guests(session_expired_before=CUTOFF)
            await uow.commit()

        async with unit_of_work() as uow:
            assert await uow.matches.get(MATCH) == a_record()
            assert seqs(await uow.matches.events(MATCH)) == [1]
            for player in (ALICE, BOB):
                history = await uow.matches.history(player.id, limit=5)
                assert [entry.match_id for entry in history] == [MATCH]


@run_async
async def test_the_clean_up_keeps_the_sessions_of_the_guests_it_keeps(
    store: StoreBackend,
) -> None:
    kept = (
        "h-alice",
        "h-bob",
        "h-recent",
        "h-live",
        "h-mixed-old",
        "h-mixed-new",
    )
    async with store.open() as unit_of_work:
        await populate(unit_of_work)

        async with unit_of_work() as uow:
            await uow.users.remove_idle_guests(session_expired_before=CUTOFF)
            await uow.commit()

        async with unit_of_work() as uow:
            for token_hash in kept:
                assert await uow.sessions.get(TokenHash(token_hash)) is not None
            assert await uow.sessions.get(TokenHash("h-idle")) is None


@run_async
async def test_the_clean_up_reads_as_done_only_in_its_own_unit_of_work_until_it_commits(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await populate(unit_of_work)

        async with unit_of_work() as uow, unit_of_work() as other:
            await uow.users.remove_idle_guests(session_expired_before=CUTOFF)

            assert await uow.users.get(IDLE.id) is None
            assert await uow.sessions.get(TokenHash("h-idle")) is None
            assert await other.users.get(IDLE.id) == IDLE
            assert await other.sessions.get(TokenHash("h-idle")) is not None
            await uow.commit()

        assert IDLE.id not in await who_is_left(unit_of_work)


@run_async
async def test_leaving_the_clean_up_without_a_commit_keeps_every_guest(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await populate(unit_of_work)

        async with unit_of_work() as uow:
            removed = await uow.users.remove_idle_guests(session_expired_before=CUTOFF)

        assert removed.guests == 2
        assert len(await who_is_left(unit_of_work)) == len(EVERYONE)


@run_async
async def test_an_extension_of_a_session_the_clean_up_removed_meanwhile_is_dropped(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await populate(unit_of_work)

        async with unit_of_work() as extending, unit_of_work() as cleaning:
            await extending.sessions.extend(
                TokenHash("h-idle"), expires_at=NOW + timedelta(days=40)
            )
            await cleaning.users.remove_idle_guests(session_expired_before=CUTOFF)
            await cleaning.commit()

            await extending.commit()

        async with unit_of_work() as uow:
            assert await uow.sessions.get(TokenHash("h-idle")) is None
            assert await uow.users.get(IDLE.id) is None


@run_async
async def test_a_second_clean_up_finds_nothing_more(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        await populate(unit_of_work)
        async with unit_of_work() as uow:
            await uow.users.remove_idle_guests(session_expired_before=CUTOFF)
            await uow.commit()

        async with unit_of_work() as uow:
            again = await uow.users.remove_idle_guests(session_expired_before=CUTOFF)

        assert again == RemovedGuests(guests=0, sessions=0)


@pytest.mark.parametrize(
    ("expires_at", "removed"),
    [
        (CUTOFF - timedelta(seconds=1), 1),
        (CUTOFF, 0),
        (CUTOFF + timedelta(seconds=1), 0),
    ],
    ids=["a-second-too-old", "exactly-at-the-cutoff", "a-second-recent"],
)
@run_async
async def test_a_session_that_expired_exactly_at_the_cutoff_is_still_recent(
    store: StoreBackend, expires_at: datetime, removed: int
) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(
            unit_of_work,
            lambda uow: uow.users.add(IDLE),
            lambda uow: uow.sessions.add(
                a_guest_session(IDLE, "h-idle", expires_at=expires_at)
            ),
        )

        async with unit_of_work() as uow:
            found = await uow.users.remove_idle_guests(session_expired_before=CUTOFF)

        assert found.guests == removed


@run_async
async def test_the_clean_up_of_an_empty_store_removes_nothing(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work, unit_of_work() as uow:
        removed = await uow.users.remove_idle_guests(session_expired_before=CUTOFF)

    assert removed == RemovedGuests(guests=0, sessions=0)


# --------------------------------------------------------------------- match rows


@run_async
async def test_a_new_match_reads_back_with_its_row_and_its_creation(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, *starting())

        async with unit_of_work() as uow:
            assert await uow.matches.get(MATCH) == a_record()
            assert await uow.matches.events(MATCH) == (
                RecordedEvent(seq=1, event=CREATION, cmd_id=None, recorded_at=LATER),
            )


@run_async
async def test_an_unknown_match_has_no_row_no_events_and_no_commands(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work, unit_of_work() as uow:
        assert await uow.matches.get(MATCH) is None
        assert await uow.matches.events(MATCH) == ()
        assert await uow.matches.command_events(MATCH, CmdId("c-1")) == ()


@run_async
async def test_a_match_id_is_stored_once(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, *starting())

        with pytest.raises(DuplicateIdError):
            await commit_writes(unit_of_work, lambda uow: uow.matches.add(a_record()))
        with pytest.raises(DuplicateIdError):
            await commit_writes(
                unit_of_work,
                lambda uow: uow.matches.add(a_record(OTHER_MATCH)),
                lambda uow: uow.matches.add(a_record(OTHER_MATCH)),
            )


@run_async
async def test_updating_a_match_replaces_its_row(store: StoreBackend) -> None:
    newer = a_record(state=STATES["AWAITING_PLAY"], version=4)
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, *starting())

        async with unit_of_work() as uow:
            await uow.matches.update(newer)
            assert await uow.matches.get(MATCH) == newer
            await uow.commit()

        async with unit_of_work() as uow:
            assert await uow.matches.get(MATCH) == newer


@run_async
async def test_updating_an_unknown_match_fails(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        with pytest.raises(MatchNotFoundError):
            await commit_writes(
                unit_of_work, lambda uow: uow.matches.update(a_record())
            )


# --------------------------------------------------------------------- appends


@run_async
async def test_appends_number_a_matchs_events_from_one_without_gaps(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, *starting())
        async with unit_of_work() as uow:
            recorded = await appending(every_event()[1:4], after=1, cmd_id="c-1")(uow)
            await uow.commit()

        assert recorded == tuple(
            RecordedEvent(seq=seq, event=event, cmd_id=CmdId("c-1"), recorded_at=LATER)
            for seq, event in zip((2, 3, 4), every_event()[1:4], strict=True)
        )
        assert seqs(await log(unit_of_work)) == [1, 2, 3, 4]


@run_async
async def test_the_events_after_a_seq_are_the_tail_of_the_log(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(
            unit_of_work,
            *starting(),
            appending(every_event()[1:4], after=1, cmd_id="c-1"),
        )

        async with unit_of_work() as uow:
            assert seqs(await uow.matches.events(MATCH, after=0)) == [1, 2, 3, 4]
            assert seqs(await uow.matches.events(MATCH, after=2)) == [3, 4]
            assert seqs(await uow.matches.events(MATCH, after=4)) == []


@pytest.mark.parametrize("expected_version", [0, 2, 7])
@run_async
async def test_appending_after_another_version_than_the_matchs_conflicts(
    store: StoreBackend, expected_version: int
) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, *starting())

        with pytest.raises(VersionConflictError):
            await commit_writes(
                unit_of_work,
                appending(every_event()[1:2], after=expected_version, cmd_id="c-1"),
            )
        assert seqs(await log(unit_of_work)) == [1]


@run_async
async def test_appending_to_an_unknown_match_fails(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        with pytest.raises(MatchNotFoundError):
            await commit_writes(unit_of_work, appending((CREATION,), after=0))


@run_async
async def test_appending_no_events_is_a_programming_error(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, *starting())

        with pytest.raises(ValueError, match="at least one event"):
            await commit_writes(unit_of_work, appending((), after=1))


# --------------------------------------------------------------------- command ids


@run_async
async def test_a_match_records_each_command_id_once(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(
            unit_of_work,
            *starting(),
            appending(every_event()[1:2], after=1, cmd_id="c-1"),
        )

        with pytest.raises(DuplicateCommandError):
            await commit_writes(
                unit_of_work, appending(every_event()[2:3], after=2, cmd_id="c-1")
            )
        with pytest.raises(DuplicateCommandError):
            await commit_writes(
                unit_of_work,
                appending(every_event()[2:3], after=2, cmd_id="c-2"),
                appending(every_event()[3:4], after=3, cmd_id="c-2"),
            )
        assert seqs(await log(unit_of_work)) == [1, 2]


@run_async
async def test_a_command_id_of_one_match_is_free_in_another(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(
            unit_of_work,
            *starting(MATCH),
            *starting(OTHER_MATCH),
            appending(every_event()[1:2], after=1, cmd_id="c-1"),
            appending(every_event()[1:2], after=1, cmd_id="c-1", match_id=OTHER_MATCH),
        )

        assert cmd_ids(await log(unit_of_work, OTHER_MATCH)) == [None, "c-1"]


@run_async
async def test_events_without_a_command_id_never_conflict(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, *starting())

        for version in (1, 2):
            await commit_writes(
                unit_of_work, appending(every_event()[1:2], after=version)
            )

        assert seqs(await log(unit_of_work)) == [1, 2, 3]


@run_async
async def test_a_commands_events_are_those_it_recorded(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, *starting())
        async with unit_of_work() as uow:
            first = await appending(every_event()[1:3], after=1, cmd_id="c-1")(uow)
            assert await uow.matches.command_events(MATCH, CmdId("c-1")) == first
            await uow.commit()
        async with unit_of_work() as uow:
            second = await appending(every_event()[3:4], after=3, cmd_id="c-2")(uow)
            await uow.commit()

        async with unit_of_work() as uow:
            assert await uow.matches.command_events(MATCH, CmdId("c-1")) == first
            assert await uow.matches.command_events(MATCH, CmdId("c-2")) == second
            assert await uow.matches.command_events(MATCH, CmdId("c-3")) == ()


# --------------------------------------------------------------------- units of work


@run_async
async def test_a_unit_of_work_reads_its_own_writes(store: StoreBackend) -> None:
    async with store.open() as unit_of_work, unit_of_work() as uow:
        await uow.users.add(ALICE)
        await uow.sessions.add(a_session())
        for write in starting():
            await write(uow)

        assert await uow.users.get(ALICE.id) == ALICE
        assert await uow.sessions.get(TokenHash("h-1")) == a_session()
        assert await uow.matches.get(MATCH) == a_record()
        assert seqs(await uow.matches.events(MATCH)) == [1]


@run_async
async def test_no_other_unit_of_work_sees_writes_before_their_commit(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        async with unit_of_work() as writer:
            await writer.users.add(ALICE)
            for write in starting():
                await write(writer)

            async with unit_of_work() as reader:
                assert await reader.users.get(ALICE.id) is None
                assert await reader.matches.get(MATCH) is None
                assert await reader.matches.events(MATCH) == ()

            await writer.commit()

        async with unit_of_work() as reader:
            assert await reader.users.get(ALICE.id) == ALICE
            assert seqs(await reader.matches.events(MATCH)) == [1]


@run_async
async def test_leaving_without_a_commit_rolls_back(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        async with unit_of_work() as uow:
            await uow.users.add(ALICE)
            for write in starting():
                await write(uow)

        async with unit_of_work() as uow:
            assert await uow.users.get(ALICE.id) is None
            assert await uow.matches.get(MATCH) is None


@run_async
async def test_an_exception_rolls_back_and_goes_through(store: StoreBackend) -> None:
    async def fail(uow: UnitOfWork) -> None:
        await uow.users.add(ALICE)
        raise RuntimeError("boom")

    async with store.open() as unit_of_work:
        with pytest.raises(RuntimeError, match="boom"):
            await commit_writes(unit_of_work, fail)

        async with unit_of_work() as uow:
            assert await uow.users.get(ALICE.id) is None


@run_async
async def test_a_rollback_drops_what_was_not_committed(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        async with unit_of_work() as uow:
            await uow.users.add(ALICE)
            await uow.commit()
            await uow.users.add(BOB)
            await uow.rollback()
            await uow.commit()

        async with unit_of_work() as uow:
            assert await uow.users.get(ALICE.id) == ALICE
            assert await uow.users.get(BOB.id) is None


@run_async
async def test_a_unit_of_work_goes_on_after_a_commit(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        async with unit_of_work() as uow:
            await uow.users.add(ALICE)
            await uow.commit()
            await uow.users.add(BOB)
            await uow.commit()

        async with unit_of_work() as uow:
            assert await uow.users.get(BOB.id) == BOB


@run_async
async def test_two_writers_after_one_version_cannot_both_commit(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, *starting())

        async with unit_of_work() as first, unit_of_work() as second:
            for writer in (first, second):
                assert seqs(await writer.matches.events(MATCH)) == [1]
            await write_and_commit(
                first, appending(every_event()[1:2], after=1, cmd_id="c-1")
            )
            with pytest.raises(VersionConflictError):
                await write_and_commit(
                    second, appending(every_event()[2:3], after=1, cmd_id="c-2")
                )

        assert cmd_ids(await log(unit_of_work)) == [None, "c-1"]


@run_async
async def test_two_writers_of_one_command_cannot_both_commit(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, *starting())

        async with unit_of_work() as first, unit_of_work() as second:
            for writer in (first, second):
                await appending(every_event()[1:2], after=1, cmd_id="c-1")(writer)
            await first.commit()
            with pytest.raises(ConflictError):
                await second.commit()

        assert seqs(await log(unit_of_work)) == [1, 2]


@pytest.mark.parametrize("table", ["users", "sessions", "matches"])
@run_async
async def test_two_writers_of_one_id_cannot_both_commit(
    store: StoreBackend, table: str
) -> None:
    writes: dict[str, Write] = {
        "users": lambda uow: uow.users.add(ALICE),
        "sessions": lambda uow: uow.sessions.add(a_session()),
        "matches": lambda uow: uow.matches.add(a_record()),
    }
    async with (
        store.open() as unit_of_work,
        unit_of_work() as first,
        unit_of_work() as second,
    ):
        await writes[table](first)
        await writes[table](second)
        await first.commit()
        with pytest.raises(DuplicateIdError):
            await second.commit()


@run_async
async def test_a_failed_commit_writes_nothing_of_the_unit_of_work(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, *starting())

        async with unit_of_work() as rival, unit_of_work() as loser:
            await loser.users.add(ALICE)
            await loser.sessions.add(a_session())
            for write in starting(OTHER_MATCH):
                await write(loser)
            await loser.matches.update(a_record(version=2, state=STATES["TURN_START"]))
            await appending(every_event()[1:2], after=1, cmd_id="c-2")(loser)
            await write_and_commit(
                rival, appending(every_event()[2:3], after=1, cmd_id="c-1")
            )
            with pytest.raises(VersionConflictError):
                await loser.commit()

        async with unit_of_work() as uow:
            assert await uow.users.get(ALICE.id) is None
            assert await uow.sessions.get(TokenHash("h-1")) is None
            assert await uow.matches.get(OTHER_MATCH) is None
            assert await uow.matches.get(MATCH) == a_record()
            assert cmd_ids(await uow.matches.events(MATCH)) == [None, "c-1"]


@run_async
async def test_a_failed_commit_leaves_its_unit_of_work_empty(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, *starting())
        async with unit_of_work() as rival, unit_of_work() as loser:
            await appending(every_event()[1:2], after=1, cmd_id="c-2")(loser)
            await write_and_commit(
                rival, appending(every_event()[2:3], after=1, cmd_id="c-1")
            )
            with pytest.raises(VersionConflictError):
                await loser.commit()

            await write_and_commit(loser, lambda uow: uow.users.add(BOB))

        async with unit_of_work() as uow:
            assert await uow.users.get(BOB.id) == BOB
            assert cmd_ids(await uow.matches.events(MATCH)) == [None, "c-1"]


# --------------------------------------------------------------------- unfinished


def a_match(
    match_id: str,
    *,
    minutes: int = 0,
    phase: str = "TURN_START",
    seats: tuple[UserId, UserId] = (ALICE.id, BOB.id),
) -> MatchRecord:
    """Return a match's row, created ``minutes`` after ``NOW``, in ``phase``."""
    white, black = seats
    return replace(
        a_record(MatchId(match_id), state=STATES[phase], version=5),
        seats=Seats(white=white, black=black),
        created_at=NOW + timedelta(minutes=minutes),
    )


def adding(*records: MatchRecord) -> tuple[Write, ...]:
    """Return the writes that add the rows."""

    def add(record: MatchRecord) -> Write:
        return lambda uow: uow.matches.add(record)

    return tuple(add(record) for record in records)


@run_async
async def test_a_store_without_matches_has_none_unfinished(store: StoreBackend) -> None:
    async with store.open() as unit_of_work, unit_of_work() as uow:
        assert await uow.matches.unfinished() == ()
        assert await uow.matches.unfinished(user_id=ALICE.id) == ()


@run_async
async def test_the_unfinished_matches_are_listed_oldest_first(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(
            unit_of_work,
            *adding(
                a_match("m-late", minutes=9),
                a_match("m-over", minutes=1, phase="MATCH_OVER"),
                a_match("m-early", minutes=-5, phase="AWAITING_PLAY"),
                a_match("m-b", minutes=2, phase="GAME_OVER, between games"),
                a_match("m-a", minutes=2, phase="CUBE_OFFERED"),
                a_match("m-new", minutes=3, phase="GAME_OVER, new"),
            ),
        )

        async with unit_of_work() as uow:
            assert await uow.matches.unfinished() == (
                "m-early",
                "m-a",
                "m-b",
                "m-new",
                "m-late",
            )


@run_async
async def test_a_users_unfinished_matches_are_those_where_it_holds_a_seat(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(
            unit_of_work,
            *adding(
                a_match("m-1", minutes=1, seats=(ALICE.id, BOB.id)),
                a_match("m-2", minutes=2, seats=(BOB.id, ALICE.id)),
                a_match("m-3", minutes=3, seats=(BOB.id, BOB.id)),
                a_match("m-4", minutes=4, seats=(ALICE.id, ALICE.id)),
                a_match("m-5", minutes=5, phase="MATCH_OVER"),
            ),
        )

        async with unit_of_work() as uow:
            assert await uow.matches.unfinished(user_id=ALICE.id) == (
                "m-1",
                "m-2",
                "m-4",
            )
            assert await uow.matches.unfinished(user_id=BOB.id) == ("m-1", "m-2", "m-3")
            assert await uow.matches.unfinished(user_id=UserId("nobody")) == ()


@run_async
async def test_a_match_that_ends_is_no_longer_unfinished(store: StoreBackend) -> None:
    playing = a_match("m-1")
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, *adding(playing, a_match("m-2", minutes=1)))

        await commit_writes(
            unit_of_work,
            lambda uow: uow.matches.update(
                replace(playing, state=STATES["MATCH_OVER"])
            ),
        )

        async with unit_of_work() as uow:
            assert await uow.matches.unfinished() == ("m-2",)
            assert await uow.matches.unfinished(user_id=ALICE.id) == ("m-2",)


@run_async
async def test_a_unit_of_work_lists_its_own_writes_and_no_others_before_the_commit(
    store: StoreBackend,
) -> None:
    ending = a_match("m-1")
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, *adding(ending, a_match("m-3", minutes=3)))

        async with unit_of_work() as writer, unit_of_work() as reader:
            await writer.matches.add(a_match("m-2", minutes=2, seats=(BOB.id, BOB.id)))
            await writer.matches.update(replace(ending, state=STATES["MATCH_OVER"]))

            assert await writer.matches.unfinished() == ("m-2", "m-3")
            assert await writer.matches.unfinished(user_id=BOB.id) == ("m-2", "m-3")
            assert await writer.matches.unfinished(user_id=ALICE.id) == ("m-3",)
            assert await reader.matches.unfinished() == ("m-1", "m-3")

            await writer.commit()

            assert await reader.matches.unfinished() == ("m-2", "m-3")


# --------------------------------------------------------------------- history


def entries(*records: MatchRecord) -> tuple[HistoryEntry, ...]:
    """Return the history entries of the rows, in the order given."""
    return tuple(HistoryEntry.of(record) for record in records)


def ids_of(found: tuple[HistoryEntry, ...]) -> list[str]:
    """Return the match ids of the entries."""
    return [entry.match_id for entry in found]


@run_async
async def test_a_user_without_matches_has_an_empty_history(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, *adding(a_match("m-1")))

        async with unit_of_work() as uow:
            assert await uow.matches.history(UserId("nobody"), limit=10) == ()


@run_async
async def test_the_history_lists_the_matches_newest_first_by_start_then_by_id(
    store: StoreBackend,
) -> None:
    rows = (
        a_match("m-old", minutes=-5, phase="MATCH_OVER"),
        a_match("m-b", minutes=2, phase="GAME_OVER, between games"),
        a_match("m-a", minutes=2, phase="CUBE_OFFERED"),
        a_match("m-new", minutes=9, phase="five-point match"),
        a_match("m-money", minutes=1, phase="money game with Jacoby"),
    )
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, *adding(*rows))

        async with unit_of_work() as uow:
            found = await uow.matches.history(ALICE.id, limit=10)

    assert ids_of(found) == ["m-new", "m-b", "m-a", "m-money", "m-old"]
    assert found == entries(rows[3], rows[1], rows[2], rows[4], rows[0])


@run_async
async def test_a_users_history_is_the_matches_where_it_holds_a_seat_once_each(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(
            unit_of_work,
            *adding(
                a_match("m-1", minutes=1, seats=(ALICE.id, BOB.id)),
                a_match("m-2", minutes=2, seats=(BOB.id, ALICE.id)),
                a_match("m-3", minutes=3, seats=(BOB.id, BOB.id)),
                a_match("m-4", minutes=4, seats=(ALICE.id, ALICE.id)),
                a_match("m-5", minutes=5, phase="MATCH_OVER"),
            ),
        )

        async with unit_of_work() as uow:
            alice = await uow.matches.history(ALICE.id, limit=10)
            bob = await uow.matches.history(BOB.id, limit=10)

    assert ids_of(alice) == ["m-5", "m-4", "m-2", "m-1"]
    assert ids_of(bob) == ["m-5", "m-3", "m-2", "m-1"]


@run_async
async def test_a_cursor_pages_the_history_without_a_gap_or_a_repeat(
    store: StoreBackend,
) -> None:
    rows = tuple(a_match(f"m-{n}", minutes=n // 2) for n in range(7))
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, *adding(*rows))

        pages: list[list[str]] = []
        before: HistoryCursor | None = None
        while True:
            async with unit_of_work() as uow:
                page = await uow.matches.history(ALICE.id, limit=3, before=before)
            if not page:
                break
            pages.append(ids_of(page))
            before = page[-1].cursor

    assert pages == [["m-6", "m-5", "m-4"], ["m-3", "m-2", "m-1"], ["m-0"]]


@run_async
async def test_a_match_started_between_two_pages_shifts_neither(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(
            unit_of_work,
            *adding(a_match("m-1", minutes=1), a_match("m-2", minutes=2)),
        )
        async with unit_of_work() as uow:
            (first,) = await uow.matches.history(ALICE.id, limit=1)

        await commit_writes(unit_of_work, *adding(a_match("m-3", minutes=3)))

        async with unit_of_work() as uow:
            second = await uow.matches.history(ALICE.id, limit=5, before=first.cursor)

    assert first.match_id == "m-2"
    assert ids_of(second) == ["m-1"]


@run_async
async def test_a_history_page_lists_at_least_one_match(store: StoreBackend) -> None:
    async with store.open() as unit_of_work, unit_of_work() as uow:
        with pytest.raises(ValueError, match="at least one"):
            await uow.matches.history(ALICE.id, limit=0)


@run_async
async def test_an_entry_follows_its_match_when_the_match_is_updated(
    store: StoreBackend,
) -> None:
    playing = a_match("m-1", phase="five-point match")
    over = replace(playing, state=STATES["MATCH_OVER"], updated_at=LATER)
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, *adding(playing))
        async with unit_of_work() as uow:
            (before,) = await uow.matches.history(ALICE.id, limit=5)

        await commit_writes(unit_of_work, lambda uow: uow.matches.update(over))

        async with unit_of_work() as uow:
            (after,) = await uow.matches.history(ALICE.id, limit=5)
            (for_bob,) = await uow.matches.history(BOB.id, limit=5)

    assert before == entries(playing)[0]
    assert before.winner is None
    assert after == for_bob == entries(over)[0]
    assert after.winner is not None
    assert after.started_at == before.started_at
    assert after.updated_at == LATER


@run_async
async def test_a_unit_of_work_lists_its_own_matches_and_no_others_before_the_commit(
    store: StoreBackend,
) -> None:
    older = a_match("m-1", minutes=1)
    newer = a_match("m-3", minutes=3)
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, *adding(older, newer))

        async with unit_of_work() as writer, unit_of_work() as reader:
            added = a_match("m-2", minutes=2)
            ended = replace(newer, state=STATES["MATCH_OVER"], updated_at=LATER)
            await writer.matches.add(added)
            await writer.matches.update(ended)

            assert await writer.matches.history(ALICE.id, limit=2) == entries(
                ended, added
            )
            assert await writer.matches.history(
                ALICE.id, limit=5, before=HistoryEntry.of(ended).cursor
            ) == entries(added, older)
            assert await reader.matches.history(ALICE.id, limit=5) == entries(
                newer, older
            )

            await writer.commit()

            assert await reader.matches.history(ALICE.id, limit=5) == entries(
                ended, added, older
            )


# --------------------------------------------------------------------- round trips


@run_async
async def test_every_event_type_reads_back_equal(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(
            unit_of_work,
            *starting(),
            appending(every_event(), after=1, cmd_id="c-1"),
        )

        read = await log(unit_of_work)

        assert tuple(recorded.event for recorded in read[1:]) == every_event()
        assert [type(recorded.event) for recorded in read[1:]] == [
            type(event) for event in every_event()
        ]


@pytest.mark.parametrize("phase", list(STATES))
@run_async
async def test_states_of_every_phase_read_back_equal(
    store: StoreBackend, phase: str
) -> None:
    record = a_record(state=STATES[phase], version=9)
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, lambda uow: uow.matches.add(record))

        async with unit_of_work() as uow:
            assert await uow.matches.get(MATCH) == record


# --------------------------------------------------------------------- exhibitions


def an_exhibition(
    match_id: str, *, minutes: int = 0, phase: str = "TURN_START"
) -> MatchRecord:
    """Return the row of a match between two bots, which Alice started."""
    return replace(
        a_match(match_id, minutes=minutes, phase=phase),
        seats=Seats(white=UserId("bot-random"), black=UserId("bot-heuristic")),
        exhibition_by=ALICE.id,
    )


def match_ids(found: tuple[MatchRecord, ...]) -> list[str]:
    """Return the match ids of the rows."""
    return [record.match_id for record in found]


@run_async
async def test_an_exhibitions_starter_is_stored_with_its_row(
    store: StoreBackend,
) -> None:
    exhibition = an_exhibition("m-1")
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, *adding(exhibition, a_match("m-2")))

        async with unit_of_work() as uow:
            read = await uow.matches.get(MatchId("m-1"))
            other = await uow.matches.get(MatchId("m-2"))

    assert read == exhibition
    assert read is not None
    assert read.exhibition_by == ALICE.id
    assert read.is_exhibition
    assert other is not None
    assert other.exhibition_by is None
    assert not other.is_exhibition


@run_async
async def test_the_exhibitions_are_listed_newest_first_and_only_they_are(
    store: StoreBackend,
) -> None:
    rows = (
        an_exhibition("m-old", minutes=-5, phase="MATCH_OVER"),
        an_exhibition("m-b", minutes=2),
        an_exhibition("m-a", minutes=2),
        an_exhibition("m-new", minutes=9),
    )
    async with store.open() as unit_of_work:
        await commit_writes(
            unit_of_work, *adding(*rows, a_match("m-guest", minutes=20))
        )

        async with unit_of_work() as uow:
            every = await uow.matches.exhibitions(limit=10)
            two = await uow.matches.exhibitions(limit=2)

    assert match_ids(every) == ["m-new", "m-b", "m-a", "m-old"]
    assert every == (rows[3], rows[1], rows[2], rows[0])
    assert match_ids(two) == ["m-new", "m-b"]


@run_async
async def test_a_store_without_exhibitions_lists_none_and_refuses_a_limit_below_one(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work, unit_of_work() as uow:
        assert await uow.matches.exhibitions(limit=5) == ()
        with pytest.raises(ValueError, match="at least one"):
            await uow.matches.exhibitions(limit=0)


@run_async
async def test_a_unit_of_work_lists_its_own_staged_exhibitions_before_its_commit(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(
            unit_of_work,
            *adding(an_exhibition("m-1", minutes=1), an_exhibition("m-2", minutes=2)),
        )

        async with unit_of_work() as uow:
            await uow.matches.add(an_exhibition("m-3", minutes=3))
            ended = replace(
                an_exhibition("m-1", minutes=1), state=STATES["MATCH_OVER"], version=9
            )
            await uow.matches.update(ended)

            staged = await uow.matches.exhibitions(limit=2)
            async with unit_of_work() as other:
                outside = await other.matches.exhibitions(limit=5)

    assert match_ids(staged) == ["m-3", "m-2"]
    assert match_ids(outside) == ["m-2", "m-1"]
    assert outside[1].state == an_exhibition("m-1").state


@run_async
async def test_a_staged_update_of_an_exhibition_replaces_its_stored_row_in_the_list(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await commit_writes(unit_of_work, *adding(an_exhibition("m-1", minutes=1)))

        async with unit_of_work() as uow:
            ended = replace(
                an_exhibition("m-1", minutes=1), state=STATES["MATCH_OVER"], version=9
            )
            await uow.matches.update(ended)

            (found,) = await uow.matches.exhibitions(limit=5)

    assert found == ended
