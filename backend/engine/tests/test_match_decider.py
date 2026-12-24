"""The match decider: the rules of a match, command by command (ADR-004)."""

from dataclasses import replace

import pytest
from builders import move, position
from match_builders import (
    ALICE,
    BLACK,
    BOB,
    CLOSED,
    DANCE,
    DECIDER,
    FIVE_POINTS,
    JACOBY,
    MONEY,
    NO_CRAWFORD,
    ONE_POINT,
    WHITE,
    create,
    game_on,
    phase_states,
    plausible,
    play_out,
    row_of,
    row_scenarios,
    run,
    submit,
    with_cube,
)

from backgammon_engine.board import starting_board
from backgammon_engine.cube import Cube
from backgammon_engine.dice import Dice, DieFace
from backgammon_engine.errors import (
    CrawfordCubeError,
    CubeLimitError,
    CubeOwnerError,
    IllegalMoveError,
    InvalidStateError,
    UnknownPlayError,
    WrongPhaseError,
    WrongSideError,
)
from backgammon_engine.match.commands import (
    AcceptResignation,
    Command,
    CreateMatch,
    DropDouble,
    Forfeit,
    OfferDouble,
    OfferResignation,
    RejectResignation,
    Roll,
    StartGame,
    SubmitPlay,
    TakeDouble,
)
from backgammon_engine.match.decider import MatchDecider
from backgammon_engine.match.events import (
    CubeDropped,
    CubeOffered,
    CubeTaken,
    DiceRolled,
    GameStarted,
    GameWon,
    MatchCreated,
    MatchForfeited,
    MatchWon,
    OpeningRolled,
    PlayMade,
    ResignAccepted,
    ResignOffered,
    ResignRejected,
    TurnPassed,
)
from backgammon_engine.match.transitions import (
    TRANSITIONS,
    Transition,
    accepted_commands,
    command_name,
)
from backgammon_engine.movegen.fast import legal_plays
from backgammon_engine.movegen.graph import PlayId
from backgammon_engine.play import Play
from backgammon_engine.side import Side
from backgammon_engine.state import (
    CrawfordStatus,
    GameState,
    MatchSettings,
    MatchState,
    Phase,
    Score,
    WinLevel,
)

RUNNER = position({24: 1, 1: 14}, {2: 15})
"""White's only checker that can move is a runner on the 24: 6-5 is a forced play."""

# --------------------------------------------------------------------- the table


def phase_of(state: MatchState | None) -> Phase | None:
    """Return the state's phase, or ``None`` before the match exists."""
    return None if state is None else state.phase


COMMAND_KINDS = sorted({row.command for row in TRANSITIONS}, key=command_name)
PAIRS = [
    (label, state, kind)
    for label, state in phase_states().items()
    for kind in COMMAND_KINDS
]
ACCEPTED = [
    pytest.param(state, kind, id=f"{label}, {command_name(kind)}")
    for label, state, kind in PAIRS
    if kind in accepted_commands(phase_of(state))
]
REFUSED = [
    pytest.param(state, kind, id=f"{label}, {command_name(kind)}")
    for label, state, kind in PAIRS
    if kind not in accepted_commands(phase_of(state))
]


def test_the_matrix_covers_every_phase_and_every_command() -> None:
    assert len(ACCEPTED) + len(REFUSED) == 8 * 11
    assert len(ACCEPTED) == 1 + 2 + 4 + 3 + 3 + 3 + 3


@pytest.mark.parametrize(("state", "kind"), ACCEPTED)
def test_a_phase_accepts_the_commands_of_its_rows(
    state: MatchState | None, kind: type[Command]
) -> None:
    command = plausible(kind, state)

    events = DECIDER.decide(state, command)
    after = DECIDER.fold(events, state)

    assert after is not None
    assert row_of(state, command, events, after).command is kind


@pytest.mark.parametrize(("state", "kind"), REFUSED)
def test_a_phase_refuses_every_other_command(
    state: MatchState | None, kind: type[Command]
) -> None:
    phase = phase_of(state)
    where = "before the match exists" if phase is None else f"in {phase.name}"

    with pytest.raises(
        WrongPhaseError, match=f"^{command_name(kind)} is not accepted {where}"
    ):
        DECIDER.decide(state, plausible(kind, state))


