"""Starting and listing exhibitions: two bots, the limits, the guards (spec BG-67).

U003: each seat is checked through the catalogue, the difficulties are stored, and the
limits (the arena open and not full, one exhibition per guest, the paid ones) are
checked one start at a time. The agents here wait for the test, so an exhibition stays
in progress until the test says otherwise.
"""

import asyncio
from dataclasses import replace
from datetime import timedelta

import pytest
from server_arena import (
    ALICE,
    BOB,
    CAROL,
    HAIKU,
    HEURISTIC,
    OPUS,
    RANDOM,
    ArenaRig,
    between,
    guest,
)
from server_builders import match_over, run_async
from server_fakes import FakeCatalogue
from server_sessions import GatedAgent, assert_no_tasks_left

from backgammon_protocol import PROTOCOL_VERSION
from backgammon_server.application import (
    DEFAULT_ARENA_MATCHES,
    DEFAULT_PAID_EXHIBITIONS,
    EXHIBITION_ACTIVE_WITHIN,
    MAX_EXHIBITION_LIMIT,
    BotNotFoundError,
    BotUnavailableError,
    ExhibitionLimits,
    MatchId,
    MatchSessionClosedError,
    RoleRequiredError,
    TooManyMatchesError,
    UserId,
)
from backgammon_server.application.matches import MatchRecord

assert PROTOCOL_VERSION == 2  # the arena adds no breaking change (spec BG-67, Q006)


def waiting_agents() -> dict[UserId, GatedAgent]:
    """Agents that think until the test answers: no exhibition plays by itself."""
    return {bot: GatedAgent() for bot in (RANDOM.id, HEURISTIC.id, OPUS.id, HAIKU.id)}


async def an_arena(limits: ExhibitionLimits | None = None) -> ArenaRig:
    rig = ArenaRig(agents=waiting_agents(), limits=limits)
    return await rig.seed()


async def row(rig: ArenaRig, match_id: MatchId) -> MatchRecord:
    record = await rig.harness.record(match_id)
    assert record is not None
    return record


async def finish(rig: ArenaRig, match_id: MatchId) -> None:
    """End a match the way the store sees it: its row says the match is over."""
    record = await row(rig, match_id)
    async with rig.harness.database.unit_of_work() as uow:
        await uow.matches.update(replace(record, state=match_over()))
        await uow.commit()


# --------------------------------------------------------------------- starting


@run_async
async def test_a_guest_starts_a_match_between_two_bots_which_the_arena_flags() -> None:
    rig = await an_arena()

    shown = await rig.exhibit()

    record = await row(rig, shown.entry.match_id)
    assert record.exhibition_by == ALICE.id
    assert record.is_exhibition
    assert (record.seats.white, record.seats.black) == (RANDOM.id, HEURISTIC.id)
    assert (shown.white.user_id, shown.black.user_id) == (RANDOM.id, HEURISTIC.id)
    assert shown.entry.length == 3
    assert not shown.paid
    assert not shown.finished
    assert record.version == 1
    await rig.sessions.close()


@run_async
async def test_the_start_is_published_and_its_session_is_live() -> None:
    rig = await an_arena()

    shown = await rig.exhibit()

    published = rig.harness.publisher.published
    assert [match for match, _ in published] == [shown.entry.match_id]
    assert rig.sessions.active == {shown.entry.match_id}
    await rig.sessions.close()
    assert_no_tasks_left()


@run_async
async def test_the_same_bot_may_hold_both_seats() -> None:
    rig = await an_arena()

    shown = await rig.exhibit(white=RANDOM.id, black=RANDOM.id)

    assert shown.white == shown.black
    await rig.sessions.close()


@run_async
async def test_each_seat_keeps_the_difficulty_its_bot_offers_or_its_default() -> None:
    rig = await an_arena(ExhibitionLimits(paid=5, matches=5))

    chosen = await rig.start.execute(
        guest(ALICE), between(OPUS.id, HAIKU.id, white_difficulty="hard")
    )
    ignored = await rig.start.execute(
        guest(BOB), between(RANDOM.id, OPUS.id, white_difficulty="hard")
    )

    seats = (await row(rig, chosen.entry.match_id)).seats
    assert (seats.white_difficulty, seats.black_difficulty) == ("hard", "medium")
    seats = (await row(rig, ignored.entry.match_id)).seats
    assert (seats.white_difficulty, seats.black_difficulty) == (None, "medium")
    await rig.sessions.close()


