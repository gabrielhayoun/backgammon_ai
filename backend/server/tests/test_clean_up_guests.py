"""Cleaning up the guests that never played and whose sessions are long gone (BG-52).

The use case over the real in-memory store, with a manual clock. What the stores must do
with the guests is the repository contract suite's business; here are the choice of the
guests and the report.
"""

import asyncio
from datetime import timedelta

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from server_builders import NOW, RANDOM, a_user, created, run_async
from server_fakes import CountingIds, ManualClock

from backgammon_server.application import (
    CleanUpGuests,
    CleanUpReport,
    CreateGuest,
    MatchId,
    MatchRecord,
    Seats,
    Session,
    SessionPolicy,
    TokenHash,
    UserId,
)
from backgammon_server.infrastructure.memory import InMemoryDatabase
from backgammon_server.infrastructure.tokens import Sha256SessionHasher

DAY = timedelta(days=1)
RETENTION = 30 * DAY


class Rig:
    """An empty in-memory store and the use cases of the clean-up around it."""

    def __init__(self) -> None:
        self.database = InMemoryDatabase(users=[RANDOM])
        self.clock = ManualClock(NOW)
        self.create_guest = CreateGuest(
            unit_of_work=self.database.unit_of_work,
            clock=self.clock,
            ids=CountingIds(),
            hasher=Sha256SessionHasher(),
            policy=SessionPolicy(lifetime=30 * DAY, renewal=DAY),
        )
        self.clean_up = CleanUpGuests(
            unit_of_work=self.database.unit_of_work,
            clock=self.clock,
            retention=RETENTION,
        )

    async def guest_with_a_match(self) -> UserId:
        """Create a guest that holds a seat in a match against the Random bot."""
        guest = await self.create_guest.execute()
        user_id = guest.principal.user_id
        async with self.database.unit_of_work() as uow:
            await uow.matches.add(
                MatchRecord(
                    match_id=MatchId(f"match-of-{user_id}"),
                    seats=Seats(white=user_id, black=RANDOM.id),
                    state=created(),
                    version=1,
                    created_at=NOW,
                    updated_at=NOW,
                )
            )
            await uow.commit()
        return user_id

    async def known(self, user_id: UserId) -> bool:
        async with self.database.unit_of_work() as uow:
            return await uow.users.get(user_id) is not None


@pytest.mark.parametrize("retention", [timedelta(0), timedelta(seconds=-1)])
def test_the_retention_must_be_positive(retention: timedelta) -> None:
    rig = Rig()

    with pytest.raises(ValueError, match="retention of a guest is a positive time"):
        CleanUpGuests(
            unit_of_work=rig.database.unit_of_work, clock=rig.clock, retention=retention
        )


@run_async
async def test_a_guest_that_never_played_goes_once_its_session_is_old_enough() -> None:
    rig = Rig()
    guest = await rig.create_guest.execute()
    rig.clock.advance(30 * DAY + RETENTION + timedelta(seconds=1))

    report = await rig.clean_up.execute()

    assert report == CleanUpReport(
        guests=1, sessions=1, cutoff=rig.clock.now() - RETENTION
    )
    assert not await rig.known(guest.principal.user_id)
    async with rig.database.unit_of_work() as uow:
        assert await uow.sessions.get(guest.session.token_hash) is None


@pytest.mark.parametrize(
    ("since_creation", "removed"),
    [
        (59 * DAY, 0),
        (60 * DAY, 0),
        (60 * DAY + timedelta(seconds=1), 1),
        (90 * DAY, 1),
    ],
    ids=["29 days after expiry", "exactly the retention", "a second more", "60 days"],
)
@run_async
async def test_the_retention_counts_from_the_day_the_session_expired(
    since_creation: timedelta, removed: int
) -> None:
    rig = Rig()
    await rig.create_guest.execute()
    rig.clock.advance(since_creation)

    report = await rig.clean_up.execute()

    assert report.guests == removed