def test_every_row_of_the_table_has_a_scenario() -> None:
    assert len(row_scenarios()) == len(TRANSITIONS)


@pytest.mark.parametrize(
    ("row", "state", "command"),
    [
        pytest.param(row, state, command, id=f"{number:02}-{command_name(row.command)}")
        for number, (row, (state, command)) in enumerate(
            zip(TRANSITIONS, row_scenarios(), strict=True), start=1
        )
    ],
)
def test_each_rows_scenario_causes_exactly_its_events_and_next_phase(
    row: Transition, state: MatchState | None, command: Command
) -> None:
    events = DECIDER.decide(state, command)
    after = DECIDER.fold(events, state)

    assert after is not None
    assert row_of(state, command, events, after) == row


# --------------------------------------------------------------------- creation


def test_creating_a_match_records_its_settings_and_its_seats() -> None:
    command = CreateMatch(settings=FIVE_POINTS, white=ALICE, black=BOB)

    assert DECIDER.decide(None, command) == (
        MatchCreated(settings=FIVE_POINTS, white=ALICE, black=BOB),
    )


def test_a_new_match_waits_between_games_with_no_points() -> None:
    assert create() == MatchState(settings=FIVE_POINTS, phase=Phase.GAME_OVER)


def test_a_match_is_created_only_once() -> None:
    command = CreateMatch(settings=FIVE_POINTS, white=ALICE, black=BOB)

    with pytest.raises(
        WrongPhaseError, match="create_match is not accepted in GAME_OVER"
    ):
        DECIDER.decide(create(), command)


@pytest.mark.parametrize(
    "command", [StartGame(opening=Dice(3, 1)), Forfeit(side=WHITE)]
)
def test_nothing_happens_before_the_match_exists(
    command: StartGame | Forfeit,
) -> None:
    with pytest.raises(WrongPhaseError, match="before the match exists"):
        DECIDER.decide(None, command)


# --------------------------------------------------------------------- opening roll


@pytest.mark.parametrize(
    ("dice", "opener"),
    [(Dice(6, 1), WHITE), (Dice(2, 5), BLACK), (Dice(4, 3), WHITE)],
)
def test_the_higher_opening_die_moves_first_and_plays_both_dice(
    dice: Dice, opener: Side
) -> None:
    state, events = play_out(create(), StartGame(opening=dice))

    assert events == [
        GameStarted(number=1, score=Score(), crawford=CrawfordStatus.NONE),
        OpeningRolled(dice=dice, opener=opener),
    ]
    assert state.phase is Phase.AWAITING_PLAY
    assert state.game == GameState(board=starting_board(), turn=opener, dice=dice)
    assert state.game_number == 1


@pytest.mark.parametrize("face", [1, 4, 6])
def test_a_tied_opening_roll_starts_nothing(face: DieFace) -> None:
    tie = Dice(face, face)
    new = create()

    events = DECIDER.decide(new, StartGame(opening=tie))

    assert events == (OpeningRolled(dice=tie, opener=None),)
    assert DECIDER.fold(events, new) == new


def test_ties_are_rolled_again_until_a_side_wins_the_opening() -> None:
    state, events = play_out(
        create(),
        StartGame(opening=Dice(3, 3)),
        StartGame(opening=Dice(5, 5)),
        StartGame(opening=Dice(2, 6)),
    )

    assert [type(event) for event in events] == [
        OpeningRolled,
        OpeningRolled,
        GameStarted,
        OpeningRolled,
    ]
    assert events[2] == GameStarted(
        number=1, score=Score(), crawford=CrawfordStatus.NONE
    )
    assert state.game is not None
    assert state.game.turn is BLACK


def test_an_opener_who_cannot_move_passes_at_once() -> None:
    closed = MatchSettings(length=5, crawford=True, jacoby=False, variant=CLOSED)

    state, events = play_out(create(closed), StartGame(opening=Dice(5, 2)))

    assert events[1:] == [
        OpeningRolled(dice=Dice(5, 2), opener=WHITE),
        TurnPassed(side=WHITE),
    ]
    assert state.phase is Phase.TURN_START
    assert state.game == GameState(board=starting_board(CLOSED), turn=BLACK)


