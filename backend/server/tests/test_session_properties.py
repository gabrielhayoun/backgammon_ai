"""Properties of the match sessions (spec BG-22, I005 and I006; Y414).

1. **Any interleaving is a serial order.** Concurrent submitters send drawn commands,
   with drawn yields between them, over a store whose units of work yield too. Replaying
   the same commands one at a time, in the order the session queued them, straight
   through the use case on a fresh store with the same dice, gives every submitter the
   same answer and records the same log: the session is a single writer.
2. **Every source keeps the session true to the store.** A person's sensible commands
   and noise, a stranger, the bot's agent answering when it is let, and restarts of the
   registry come in a drawn order. After each step the log folds to the stored
   snapshot, the session sees what the store holds, the person owes exactly the
   decision the rules give it, the agent is asked exactly when the bot owes a decision,
   and every notice went to a seat that had to act.

Interleavings come only from drawn ``asyncio.sleep(0)`` yields and the store's own, and
the dice, the clock and the ids are seeded or counted, so every example replays exactly.
"""

import asyncio
import itertools
from typing import Final

from hypothesis import event, given, settings
from hypothesis import strategies as st
from server_builders import ALICE, BOB, DECIDER, FIVE_POINTS, RANDOM, principal
from server_harness import Harness
from server_sessions import GatedAgent, OverlapMeter, SessionRig

from backgammon_ai.decisions import (
    Action,
    Decision,
    DecisionRequest,
    pending_decision,
)
from backgammon_engine import (
    IllegalCommandError,
    MatchState,
    Phase,
    PlayId,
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
)
from backgammon_server.application.errors import ApplicationError
from backgammon_server.application.identity import Principal
from backgammon_server.application.ids import CmdId, MatchId, TurnId
from backgammon_server.application.match_session import MatchSession
from backgammon_server.application.matches import RecordedEvent
from backgammon_server.application.seats import (
    ActingSeat,
    AgentSeat,
    ClientSeat,
    PendingDecision,
    acting_seats,
)
from backgammon_server.infrastructure.dice import SeededDiceSource