@pytest.mark.parametrize(
    ("white", "black"),
    [(OPUS.id, RANDOM.id), (RANDOM.id, HAIKU.id), (OPUS.id, HAIKU.id)],
    ids=["white-paid", "black-paid", "both-paid"],
)
@run_async
async def test_an_exhibition_with_a_paid_seat_is_flagged_paid(
    white: UserId, black: UserId
) -> None:
    rig = await an_arena()

    shown = await rig.exhibit(white=white, black=black)

    assert shown.paid
    await rig.sessions.close()


@run_async
async def test_only_a_person_with_the_player_role_starts_an_exhibition() -> None:
    rig = await an_arena()

    with pytest.raises(RoleRequiredError, match="is a bot"):
        await rig.exhibit(guest(RANDOM))
    assert rig.harness.publisher.published == []


@run_async
async def test_a_bot_the_catalogue_does_not_know_is_refused() -> None:
    rig = await an_arena()

    with pytest.raises(BotNotFoundError, match="no built-in bot has id bot-nope"):
        await rig.exhibit(white=UserId("bot-nope"))


@run_async
async def test_a_bot_that_cannot_play_is_refused_and_nothing_is_stored() -> None:
    rig = ArenaRig(agents=waiting_agents(), unavailable=(OPUS.id,))
    await rig.seed()

    with pytest.raises(BotUnavailableError, match="is not available now"):
        await rig.exhibit(black=OPUS.id)

    assert rig.harness.publisher.published == []
    async with rig.harness.database.unit_of_work() as uow:
        assert await uow.matches.exhibitions(limit=5) == ()


@pytest.mark.parametrize(
    "listed", [ALICE.id, UserId("bot-ghost")], ids=["not-a-bot", "no-user"]
)
@run_async
async def test_a_catalogue_entry_without_a_bot_user_is_refused(listed: UserId) -> None:
    rig = ArenaRig(catalogue=FakeCatalogue(RANDOM.id, listed))
    await rig.seed()

    with pytest.raises(BotNotFoundError, match=f"no bot has id {listed}"):
        await rig.exhibit(white=RANDOM.id, black=listed)


# --------------------------------------------------------------------- limits


@run_async
async def test_the_arena_is_closed_when_it_holds_no_match() -> None:
    rig = await an_arena(ExhibitionLimits(matches=0))

    with pytest.raises(TooManyMatchesError, match="the arena is closed"):
        await rig.exhibit()


@run_async
async def test_the_arena_holds_so_many_exhibitions_in_progress_and_no_more() -> None:
    rig = await an_arena(ExhibitionLimits(matches=2))
    await rig.exhibit(guest(ALICE))
    await rig.exhibit(guest(BOB))

    with pytest.raises(TooManyMatchesError, match="already holds 2 exhibitions"):
        await rig.exhibit(guest(CAROL))
    await rig.sessions.close()


@run_async
async def test_a_guest_has_one_exhibition_in_progress() -> None:
    rig = await an_arena(ExhibitionLimits(matches=5))
    await rig.exhibit(guest(ALICE))

    with pytest.raises(TooManyMatchesError, match="already has an exhibition"):
        await rig.exhibit(guest(ALICE))
    await rig.exhibit(guest(BOB))
    await rig.sessions.close()


@run_async
async def test_a_finished_exhibition_leaves_its_place() -> None:
    rig = await an_arena(ExhibitionLimits(matches=1))
    first = await rig.exhibit(guest(ALICE))

    await finish(rig, first.entry.match_id)

    second = await rig.exhibit(guest(ALICE))
    assert second.entry.match_id != first.entry.match_id
    await rig.sessions.close()