def test_each_game_starts_from_the_score_and_replaces_the_last_one() -> None:
    finished = GameState(
        board=starting_board(), turn=BLACK, cube=Cube(value=4, owner=WHITE)
    )
    between = MatchState(
        settings=FIVE_POINTS,
        phase=Phase.GAME_OVER,
        score=Score(white=2, black=1),
        game=finished,
        game_number=3,
    )

    state, events = play_out(between, StartGame(opening=Dice(1, 3)))

    assert events[0] == GameStarted(
        number=4, score=Score(white=2, black=1), crawford=CrawfordStatus.NONE
    )
    assert state.game == GameState(board=starting_board(), turn=BLACK, dice=Dice(1, 3))
    assert state.game_number == 4
    assert state.score == Score(white=2, black=1)


# --------------------------------------------------------------------- turns and plays


def test_the_side_on_turn_plays_and_then_the_opponent_rolls() -> None:
    opened = run(create(), StartGame(opening=Dice(3, 1)))

    played, events = play_out(opened, submit(opened, "8/5 6/5"))

    assert events == [PlayMade(side=WHITE, play=Play((move(8, 5, 3), move(6, 5, 1))))]
    assert played.phase is Phase.TURN_START
    assert played.game is not None
    assert played.game.turn is BLACK
    assert played.game.dice is None
    rolled, events = play_out(played, Roll(side=BLACK, dice=Dice(6, 5)))
    assert events == [DiceRolled(side=BLACK, dice=Dice(6, 5))]
    assert rolled.phase is Phase.AWAITING_PLAY
    assert rolled.game is not None
    assert rolled.game.dice == Dice(6, 5)


@pytest.mark.parametrize("dice", [Dice(6, 6), Dice(1, 2), Dice(5, 3)])
def test_a_roll_without_a_legal_play_passes_the_turn(dice: Dice) -> None:
    state, events = play_out(game_on(DANCE), Roll(side=WHITE, dice=dice))

    assert events == [DiceRolled(side=WHITE, dice=dice), TurnPassed(side=WHITE)]
    assert state.phase is Phase.TURN_START
    assert state.game == GameState(board=DANCE, turn=BLACK)


def test_a_forced_play_is_still_submitted() -> None:
    awaiting = run(game_on(RUNNER), Roll(side=WHITE, dice=Dice(6, 5)))

    assert awaiting.phase is Phase.AWAITING_PLAY
    events = DECIDER.decide(awaiting, SubmitPlay(side=WHITE, play_id=PlayId(0)))
    assert events == (
        PlayMade(side=WHITE, play=Play((move(24, 18, 6), move(18, 13, 5)))),
    )


def test_every_play_id_of_a_roll_records_its_canonical_play() -> None:
    opened = run(create(), StartGame(opening=Dice(6, 1)))
    plays = legal_plays(starting_board(), WHITE, Dice(6, 1))

    for play_id, play in enumerate(plays):
        command = SubmitPlay(side=WHITE, play_id=PlayId(play_id))
        assert DECIDER.decide(opened, command) == (PlayMade(side=WHITE, play=play),)


@pytest.mark.parametrize("play_id", [-1, 10, 11])
def test_a_play_id_outside_the_rolls_plays_is_refused(play_id: int) -> None:
    opened = run(create(), StartGame(opening=Dice(6, 1)))

    with pytest.raises(UnknownPlayError, match=f"no legal play has id {play_id}: "):
        DECIDER.decide(opened, SubmitPlay(side=WHITE, play_id=PlayId(play_id)))


def test_only_the_side_on_turn_rolls() -> None:
    with pytest.raises(WrongSideError, match="Black cannot roll: it is White's turn"):
        DECIDER.decide(game_on(DANCE), Roll(side=BLACK, dice=Dice(3, 1)))


def test_only_the_side_on_turn_plays() -> None:
    opened = run(create(), StartGame(opening=Dice(6, 1)))

    with pytest.raises(WrongSideError, match="Black cannot submit_play"):
        DECIDER.decide(opened, SubmitPlay(side=BLACK, play_id=PlayId(0)))


# --------------------------------------------------------------------- game end

