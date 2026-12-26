"""The commentary part of the repository contract suite (spec BG-66, U002).

Every store behind the ports keeps a command's commentary beside the first event the
command recorded, in the unit of work of the events: it reads back with the event, a
unit of work reads its own, no other sees it before the commit, and a rollback drops it.
The suite runs once per backend of ``server_stores.BACKENDS``.
"""

from datetime import timedelta

import pytest
from server_builders import ALICE, BOB, NOW, created, run_async
from server_stores import BACKENDS, StoreBackend, every_event

from backgammon_engine import Event, MatchCreated, SeatId, Side
from backgammon_server.application.commentary import Commentary, Remark
from backgammon_server.application.ids import CmdId, MatchId, UserId
from backgammon_server.application.matches import MatchRecord, RecordedEvent, Seats
from backgammon_server.application.ports import UnitOfWork, UnitOfWorkFactory

MATCH = MatchId("m-1")
OTHER = MatchId("m-2")
LATER = NOW + timedelta(minutes=1)
BOT = UserId("bot-claude-opus-5-5")
CREATION: Event = MatchCreated(
    settings=created().settings, white=SeatId("alice"), black=SeatId("bob")
)
EVENTS = every_event()


@pytest.fixture(params=BACKENDS, ids=lambda backend: backend.name)
def store(request: pytest.FixtureRequest) -> StoreBackend:
    backend: StoreBackend = request.param
    return backend


def remark(
    text: str = "Making my five-point.",
    *,
    kind: str = "comment",
    author: UserId = BOT,
    side: Side = Side.BLACK,
) -> Remark:
    return Remark(author=author, side=side, kind=kind, text=text)  # type: ignore[arg-type]


async def start(uow: UnitOfWork, match_id: MatchId = MATCH) -> None:
    """Create a match with its creation event."""
    await uow.matches.add(
        MatchRecord(
            match_id=match_id,
            seats=Seats(white=ALICE.id, black=BOB.id),
            state=created(),
            version=1,
            created_at=NOW,
            updated_at=NOW,
        )
    )
    await uow.matches.append(
        match_id, (CREATION,), expected_version=0, cmd_id=None, recorded_at=NOW
    )


async def append(  # noqa: PLR0913 (a test helper's parts, all keyword-only but two)
    uow: UnitOfWork,
    events: tuple[Event, ...],
    *,
    after: int,
    cmd_id: str,
    remarks: tuple[Remark, ...] = (),
    match_id: MatchId = MATCH,
) -> tuple[RecordedEvent, ...]:
    return await uow.matches.append(
        match_id,
        events,
        expected_version=after,
        cmd_id=CmdId(cmd_id),
        recorded_at=LATER,
        remarks=remarks,
    )


async def started(unit_of_work: UnitOfWorkFactory) -> None:
    async with unit_of_work() as uow:
        await start(uow)
        await uow.commit()


def said(
    seq: int, text: str = "Making my five-point.", kind: str = "comment"
) -> Commentary:
    return Commentary(
        seq=seq,
        author=BOT,
        side=Side.BLACK,
        kind=kind,  # type: ignore[arg-type]
        text=text,
    )


