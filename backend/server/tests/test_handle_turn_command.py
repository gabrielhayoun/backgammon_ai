"""Handling a turn command: every action through the engine, as one unit of work.

The expected events come from the engine's own decider, so these tests check what the
use case adds: the side it acts for, the dice it draws, the log, the snapshot, the
publication, and the checks it makes first.
"""

from datetime import timedelta

import pytest
from server_builders import (
    ADMIN,
    ALICE,
    BLACK,
    BOB,
    DECIDER,
    NOW,
    ONE_POINT,
    OWNER,
    RANDOM,
    SPECTATOR,
    WHITE,
    awaiting_play,
    created,
    principal,
    run_async,
)
from server_fakes import ScriptedDice
from server_harness import Harness

from backgammon_engine import (
    CubeDropped,
    CubeOffered,
    CubeOwnerError,
    CubeTaken,
    Dice,
    DiceRolled,
    GameStarted,
    GameWon,
    MatchWon,
    OpeningRolled,
    Phase,
    PlayId,
    PlayMade,
    ResignAccepted,
    ResignOffered,
    ResignRejected,
    StartGame,
    UnknownPlayError,
    WinLevel,
    WrongPhaseError,
    WrongSideError,
    legal_plays,
)
from backgammon_server.application.actions import (
    AnswerDouble,
    AnswerResignation,
    ChoosePlay,
    Double,
    Resign,
    RollDice,
    StartNextGame,
    TurnAction,
)
from backgammon_server.application.errors import (
    MatchNotFoundError,
    NotAParticipantError,
    RoleRequiredError,
)
from backgammon_server.application.identity import User
from backgammon_server.application.ids import MatchId

ALICE_PLAYS = principal(ALICE)
BOT_PLAYS = principal(RANDOM)

EVERY_ACTION: list[TurnAction] = [
    StartNextGame(),
    RollDice(),
    ChoosePlay(play_id=PlayId(0)),
    Double(),
    AnswerDouble(take=True),
    Resign(level=WinLevel.SINGLE),
    AnswerResignation(accept=False),
]


async def black_on_turn(harness: Harness) -> MatchId:
    """A hot-seat match: White opened with 3-1 and played; Black is on turn."""
    match = await harness.hot_seat()
    await harness.act(ALICE_PLAYS, match, StartNextGame())
    await harness.act(ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(0)))
    return match


# --------------------------------------------------------------------- the actions


@run_async
async def test_the_next_game_starts_with_an_opening_roll_from_the_dice_source() -> None:
    harness = Harness(dice=ScriptedDice((3, 1)))
    match = await harness.hot_seat()

    outcome = await harness.act(ALICE_PLAYS, match, StartNextGame(), cmd_id="c-1")

    opening = DECIDER.decide(created(), StartGame(opening=Dice(3, 1)))
    assert [recorded.event for recorded in outcome.events] == list(opening)
    assert [recorded.seq for recorded in outcome.events] == [2, 3]
    assert {recorded.cmd_id for recorded in outcome.events} == {"c-1"}
    assert {recorded.recorded_at for recorded in outcome.events} == {NOW}
    assert (outcome.state, outcome.version, outcome.duplicate) == (
        awaiting_play(),
        3,
        False,
    )
    assert outcome.turn_id == 3


@run_async
async def test_tied_opening_rolls_are_rolled_again_and_all_recorded_at_once() -> None:
    dice = ScriptedDice((4, 4), (2, 2), (6, 1))
    harness = Harness(dice=dice)
    match = await harness.hot_seat()

    outcome = await harness.act(ALICE_PLAYS, match, StartNextGame())

    assert [type(recorded.event) for recorded in outcome.events] == [
        OpeningRolled,
        OpeningRolled,
        GameStarted,
        OpeningRolled,
    ]
    openers = [
        (recorded.event.dice, recorded.event.opener)
        for recorded in outcome.events
        if isinstance(recorded.event, OpeningRolled)
    ]
    assert openers == [(Dice(4, 4), None), (Dice(2, 2), None), (Dice(6, 1), WHITE)]
    assert [recorded.seq for recorded in outcome.events] == [2, 3, 4, 5]
    assert dice.drawn == [Dice(4, 4), Dice(2, 2), Dice(6, 1)]