LAST_CHECKER = {3: 1}
"""White's last checker, on its 3-point: 2-1 bears it off."""

LOSERS = [
    pytest.param({19: 14}, WinLevel.SINGLE, id="single"),
    pytest.param({19: 15}, WinLevel.GAMMON, id="gammon"),
    pytest.param({19: 14, 5: 1}, WinLevel.BACKGAMMON, id="backgammon"),
]


@pytest.mark.parametrize(("theirs", "level"), LOSERS)
def test_bearing_off_the_last_checker_wins_the_game(
    theirs: dict[int, int], level: WinLevel
) -> None:
    awaiting = game_on(position(LAST_CHECKER, theirs), dice=Dice(2, 1))

    state, events = play_out(awaiting, submit(awaiting, "3/1 1/off"))

    assert events[1:] == [GameWon(winner=WHITE, level=level, points=level.multiplier)]
    assert state.phase is Phase.GAME_OVER
    assert state.score == Score(white=level.multiplier)
    assert state.game is not None
    assert state.game.board.counts(WHITE)[0] == 15


@pytest.mark.parametrize(("theirs", "level"), LOSERS)
def test_a_win_scores_the_cube_times_its_level(
    theirs: dict[int, int], level: WinLevel
) -> None:
    awaiting = with_cube(
        game_on(position(LAST_CHECKER, theirs), dice=Dice(2, 1)),
        Cube(value=4, owner=BLACK),
    )

    state = run(awaiting, submit(awaiting, "3/1 1/off"))

    assert state.score == Score(white=4 * level.multiplier)


def test_a_hit_on_the_way_home_can_turn_a_gammon_into_a_backgammon() -> None:
    # Black's blot on White's 7-point is outside White's home board, which would be
    # a gammon; the winning play hits it, and a checker on the bar is a backgammon.
    awaiting = game_on(position({13: 1}, {7: 1, 19: 14}), dice=Dice(6, 6))

    state, events = play_out(awaiting, submit(awaiting, "13/7* 7/1 1/off(6)"))

    assert events[1:] == [GameWon(winner=WHITE, level=WinLevel.BACKGAMMON, points=3)]
    assert state.score == Score(white=3)


def test_a_black_win_scores_for_black() -> None:
    board = position(LAST_CHECKER, {19: 15}, side=BLACK)
    awaiting = game_on(board, turn=BLACK, dice=Dice(1, 2))

    state = run(awaiting, submit(awaiting, "3/1 1/off"))

    assert state.score == Score(black=2)


@pytest.mark.parametrize(
    ("before", "theirs", "after"),
    [
        pytest.param(Score(white=4), {19: 14}, Score(white=5), id="exactly"),
        pytest.param(
            Score(white=4, black=4), {19: 15}, Score(white=6, black=4), id="beyond"
        ),
    ],
)
def test_reaching_the_length_wins_the_match_and_keeps_every_point(
    before: Score, theirs: dict[int, int], after: Score
) -> None:
    awaiting = replace(
        game_on(position(LAST_CHECKER, theirs), dice=Dice(2, 1)), score=before
    )

    state, events = play_out(awaiting, submit(awaiting, "3/1 1/off"))

    assert [type(event) for event in events] == [PlayMade, GameWon, MatchWon]
    assert events[-1] == MatchWon(winner=WHITE)
    assert state.phase is Phase.MATCH_OVER
    assert state.winner is WHITE
    assert state.score == after


def test_a_win_short_of_the_length_waits_for_the_next_game() -> None:
    awaiting = replace(
        game_on(position(LAST_CHECKER, {19: 14}), dice=Dice(2, 1)),
        score=Score(white=3, black=4),
    )

    state = run(awaiting, submit(awaiting, "3/1 1/off"))

    assert state.phase is Phase.GAME_OVER
    assert state.score == Score(white=4, black=4)


def test_a_money_session_never_ends_by_points() -> None:
    awaiting = replace(
        game_on(position(LAST_CHECKER, {19: 15}), dice=Dice(2, 1), settings=MONEY),
        score=Score(white=1_000, black=7),
    )

    state, events = play_out(awaiting, submit(awaiting, "3/1 1/off"))

    assert [type(event) for event in events] == [PlayMade, GameWon]
    assert state.phase is Phase.GAME_OVER
    assert state.score == Score(white=1_002, black=7)


