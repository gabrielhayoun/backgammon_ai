"""Retries, late clicks and races: what makes a turn command safe to send (ADR-005).

A repeated command id gets the first answer again; a stale turn id is refused; a commit
that loses a race to another writer is run again, and then answered as a duplicate or
refused as stale; dice are drawn, then committed, and only then published; and a
command whose commit fails leaves no trace.
"""

import pytest
from server_builders import ALICE, BLACK, RANDOM, WHITE, principal, run_async
from server_fakes import (
    Journal,
    JournalingUnitOfWork,
    RivalledUnitOfWork,
    ScriptedDice,
)
from server_harness import Harness

from backgammon_engine import CubeOffered, Dice, OpeningRolled, PlayId, WinLevel
from backgammon_server.application.actions import (
    AnswerDouble,
    ChoosePlay,
    Double,
    Resign,
    RollDice,
    StartNextGame,
    TurnAction,
    TurnCommand,
)
from backgammon_server.application.errors import (
    NotAParticipantError,
    StaleTurnError,
)
from backgammon_server.application.handle_turn_command import (
    MAX_OPENING_ROLLS,
    HandleTurnCommand,
)
from backgammon_server.application.ids import CmdId, MatchId, TurnId

ALICE_PLAYS = principal(ALICE)
BOT_PLAYS = principal(RANDOM)


class AlwaysTies:
    """A broken dice source: every roll is a double, so every opening roll ties."""

    def __init__(self) -> None:
        self.rolls = 0

    def roll(self) -> Dice:
        self.rolls += 1
        return Dice(3, 3)


async def black_on_turn(harness: Harness) -> MatchId:
    """A hot-seat match: White opened with 3-1 and played; Black is on turn."""
    match = await harness.hot_seat()
    await harness.act(ALICE_PLAYS, match, StartNextGame())
    await harness.act(ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(0)))
    return match


def a_rival(harness: Harness) -> HandleTurnCommand:
    """The same use case over the same database, but outside the race: a rival."""
    return HandleTurnCommand(
        unit_of_work=harness.database.unit_of_work,
        publisher=harness.publisher,
        dice=harness.dice,
        clock=harness.clock,
    )


def race_of(harness: Harness) -> RivalledUnitOfWork:
    race = harness.unit_of_work
    assert isinstance(race, RivalledUnitOfWork)
    return race


# --------------------------------------------------------------------- duplicates


@run_async
async def test_a_repeated_command_gets_the_first_answer_and_changes_nothing() -> None:
    dice = ScriptedDice((3, 1), (6, 5))
    harness = Harness(dice=dice)
    match = await black_on_turn(harness)
    first = await harness.act(ALICE_PLAYS, match, RollDice(), cmd_id="roll-1")
    log, published = await harness.log(match), list(harness.publisher.published)

    again = await harness.act(
        ALICE_PLAYS, match, RollDice(), cmd_id="roll-1", turn_id=first.version - 1
    )

    assert again.duplicate
    assert again.events == first.events
    assert (again.state, again.version) == (first.state, first.version)
    assert await harness.log(match) == log
    assert harness.publisher.published == published
    assert dice.drawn == [Dice(3, 1), Dice(6, 5)]


@pytest.mark.parametrize(
    "action",
    [RollDice(), Double(), ChoosePlay(play_id=PlayId(0))],
    ids=repr,
)
@run_async
async def test_a_repeat_is_answered_by_its_id_whatever_it_now_asks(
    action: TurnAction,
) -> None:
    harness = Harness(dice=ScriptedDice((3, 1), (6, 5)))
    match = await black_on_turn(harness)
    first = await harness.act(ALICE_PLAYS, match, RollDice(), cmd_id="roll-1")

    again = await harness.act(ALICE_PLAYS, match, action, cmd_id="roll-1")

    assert (again.duplicate, again.events) == (True, first.events)


@run_async
async def test_a_repeat_after_later_commands_shows_where_the_match_stands_now() -> None:
    harness = Harness(dice=ScriptedDice((3, 1), (6, 5)))
    match = await black_on_turn(harness)
    first = await harness.act(ALICE_PLAYS, match, Double(), cmd_id="double-1")
    later = await harness.act(ALICE_PLAYS, match, AnswerDouble(take=True))

    again = await harness.act(ALICE_PLAYS, match, Double(), cmd_id="double-1")

    assert again.events == first.events
    assert [recorded.event for recorded in again.events] == [CubeOffered(side=BLACK)]
    assert (again.state, again.version) == (later.state, later.version)


@run_async
async def test_every_repeat_gets_the_same_answer() -> None:
    harness = Harness(dice=ScriptedDice((3, 1)))
    match = await harness.hot_seat()
    first = await harness.act(ALICE_PLAYS, match, StartNextGame(), cmd_id="start")

    repeats = [
        await harness.act(ALICE_PLAYS, match, StartNextGame(), cmd_id="start")
        for _ in range(3)
    ]

    assert all(repeat.duplicate for repeat in repeats)
    assert {repeat.events for repeat in repeats} == {first.events}


@run_async
async def test_a_command_id_of_one_match_is_a_new_command_in_another() -> None:
    harness = Harness(dice=ScriptedDice((3, 1), (5, 2)))
    first_match = await harness.hot_seat()
    second_match = await harness.hot_seat()

    first = await harness.act(ALICE_PLAYS, first_match, StartNextGame(), cmd_id="c-1")
    second = await harness.act(ALICE_PLAYS, second_match, StartNextGame(), cmd_id="c-1")

    assert not first.duplicate
    assert not second.duplicate
    assert second.events[-1].event == OpeningRolled(dice=Dice(5, 2), opener=WHITE)