EXAMPLES: Final = max(25, settings().max_examples // 20)
"""A twentieth of the active profile's examples, at least 25 (spec BG-22, Q016)."""

STEPS: Final = 30
"""The most steps one example of the sources property takes."""

ALICE_PLAYS: Final = principal(ALICE)
BOT_PLAYS: Final = principal(RANDOM)
STRANGER: Final = principal(BOB)

type Answer = TurnOutcome | Exception
"""What a submitter gets back: an outcome, or the error that refused its command."""

REFUSALS: Final = (ApplicationError, IllegalCommandError, UnknownPlayError)
"""Every error a turn command may be refused with."""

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


def sensible(data: st.DataObject, state: MatchState) -> TurnAction:
    """Draw what a person would sensibly send for the decision ``state`` awaits."""
    game = state.game
    match state.phase:
        case Phase.TURN_START:
            return start_of_turn(data, state)
        case Phase.AWAITING_PLAY if game is not None and game.dice is not None:
            last = len(legal_plays(game.board, game.turn, game.dice)) - 1
            return ChoosePlay(play_id=PlayId(data.draw(st.integers(0, last))))
        case Phase.CUBE_OFFERED:
            return AnswerDouble(take=data.draw(st.booleans()))
        case Phase.RESIGN_OFFERED:
            return AnswerResignation(accept=data.draw(st.booleans()))
        case _:
            return StartNextGame()


def start_of_turn(data: st.DataObject, state: MatchState) -> TurnAction:
    """Draw how a person starts its turn: mostly a roll, sometimes a double or a
    resignation."""
    request = pending_decision(state)
    may_double = request is not None and Action.DOUBLE in request.options
    choice = data.draw(st.integers(min_value=0, max_value=9))
    if choice == 0 and may_double:
        return Double()
    if choice == 1:
        return Resign(level=data.draw(levels))
    return RollDice()


def same(answer: Answer, expected: Answer) -> bool:
    """Whether two answers are the same: equal outcomes, or alike refusals."""
    if isinstance(answer, TurnOutcome) or isinstance(expected, TurnOutcome):
        return answer == expected
    return type(answer) is type(expected) and str(answer) == str(expected)


# --------------------------------------------------------------------- interleavings


async def interleaved(data: st.DataObject, seed: int) -> None:
    """Run drawn submitters at once, then replay their commands one at a time."""
    meter = OverlapMeter()
    rig = SessionRig(dice=SeededDiceSource(seed), wrap=meter.wrap)
    match = await rig.harness.against_bot(settings=FIVE_POINTS)
    session = await rig.session(match)
    queued: list[tuple[Principal, TurnCommand]] = []
    answers: dict[int, Answer] = {}
    fresh = itertools.count(1)

    def draw_command(who: Principal) -> TurnCommand:
        owed = [d for d in session.pending if d.user_id == who.user_id]
        if owed and data.draw(st.integers(min_value=0, max_value=3)) > 0:
            decision = owed[0]
            action = sensible(data, decision.state)
            turn_id = int(decision.turn_id)
            cmd_id: str | None = None
        else:
            action = data.draw(any_action)
            turn_id = session.version + data.draw(st.sampled_from([0, 0, -1, 1]))
            repeats = sorted({command.cmd_id for _, command in queued})
            cmd_id = data.draw(st.sampled_from([None, *repeats]))
        return TurnCommand(
            match_id=match,
            cmd_id=CmdId(f"c-{next(fresh)}" if cmd_id is None else cmd_id),
            turn_id=TurnId(turn_id),
            action=action,
        )

    async def submitter(who: Principal, steps: int) -> None:
        for _ in range(steps):
            for _ in range(data.draw(st.integers(min_value=0, max_value=3))):
                await asyncio.sleep(0)
            command = draw_command(who)
            index = len(queued)
            queued.append((who, command))  # submit queues it before it awaits
            try:
                answers[index] = await rig.sessions.submit(who, command)
            except REFUSALS as error:
                answers[index] = error

    who_sends = [ALICE_PLAYS, ALICE_PLAYS, BOT_PLAYS, STRANGER]
    steps = [data.draw(st.integers(min_value=0, max_value=6)) for _ in who_sends]
    await asyncio.gather(*map(submitter, who_sends, steps))
    await rig.sessions.close()

    assert meter.most == 1
    replay = Harness(dice=SeededDiceSource(seed))
    assert await replay.against_bot(settings=FIVE_POINTS) == match
    for index, (who, command) in enumerate(queued):
        expected: Answer
        try:
            expected = await replay.handle_turn_command.execute(who, command)
        except REFUSALS as error:
            expected = error
        assert same(answers[index], expected), (index, answers[index], expected)
        event(f"an answer: {type(expected).__name__}")
    log = await rig.harness.log(match)
    assert log == await replay.log(match)
    assert (session.state, session.version) == await rig.harness.current(match)
    event(f"{len(queued)} commands, {len(log) - 1} events")


@settings(max_examples=EXAMPLES, deadline=None)
@given(data=st.data(), seed=st.integers(min_value=0, max_value=2**32 - 1))
def test_any_interleaving_of_submitters_is_a_serial_order(
    data: st.DataObject, seed: int
) -> None:
    asyncio.run(interleaved(data, seed))


# --------------------------------------------------------------------- sources


def bot_owes(state: MatchState, session: MatchSession) -> bool:
    """Whether the bot's agent seat owes a decision in a game in ``state``."""
    return state.phase not in {Phase.GAME_OVER, Phase.MATCH_OVER} and any(
        isinstance(acting.seat, AgentSeat)
        for acting in acting_seats(state, session.seats)
    )


def allowed(data: st.DataObject, request: DecisionRequest) -> Decision:
    """Draw a decision ``request`` allows."""
    action = data.draw(st.sampled_from(sorted(request.options, key=lambda a: a.value)))
    if action is Action.PLAY:
        last = len(request.plays) - 1
        return Decision(action=action, play_id=PlayId(data.draw(st.integers(0, last))))
    return Decision(action=action)


async def settled(rig: SessionRig, match: MatchId, agent: GatedAgent) -> MatchSession:
    """Wait until the session has caught up with the store and set its seats to work.

    The match is never left between games, since the session starts the next game
    itself; the agent is thinking exactly when the bot owes a decision in a game.
    """
    session = await rig.session(match)
    for _ in range(10_000):
        state, version = await rig.harness.current(match)
        asked = agent.waiting
        quiet = session.version == version and state.phase is not Phase.GAME_OVER
        if quiet and bot_owes(state, session):
            quiet = asked is not None and asked.state == state
        elif quiet:
            quiet = asked is None
        if quiet:
            return session
        await asyncio.sleep(0)
    msg = "the session did not settle"
    raise AssertionError(msg)


def state_at(log: tuple[RecordedEvent, ...], version: int) -> MatchState:
    """The match after the first ``version`` events of its log."""
    state = DECIDER.fold(recorded.event for recorded in log[:version])
    assert state is not None
    return state


async def check(rig: SessionRig, match: MatchId, session: MatchSession) -> None:
    """Check the store, the session, the pending decisions and every notice so far."""
    log = await rig.harness.log(match)
    record = await rig.harness.record(match)
    assert record is not None
    assert (record.state, record.version) == (state_at(log, len(log)), len(log))
    assert (session.state, session.version) == (record.state, record.version)
    owed = tuple(
        PendingDecision(
            match_id=match,
            user_id=ALICE.id,
            side=acting.side,
            turn_id=TurnId(record.version),
            state=record.state,
        )
        for acting in acting_seats(record.state, session.seats)
        if acting.seat == ClientSeat(user_id=ALICE.id)
    )
    assert await rig.sessions.pending_decisions(ALICE_PLAYS, match) == owed
    for notice in rig.notifier.notified:
        assert notice.user_id == ALICE.id
        assert notice.state == state_at(log, notice.turn_id)
        alice = ActingSeat(side=notice.side, seat=ClientSeat(user_id=ALICE.id))
        assert alice in acting_seats(notice.state, session.seats)


async def from_every_source(data: st.DataObject, seed: int) -> None:
    """Play drawn steps from every source on a match between Alice and a gated bot."""
    agent = GatedAgent()
    rig = SessionRig(dice=SeededDiceSource(seed), agents={RANDOM.id: agent})
    match = await rig.harness.against_bot(settings=FIVE_POINTS)
    session = await settled(rig, match, agent)
    fresh = itertools.count(1)
    sources = st.sampled_from(
        ["person", "person", "noise", "stranger", "bot", "restart"]
    )

    for _ in range(data.draw(st.integers(min_value=1, max_value=STEPS))):
        source = data.draw(sources)
        event(f"a step from {source}")
        owed = await rig.sessions.pending_decisions(ALICE_PLAYS, match)
        if source == "person" and owed:
            action = sensible(data, owed[0].state)
            await rig.submit(
                ALICE_PLAYS,
                match,
                action,
                turn_id=owed[0].turn_id,
                cmd_id=f"s-{next(fresh)}",
            )
        elif source == "noise":
            try:
                await rig.submit(
                    ALICE_PLAYS,
                    match,
                    data.draw(any_action),
                    turn_id=session.version + data.draw(st.sampled_from([0, -1, 1])),
                    cmd_id=data.draw(
                        st.sampled_from(["n-1", "n-2", f"n-{next(fresh)}"])
                    ),
                )
            except REFUSALS:
                event("noise is refused")
        elif source == "stranger":
            try:
                await rig.submit(STRANGER, match, RollDice(), turn_id=session.version)
            except ApplicationError:
                event("a stranger is refused")
        elif source == "bot" and agent.waiting is not None:
            agent.answer(allowed(data, agent.waiting))
        elif source == "restart":
            await rig.restart()
        session = await settled(rig, match, agent)
        await check(rig, match, session)

    event(f"the example ends in {session.state.phase.name}")
    await rig.sessions.close()


@settings(max_examples=EXAMPLES, deadline=None)
@given(data=st.data(), seed=st.integers(min_value=0, max_value=2**32 - 1))
def test_commands_from_every_source_keep_the_session_true_to_the_store(
    data: st.DataObject, seed: int
) -> None:
    asyncio.run(from_every_source(data, seed))
