"""Position analysis in the application: the values, and which frames are analysed.

The analyser is a fake that records its calls (Z303); the logs are built by running
engine commands through the decider, and the expectations are written from the events
each scenario holds, never from the code under test (spec BG-64, U001 and U002).
"""

from typing import Final

import pytest
from server_builders import (
    BLACK,
    DECIDER,
    NOW,
    ONE_POINT,
    WHITE,
    awaiting_play,
    between_games,
    created,
    cube_offered,
    match_over,
    resign_offered,
    run_async,
    turn_start,
)
from server_fakes import RecordingAnalyser

from backgammon_engine import (
    AcceptResignation,
    Command,
    CreateMatch,
    Dice,
    DropDouble,
    Forfeit,
    MatchSettings,
    MatchState,
    OfferDouble,
    OfferResignation,
    PlayId,
    Roll,
    SeatId,
    Side,
    StartGame,
    SubmitPlay,
    WinLevel,
)
from backgammon_server.application.analysis import (
    analyse_frames,
    analyse_state,
    position_to_analyse,
)
from backgammon_server.application.catch_up import FoldedEvent
from backgammon_server.application.chances import (
    AnalysisPosition,
    PositionAnalysis,
    SideChances,
)
from backgammon_server.application.matches import RecordedEvent

CREATE: Final = CreateMatch(
    settings=MatchSettings(length=5, crawford=True, jacoby=False),
    white=SeatId("alice"),
    black=SeatId("bob"),
)
CREATE_ONE_POINT: Final = CreateMatch(
    settings=ONE_POINT, white=SeatId("alice"), black=SeatId("bob")
)
OPENING: Final = StartGame(opening=Dice(3, 1))
WHITE_PLAYS: Final = SubmitPlay(side=WHITE, play_id=PlayId(0))


def a_log(*commands: Command) -> tuple[FoldedEvent, ...]:
    """Run the commands through the decider: each event, and the match after it."""
    state = None
    log: list[FoldedEvent] = []
    for command in commands:
        for event in DECIDER.decide(state, command):
            state = DECIDER.evolve(state, event)
            recorded = RecordedEvent(
                seq=len(log) + 1, event=event, cmd_id=None, recorded_at=NOW
            )
            log.append(FoldedEvent(recorded=recorded, state=state))
    return tuple(log)


def position_after(log: tuple[FoldedEvent, ...], seq: int) -> AnalysisPosition:
    """The position the frame ``seq`` shows: its board and the side on turn."""
    game = log[seq - 1].state.game
    assert game is not None
    return AnalysisPosition(board=game.board, on_roll=game.turn)


def types(log: tuple[FoldedEvent, ...], seqs: list[int]) -> list[str]:
    """The event types of the frames, to say what a failing test looked at."""
    return [type(log[seq - 1].recorded.event).__name__ for seq in seqs]


# --------------------------------------------------------------------- the values


@pytest.mark.parametrize("winner", [WHITE, BLACK], ids=["white", "black"])
@pytest.mark.parametrize(
    ("level", "gammon", "backgammon", "points"),
    [
        (WinLevel.SINGLE, 0.0, 0.0, 1.0),
        (WinLevel.GAMMON, 1.0, 0.0, 2.0),
        (WinLevel.BACKGAMMON, 1.0, 1.0, 3.0),
    ],
)
def test_a_decided_game_is_the_exact_result_for_both_sides(
    winner: Side, level: WinLevel, gammon: float, backgammon: float, points: float
) -> None:
    analysis = PositionAnalysis.decided(winner, level)

    assert analysis.of(winner) == SideChances(
        win=1.0, gammon=gammon, backgammon=backgammon, equity=points
    )
    assert analysis.of(winner.opponent) == SideChances(
        win=0.0, gammon=0.0, backgammon=0.0, equity=-points
    )


def test_an_analysis_gives_each_side_its_own_chances() -> None:
    analysis = PositionAnalysis.decided(WHITE, WinLevel.GAMMON)

    assert analysis.of(WHITE) is analysis.white
    assert analysis.of(BLACK) is analysis.black