# --------------------------------------------------------------------- the cube


def doubled(state: MatchState) -> MatchState:
    """Let the side on turn double, so that its opponent must answer."""
    assert state.game is not None
    return run(state, OfferDouble(side=state.game.turn))


@pytest.mark.parametrize("side", list(Side))
def test_either_side_may_double_a_centred_cube_before_rolling(side: Side) -> None:
    before = game_on(starting_board(), turn=side)

    state, events = play_out(before, OfferDouble(side=side))

    assert events == [CubeOffered(side=side)]
    assert state.phase is Phase.CUBE_OFFERED
    assert state.game == before.game


def test_a_take_doubles_the_cube_gives_it_to_the_taker_and_the_doubler_rolls() -> None:
    offered = doubled(game_on(starting_board()))

    state, events = play_out(offered, TakeDouble(side=BLACK))

    assert events == [CubeTaken(side=BLACK)]
    assert state.phase is Phase.TURN_START
    assert state.game == GameState(
        board=starting_board(), turn=WHITE, cube=Cube(value=2, owner=BLACK)
    )
    assert run(state, Roll(side=WHITE, dice=Dice(4, 2))).phase is Phase.AWAITING_PLAY


@pytest.mark.parametrize("value", [1, 2, 16])
def test_a_drop_gives_the_doubler_the_game_at_the_cube_before_the_double(
    value: int,
) -> None:
    owner = None if value == 1 else WHITE
    money = game_on(starting_board(), settings=MONEY)
    offered = doubled(with_cube(money, Cube(value=value, owner=owner)))

    state, events = play_out(offered, DropDouble(side=BLACK))

    assert events == [
        CubeDropped(side=BLACK),
        GameWon(winner=WHITE, level=WinLevel.SINGLE, points=value),
    ]
    assert state.phase is Phase.GAME_OVER
    assert state.score == Score(white=value)


def test_a_drop_that_gives_the_doubler_its_last_points_ends_the_match() -> None:
    offered = doubled(replace(game_on(starting_board()), score=Score(white=4, black=1)))

    state, events = play_out(offered, DropDouble(side=BLACK))

    assert events[-1] == MatchWon(winner=WHITE)
    assert state.phase is Phase.MATCH_OVER


def test_the_owner_redoubles_and_the_cube_changes_hands() -> None:
    owned = with_cube(game_on(starting_board()), Cube(value=2, owner=WHITE))

    state = run(doubled(owned), TakeDouble(side=BLACK))

    assert state.game is not None
    assert state.game.cube == Cube(value=4, owner=BLACK)


def test_only_the_cubes_owner_may_double_it() -> None:
    owned = with_cube(game_on(starting_board()), Cube(value=2, owner=BLACK))

    with pytest.raises(CubeOwnerError, match="Black owns the cube at 2"):
        DECIDER.decide(owned, OfferDouble(side=WHITE))


def test_the_doubler_cannot_double_again_after_a_take() -> None:
    taken = run(doubled(game_on(starting_board())), TakeDouble(side=BLACK))

    with pytest.raises(CubeOwnerError, match="only Black may double"):
        DECIDER.decide(taken, OfferDouble(side=WHITE))


def test_the_cube_cannot_pass_the_matchs_maximum() -> None:
    settings = MatchSettings(length=None, crawford=False, jacoby=False, max_cube=4)
    owned = with_cube(
        game_on(starting_board(), settings=settings), Cube(value=4, owner=WHITE)
    )

    with pytest.raises(CubeLimitError, match=r"at 4: .* maximum of 4"):
        DECIDER.decide(owned, OfferDouble(side=WHITE))


def test_a_double_may_reach_the_maximum_exactly() -> None:
    settings = MatchSettings(length=None, crawford=False, jacoby=False, max_cube=4)
    owned = with_cube(
        game_on(starting_board(), settings=settings), Cube(value=2, owner=WHITE)
    )

    state = run(doubled(owned), TakeDouble(side=BLACK))

    assert state.game is not None
    assert state.game.cube == Cube(value=4, owner=BLACK)