@run_async
async def test_a_repeat_is_answered_whichever_seat_sends_it() -> None:
    harness = Harness(dice=ScriptedDice((3, 1)))
    match = await harness.against_bot()
    first = await harness.act(ALICE_PLAYS, match, StartNextGame(), cmd_id="c-1")

    again = await harness.act(BOT_PLAYS, match, StartNextGame(), cmd_id="c-1")

    assert (again.duplicate, again.events) == (True, first.events)


# --------------------------------------------------------------------- stale turns


@pytest.mark.parametrize("offset", [-1, 1, -4])
@run_async
async def test_a_turn_id_other_than_the_matchs_version_is_stale(offset: int) -> None:
    dice = ScriptedDice((3, 1), (6, 5))
    harness = Harness(dice=dice)
    match = await black_on_turn(harness)
    _, version = await harness.current(match)

    with pytest.raises(StaleTurnError) as refused:
        await harness.act(ALICE_PLAYS, match, RollDice(), turn_id=version + offset)

    assert (refused.value.current, refused.value.received) == (
        version,
        version + offset,
    )
    assert dice.drawn == [Dice(3, 1)]
    assert len(await harness.log(match)) == version


@run_async
async def test_a_stranger_is_refused_for_its_seat_before_its_turn_id() -> None:
    harness = Harness(dice=ScriptedDice((3, 1)))
    match = await harness.hot_seat()

    with pytest.raises(NotAParticipantError):
        await harness.act(principal(RANDOM), match, StartNextGame(), turn_id=99)


# --------------------------------------------------------------------- races


@run_async
async def test_a_command_that_loses_a_race_is_run_again_and_found_stale() -> None:
    harness = Harness(dice=ScriptedDice((3, 1)), wrap=RivalledUnitOfWork)
    match = await black_on_turn(harness)
    _, version = await harness.current(match)
    rival = a_rival(harness)

    async def double_first() -> None:
        await rival.execute(
            ALICE_PLAYS,
            TurnCommand(
                match_id=match,
                cmd_id=CmdId("rival"),
                turn_id=TurnId(version),
                action=Double(),
            ),
        )

    race_of(harness).race(double_first)
    with pytest.raises(StaleTurnError) as refused:
        await harness.act(
            ALICE_PLAYS,
            match,
            Resign(level=WinLevel.SINGLE),
            cmd_id="mine",
            turn_id=version,
        )

    assert (refused.value.current, refused.value.received) == (version + 1, version)
    log = await harness.log(match)
    assert [recorded.cmd_id for recorded in log[version:]] == ["rival"]


@run_async
async def test_a_retry_racing_its_original_is_answered_as_the_duplicate() -> None:
    harness = Harness(dice=ScriptedDice((3, 1)), wrap=RivalledUnitOfWork)
    match = await black_on_turn(harness)
    _, version = await harness.current(match)
    rival = a_rival(harness)
    command = TurnCommand(
        match_id=match, cmd_id=CmdId("double"), turn_id=TurnId(version), action=Double()
    )

    async def original_first() -> None:
        await rival.execute(ALICE_PLAYS, command)

    race_of(harness).race(original_first)
    outcome = await harness.handle_turn_command.execute(ALICE_PLAYS, command)

    assert outcome.duplicate
    assert [recorded.seq for recorded in outcome.events] == [version + 1]
    assert len(await harness.log(match)) == version + 1


# --------------------------------------------------------------------- order


@run_async
async def test_dice_are_drawn_then_committed_and_only_then_published() -> None:
    journal: Journal = []
    harness = Harness(
        dice=ScriptedDice((3, 1), (6, 5), journal=journal),
        wrap=lambda inner: JournalingUnitOfWork(inner, journal),
        journal=journal,
    )
    match = await black_on_turn(harness)
    journal.clear()

    outcome = await harness.act(ALICE_PLAYS, match, RollDice())

    assert journal == ["draw", "commit", "publish"]
    assert harness.publisher.published[-1] == (match, outcome.events)
    assert all(harness.publisher.committed_when_published)


@run_async
async def test_tied_openings_are_all_drawn_before_the_one_commit() -> None:
    journal: Journal = []
    harness = Harness(
        dice=ScriptedDice((2, 2), (5, 5), (4, 1), journal=journal),
        wrap=lambda inner: JournalingUnitOfWork(inner, journal),
        journal=journal,
    )
    match = await harness.hot_seat()
    journal.clear()

    await harness.act(ALICE_PLAYS, match, StartNextGame())

    assert journal == ["draw", "draw", "draw", "commit", "publish"]


@run_async
async def test_a_command_whose_commit_fails_leaves_no_trace() -> None:
    dice = ScriptedDice((3, 1), (6, 5))
    harness = Harness(dice=dice, wrap=RivalledUnitOfWork)
    match = await black_on_turn(harness)
    log, published = await harness.log(match), list(harness.publisher.published)
    record = await harness.record(match)

    async def database_goes_away() -> None:
        raise ConnectionError("the database went away")

    race_of(harness).race(database_goes_away)
    with pytest.raises(ConnectionError, match="went away"):
        await harness.act(ALICE_PLAYS, match, RollDice())

    assert await harness.log(match) == log
    assert await harness.record(match) == record
    assert harness.publisher.published == published
    assert dice.drawn[-1] == Dice(6, 5)


@run_async
async def test_a_dice_source_that_only_ties_stops_the_game_from_starting() -> None:
    dice = AlwaysTies()
    harness = Harness(dice=dice)
    match = await harness.hot_seat()

    with pytest.raises(RuntimeError, match="100 tied opening rolls"):
        await harness.act(ALICE_PLAYS, match, StartNextGame())

    assert dice.rolls == MAX_OPENING_ROLLS
    assert len(await harness.log(match)) == 1