# --------------------------------------------------------------------- one position


@pytest.mark.parametrize(
    ("state", "on_roll"),
    [
        (awaiting_play(), WHITE),
        (turn_start(), BLACK),
        (cube_offered(), BLACK),
        (resign_offered(), BLACK),
    ],
    ids=["awaiting-play", "turn-start", "cube-offered", "resign-offered"],
)
def test_a_game_in_progress_is_its_board_with_the_side_on_turn_on_roll(
    state: MatchState, on_roll: Side
) -> None:
    assert state.game is not None

    assert position_to_analyse(state) == AnalysisPosition(
        board=state.game.board, on_roll=on_roll
    )


@pytest.mark.parametrize(
    "state",
    [created(), between_games(), match_over()],
    ids=["no-game-yet", "game-over", "match-over"],
)
def test_there_is_no_position_to_value_without_a_game_in_progress(
    state: MatchState,
) -> None:
    assert position_to_analyse(state) is None


@run_async
async def test_a_state_is_analysed_through_the_port() -> None:
    analyser = RecordingAnalyser()
    state = turn_start()

    analysis = await analyse_state(analyser, state)

    position = position_to_analyse(state)
    assert position is not None
    assert analysis == RecordingAnalyser.chances(position)
    assert analyser.calls == [(position,)]


@run_async
async def test_a_state_with_no_position_is_not_sent_to_the_analyser() -> None:
    analyser = RecordingAnalyser()

    assert await analyse_state(analyser, between_games()) is None
    assert analyser.calls == []


@run_async
async def test_a_state_is_not_analysed_when_the_analyser_cannot() -> None:
    assert await analyse_state(RecordingAnalyser(answers=False), turn_start()) is None


# --------------------------------------------------------------------- the frames


@run_async
async def test_a_dropped_double_ends_the_game_with_the_exact_result() -> None:
    log = a_log(
        CREATE,
        OPENING,
        WHITE_PLAYS,
        Roll(side=BLACK, dice=Dice(5, 2)),
        SubmitPlay(side=BLACK, play_id=PlayId(0)),
        OfferDouble(side=WHITE),
        DropDouble(side=BLACK),
    )
    assert types(log, [1, 2, 3, 7, 8, 9]) == [
        "MatchCreated",
        "GameStarted",
        "OpeningRolled",
        "CubeOffered",
        "CubeDropped",
        "GameWon",
    ]
    analyser = RecordingAnalyser()

    analysis = await analyse_frames(analyser, log, log)

    won = PositionAnalysis.decided(WHITE, WinLevel.SINGLE)
    assert {seq: analysis.get(seq) for seq in range(1, 10)} == {
        1: None,
        2: None,
        3: RecordingAnalyser.chances(position_after(log, 3)),
        4: RecordingAnalyser.chances(position_after(log, 4)),
        5: RecordingAnalyser.chances(position_after(log, 5)),
        6: RecordingAnalyser.chances(position_after(log, 6)),
        7: RecordingAnalyser.chances(position_after(log, 7)),
        8: won,
        9: won,
    }


@run_async
async def test_frames_that_change_nothing_carry_the_position_they_follow() -> None:
    log = a_log(
        CREATE,
        OPENING,
        WHITE_PLAYS,
        Roll(side=BLACK, dice=Dice(5, 2)),
        SubmitPlay(side=BLACK, play_id=PlayId(0)),
        OfferDouble(side=WHITE),
        DropDouble(side=BLACK),
    )

    analysis = await analyse_frames(RecordingAnalyser(), log, log)

    assert position_after(log, 4) == position_after(log, 5)
    assert analysis[4] == analysis[5]
    assert position_after(log, 6) == position_after(log, 7)
    assert analysis[6] == analysis[7]
    assert analysis[4] != analysis[3]


