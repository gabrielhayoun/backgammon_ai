"""A guest's history: the entries, the summaries, the order, and the list use case
(spec BG-44, U001 to U003).

Matches are stored straight into the harness's database, at chosen start times; the
paging goes through the use case, as the route will call it.
"""

from dataclasses import replace
from datetime import timedelta

import pytest
from server_builders import (
    ALICE,
    BOB,
    MONEY_JACOBY,
    NOW,
    RANDOM,
    THREE_POINTS,
    created,
    match_over,
    principal,
    run,
    run_async,
    turn_start,
)
from server_harness import Harness

from backgammon_engine import Forfeit, MatchState, Score, Side
from backgammon_server.application.errors import UserNotFoundError
from backgammon_server.application.history import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    HistoryCursor,
    HistoryEntry,
    MatchResult,
    MatchSummary,
    newest_first,
)
from backgammon_server.application.ids import MatchId, UserId
from backgammon_server.application.matches import MatchRecord, Player, Seats
from backgammon_server.application.start_match import AgainstBot, NewMatch

ALICE_LISTS = principal(ALICE)


def a_record(
    match_id: str,
    *,
    minutes: int = 0,
    seats: tuple[UserId, UserId] = (ALICE.id, RANDOM.id),
    state: MatchState | None = None,
) -> MatchRecord:
    """Return a match's row, created ``minutes`` after ``NOW``."""
    start = NOW + timedelta(minutes=minutes)
    return MatchRecord(
        match_id=MatchId(match_id),
        seats=Seats(white=seats[0], black=seats[1]),
        state=turn_start() if state is None else state,
        version=5,
        created_at=start,
        updated_at=start + timedelta(minutes=30),
    )


def an_entry(match_id: str, *, minutes: int = 0) -> HistoryEntry:
    return HistoryEntry.of(a_record(match_id, minutes=minutes))


async def store(harness: Harness, *records: MatchRecord) -> None:
    """Commit the rows to the harness's database."""
    async with harness.database.unit_of_work() as uow:
        for record in records:
            await uow.matches.add(record)
        await uow.commit()


# --------------------------------------------------------------------- the entry


def test_an_entry_of_a_match_to_points_says_its_length_and_score() -> None:
    state = run(created(THREE_POINTS))
    record = a_record("m-1", state=replace(state, score=Score(white=2, black=1)))

    entry = HistoryEntry.of(record)

    assert entry == HistoryEntry(
        match_id=MatchId("m-1"),
        seats=Seats(white=ALICE.id, black=RANDOM.id),
        length=3,
        jacoby=False,
        score=Score(white=2, black=1),
        winner=None,
        started_at=NOW,
        updated_at=NOW + timedelta(minutes=30),
    )
    assert not entry.finished


def test_an_entry_of_a_money_session_has_no_length_and_keeps_the_jacoby_flag() -> None:
    entry = HistoryEntry.of(a_record("m-1", state=created(MONEY_JACOBY)))

    assert (entry.length, entry.jacoby) == (None, True)


def test_an_entry_is_finished_once_a_side_has_won() -> None:
    entry = HistoryEntry.of(a_record("m-1", state=match_over()))

    assert entry.finished
    assert entry.winner is Side.WHITE


def test_an_entrys_cursor_names_its_start_and_its_match() -> None:
    entry = an_entry("m-7", minutes=3)

    assert entry.cursor == HistoryCursor(
        started_at=NOW + timedelta(minutes=3), match_id=MatchId("m-7")
    )


# ------------------------------------------------------------------- the summary


def a_summary(sides: frozenset[Side], state: MatchState) -> MatchSummary:
    return MatchSummary(
        entry=HistoryEntry.of(a_record("m-1", state=state)),
        white=Player.of(ALICE),
        black=Player.of(RANDOM),
        sides=sides,
    )


FORFEITED_BY_BLACK = match_over()
FORFEITED_BY_WHITE = run(turn_start(), Forfeit(side=Side.WHITE))