@run_async
async def test_a_guest_with_a_session_in_use_is_never_removed() -> None:
    rig = Rig()
    guest = await rig.create_guest.execute()
    rig.clock.advance(100 * DAY)

    assert (await rig.clean_up.execute()).guests == 1

    other = await rig.create_guest.execute()
    rig.clock.advance(10 * DAY)

    assert (await rig.clean_up.execute()).guests == 0
    assert await rig.known(other.principal.user_id)
    assert not await rig.known(guest.principal.user_id)


@run_async
async def test_a_guest_with_a_match_is_never_removed_however_old_its_sessions() -> None:
    rig = Rig()
    played = await rig.guest_with_a_match()
    idle = await rig.create_guest.execute()
    rig.clock.advance(1_000 * DAY)

    report = await rig.clean_up.execute()

    assert (report.guests, report.sessions) == (1, 1)
    assert await rig.known(played)
    assert not await rig.known(idle.principal.user_id)
    async with rig.database.unit_of_work() as uow:
        assert await uow.matches.get(MatchId(f"match-of-{played}")) is not None


@run_async
async def test_a_bot_is_never_removed() -> None:
    rig = Rig()
    rig.clock.advance(1_000 * DAY)

    report = await rig.clean_up.execute()

    assert (report.guests, report.sessions) == (0, 0)
    assert await rig.known(RANDOM.id)


@run_async
async def test_the_cutoff_is_the_retention_before_now() -> None:
    rig = Rig()

    report = await rig.clean_up.execute()

    assert report.cutoff == NOW - RETENTION


@run_async
async def test_running_the_clean_up_again_removes_nothing_more() -> None:
    rig = Rig()
    await rig.create_guest.execute()
    rig.clock.advance(365 * DAY)

    first = await rig.clean_up.execute()
    second = await rig.clean_up.execute()

    assert (first.guests, second.guests) == (1, 0)


# --------------------------------------------------------------------- a property


@settings(deadline=None, max_examples=60)
@given(
    population=st.lists(
        st.tuples(
            st.booleans(),
            st.lists(st.integers(min_value=-120, max_value=40), max_size=3),
        ),
        max_size=12,
    )
)
def test_exactly_the_guests_without_a_match_or_a_recent_session_are_removed(
    population: list[tuple[bool, list[int]]],
) -> None:
    """Each guest: whether it has a match, and when its sessions expire, in days."""

    async def scenario() -> None:
        database = InMemoryDatabase(users=[RANDOM])
        clock = ManualClock(NOW)
        async with database.unit_of_work() as uow:
            for number, (played, expiries) in enumerate(population):
                user = a_user(f"guest-{number}")
                await uow.users.add(user)
                for index, days in enumerate(expiries):
                    expires_at = NOW + days * DAY
                    await uow.sessions.add(
                        Session(
                            token_hash=TokenHash(f"h-{number}-{index}"),
                            user_id=user.id,
                            created_at=expires_at - DAY,
                            expires_at=expires_at,
                        )
                    )
                if played:
                    await uow.matches.add(
                        MatchRecord(
                            match_id=MatchId(f"m-{number}"),
                            seats=Seats(white=user.id, black=RANDOM.id),
                            state=created(),
                            version=1,
                            created_at=NOW,
                            updated_at=NOW,
                        )
                    )
            await uow.commit()

        report = await CleanUpGuests(
            unit_of_work=database.unit_of_work, clock=clock, retention=RETENTION
        ).execute()

        cutoff = NOW - RETENTION
        idle = {
            f"guest-{number}"
            for number, (played, expiries) in enumerate(population)
            if not played and all(NOW + days * DAY < cutoff for days in expiries)
        }
        async with database.unit_of_work() as uow:
            left = {
                f"guest-{number}"
                for number in range(len(population))
                if await uow.users.get(UserId(f"guest-{number}")) is not None
            }
            assert await uow.users.get(RANDOM.id) is not None
        everyone = {f"guest-{number}" for number in range(len(population))}
        assert left == everyone - idle
        assert report.guests == len(idle)
        assert report.sessions == sum(
            len(expiries)
            for number, (_, expiries) in enumerate(population)
            if f"guest-{number}" in idle
        )

    asyncio.run(scenario())