@run_async
async def test_a_commands_remark_is_stored_beside_the_first_event_it_recorded(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await started(unit_of_work)
        async with unit_of_work() as uow:
            recorded = await append(
                uow, EVENTS[4:7], after=1, cmd_id="c-1", remarks=(remark(),)
            )
            await uow.commit()

        assert [event.seq for event in recorded] == [2, 3, 4]
        assert recorded[0].commentary == (said(2),)
        assert recorded[1].commentary == recorded[2].commentary == ()
        async with unit_of_work() as uow:
            whole = await uow.matches.events(MATCH)
            assert whole[1:] == recorded
            assert whole[0].commentary == ()


@run_async
async def test_events_without_a_remark_carry_no_commentary(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        await started(unit_of_work)
        async with unit_of_work() as uow:
            recorded = await append(uow, EVENTS[4:6], after=1, cmd_id="c-1")
            await uow.commit()

        assert all(event.commentary == () for event in recorded)
        async with unit_of_work() as uow:
            assert all(
                event.commentary == () for event in await uow.matches.events(MATCH)
            )


@run_async
async def test_the_events_after_a_seq_come_with_their_commentary(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await started(unit_of_work)
        async with unit_of_work() as uow:
            await append(
                uow, EVENTS[4:5], after=1, cmd_id="c-1", remarks=(remark("a"),)
            )
            await append(
                uow, EVENTS[5:6], after=2, cmd_id="c-2", remarks=(remark("b"),)
            )
            await append(uow, EVENTS[6:7], after=3, cmd_id="c-3")
            await uow.commit()

        async with unit_of_work() as uow:
            tail = await uow.matches.events(MATCH, after=2)
            assert [(event.seq, event.commentary) for event in tail] == [
                (3, (said(3, "b"),)),
                (4, ()),
            ]
            whole = await uow.matches.events(MATCH)
            assert [event.commentary for event in whole] == [
                (),
                (said(2, "a"),),
                (said(3, "b"),),
                (),
            ]


@run_async
async def test_a_commands_events_come_with_its_commentary(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        await started(unit_of_work)
        async with unit_of_work() as uow:
            first = await append(
                uow, EVENTS[4:6], after=1, cmd_id="c-1", remarks=(remark("a"),)
            )
            assert await uow.matches.command_events(MATCH, CmdId("c-1")) == first
            await uow.commit()
        async with unit_of_work() as uow:
            second = await append(uow, EVENTS[6:7], after=3, cmd_id="c-2")
            await uow.commit()

        async with unit_of_work() as uow:
            found = await uow.matches.command_events(MATCH, CmdId("c-1"))
            assert found == first
            assert found[0].commentary == (said(2, "a"),)
            assert await uow.matches.command_events(MATCH, CmdId("c-2")) == second


@run_async
async def test_a_command_may_carry_remarks_of_several_authors_and_kinds(
    store: StoreBackend,
) -> None:
    other = UserId("bot-td-2ply")
    remarks = (
        remark("Claude is resting.", kind="notice"),
        remark("Hit loose."),
        remark("TD 2-ply: wins 55%, gammon 12%", kind="analysis", author=other),
    )
    async with store.open() as unit_of_work:
        await started(unit_of_work)
        async with unit_of_work() as uow:
            recorded = await append(
                uow, EVENTS[4:5], after=1, cmd_id="c-1", remarks=remarks
            )
            await uow.commit()

        async with unit_of_work() as uow:
            (event,) = await uow.matches.events(MATCH, after=1)
            assert event == recorded[0]
            assert {
                (line.author, line.kind, line.text) for line in event.commentary
            } == {
                (BOT, "notice", "Claude is resting."),
                (BOT, "comment", "Hit loose."),
                (other, "analysis", "TD 2-ply: wins 55%, gammon 12%"),
            }
            assert {line.seq for line in event.commentary} == {2}


@run_async
async def test_two_remarks_of_one_author_and_kind_for_one_event_are_refused(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await started(unit_of_work)
        async with unit_of_work() as uow:
            with pytest.raises(ValueError, match="one remark of each kind"):
                await append(
                    uow,
                    EVENTS[4:5],
                    after=1,
                    cmd_id="c-1",
                    remarks=(remark("a"), remark("b")),
                )
            assert (await uow.matches.events(MATCH))[-1].seq == 1


@run_async
async def test_a_unit_of_work_reads_its_own_commentary_and_no_other_does_before_commit(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await started(unit_of_work)
        async with unit_of_work() as writer:
            await append(
                writer, EVENTS[4:5], after=1, cmd_id="c-1", remarks=(remark(),)
            )

            assert (await writer.matches.events(MATCH, after=1))[0].commentary == (
                said(2),
            )
            assert await writer.matches.recent_commentary(MATCH, limit=5) == (said(2),)
            async with unit_of_work() as reader:
                assert await reader.matches.events(MATCH, after=1) == ()
                assert await reader.matches.recent_commentary(MATCH, limit=5) == ()

            await writer.commit()

        async with unit_of_work() as reader:
            assert await reader.matches.recent_commentary(MATCH, limit=5) == (said(2),)


@run_async
async def test_a_rollback_and_leaving_without_a_commit_drop_the_commentary(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await started(unit_of_work)
        async with unit_of_work() as uow:
            await append(uow, EVENTS[4:5], after=1, cmd_id="c-1", remarks=(remark(),))
            await uow.rollback()
            assert await uow.matches.recent_commentary(MATCH, limit=5) == ()
        async with unit_of_work() as uow:
            await append(uow, EVENTS[4:5], after=1, cmd_id="c-2", remarks=(remark(),))

        async with unit_of_work() as uow:
            assert await uow.matches.recent_commentary(MATCH, limit=5) == ()
            assert [event.seq for event in await uow.matches.events(MATCH)] == [1]


@run_async
async def test_the_recent_commentary_is_the_last_lines_in_the_order_of_the_log(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await started(unit_of_work)
        async with unit_of_work() as uow:
            for index in range(5):
                await append(
                    uow,
                    EVENTS[4:5],
                    after=index + 1,
                    cmd_id=f"c-{index}",
                    remarks=(remark(f"line {index}"),),
                )
            await uow.commit()
        async with unit_of_work() as uow:
            await append(
                uow, EVENTS[4:5], after=6, cmd_id="c-5", remarks=(remark("line 5"),)
            )

            assert [
                line.text
                for line in await uow.matches.recent_commentary(MATCH, limit=3)
            ] == [
                "line 3",
                "line 4",
                "line 5",
            ]
            assert [
                line.seq
                for line in await uow.matches.recent_commentary(MATCH, limit=99)
            ] == [
                2,
                3,
                4,
                5,
                6,
                7,
            ]


@run_async
async def test_the_recent_commentary_is_one_matchs_and_an_unknown_match_has_none(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        async with unit_of_work() as uow:
            await start(uow)
            await start(uow, OTHER)
            await append(
                uow, EVENTS[4:5], after=1, cmd_id="c-1", remarks=(remark("mine"),)
            )
            await append(
                uow,
                EVENTS[4:5],
                after=1,
                cmd_id="c-1",
                remarks=(remark("theirs"),),
                match_id=OTHER,
            )
            await uow.commit()

        async with unit_of_work() as uow:
            assert [
                line.text
                for line in await uow.matches.recent_commentary(MATCH, limit=9)
            ] == ["mine"]
            assert await uow.matches.recent_commentary(MatchId("nope"), limit=9) == ()


@pytest.mark.parametrize("limit", [0, -1])
@run_async
async def test_the_recent_commentary_asks_for_at_least_one_line(
    store: StoreBackend, limit: int
) -> None:
    async with store.open() as unit_of_work, unit_of_work() as uow:
        with pytest.raises(ValueError, match="at least one"):
            await uow.matches.recent_commentary(MATCH, limit=limit)