def test_a_maximum_cube_of_one_turns_doubling_off() -> None:
    settings = MatchSettings(length=5, crawford=True, jacoby=False, max_cube=1)

    with pytest.raises(CubeLimitError, match="maximum of 1"):
        DECIDER.decide(
            game_on(starting_board(), settings=settings), OfferDouble(side=WHITE)
        )


def test_nobody_doubles_after_rolling() -> None:
    opened = run(create(), StartGame(opening=Dice(6, 1)))

    with pytest.raises(
        WrongPhaseError, match="offer_double is not accepted in AWAITING"
    ):
        DECIDER.decide(opened, OfferDouble(side=WHITE))


def test_only_the_side_on_turn_doubles() -> None:
    with pytest.raises(
        WrongSideError, match="Black cannot offer_double: it is White's"
    ):
        DECIDER.decide(game_on(starting_board()), OfferDouble(side=BLACK))


@pytest.mark.parametrize("answer", [TakeDouble(side=WHITE), DropDouble(side=WHITE)])
def test_only_the_doublers_opponent_answers(answer: TakeDouble | DropDouble) -> None:
    offered = doubled(game_on(starting_board()))

    with pytest.raises(
        WrongSideError,
        match=r"White cannot (take|drop)_double: it made the offer, and Black answers",
    ):
        DECIDER.decide(offered, answer)


# --------------------------------------------------------------------- Crawford


def between_games(
    settings: MatchSettings, score: Score, last: CrawfordStatus = CrawfordStatus.NONE
) -> MatchState:
    """Build a match between two games, after its third, with ``score``."""
    return MatchState(
        settings=settings,
        phase=Phase.GAME_OVER,
        score=score,
        game_number=3,
        crawford=last,
    )


CRAWFORD = CrawfordStatus.CRAWFORD
POST = CrawfordStatus.POST_CRAWFORD
NONE = CrawfordStatus.NONE


@pytest.mark.parametrize(
    ("settings", "score", "last", "status"),
    [
        pytest.param(FIVE_POINTS, Score(white=3, black=2), NONE, NONE, id="3-2"),
        pytest.param(FIVE_POINTS, Score(white=4, black=2), NONE, CRAWFORD, id="4-2"),
        pytest.param(FIVE_POINTS, Score(white=1, black=4), NONE, CRAWFORD, id="1-4"),
        pytest.param(FIVE_POINTS, Score(white=4, black=3), CRAWFORD, POST, id="after"),
        pytest.param(FIVE_POINTS, Score(white=4, black=4), CRAWFORD, POST, id="4-4"),
        pytest.param(FIVE_POINTS, Score(white=4, black=4), POST, POST, id="still"),
        pytest.param(
            MatchSettings(length=2, crawford=True, jacoby=False),
            Score(black=1),
            NONE,
            CRAWFORD,
            id="2-point match, 0-1",
        ),
        pytest.param(ONE_POINT, Score(), NONE, NONE, id="1-point match"),
        pytest.param(NO_CRAWFORD, Score(white=4, black=1), NONE, NONE, id="no rule"),
        pytest.param(MONEY, Score(white=40, black=4), NONE, NONE, id="money"),
    ],
)
def test_the_game_after_a_side_first_reaches_match_point_is_the_crawford_game(
    settings: MatchSettings, score: Score, last: CrawfordStatus, status: CrawfordStatus
) -> None:
    state, events = play_out(
        between_games(settings, score, last), StartGame(opening=Dice(5, 2))
    )

    assert events[0] == GameStarted(number=4, score=score, crawford=status)
    assert state.crawford is status


@pytest.mark.parametrize("side", list(Side))
def test_nobody_doubles_in_the_crawford_game(side: Side) -> None:
    crawford = replace(
        game_on(starting_board(), turn=side), score=Score(white=4), crawford=CRAWFORD
    )

    with pytest.raises(CrawfordCubeError, match="Crawford game"):
        DECIDER.decide(crawford, OfferDouble(side=side))


def test_the_cube_is_back_after_the_crawford_game() -> None:
    post = replace(
        game_on(starting_board(), turn=BLACK),
        score=Score(white=4, black=2),
        crawford=POST,
    )

    assert run(post, OfferDouble(side=BLACK)).phase is Phase.CUBE_OFFERED


