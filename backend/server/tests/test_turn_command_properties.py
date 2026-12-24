"""Any sequence of turn commands keeps a match's store consistent (spec BG-21, I004).

Hypothesis plays a match between Alice and the Random bot through ``HandleTurnCommand``.
Most steps are what the acting seat would sensibly send; the others are noise: a
stranger, a repeated command id, a stale or early turn id, any action from any seat.
After every step the answer must be the one the rules of the application give:

- a stranger is refused, whatever it sends;
- a command id the match has recorded is answered as the duplicate, with its events;
- a fresh command with another turn id than the match's version is stale;
- anything else is applied or refused by the engine.

Applied commands extend the log without gaps, fold into the new state and are published
once; everything else leaves the log, the snapshot and the publications as they were.
At the end, folding the whole log gives the stored snapshot.
"""

import asyncio
from typing import Final

from hypothesis import event, given, settings
from hypothesis import strategies as st
from server_builders import ALICE, BOB, DECIDER, FIVE_POINTS, RANDOM, principal
from server_harness import Harness

from backgammon_engine import (
    IllegalCommandError,
    MatchState,
    Phase,
    PlayId,
    Side,
    UnknownPlayError,
    WinLevel,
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
    TurnCommand,
    TurnOutcome,
    acting_side,
)
from backgammon_server.application.errors import NotAParticipantError, StaleTurnError
from backgammon_server.application.identity import Principal
from backgammon_server.application.ids import CmdId, MatchId, TurnId
from backgammon_server.application.matches import RecordedEvent
from backgammon_server.infrastructure.dice import SeededDiceSource

STEPS: Final = 30
"""The most commands one example sends."""