@pytest.mark.parametrize(
    ("sides", "state", "result"),
    [
        (frozenset({Side.WHITE}), FORFEITED_BY_BLACK, MatchResult.WON),
        (frozenset({Side.WHITE}), FORFEITED_BY_WHITE, MatchResult.LOST),
        (frozenset({Side.BLACK}), FORFEITED_BY_BLACK, MatchResult.LOST),
        (frozenset({Side.BLACK}), FORFEITED_BY_WHITE, MatchResult.WON),
        (frozenset({Side.WHITE}), turn_start(), None),
        (frozenset(Side), FORFEITED_BY_BLACK, None),
        (frozenset(Side), turn_start(), None),
    ],
    ids=[
        "white-wins-as-white",
        "white-loses-as-white",
        "white-wins-as-black",
        "black-wins-as-black",
        "in-progress",
        "hot-seat-finished",
        "hot-seat-in-progress",
    ],
)
def test_the_result_is_from_the_users_side_and_none_in_hot_seat_or_in_progress(
    sides: frozenset[Side], state: MatchState, result: MatchResult | None
) -> None:
    assert a_summary(sides, state).result is result


def test_the_opponent_is_the_other_seat_and_none_in_hot_seat() -> None:
    state = turn_start()

    assert a_summary(frozenset({Side.WHITE}), state).opponent == Player.of(RANDOM)
    assert a_summary(frozenset({Side.BLACK}), state).opponent == Player.of(ALICE)
    assert a_summary(frozenset(Side), state).opponent is None


def test_a_finished_match_ended_at_its_last_write_and_a_played_one_has_no_end() -> None:
    over = a_summary(frozenset({Side.WHITE}), FORFEITED_BY_BLACK)
    playing = a_summary(frozenset({Side.WHITE}), turn_start())

    assert over.finished
    assert over.finished_at == NOW + timedelta(minutes=30)
    assert not playing.finished
    assert playing.finished_at is None


# ------------------------------------------------------------------ the order


def test_entries_are_ordered_newest_first_then_by_descending_id() -> None:
    entries = [an_entry("m-a", minutes=1), an_entry("m-c"), an_entry("m-b", minutes=1)]

    found = newest_first(entries, before=None, limit=10)

    assert [entry.match_id for entry in found] == ["m-b", "m-a", "m-c"]


def test_the_cursor_is_exclusive_and_the_limit_cuts_the_page() -> None:
    entries = [an_entry(f"m-{n}", minutes=n) for n in range(5)]
    cursor = entries[3].cursor

    found = newest_first(entries, before=cursor, limit=2)

    assert [entry.match_id for entry in found] == ["m-2", "m-1"]


def test_the_cursor_of_a_tie_keeps_the_entries_below_its_id() -> None:
    entries = [an_entry("m-a"), an_entry("m-b"), an_entry("m-c")]

    found = newest_first(entries, before=entries[1].cursor, limit=10)

    assert [entry.match_id for entry in found] == ["m-a"]


# ------------------------------------------------------------------ the use case


@run_async
async def test_a_new_guest_has_an_empty_history() -> None:
    harness = Harness()
    guest = await harness.create_guest.execute()

    page = await harness.list_my_matches.execute(guest.principal)

    assert page.matches == ()
    assert page.next_cursor is None


@run_async
async def test_a_guest_lists_its_own_matches_with_their_players_and_results() -> None:
    harness = Harness()
    await store(
        harness,
        a_record("m-1", minutes=1, state=match_over()),
        a_record("m-2", minutes=2, seats=(ALICE.id, ALICE.id)),
        a_record("m-3", minutes=3, seats=(BOB.id, RANDOM.id)),
        a_record("m-4", minutes=4, seats=(RANDOM.id, ALICE.id)),
    )

    page = await harness.list_my_matches.execute(ALICE_LISTS)

    assert [summary.entry.match_id for summary in page.matches] == ["m-4", "m-2", "m-1"]
    assert page.next_cursor is None
    as_black, hot_seat, won = page.matches
    assert as_black.opponent == Player.of(RANDOM)
    assert (as_black.white, as_black.black) == (Player.of(RANDOM), Player.of(ALICE))
    assert as_black.sides == {Side.BLACK}
    assert hot_seat.opponent is None
    assert hot_seat.sides == {Side.WHITE, Side.BLACK}
    assert (won.result, won.finished) == (MatchResult.WON, True)