@run_async
async def test_a_silent_exhibition_stops_holding_its_place() -> None:
    rig = await an_arena(ExhibitionLimits(matches=1))
    await rig.exhibit(guest(ALICE))

    rig.harness.clock.advance(EXHIBITION_ACTIVE_WITHIN + timedelta(seconds=1))

    await rig.exhibit(guest(ALICE))
    await rig.sessions.close()


@run_async
async def test_only_so_many_exhibitions_with_a_paid_seat_play_at_once() -> None:
    rig = await an_arena(ExhibitionLimits(matches=5, paid=1))
    await rig.exhibit(guest(ALICE), white=OPUS.id, black=HAIKU.id)

    with pytest.raises(TooManyMatchesError, match="with a paid model"):
        await rig.exhibit(guest(BOB), white=HAIKU.id)
    await rig.exhibit(guest(BOB))
    await rig.sessions.close()


@run_async
async def test_no_paid_exhibition_plays_when_the_arena_allows_none() -> None:
    rig = await an_arena(ExhibitionLimits(paid=0))

    with pytest.raises(TooManyMatchesError, match="with a paid model"):
        await rig.exhibit(white=OPUS.id)
    await rig.exhibit()
    await rig.sessions.close()


@run_async
async def test_two_starts_at_once_by_one_guest_make_one_exhibition() -> None:
    rig = await an_arena(ExhibitionLimits(matches=5))

    results = await asyncio.gather(
        rig.exhibit(guest(ALICE)), rig.exhibit(guest(ALICE)), return_exceptions=True
    )

    assert sum(isinstance(result, TooManyMatchesError) for result in results) == 1
    async with rig.harness.database.unit_of_work() as uow:
        assert len(await uow.matches.exhibitions(limit=5)) == 1
    await rig.sessions.close()


@run_async
async def test_a_start_after_the_server_stops_leaves_the_match_stored() -> None:
    rig = await an_arena()
    await rig.sessions.close()

    with pytest.raises(MatchSessionClosedError):
        await rig.exhibit()

    async with rig.harness.database.unit_of_work() as uow:
        assert len(await uow.matches.exhibitions(limit=5)) == 1


def test_the_limits_defaults_and_their_checks() -> None:
    limits = ExhibitionLimits()
    assert (limits.matches, limits.paid) == (
        DEFAULT_ARENA_MATCHES,
        DEFAULT_PAID_EXHIBITIONS,
    )
    assert limits.per_guest == 1
    assert limits.active_within == EXHIBITION_ACTIVE_WITHIN
    with pytest.raises(ValueError, match="a count from 0"):
        ExhibitionLimits(matches=-1)
    with pytest.raises(ValueError, match="a positive time"):
        ExhibitionLimits(active_within=timedelta(0))


# --------------------------------------------------------------------- listing


@run_async
async def test_the_list_holds_the_live_and_the_finished_exhibitions_newest_first() -> (
    None
):
    rig = await an_arena(ExhibitionLimits(matches=5, paid=5))
    first = await rig.exhibit(guest(ALICE))
    rig.harness.clock.advance(timedelta(minutes=1))
    second = await rig.exhibit(guest(BOB), white=OPUS.id)
    await finish(rig, first.entry.match_id)
    await rig.sessions.close()

    listed = await rig.list.execute()

    assert [shown.entry.match_id for shown in listed] == [
        second.entry.match_id,
        first.entry.match_id,
    ]
    assert [shown.paid for shown in listed] == [True, False]
    assert [shown.finished for shown in listed] == [False, True]
    assert (listed[0].white.display_name, listed[0].black.display_name) == (
        OPUS.display_name,
        HEURISTIC.display_name,
    )
    assert [shown.entry.match_id for shown in await rig.list.execute(limit=1)] == [
        second.entry.match_id
    ]


@run_async
async def test_a_list_without_exhibitions_is_empty_and_its_limit_is_bounded() -> None:
    rig = await an_arena()

    assert await rig.list.execute() == ()
    for limit in (0, MAX_EXHIBITION_LIMIT + 1):
        with pytest.raises(ValueError, match="a list holds 1 to 50"):
            await rig.list.execute(limit=limit)