EXAMPLES: Final = max(25, settings().max_examples // 20)
"""A twentieth of the active profile's examples, at least 25 (spec BG-21, Q025)."""

ALICE_PLAYS = principal(ALICE)
BOT_PLAYS = principal(RANDOM)
STRANGER = principal(BOB)

levels = st.sampled_from(WinLevel)
any_action: st.SearchStrategy[TurnAction] = st.one_of(
    st.just(StartNextGame()),
    st.just(RollDice()),
    st.integers(min_value=-1, max_value=30).map(
        lambda play_id: ChoosePlay(play_id=PlayId(play_id))
    ),
    st.just(Double()),
    st.booleans().map(lambda take: AnswerDouble(take=take)),
    levels.map(lambda level: Resign(level=level)),
    st.booleans().map(lambda accept: AnswerResignation(accept=accept)),
)

rolls_mostly: list[TurnAction] = [RollDice(), RollDice(), RollDice(), Double()]
on_turn: st.SearchStrategy[TurnAction] = st.one_of(
    st.sampled_from(rolls_mostly), levels.map(lambda level: Resign(level=level))
)
"""What the side on turn sends before rolling: mostly a roll, sometimes a double or a
resignation."""


def sensible(data: st.DataObject, state: MatchState) -> TurnAction:
    """Draw what the acting seat would sensibly send in ``state``."""
    game = state.game
    match state.phase:
        case Phase.TURN_START:
            return data.draw(on_turn)
        case Phase.AWAITING_PLAY if game is not None and game.dice is not None:
            plays = legal_plays(game.board, game.turn, game.dice)
            play_id = data.draw(st.integers(min_value=0, max_value=len(plays) - 1))
            return ChoosePlay(play_id=PlayId(play_id))
        case Phase.CUBE_OFFERED:
            return AnswerDouble(take=data.draw(st.booleans()))
        case Phase.RESIGN_OFFERED:
            return AnswerResignation(accept=data.draw(st.booleans()))
        case _:
            return StartNextGame()


def seat_for(state: MatchState, action: TurnAction) -> Principal:
    """Return the principal of the side that would send ``action``."""
    side = acting_side(state, action)
    return BOT_PLAYS if side is Side.BLACK else ALICE_PLAYS


class Model:
    """What the test knows the match holds: its state, version, commands and
    publications."""

    def __init__(self, state: MatchState, version: int, publications: int) -> None:
        self.state = state
        self.version = version
        self.publications = publications
        self.recorded: dict[str, tuple[RecordedEvent, ...]] = {}
        self.fresh = 0

    def new_cmd_id(self) -> str:
        self.fresh += 1
        return f"cmd-{self.fresh}"


async def step(
    harness: Harness, match: MatchId, model: Model, data: st.DataObject
) -> None:
    """Send one drawn command, and check the answer and the store against the model."""
    if data.draw(st.integers(min_value=0, max_value=3)) > 0:
        action = sensible(data, model.state)
        who, cmd_id, turn_id = seat_for(model.state, action), None, model.version
    else:
        action = data.draw(any_action)
        who = data.draw(st.sampled_from([ALICE_PLAYS, BOT_PLAYS, STRANGER]))
        cmd_id = data.draw(st.sampled_from([None, *sorted(model.recorded)]))
        turn_id = model.version + data.draw(st.sampled_from([0, 0, -1, 1]))
    cmd_id = model.new_cmd_id() if cmd_id is None else cmd_id
    command = TurnCommand(
        match_id=match, cmd_id=CmdId(cmd_id), turn_id=TurnId(turn_id), action=action
    )

    outcome: TurnOutcome | None = None
    refusal: Exception | None = None
    try:
        outcome = await harness.handle_turn_command.execute(who, command)
    except (
        NotAParticipantError,
        StaleTurnError,
        IllegalCommandError,
        UnknownPlayError,
    ) as error:
        refusal = error

    if who is STRANGER:
        event("a stranger is refused")
        assert isinstance(refusal, NotAParticipantError)
    elif cmd_id in model.recorded:
        event("a repeated command is the duplicate")
        assert outcome is not None
        assert outcome.duplicate
        assert outcome.events == model.recorded[cmd_id]
        assert (outcome.state, outcome.version) == (model.state, model.version)
    elif turn_id != model.version:
        event("a stale turn is refused")
        assert isinstance(refusal, StaleTurnError)
        assert (refusal.current, refusal.received) == (model.version, turn_id)
    elif outcome is not None:
        event("a command is applied")
        assert not outcome.duplicate
        assert [event.seq for event in outcome.events] == list(
            range(model.version + 1, outcome.version + 1)
        )
        events = [recorded.event for recorded in outcome.events]
        assert DECIDER.fold(events, model.state) == outcome.state
        assert harness.publisher.published[-1] == (match, outcome.events)
        model.state, model.version = outcome.state, outcome.version
        model.recorded[cmd_id] = outcome.events
        model.publications += 1
    else:
        event("the engine refuses a command")
        assert isinstance(refusal, IllegalCommandError | UnknownPlayError)

    assert len(await harness.log(match)) == model.version
    assert len(harness.publisher.published) == model.publications
    record = await harness.record(match)
    assert record is not None
    assert (record.state, record.version) == (model.state, model.version)


async def scenario(data: st.DataObject, seed: int) -> None:
    """Play one drawn sequence of commands on a new match against the bot."""
    harness = Harness(dice=SeededDiceSource(seed))
    match = await harness.against_bot(settings=FIVE_POINTS)
    state, version = await harness.current(match)
    model = Model(state, version, publications=len(harness.publisher.published))

    for _ in range(data.draw(st.integers(min_value=1, max_value=STEPS))):
        await step(harness, match, model, data)

    event(f"the match ends the example in {model.state.phase.name}")
    log = await harness.log(match)
    assert DECIDER.fold(recorded.event for recorded in log) == model.state
    assert all(harness.publisher.committed_when_published)


@settings(max_examples=EXAMPLES, deadline=None)
@given(data=st.data(), seed=st.integers(min_value=0, max_value=2**32 - 1))
def test_any_command_sequence_keeps_the_match_store_consistent(
    data: st.DataObject, seed: int
) -> None:
    asyncio.run(scenario(data, seed))