@run_async
async def test_a_bot_match_counts_for_the_guest_who_played_it_alone() -> None:
    harness = Harness()
    guest = await harness.create_guest.execute()
    started = await harness.start_match.execute(
        guest.principal,
        NewMatch(settings=THREE_POINTS, opponent=AgainstBot(bot_id=RANDOM.id)),
    )

    mine = await harness.list_my_matches.execute(guest.principal)
    strangers = await harness.list_my_matches.execute(ALICE_LISTS)

    assert [summary.entry.match_id for summary in mine.matches] == [started.match_id]
    assert strangers.matches == ()


@run_async
async def test_pages_follow_one_another_without_a_gap_or_a_repeat() -> None:
    harness = Harness()
    await store(harness, *(a_record(f"m-{n}", minutes=n) for n in range(5)))

    first = await harness.list_my_matches.execute(ALICE_LISTS, limit=2)
    assert first.next_cursor is not None
    second = await harness.list_my_matches.execute(
        ALICE_LISTS, limit=2, after=first.next_cursor
    )
    assert second.next_cursor is not None
    third = await harness.list_my_matches.execute(
        ALICE_LISTS, limit=2, after=second.next_cursor
    )

    pages = [
        [summary.entry.match_id for summary in page.matches]
        for page in (first, second, third)
    ]
    assert pages == [["m-4", "m-3"], ["m-2", "m-1"], ["m-0"]]
    assert third.next_cursor is None


@run_async
async def test_a_page_that_ends_with_the_last_match_has_no_cursor() -> None:
    harness = Harness()
    await store(harness, a_record("m-1"), a_record("m-2", minutes=1))

    page = await harness.list_my_matches.execute(ALICE_LISTS, limit=2)

    assert len(page.matches) == 2
    assert page.next_cursor is None


@run_async
async def test_a_match_started_between_two_pages_does_not_shift_the_next_one() -> None:
    harness = Harness()
    await store(harness, *(a_record(f"m-{n}", minutes=n) for n in range(3)))
    first = await harness.list_my_matches.execute(ALICE_LISTS, limit=2)
    await store(harness, a_record("m-new", minutes=9))

    second = await harness.list_my_matches.execute(
        ALICE_LISTS, limit=2, after=first.next_cursor
    )

    assert [summary.entry.match_id for summary in second.matches] == ["m-0"]


@run_async
async def test_a_page_defaults_to_twenty_matches() -> None:
    harness = Harness()
    await store(harness, *(a_record(f"m-{n:03}", minutes=n) for n in range(25)))

    page = await harness.list_my_matches.execute(ALICE_LISTS)

    assert DEFAULT_PAGE_SIZE == 20
    assert len(page.matches) == 20
    assert page.next_cursor == page.matches[-1].entry.cursor


@pytest.mark.parametrize("limit", [0, -1, MAX_PAGE_SIZE + 1])
@run_async
async def test_a_page_outside_the_bounds_is_refused(limit: int) -> None:
    with pytest.raises(ValueError, match="a page lists 1 to 100"):
        await Harness().list_my_matches.execute(ALICE_LISTS, limit=limit)


@run_async
async def test_a_match_with_a_missing_user_is_corrupt_data() -> None:
    harness = Harness()
    await store(harness, a_record("m-1", seats=(ALICE.id, UserId("ghost"))))

    with pytest.raises(UserNotFoundError, match="ghost"):
        await harness.list_my_matches.execute(ALICE_LISTS)