@pytest.mark.parametrize("play_id", [0, 1, 3])
@run_async
async def test_a_chosen_play_is_recorded_as_the_engines_canonical_play(
    play_id: int,
) -> None:
    harness = Harness(dice=ScriptedDice((3, 1)))
    match = await harness.hot_seat()
    opened = await harness.act(ALICE_PLAYS, match, StartNextGame())

    outcome = await harness.act(ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(play_id)))

    assert opened.state.game is not None
    plays = legal_plays(opened.state.game.board, WHITE, Dice(3, 1))
    assert [recorded.event for recorded in outcome.events] == [
        PlayMade(side=WHITE, play=plays[play_id])
    ]
    assert outcome.state.phase is Phase.TURN_START
    assert outcome.version == opened.version + 1


@run_async
async def test_a_roll_records_the_dice_drawn_for_the_side_on_turn() -> None:
    harness = Harness(dice=ScriptedDice((3, 1), (6, 5)))
    match = await black_on_turn(harness)

    outcome = await harness.act(ALICE_PLAYS, match, RollDice())

    assert [recorded.event for recorded in outcome.events] == [
        DiceRolled(side=BLACK, dice=Dice(6, 5))
    ]
    assert outcome.state.game is not None
    assert outcome.state.game.dice == Dice(6, 5)


@run_async
async def test_a_double_is_offered_by_the_side_on_turn_and_taken_by_the_other() -> None:
    harness = Harness(dice=ScriptedDice((3, 1)))
    match = await black_on_turn(harness)

    offered = await harness.act(ALICE_PLAYS, match, Double())
    taken = await harness.act(ALICE_PLAYS, match, AnswerDouble(take=True))

    assert [recorded.event for recorded in offered.events] == [CubeOffered(side=BLACK)]
    assert [recorded.event for recorded in taken.events] == [CubeTaken(side=WHITE)]
    assert taken.state.game is not None
    assert (taken.state.game.cube.value, taken.state.game.cube.owner) == (2, WHITE)


@run_async
async def test_a_dropped_double_ends_the_game() -> None:
    harness = Harness(dice=ScriptedDice((3, 1)))
    match = await black_on_turn(harness)
    await harness.act(ALICE_PLAYS, match, Double())

    dropped = await harness.act(ALICE_PLAYS, match, AnswerDouble(take=False))

    assert [recorded.event for recorded in dropped.events] == [
        CubeDropped(side=WHITE),
        GameWon(winner=BLACK, level=WinLevel.SINGLE, points=1),
    ]
    assert dropped.state.phase is Phase.GAME_OVER


@run_async
async def test_a_resignation_is_rejected_then_offered_again_and_accepted() -> None:
    harness = Harness(dice=ScriptedDice((3, 1)))
    match = await black_on_turn(harness)

    offered = await harness.act(ALICE_PLAYS, match, Resign(level=WinLevel.GAMMON))
    rejected = await harness.act(ALICE_PLAYS, match, AnswerResignation(accept=False))
    await harness.act(ALICE_PLAYS, match, Resign(level=WinLevel.SINGLE))
    accepted = await harness.act(ALICE_PLAYS, match, AnswerResignation(accept=True))

    assert [recorded.event for recorded in offered.events] == [
        ResignOffered(side=BLACK, level=WinLevel.GAMMON)
    ]
    assert [recorded.event for recorded in rejected.events] == [
        ResignRejected(side=WHITE)
    ]
    assert rejected.state.phase is Phase.TURN_START
    assert [recorded.event for recorded in accepted.events] == [
        ResignAccepted(side=WHITE),
        GameWon(winner=WHITE, level=WinLevel.SINGLE, points=1),
    ]


@run_async
async def test_a_command_is_committed_with_the_new_snapshot_and_published() -> None:
    harness = Harness(dice=ScriptedDice((3, 1)))
    match = await harness.hot_seat()
    harness.clock.advance(timedelta(minutes=5))

    outcome = await harness.act(ALICE_PLAYS, match, StartNextGame())

    record = await harness.record(match)
    assert record is not None
    assert (record.state, record.version) == (outcome.state, outcome.version)
    assert record.updated_at == NOW + timedelta(minutes=5)
    assert record.created_at == NOW
    assert (await harness.log(match))[1:] == outcome.events
    assert {recorded.recorded_at for recorded in outcome.events} == {
        NOW + timedelta(minutes=5)
    }
    assert harness.publisher.published[-1] == (match, outcome.events)
    assert harness.publisher.committed_when_published == [True, True]


