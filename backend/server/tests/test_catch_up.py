"""What a participant missed: replayed events, or the snapshot (spec BG-24, U004)."""

import pytest
from server_builders import ALICE, BOB, DECIDER, MONEY_JACOBY, principal, run_async
from server_harness import Harness
from server_sockets import play_on

from backgammon_ai.decisions import Comment
from backgammon_engine import MatchCreated
from backgammon_server.application.catch_up import CatchUp, MissedEvents, fold_events
from backgammon_server.application.commentary import RECENT_COMMENTARY
from backgammon_server.application.errors import NotAParticipantError
from backgammon_server.application.ids import MatchId
from backgammon_server.application.matches import MatchSnapshot, Player
from backgammon_server.infrastructure.dice import SeededDiceSource

ALICE_PLAYS = principal(ALICE)


async def a_match_of(events: int) -> tuple[Harness, MatchId]:
    """A hot-seat money session played on until its log holds ``events`` or more."""
    harness = Harness(dice=SeededDiceSource(24))
    match = await harness.hot_seat(MONEY_JACOBY)
    await play_on(harness, match, until=events)
    return harness, match


def catch_up(harness: Harness) -> CatchUp:
    return CatchUp(unit_of_work=harness.unit_of_work)


@run_async
async def test_each_event_folds_into_the_match_after_it() -> None:
    harness, match = await a_match_of(12)
    log = await harness.log(match)

    folded = fold_events(None, log)

    assert [item.recorded for item in folded] == list(log)
    for count, item in enumerate(folded, start=1):
        assert item.state == DECIDER.fold(recorded.event for recorded in log[:count])


@run_async
async def test_folding_goes_on_from_the_state_it_is_given() -> None:
    harness, match = await a_match_of(12)
    log = await harness.log(match)
    before = fold_events(None, log[:5])[-1].state

    assert fold_events(before, log[5:]) == fold_events(None, log)[5:]
    assert fold_events(before, ()) == ()


@run_async
async def test_a_participant_who_missed_nothing_gets_no_event() -> None:
    harness, match = await a_match_of(12)
    state, version = await harness.current(match)

    missed = await catch_up(harness).execute(
        ALICE_PLAYS, match, after=version, most=200
    )

    assert missed == MissedEvents(events=(), state=state, version=version)


@run_async
async def test_missed_events_come_in_order_each_with_the_match_after_it() -> None:
    harness, match = await a_match_of(12)
    state, version = await harness.current(match)
    log = await harness.log(match)

    missed = await catch_up(harness).execute(ALICE_PLAYS, match, after=4, most=200)

    assert isinstance(missed, MissedEvents)
    assert missed.events == fold_events(None, log)[4:]
    assert [item.recorded.seq for item in missed.events] == list(range(5, version + 1))
    assert (missed.state, missed.version) == (state, version)


@run_async
async def test_a_client_that_saw_nothing_gets_the_whole_log() -> None:
    harness, match = await a_match_of(12)

    missed = await catch_up(harness).execute(ALICE_PLAYS, match, after=0, most=200)

    assert isinstance(missed, MissedEvents)
    first = missed.events[0]
    assert first.recorded.seq == 1
    assert isinstance(first.recorded.event, MatchCreated)


@run_async
async def test_exactly_most_missed_events_are_replayed() -> None:
    harness, match = await a_match_of(12)
    _, version = await harness.current(match)

    missed = await catch_up(harness).execute(
        ALICE_PLAYS, match, after=version - 5, most=5
    )

    assert isinstance(missed, MissedEvents)
    assert len(missed.events) == 5


@pytest.mark.parametrize(("behind", "ahead"), [(6, 0), (0, 1), (0, 50)])
@run_async
async def test_too_many_missed_events_or_a_seq_beyond_the_log_give_the_snapshot(
    behind: int, ahead: int
) -> None:
    harness, match = await a_match_of(12)
    state, version = await harness.current(match)

    found = await catch_up(harness).execute(
        ALICE_PLAYS, match, after=version - behind + ahead, most=5
    )

    assert found == MatchSnapshot(
        match_id=match,
        white=Player.of(ALICE),
        black=Player.of(ALICE),
        state=state,
        version=version,
    )


@pytest.mark.parametrize("after", [0, 10_000])
@run_async
async def test_a_stranger_catches_up_on_nothing(after: int) -> None:
    harness, match = await a_match_of(5)

    with pytest.raises(NotAParticipantError, match="holds no seat"):
        await catch_up(harness).execute(principal(BOB), match, after=after, most=200)


@pytest.mark.parametrize(("after", "most"), [(-1, 200), (0, -1)])
@run_async
async def test_a_negative_seq_or_limit_is_a_programming_error(
    after: int, most: int
) -> None:
    harness, match = await a_match_of(1)

    with pytest.raises(ValueError, match="from 0"):
        await catch_up(harness).execute(ALICE_PLAYS, match, after=after, most=most)


# ------------------------------------------------------------------ commentary

SAID = Comment(kind="comment", text="Making my five-point.")


@run_async
async def test_missed_events_come_with_the_commentary_stored_beside_them() -> None:
    harness = Harness(dice=SeededDiceSource(24))
    match = await harness.hot_seat(MONEY_JACOBY)
    await play_on(harness, match, until=2, comment=SAID)
    await play_on(harness, match, until=6)

    missed = await catch_up(harness).execute(ALICE_PLAYS, match, after=0, most=200)

    assert isinstance(missed, MissedEvents)
    said = [item.recorded.commentary for item in missed.events]
    assert [bool(lines) for lines in said] == [False, True] + [False] * (len(said) - 2)
    assert said[1][0].text == SAID.text
    assert said[1][0].seq == 2


@run_async
async def test_the_snapshot_carries_the_most_recent_commentary_oldest_first() -> None:
    harness = Harness(dice=SeededDiceSource(24))
    match = await harness.hot_seat(MONEY_JACOBY)
    await play_on(harness, match, until=80, comment=SAID)
    log = await harness.log(match)
    all_lines = [line for event in log for line in event.commentary]
    assert len(all_lines) > RECENT_COMMENTARY

    found = await catch_up(harness).execute(ALICE_PLAYS, match, after=0, most=5)

    assert isinstance(found, MatchSnapshot)
    assert found.commentary == tuple(all_lines[-RECENT_COMMENTARY:])
    assert [line.seq for line in found.commentary] == sorted(
        line.seq for line in found.commentary
    )


@run_async
async def test_a_snapshot_of_a_match_that_said_nothing_carries_no_commentary() -> None:
    harness, match = await a_match_of(12)

    found = await catch_up(harness).execute(ALICE_PLAYS, match, after=0, most=5)

    assert isinstance(found, MatchSnapshot)
    assert found.commentary == ()