# --------------------------------------------------------------------- resignations


def resigned(state: MatchState, level: WinLevel = WinLevel.SINGLE) -> MatchState:
    """Let the side on turn offer to resign at ``level``."""
    assert state.game is not None
    return run(state, OfferResignation(side=state.game.turn, level=level))


def test_a_resignation_offered_before_rolling_waits_for_the_answer() -> None:
    before = game_on(starting_board())

    state, events = play_out(
        before, OfferResignation(side=WHITE, level=WinLevel.GAMMON)
    )

    assert events == [ResignOffered(side=WHITE, level=WinLevel.GAMMON)]
    assert state.phase is Phase.RESIGN_OFFERED
    assert state.resignation is WinLevel.GAMMON
    assert state.game == before.game


def test_a_resignation_offered_after_rolling_keeps_the_dice_on_the_board() -> None:
    opened = run(create(), StartGame(opening=Dice(6, 1)))

    state = resigned(opened)

    assert state.phase is Phase.RESIGN_OFFERED
    assert state.game is not None
    assert state.game.dice == Dice(6, 1)


@pytest.mark.parametrize("level", list(WinLevel))
@pytest.mark.parametrize("value", [1, 2])
def test_an_accepted_resignation_scores_its_level_times_the_cube(
    level: WinLevel, value: int
) -> None:
    owner = None if value == 1 else BLACK
    money = with_cube(
        game_on(starting_board(), settings=MONEY), Cube(value=value, owner=owner)
    )

    state, events = play_out(resigned(money, level), AcceptResignation(side=BLACK))

    points = value * level.multiplier
    assert events == [
        ResignAccepted(side=BLACK),
        GameWon(winner=BLACK, level=level, points=points),
    ]
    assert state.phase is Phase.GAME_OVER
    assert state.resignation is None
    assert state.score == Score(black=points)


@pytest.mark.parametrize(
    ("cube", "points"),
    [(Cube(), 1), (Cube(value=2, owner=WHITE), 4)],
    ids=["centred: counts single", "turned: counts double"],
)
def test_a_resigned_gammon_follows_the_jacoby_rule(cube: Cube, points: int) -> None:
    jacoby = with_cube(game_on(starting_board(), settings=JACOBY), cube)

    state = run(resigned(jacoby, WinLevel.GAMMON), AcceptResignation(side=BLACK))

    assert state.score == Score(black=points)


def test_an_accepted_resignation_after_rolling_clears_the_dice() -> None:
    opened = run(create(), StartGame(opening=Dice(6, 1)))

    state = run(resigned(opened), AcceptResignation(side=BLACK))

    assert state.game is not None
    assert state.game.dice is None


def test_an_accepted_resignation_that_reaches_the_length_ends_the_match() -> None:
    match_point = replace(game_on(starting_board()), score=Score(white=1, black=4))

    state, events = play_out(resigned(match_point), AcceptResignation(side=BLACK))

    assert events[-1] == MatchWon(winner=BLACK)
    assert state.phase is Phase.MATCH_OVER
    assert state.winner is BLACK


def test_a_rejected_resignation_resumes_the_turn_before_rolling() -> None:
    before = game_on(starting_board())

    state, events = play_out(resigned(before), RejectResignation(side=BLACK))

    assert events == [ResignRejected(side=BLACK)]
    assert state == before


def test_a_rejected_resignation_resumes_the_play_with_the_same_dice() -> None:
    opened = run(create(), StartGame(opening=Dice(6, 1)))

    state = run(resigned(opened, WinLevel.BACKGAMMON), RejectResignation(side=BLACK))

    assert state == opened
    assert run(state, submit(state, "13/7 8/7")).phase is Phase.TURN_START


def test_a_side_may_offer_again_after_a_rejection() -> None:
    rejected = run(resigned(game_on(starting_board())), RejectResignation(side=BLACK))

    state = run(resigned(rejected, WinLevel.GAMMON), AcceptResignation(side=BLACK))

    assert state.score == Score(black=2)


def test_only_the_side_on_turn_offers_to_resign() -> None:
    with pytest.raises(WrongSideError, match="Black cannot offer_resignation: it is"):
        DECIDER.decide(
            game_on(starting_board()),
            OfferResignation(side=BLACK, level=WinLevel.SINGLE),
        )


