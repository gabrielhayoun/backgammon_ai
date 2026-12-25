"""Replaying a match: its events in order, each with the match after it (spec BG-44).

The log is built through the use cases, so the frames are checked against the fold of
the events the store holds, never against the use case's own folding.
"""

import pytest
from server_builders import (
    ALICE,
    BLACK,
    BOB,
    DECIDER,
    ONE_POINT,
    RANDOM,
    WHITE,
    principal,
    run_async,
)
from server_fakes import RecordingAnalyser, ScriptedDice
from server_harness import Harness
from server_replays import play_match

from backgammon_engine import GameWon, MatchCreated, MatchWon, Phase, PlayId
from backgammon_server.application.actions import ChoosePlay, RollDice, StartNextGame
from backgammon_server.application.analysis import position_to_analyse
from backgammon_server.application.chances import PositionAnalysis
from backgammon_server.application.errors import (
    MatchNotFoundError,
    NotAParticipantError,
)
from backgammon_server.application.get_match_replay import (
    DEFAULT_REPLAY_LIMIT,
    MAX_REPLAY_LIMIT,
    MatchReplay,
)
from backgammon_server.application.ids import MatchId
from backgammon_server.application.matches import Player
from backgammon_server.infrastructure.dice import SeededDiceSource

ALICE_PLAYS = principal(ALICE)


async def a_match_of_five_events(harness: Harness) -> MatchId:
    """A hot-seat match: created, game started, opening roll, a play, a roll."""
    match = await harness.hot_seat()
    await harness.act(ALICE_PLAYS, match, StartNextGame())
    await harness.act(ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(0)))
    await harness.act(ALICE_PLAYS, match, RollDice())
    assert (await harness.current(match))[1] == 5
    return match


def a_harness() -> Harness:
    return Harness(dice=ScriptedDice((3, 1), (5, 2)))


@run_async
async def test_every_frame_is_an_event_of_the_log_and_the_fold_up_to_it() -> None:
    harness = a_harness()
    match = await a_match_of_five_events(harness)
    log = await harness.log(match)

    replay = await harness.get_match_replay.execute(ALICE_PLAYS, match)

    assert [frame.recorded for frame in replay.frames] == list(log)
    for position, frame in enumerate(replay.frames, start=1):
        assert frame.state == DECIDER.fold(
            recorded.event for recorded in log[:position]
        )
    assert isinstance(replay.frames[0].recorded.event, MatchCreated)
    assert replay.frames[0].state.phase is Phase.GAME_OVER
    assert replay.frames[0].state.game is None


@run_async
async def test_the_last_frame_is_the_stored_snapshot() -> None:
    harness = a_harness()
    match = await a_match_of_five_events(harness)
    record = await harness.record(match)
    assert record is not None

    replay = await harness.get_match_replay.execute(ALICE_PLAYS, match)

    assert replay.frames[-1].state == record.state == replay.state
    assert replay.frames[-1].recorded.seq == record.version == replay.version
    assert replay.next_after is None
    assert (replay.white, replay.black) == (Player.of(ALICE), Player.of(ALICE))


@run_async
async def test_a_new_match_replays_its_creation() -> None:
    harness = a_harness()
    match = await harness.hot_seat()

    replay = await harness.get_match_replay.execute(ALICE_PLAYS, match)

    assert [frame.recorded.seq for frame in replay.frames] == [1]
    assert replay.version == 1


@run_async
async def test_pages_follow_one_another_without_a_gap_or_a_repeat() -> None:
    harness = a_harness()
    match = await a_match_of_five_events(harness)
    whole = await harness.get_match_replay.execute(ALICE_PLAYS, match)

    pages = []
    after = 0
    while True:
        page = await harness.get_match_replay.execute(
            ALICE_PLAYS, match, after=after, limit=2
        )
        pages.append(page)
        if page.next_after is None:
            break
        after = page.next_after

    assert [[frame.recorded.seq for frame in page.frames] for page in pages] == [
        [1, 2],
        [3, 4],
        [5],
    ]
    assert [page.next_after for page in pages] == [2, 4, None]
    assert tuple(frame for page in pages for frame in page.frames) == whole.frames
    assert {page.version for page in pages} == {5}


@run_async
async def test_a_page_that_ends_exactly_at_the_last_event_has_no_next_page() -> None:
    harness = a_harness()
    match = await a_match_of_five_events(harness)

    page = await harness.get_match_replay.execute(ALICE_PLAYS, match, after=2, limit=3)

    assert [frame.recorded.seq for frame in page.frames] == [3, 4, 5]
    assert page.next_after is None


@pytest.mark.parametrize("after", [5, 6, 1000])
@run_async
async def test_a_page_at_or_past_the_end_has_no_frames(after: int) -> None:
    harness = a_harness()
    match = await a_match_of_five_events(harness)

    page = await harness.get_match_replay.execute(ALICE_PLAYS, match, after=after)

    assert page.frames == ()
    assert page.next_after is None
    assert page.version == 5


