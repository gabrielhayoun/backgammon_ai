"""Who may watch and read an exhibition, and who may not (spec BG-67, U002).

An exhibition between two built-in bots is public: anyone with a session watches it and
reads its snapshot, its catch-up and its replay. No other match is: a guest's own, an
operator's, a guessed id, or a match flagged as an exhibition that a person holds a seat
in, which only a bug could make.
"""

from dataclasses import replace

import pytest
from server_arena import ALICE, BOB, HEURISTIC, RANDOM, ArenaRig, guest
from server_builders import run_async

from backgammon_server.application import (
    GetMatchReplay,
    GetMatchSnapshot,
    GetParticipation,
    MatchId,
    MatchNotFoundError,
    MissedEvents,
    NotAParticipantError,
)
from backgammon_server.application.access import require_reader, require_viewer
from backgammon_server.application.matches import MatchRecord, Player


async def flagged(rig: ArenaRig) -> MatchId:
    """Return a match of Alice's against the Random bot, flagged as an exhibition."""
    match = await rig.harness.against_bot()
    record = await rig.harness.record(match)
    assert record is not None
    async with rig.harness.database.unit_of_work() as uow:
        await uow.matches.update(replace(record, exhibition_by=ALICE.id))
        await uow.commit()
    return match


@run_async
async def test_anyone_watches_an_exhibition_between_two_bots() -> None:
    rig = await ArenaRig().seed()
    shown = await rig.exhibit()

    place = await rig.watching.execute(guest(BOB), shown.entry.match_id)

    assert place.is_watcher
    assert place.sides == frozenset()
    assert (place.white, place.black) == (Player.of(RANDOM), Player.of(HEURISTIC))
    assert place.match_id == shown.entry.match_id
    await rig.sessions.close()


@run_async
async def test_a_participant_is_no_watcher() -> None:
    rig = await ArenaRig().seed()
    match = await rig.harness.against_bot()

    place = await GetParticipation(unit_of_work=rig.harness.unit_of_work).execute(
        guest(ALICE), match
    )

    assert not place.is_watcher


@run_async
async def test_a_guests_match_is_never_watched_by_a_stranger() -> None:
    rig = await ArenaRig().seed()
    match = await rig.harness.against_bot()

    with pytest.raises(NotAParticipantError, match="only an exhibition between two"):
        await rig.watching.execute(guest(BOB), match)


@run_async
async def test_a_flagged_match_with_a_person_in_it_is_not_watched() -> None:
    rig = await ArenaRig().seed()
    match = await flagged(rig)

    with pytest.raises(NotAParticipantError, match="may not watch match"):
        await rig.watching.execute(guest(BOB), match)


@run_async
async def test_a_guessed_match_id_has_no_watchers() -> None:
    rig = await ArenaRig().seed()

    with pytest.raises(MatchNotFoundError):
        await rig.watching.execute(guest(BOB), MatchId("guess"))


@run_async
async def test_a_stranger_reads_an_exhibitions_snapshot_catch_up_and_replay() -> None:
    rig = await ArenaRig().seed()
    shown = await rig.exhibit()
    match, bob = shown.entry.match_id, guest(BOB)

    snapshot = await GetMatchSnapshot(unit_of_work=rig.harness.unit_of_work).execute(
        bob, match
    )
    missed = await rig.catch_up.execute(bob, match, after=0, most=200)
    replay = await GetMatchReplay(unit_of_work=rig.harness.unit_of_work).execute(
        bob, match
    )

    assert snapshot.match_id == match
    assert isinstance(missed, MissedEvents)
    assert [item.recorded.seq for item in missed.events][:1] == [1]
    assert replay.frames[0].recorded.seq == 1
    await rig.sessions.close()


@run_async
async def test_a_stranger_reads_nothing_of_a_guests_own_match() -> None:
    rig = await ArenaRig().seed()
    match = await rig.harness.against_bot()
    unit = rig.harness.unit_of_work
    bob = guest(BOB)

    with pytest.raises(NotAParticipantError, match="may not read match"):
        await GetMatchSnapshot(unit_of_work=unit).execute(bob, match)
    with pytest.raises(NotAParticipantError, match="holds no seat"):
        await rig.catch_up.execute(bob, match, after=0, most=200)
    with pytest.raises(NotAParticipantError, match="holds no seat"):
        await GetMatchReplay(unit_of_work=unit).execute(bob, match)


@run_async
async def test_the_rules_of_reading_hold_on_a_row_alone() -> None:
    rig = await ArenaRig().seed()
    match = await rig.harness.against_bot()
    record = await rig.harness.record(match)
    assert isinstance(record, MatchRecord)
    public = replace(record, exhibition_by=ALICE.id)

    require_reader(guest(BOB), public)
    require_viewer(guest(BOB), public)
    require_reader(guest(ALICE), record)
    require_viewer(guest(ALICE), record)
    with pytest.raises(NotAParticipantError):
        require_reader(guest(BOB), record)
    with pytest.raises(NotAParticipantError):
        require_viewer(guest(BOB), record)