@pytest.mark.parametrize(
    "answer", [AcceptResignation(side=WHITE), RejectResignation(side=WHITE)]
)
def test_the_resigning_side_does_not_answer_its_own_offer(
    answer: AcceptResignation | RejectResignation,
) -> None:
    offered = resigned(game_on(starting_board()))

    with pytest.raises(WrongSideError, match=r"White cannot .*_resignation: it made"):
        DECIDER.decide(offered, answer)


def test_nobody_resigns_while_a_double_is_offered() -> None:
    offered = doubled(game_on(starting_board()))

    with pytest.raises(WrongPhaseError, match="offer_resignation is not accepted in"):
        DECIDER.decide(offered, OfferResignation(side=BLACK, level=WinLevel.SINGLE))


# --------------------------------------------------------------------- forfeits


@pytest.mark.parametrize("side", list(Side))
def test_either_side_may_forfeit_before_the_first_game(side: Side) -> None:
    state, events = play_out(create(), Forfeit(side=side))

    assert events == [MatchForfeited(side=side)]
    assert state.phase is Phase.MATCH_OVER
    assert state.winner is side.opponent
    assert state.score == Score()


@pytest.mark.parametrize("side", list(Side))
def test_a_forfeit_with_dice_on_the_board_clears_them_and_keeps_the_score(
    side: Side,
) -> None:
    playing = replace(
        run(create(), StartGame(opening=Dice(6, 1))), score=Score(white=1, black=3)
    )

    state = run(playing, Forfeit(side=side))

    assert state.phase is Phase.MATCH_OVER
    assert state.winner is side.opponent
    assert state.score == Score(white=1, black=3)
    assert state.game is not None
    assert state.game.dice is None


@pytest.mark.parametrize(
    "command", [StartGame(opening=Dice(3, 1)), Forfeit(side=BLACK)]
)
def test_a_finished_match_accepts_nothing(command: StartGame | Forfeit) -> None:
    over = run(create(), Forfeit(side=WHITE))

    with pytest.raises(WrongPhaseError, match="MATCH_OVER: the match is over"):
        DECIDER.decide(over, command)


# --------------------------------------------------------------------- evolve and fold


def test_folding_the_log_from_the_start_or_from_a_snapshot_gives_the_same_state() -> (
    None
):
    commands = (
        CreateMatch(settings=FIVE_POINTS, white=ALICE, black=BOB),
        StartGame(opening=Dice(2, 2)),
        StartGame(opening=Dice(3, 5)),
        Forfeit(side=BLACK),
    )
    live, events = play_out(None, *commands)

    assert DECIDER.fold(events) == live
    for cut in range(1, len(events)):
        snapshot = DECIDER.fold(events[:cut])
        assert snapshot is not None
        assert DECIDER.fold(events[cut:], snapshot) == live


def test_an_empty_log_folds_to_no_match() -> None:
    assert DECIDER.fold([]) is None


def test_a_log_starts_with_the_creation_of_its_match() -> None:
    event = GameStarted(number=1, score=Score(), crawford=CrawfordStatus.NONE)

    with pytest.raises(InvalidStateError, match="starts with MatchCreated"):
        DECIDER.evolve(None, event)


def test_an_event_that_needs_a_game_fails_loudly_without_one() -> None:
    with pytest.raises(InvalidStateError, match="no game in progress"):
        DECIDER.evolve(create(), TurnPassed(side=WHITE))


def test_a_play_the_board_does_not_allow_fails_loudly() -> None:
    corrupt = PlayMade(side=WHITE, play=Play((move(13, 7, 6),)))

    with pytest.raises(IllegalMoveError, match="cannot play 13/7"):
        DECIDER.evolve(game_on(RUNNER, dice=Dice(6, 5)), corrupt)


def test_deciding_twice_gives_the_same_events() -> None:
    command = StartGame(opening=Dice(4, 2))

    assert DECIDER.decide(create(), command) == DECIDER.decide(create(), command)


def test_the_decider_holds_no_state() -> None:
    assert MatchDecider.__slots__ == ()
    assert not hasattr(MatchDecider(), "__dict__")