@run_async
async def test_a_match_against_a_bot_replays_for_the_guest_and_for_the_bot() -> None:
    harness = a_harness()
    match = await harness.against_bot()

    for reader in (ALICE_PLAYS, principal(RANDOM)):
        replay = await harness.get_match_replay.execute(reader, match)
        assert (replay.white, replay.black) == (Player.of(ALICE), Player.of(RANDOM))


@run_async
async def test_only_the_holder_of_a_seat_reads_a_replay() -> None:
    harness = a_harness()
    match = await harness.hot_seat()

    with pytest.raises(NotAParticipantError):
        await harness.get_match_replay.execute(principal(BOB), match)


@run_async
async def test_a_match_that_does_not_exist_has_no_replay() -> None:
    with pytest.raises(MatchNotFoundError):
        await a_harness().get_match_replay.execute(ALICE_PLAYS, MatchId("nope"))


@pytest.mark.parametrize(
    ("after", "limit"),
    [(-1, 10), (0, 0), (0, MAX_REPLAY_LIMIT + 1)],
    ids=["negative-after", "no-frames", "too-many-frames"],
)
@run_async
async def test_a_page_outside_the_bounds_is_refused(after: int, limit: int) -> None:
    harness = a_harness()
    match = await harness.hot_seat()

    with pytest.raises(ValueError, match="a replay starts after"):
        await harness.get_match_replay.execute(
            ALICE_PLAYS, match, after=after, limit=limit
        )


def test_the_default_page_is_within_the_bound() -> None:
    assert 1 <= DEFAULT_REPLAY_LIMIT <= MAX_REPLAY_LIMIT


# --------------------------------------------------------------------- the analysis


@run_async
async def test_a_replay_without_an_analyser_carries_no_analysis() -> None:
    harness = a_harness()
    match = await a_match_of_five_events(harness)

    replay = await harness.get_match_replay.execute(ALICE_PLAYS, match)

    assert replay.analysis == {}
    assert len(replay.frames) == 5


@run_async
async def test_each_frame_of_a_page_carries_the_analysis_of_its_position() -> None:
    analyser = RecordingAnalyser()
    harness = Harness(dice=ScriptedDice((3, 1), (5, 2)), analyser=analyser)
    match = await a_match_of_five_events(harness)

    replay = await harness.get_match_replay.execute(ALICE_PLAYS, match)

    assert sorted(replay.analysis) == [3, 4, 5]
    for frame in replay.frames[2:]:
        position = position_to_analyse(frame.state)
        assert position is not None
        assert replay.analysis[frame.recorded.seq] == RecordingAnalyser.chances(
            position
        )
    assert len(analyser.calls) == 1


@run_async
async def test_a_later_page_is_analysed_alone() -> None:
    analyser = RecordingAnalyser()
    harness = Harness(dice=ScriptedDice((3, 1), (5, 2)), analyser=analyser)
    match = await a_match_of_five_events(harness)

    page = await harness.get_match_replay.execute(ALICE_PLAYS, match, after=3, limit=2)

    assert sorted(page.analysis) == [4, 5]
    assert page.analysis[4] == page.analysis[5]  # a roll repeats the position
    assert [len(call) for call in analyser.calls] == [1]


@run_async
async def test_an_analyser_that_cannot_answer_costs_the_replay_nothing() -> None:
    harness = Harness(
        dice=ScriptedDice((3, 1), (5, 2)), analyser=RecordingAnalyser(answers=False)
    )
    match = await a_match_of_five_events(harness)
    plain = await a_harness_with_the_same_match()

    replay = await harness.get_match_replay.execute(ALICE_PLAYS, match)

    assert replay.analysis == {}
    assert replay.frames == plain.frames


async def a_harness_with_the_same_match() -> MatchReplay:
    harness = a_harness()
    match = await a_match_of_five_events(harness)
    return await harness.get_match_replay.execute(ALICE_PLAYS, match)


@run_async
async def test_a_played_match_ends_with_the_exact_result_of_its_last_game() -> None:
    harness = Harness(dice=SeededDiceSource(2026), analyser=RecordingAnalyser())
    match = await harness.hot_seat(ONE_POINT)
    final = await play_match(
        harness.handle_turn_command,
        harness.unit_of_work,
        match,
        {WHITE: ALICE_PLAYS, BLACK: ALICE_PLAYS},
    )

    replay = await harness.get_match_replay.execute(
        ALICE_PLAYS, match, limit=MAX_REPLAY_LIMIT
    )

    assert replay.next_after is None
    *_, played, won, match_won = replay.frames
    assert isinstance(won.recorded.event, GameWon)
    assert isinstance(match_won.recorded.event, MatchWon)
    assert final.winner is not None
    result = PositionAnalysis.decided(final.winner, won.recorded.event.level)
    assert [
        replay.analysis[frame.recorded.seq] for frame in (played, won, match_won)
    ] == [
        result,
        result,
        result,
    ]
    assert sorted(replay.analysis) == list(range(3, len(replay.frames) + 1))