# --------------------------------------------------------------------- the engine


@run_async
async def test_a_refused_roll_records_nothing_and_its_dice_are_never_shown() -> None:
    dice = ScriptedDice((6, 5))
    harness = Harness(dice=dice)
    match = await harness.hot_seat()

    with pytest.raises(WrongPhaseError, match="roll is not accepted in GAME_OVER"):
        await harness.act(ALICE_PLAYS, match, RollDice())

    assert dice.drawn == [Dice(6, 5)]
    assert len(await harness.log(match)) == 1
    assert len(harness.publisher.published) == 1


@run_async
async def test_a_single_seat_cannot_act_out_of_turn() -> None:
    harness = Harness(dice=ScriptedDice((1, 6)))
    match = await harness.against_bot(side=WHITE)
    await harness.act(ALICE_PLAYS, match, StartNextGame())

    with pytest.raises(WrongSideError, match="White cannot submit_play"):
        await harness.act(ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(0)))

    assert len(await harness.log(match)) == 3


@run_async
async def test_a_bot_acts_in_its_own_seat_with_its_own_principal() -> None:
    harness = Harness(dice=ScriptedDice((1, 6)))
    match = await harness.against_bot(side=WHITE)
    await harness.act(ALICE_PLAYS, match, StartNextGame())

    outcome = await harness.act(BOT_PLAYS, match, ChoosePlay(play_id=PlayId(0)))

    assert isinstance(outcome.events[0].event, PlayMade)
    assert outcome.events[0].event.side is BLACK


@run_async
async def test_an_unknown_play_id_is_refused() -> None:
    harness = Harness(dice=ScriptedDice((3, 1)))
    match = await harness.hot_seat()
    await harness.act(ALICE_PLAYS, match, StartNextGame())

    with pytest.raises(UnknownPlayError, match="no legal play has id 99"):
        await harness.act(ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(99)))


@run_async
async def test_only_the_cubes_owner_may_double_again() -> None:
    harness = Harness(dice=ScriptedDice((3, 1)))
    match = await black_on_turn(harness)
    await harness.act(ALICE_PLAYS, match, Double())
    await harness.act(ALICE_PLAYS, match, AnswerDouble(take=True))

    with pytest.raises(CubeOwnerError, match="White owns the cube"):
        await harness.act(ALICE_PLAYS, match, Double())


@pytest.mark.parametrize("action", EVERY_ACTION, ids=repr)
@run_async
async def test_a_finished_match_refuses_every_action(action: TurnAction) -> None:
    harness = Harness(dice=ScriptedDice((3, 1), (5, 2)))
    match = await harness.hot_seat(ONE_POINT)
    await harness.act(ALICE_PLAYS, match, StartNextGame())
    await harness.act(ALICE_PLAYS, match, Resign(level=WinLevel.SINGLE))
    won = await harness.act(ALICE_PLAYS, match, AnswerResignation(accept=True))
    assert won.events[-1].event == MatchWon(winner=BLACK)

    with pytest.raises(WrongPhaseError, match="the match is over"):
        await harness.act(ALICE_PLAYS, match, action)

    assert len(await harness.log(match)) == won.version


# --------------------------------------------------------------------- seats and roles


@pytest.mark.parametrize("user", [BOB, ADMIN, OWNER], ids=repr)
@run_async
async def test_a_principal_without_a_seat_is_refused_whatever_it_sends(
    user: User,
) -> None:
    harness = Harness(dice=ScriptedDice((3, 1)))
    match = await harness.hot_seat()

    with pytest.raises(NotAParticipantError, match="holds no seat in match match-1"):
        await harness.act(principal(user), match, StartNextGame())

    assert harness.dice.roll() == Dice(3, 1)
    assert len(await harness.log(match)) == 1


@run_async
async def test_a_principal_without_the_player_role_is_refused() -> None:
    harness = Harness()
    match = await harness.hot_seat()

    with pytest.raises(RoleRequiredError, match="needs the player role"):
        await harness.act(principal(SPECTATOR), match, StartNextGame())


@run_async
async def test_an_unknown_match_is_refused() -> None:
    harness = Harness()

    with pytest.raises(MatchNotFoundError, match="no match has id match-9"):
        await harness.act(ALICE_PLAYS, MatchId("match-9"), RollDice(), turn_id=1)