@run_async
async def test_the_batch_holds_each_distinct_position_once_in_order_of_appearance() -> (
    None
):
    log = a_log(
        CREATE,
        OPENING,
        WHITE_PLAYS,
        Roll(side=BLACK, dice=Dice(5, 2)),
        SubmitPlay(side=BLACK, play_id=PlayId(0)),
        OfferDouble(side=WHITE),
        DropDouble(side=BLACK),
    )
    analyser = RecordingAnalyser()

    await analyse_frames(analyser, log, log)

    assert analyser.calls == [
        (position_after(log, 3), position_after(log, 4), position_after(log, 6))
    ]


@run_async
async def test_an_accepted_resignation_ends_the_game_at_the_level_offered() -> None:
    log = a_log(
        CREATE,
        OPENING,
        WHITE_PLAYS,
        OfferResignation(side=BLACK, level=WinLevel.GAMMON),
        AcceptResignation(side=WHITE),
    )
    assert types(log, [5, 6, 7]) == ["ResignOffered", "ResignAccepted", "GameWon"]

    analysis = await analyse_frames(RecordingAnalyser(), log, log)

    won = PositionAnalysis.decided(WHITE, WinLevel.GAMMON)
    assert analysis[5] == analysis[4]
    assert analysis[6] == won
    assert analysis[7] == won


@run_async
async def test_the_match_won_after_the_last_game_carries_its_result_too() -> None:
    log = a_log(
        CREATE_ONE_POINT,
        OPENING,
        WHITE_PLAYS,
        OfferDouble(side=BLACK),
        DropDouble(side=WHITE),
    )
    assert types(log, [6, 7, 8]) == ["CubeDropped", "GameWon", "MatchWon"]

    analysis = await analyse_frames(RecordingAnalyser(), log, log)

    won = PositionAnalysis.decided(BLACK, WinLevel.SINGLE)
    assert [analysis[seq] for seq in (6, 7, 8)] == [won, won, won]
    assert analysis[5] != won


@run_async
async def test_a_tied_opening_roll_and_a_forfeit_have_no_analysis() -> None:
    tied = a_log(CREATE, StartGame(opening=Dice(4, 4)))
    forfeited = a_log(CREATE, OPENING, WHITE_PLAYS, Forfeit(side=BLACK))

    assert await analyse_frames(RecordingAnalyser(), tied, tied) == {}
    analysis = await analyse_frames(RecordingAnalyser(), forfeited, forfeited)

    assert sorted(analysis) == [3, 4]


@run_async
async def test_only_the_frames_of_the_page_are_analysed_with_the_whole_log_read() -> (
    None
):
    log = a_log(
        CREATE,
        OPENING,
        WHITE_PLAYS,
        OfferResignation(side=BLACK, level=WinLevel.GAMMON),
        AcceptResignation(side=WHITE),
    )
    analyser = RecordingAnalyser()

    analysis = await analyse_frames(analyser, log, log[3:6])

    assert sorted(analysis) == [4, 5, 6]
    assert analysis[6] == PositionAnalysis.decided(WHITE, WinLevel.GAMMON)
    assert analyser.calls == [(position_after(log, 4),)]


@run_async
async def test_a_page_of_exact_results_does_not_ask_the_analyser() -> None:
    log = a_log(
        CREATE_ONE_POINT,
        OPENING,
        WHITE_PLAYS,
        OfferDouble(side=BLACK),
        DropDouble(side=WHITE),
    )
    analyser = RecordingAnalyser()

    analysis = await analyse_frames(analyser, log, log[5:])

    assert sorted(analysis) == [6, 7, 8]
    assert analyser.calls == []


@pytest.mark.parametrize("analyser", [None, RecordingAnalyser(answers=False)])
@run_async
async def test_with_no_analyser_or_no_answer_no_frame_is_analysed(
    analyser: RecordingAnalyser | None,
) -> None:
    log = a_log(
        CREATE_ONE_POINT,
        OPENING,
        WHITE_PLAYS,
        OfferDouble(side=BLACK),
        DropDouble(side=WHITE),
    )

    assert await analyse_frames(analyser, log, log) == {}
