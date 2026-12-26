"""The match session: one writer per match, its seats, its failures and its lifecycle.

Every test plays through BG-21's real use case over the in-memory store, with the
harness's fakes for chance, time and ids, and builds its session through the registry
(spec BG-22, U004 to U015). Agents decide in-process; waits poll a condition, so no
outcome depends on timing.
"""

import asyncio
from typing import Final

import pytest
from ai_test_policies import ScriptedPolicy
from server_builders import (
    ALICE,
    BLACK,
    BOB,
    DECIDER,
    RANDOM,
    WHITE,
    principal,
    run_async,
)
from server_fakes import ScriptedDice
from server_sessions import (
    FailingAgent,
    GatedAgent,
    InstantAgent,
    OverlapMeter,
    SayingAgent,
    SessionRig,
    WrongAgent,
    assert_no_tasks_left,
    eventually,
)

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import Action, Decision, DecisionKind
from backgammon_ai.policy import DoubleResponse
from backgammon_engine import (
    Dice,
    DieFace,
    GameStarted,
    MatchState,
    Phase,
    PlayId,
    WrongPhaseError,
)
from backgammon_server.application.actions import (
    AnswerDouble,
    ChoosePlay,
    Double,
    RollDice,
    StartNextGame,
    TurnAction,
    TurnOutcome,
)
from backgammon_server.application.errors import (
    MatchSessionClosedError,
    NotAParticipantError,
    StaleTurnError,
)
from backgammon_server.application.ids import MatchId, TurnId
from backgammon_server.application.match_session import MatchSession
from backgammon_server.application.matches import RecordedEvent
from backgammon_server.application.seats import (
    ActingSeat,
    ClientSeat,
    PendingDecision,
    acting_seats,
)

ALICE_PLAYS: Final = principal(ALICE)
BOT_PLAYS: Final = principal(RANDOM)
STRANGER: Final = principal(BOB)


async def hot_seat_after_the_opening(rig: SessionRig) -> MatchId:
    """A hot-seat match whose first game has started: White, on 3-1, must play."""
    match = await rig.harness.hot_seat()
    await rig.submit(ALICE_PLAYS, match, StartNextGame(), turn_id=1)
    return match


def state_at(log: tuple[RecordedEvent, ...], version: int) -> MatchState:
    """The match after the first ``version`` events of its log."""
    state = DECIDER.fold(recorded.event for recorded in log[:version])
    assert state is not None
    return state


def commands_in(log: tuple[RecordedEvent, ...]) -> list[str]:
    """The command ids of a log, each once, in the order they were recorded."""
    seen: list[str] = []
    for recorded in log:
        if recorded.cmd_id is not None and recorded.cmd_id not in seen:
            seen.append(recorded.cmd_id)
    return seen


# --------------------------------------------------------------------- the queue


@run_async
async def test_commands_queued_back_to_back_run_in_the_order_submitted() -> None:
    rig = SessionRig(dice=ScriptedDice((3, 1), (5, 2), (6, 4)))
    match = await rig.harness.hot_seat()
    await rig.session(match)
    # Each command carries the turn id its predecessors lead to: the opening records
    # two events, and every other command one.
    script: list[tuple[TurnAction, int]] = [
        (StartNextGame(), 1),
        (ChoosePlay(play_id=PlayId(0)), 3),
        (RollDice(), 4),
        (ChoosePlay(play_id=PlayId(0)), 5),
        (RollDice(), 6),
        (ChoosePlay(play_id=PlayId(0)), 7),
    ]

    outcomes = await asyncio.gather(
        *(
            rig.submit(ALICE_PLAYS, match, action, turn_id=turn_id, cmd_id=f"q-{n}")
            for n, (action, turn_id) in enumerate(script)
        )
    )

    assert [outcome.version for outcome in outcomes] == [3, 4, 5, 6, 7, 8]
    assert commands_in(await rig.harness.log(match)) == [f"q-{n}" for n in range(6)]
    await rig.sessions.close()


@run_async
async def test_through_the_session_units_of_work_never_overlap() -> None:
    meter = OverlapMeter()
    rig = SessionRig(dice=ScriptedDice((3, 1)), wrap=meter.wrap)
    match = await hot_seat_after_the_opening(rig)
    meter.most = 0

    first, *others = await asyncio.gather(
        *(
            rig.submit(ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(n)), turn_id=3)
            for n in range(5)
        ),
        return_exceptions=True,
    )

    assert meter.most == 1
    assert isinstance(first, TurnOutcome)
    assert first.version == 4
    assert [type(other) for other in others] == [StaleTurnError] * 4
    assert {getattr(other, "current", None) for other in others} == {4}
    await rig.sessions.close()


@run_async
async def test_straight_to_the_use_case_the_same_submitters_overlap() -> None:
    meter = OverlapMeter()
    rig = SessionRig(dice=ScriptedDice((3, 1)), wrap=meter.wrap)
    match = await hot_seat_after_the_opening(rig)
    await rig.sessions.close()
    meter.most = 0

    answers = await asyncio.gather(
        *(
            rig.harness.handle_turn_command.execute(
                ALICE_PLAYS,
                rig.command(match, ChoosePlay(play_id=PlayId(n)), turn_id=3),
            )
            for n in range(5)
        ),
        return_exceptions=True,
    )

    assert meter.most > 1
    assert sum(isinstance(answer, TurnOutcome) for answer in answers) == 1


# --------------------------------------------------------------------- the answers


@run_async
async def test_each_submitter_gets_its_own_answer_and_refusals_change_nothing() -> None:
    rig = SessionRig(dice=ScriptedDice((3, 1)))
    match = await hot_seat_after_the_opening(rig)
    session = await rig.session(match)
    before = (session.state, session.version, session.pending)

    stranger, early, wrong_phase = await asyncio.gather(
        rig.submit(STRANGER, match, ChoosePlay(play_id=PlayId(0)), turn_id=3),
        rig.submit(ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(0)), turn_id=4),
        rig.submit(ALICE_PLAYS, match, Double(), turn_id=3),
        return_exceptions=True,
    )

    assert isinstance(stranger, NotAParticipantError)
    assert isinstance(early, StaleTurnError)
    assert isinstance(wrong_phase, WrongPhaseError)
    assert (session.state, session.version, session.pending) == before
    played = await rig.submit(
        ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(1)), turn_id=3
    )
    assert (session.state, session.version) == (played.state, 4)
    await rig.sessions.close()


@run_async
async def test_a_duplicate_is_answered_again_and_tells_nobody_anything() -> None:
    rig = SessionRig(dice=ScriptedDice((3, 1)))
    match = await hot_seat_after_the_opening(rig)
    played = await rig.submit(
        ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(0)), turn_id=3, cmd_id="once"
    )
    notified = list(rig.notifier.notified)

    again = await rig.submit(
        ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(0)), turn_id=3, cmd_id="once"
    )

    assert again.duplicate
    assert again.events == played.events
    assert rig.notifier.notified == notified
    await rig.sessions.close()


# --------------------------------------------------------------------- abandoned


@run_async
async def test_a_command_whose_sender_gave_up_while_it_waited_is_skipped() -> None:
    meter = OverlapMeter()
    rig = SessionRig(dice=ScriptedDice((3, 1)), wrap=meter.wrap)
    match = await rig.harness.hot_seat()
    session = await rig.session(match)
    meter.hold()
    running = asyncio.create_task(
        rig.submit(ALICE_PLAYS, match, StartNextGame(), turn_id=1, cmd_id="first")
    )
    await eventually(lambda: meter.held == 1)
    # Were it run, this play would be applied, and the test's own play refused.
    waiting = asyncio.create_task(
        rig.submit(
            ALICE_PLAYS,
            match,
            ChoosePlay(play_id=PlayId(0)),
            turn_id=3,
            cmd_id="second",
        )
    )
    await asyncio.sleep(0)  # it queues its command behind the one held at the gate

    waiting.cancel()
    meter.release()

    assert (await running).version == 3
    with pytest.raises(asyncio.CancelledError):
        await waiting
    played = await rig.submit(
        ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(0)), turn_id=3
    )
    assert played.version == session.version == 4
    assert "second" not in commands_in(await rig.harness.log(match))
    await rig.sessions.close()


@run_async
async def test_a_command_whose_sender_gave_up_while_it_ran_is_still_recorded() -> None:
    meter = OverlapMeter()
    rig = SessionRig(dice=ScriptedDice((3, 1)), wrap=meter.wrap)
    match = await rig.harness.hot_seat()
    await rig.session(match)
    meter.hold()
    gone = asyncio.create_task(
        rig.submit(ALICE_PLAYS, match, StartNextGame(), turn_id=1, cmd_id="gone")
    )
    await eventually(lambda: meter.held == 1)

    gone.cancel()
    meter.release()

    with pytest.raises(asyncio.CancelledError):
        await gone
    retry = await rig.submit(
        ALICE_PLAYS, match, StartNextGame(), turn_id=1, cmd_id="gone"
    )
    assert retry.duplicate
    assert (retry.version, [event.seq for event in retry.events]) == (3, [2, 3])
    await rig.sessions.close()
    assert_no_tasks_left()


# --------------------------------------------------------------------- client seats


def owes(session: MatchSession, decision: PendingDecision) -> bool:
    """Whether ``decision`` names a client seat that must act in its own state."""
    return ActingSeat(
        side=decision.side, seat=ClientSeat(user_id=decision.user_id)
    ) in acting_seats(decision.state, session.seats)


@run_async
async def test_each_decision_goes_to_the_seat_that_must_act_and_to_it_alone() -> None:
    rig = SessionRig(dice=ScriptedDice((3, 1), (5, 2)))
    match = await rig.harness.against_bot()
    session = await rig.session(match)

    await rig.submit(ALICE_PLAYS, match, StartNextGame(), turn_id=1)
    await rig.submit(ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(0)), turn_id=3)
    await rig.submit(BOT_PLAYS, match, RollDice(), turn_id=4)
    await rig.submit(BOT_PLAYS, match, ChoosePlay(play_id=PlayId(0)), turn_id=5)

    notified = rig.notifier.notified
    assert [(d.user_id, d.side, d.turn_id) for d in notified] == [
        (ALICE.id, WHITE, 3),
        (RANDOM.id, BLACK, 4),
        (RANDOM.id, BLACK, 5),
        (ALICE.id, WHITE, 6),
    ]
    assert all(owes(session, decision) for decision in notified)
    log = await rig.harness.log(match)
    assert [d.state for d in notified] == [state_at(log, d.turn_id) for d in notified]
    assert session.pending == (notified[-1],)
    await rig.sessions.close()


@run_async
async def test_between_games_every_client_seat_is_asked_to_be_ready() -> None:
    rig = SessionRig(dice=ScriptedDice((3, 1)))
    match = await rig.harness.against_bot()
    session = await rig.session(match)
    asked_at_first = {(d.user_id, d.side) for d in session.pending}
    await rig.submit(ALICE_PLAYS, match, StartNextGame(), turn_id=1)
    await rig.submit(ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(0)), turn_id=3)
    await rig.submit(BOT_PLAYS, match, Double(), turn_id=4)

    await rig.submit(ALICE_PLAYS, match, AnswerDouble(take=False), turn_id=5)

    assert asked_at_first == {(ALICE.id, WHITE), (RANDOM.id, BLACK)}
    assert rig.notifier.notified[0].turn_id == 3  # nobody is told at the build
    readiness = [(d.user_id, d.side) for d in rig.notifier.notified if d.turn_id == 7]
    assert readiness == [(ALICE.id, WHITE), (RANDOM.id, BLACK)]
    assert {d.turn_id for d in session.pending} == {7}
    await rig.sessions.close()


@run_async
async def test_in_hot_seat_the_holder_of_both_seats_gets_every_decision() -> None:
    rig = SessionRig(dice=ScriptedDice((1, 3)))
    match = await rig.harness.hot_seat()
    session = await rig.session(match)
    first = session.pending

    await rig.submit(ALICE_PLAYS, match, StartNextGame(), turn_id=1)
    await rig.submit(ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(0)), turn_id=3)
    await rig.submit(ALICE_PLAYS, match, Double(), turn_id=4)
    await rig.submit(ALICE_PLAYS, match, AnswerDouble(take=False), turn_id=5)

    assert [(d.user_id, d.side, d.turn_id) for d in first] == [(ALICE.id, WHITE, 1)]
    assert [(d.user_id, d.side, d.turn_id) for d in rig.notifier.notified] == [
        (ALICE.id, BLACK, 3),  # Black won the opening with 3-1
        (ALICE.id, WHITE, 4),
        (ALICE.id, BLACK, 5),  # Black answers White's double
        (ALICE.id, WHITE, 7),  # one decision between games, for White
    ]
    assert all(owes(session, decision) for decision in rig.notifier.notified)
    await rig.sessions.close()


# --------------------------------------------------------------------- agent seats


def scripted_bot(response: DoubleResponse = Action.TAKE) -> InstantAgent:
    """An agent that plays the first legal play, rolls, and answers doubles so."""
    return InstantAgent(ScriptedPolicy(play=0, cube=Action.ROLL, response=response))


@run_async
async def test_an_agent_seat_plays_the_bot_s_turns_as_the_bot() -> None:
    bot = scripted_bot()
    rig = SessionRig(dice=ScriptedDice((1, 3), (6, 4), (5, 2)), agents={RANDOM.id: bot})
    match = await rig.harness.against_bot()

    session = await rig.session(match)
    await eventually(lambda: bool(session.pending))
    opened = session.pending
    await rig.submit(ALICE_PLAYS, match, RollDice(), turn_id=opened[0].turn_id)
    await rig.submit(
        ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(0)), turn_id=session.version
    )
    await eventually(lambda: bool(session.pending))

    log = await rig.harness.log(match)
    assert [request.kind for request in bot.requests] == [
        DecisionKind.PLAY,  # the bot won the opening with 3-1
        DecisionKind.ROLL,
        DecisionKind.PLAY,
    ]
    assert [request.state for request in bot.requests] == [
        state_at(log, version) for version in (3, 6, 7)
    ]
    assert commands_in(log) == [
        "command-1",  # the session started the game itself, as the bot
        "command-2",  # the bot's opening play
        "c-1",
        "c-2",
        "command-3",  # the bot's roll
        "command-4",  # and its play
    ]
    assert [(d.user_id, d.side, d.turn_id) for d in rig.notifier.notified] == [
        (ALICE.id, WHITE, 4),  # after the bot's opening play: Alice rolls
        (ALICE.id, WHITE, 5),  # then plays
        (ALICE.id, WHITE, 8),  # after the bot's turn
    ]
    assert opened == (
        PendingDecision(
            match_id=match,
            user_id=ALICE.id,
            side=WHITE,
            turn_id=TurnId(4),
            state=state_at(log, 4),
        ),
    )
    await rig.sessions.close()


@run_async
async def test_what_an_agent_says_with_a_play_is_stored_beside_the_bots_play() -> None:
    bot = SayingAgent(ScriptedPolicy(play=0, cube=Action.ROLL, response=Action.TAKE))
    rig = SessionRig(dice=ScriptedDice((1, 3), (6, 4), (5, 2)), agents={RANDOM.id: bot})
    match = await rig.harness.against_bot()
    session = await rig.session(match)
    await eventually(lambda: bool(session.pending))
    await rig.submit(ALICE_PLAYS, match, RollDice(), turn_id=session.pending[0].turn_id)
    await rig.submit(
        ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(0)), turn_id=session.version
    )
    await eventually(lambda: bool(session.pending))

    log = await rig.harness.log(match)
    said = [(event.seq, event.commentary) for event in log if event.commentary]

    assert [seq for seq, _ in said] == [4, 8]
    for seq, commentary in said:
        (line,) = commentary
        assert (line.seq, line.author, line.side, line.kind) == (
            seq,
            RANDOM.id,
            BLACK,
            "comment",
        )
        assert line.text.startswith("I choose play 0 of ")
    assert all(not event.commentary for event in log if event.cmd_id in {"c-1", "c-2"})
    await rig.sessions.close()


@run_async
async def test_a_notice_an_agent_gives_is_stored_as_the_agents_own_line() -> None:
    bot = SayingAgent(ScriptedPolicy(play=0, cube=Action.ROLL), kind="notice")
    rig = SessionRig(dice=ScriptedDice((1, 3)), agents={RANDOM.id: bot})
    match = await rig.harness.against_bot()
    session = await rig.session(match)
    await eventually(lambda: bool(session.pending))

    log = await rig.harness.log(match)

    assert [line.kind for event in log for line in event.commentary] == ["notice"]
    await rig.sessions.close()


@run_async
async def test_in_a_match_against_an_agent_the_session_starts_every_game() -> None:
    bot = scripted_bot(response=Action.DROP)
    rig = SessionRig(dice=ScriptedDice((3, 1), (4, 2), (5, 2)), agents={RANDOM.id: bot})
    match = await rig.harness.against_bot()
    session = await rig.session(match)
    await eventually(lambda: bool(session.pending))
    await rig.submit(ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(0)), turn_id=3)
    await eventually(lambda: bool(session.pending))

    await rig.submit(ALICE_PLAYS, match, Double(), turn_id=session.version)
    await eventually(lambda: session.state.game_number == 2 and bool(session.pending))

    kinds = [type(recorded.event) for recorded in await rig.harness.log(match)]
    assert kinds.count(GameStarted) == 2
    assert all(
        decision.state.phase is not Phase.GAME_OVER
        for decision in rig.notifier.notified
    )
    await rig.sessions.close()


@run_async
async def test_a_match_waiting_on_its_agent_holds_no_other_match_back() -> None:
    gated = GatedAgent()
    # The bot plays White and wins the first opening; the hot-seat game opens next.
    rig = SessionRig(dice=ScriptedDice((3, 1), (6, 5)), agents={RANDOM.id: gated})
    waiting = await rig.harness.against_bot(side=BLACK)
    playing = await rig.harness.hot_seat()
    held = await rig.session(waiting)
    await eventually(lambda: gated.waiting is not None)
    version = held.version

    opened = await rig.submit(ALICE_PLAYS, playing, StartNextGame(), turn_id=1)
    played = await rig.submit(
        ALICE_PLAYS, playing, ChoosePlay(play_id=PlayId(0)), turn_id=opened.version
    )

    assert played.version > opened.version
    assert gated.waiting is not None
    assert held.version == version
    await rig.sessions.close()
    assert_no_tasks_left()


# --------------------------------------------------------------------- failures

LOGGER: Final = "backgammon_server.application.match_session"


def logged(caplog: pytest.LogCaptureFixture, level: str) -> list[str]:
    """Return the session's log messages at ``level``."""
    return [
        record.getMessage()
        for record in caplog.records
        if record.name == LOGGER and record.levelname == level
    ]


@pytest.mark.parametrize(
    "agent", [FailingAgent(), WrongAgent()], ids=["raises", "wrong"]
)
@run_async
async def test_an_agent_that_cannot_decide_is_logged_and_its_seat_waits(
    agent: Agent, caplog: pytest.LogCaptureFixture
) -> None:
    rig = SessionRig(dice=ScriptedDice((1, 3)), agents={RANDOM.id: agent})
    match = await rig.harness.against_bot()

    with caplog.at_level("INFO", logger=LOGGER):
        session = await rig.session(match)
        await eventually(lambda: bool(logged(caplog, "ERROR")))

    assert logged(caplog, "ERROR") == [
        f"match {match}: the agent of {RANDOM.id} could not decide turn 3; "
        "the seat waits"
    ]
    assert (session.version, session.pending) == (3, ())
    assert len(await rig.harness.log(match)) == 3
    await rig.sessions.close()


@run_async
async def test_a_bot_decision_overtaken_by_another_writer_changes_nothing(
    caplog: pytest.LogCaptureFixture,
) -> None:
    gated = GatedAgent()
    rig = SessionRig(dice=ScriptedDice((1, 3)), agents={RANDOM.id: gated})
    match = await rig.harness.against_bot()
    session = await rig.session(match)
    await eventually(lambda: gated.waiting is not None)
    rival = await rig.harness.handle_turn_command.execute(
        BOT_PLAYS, rig.command(match, ChoosePlay(play_id=PlayId(1)), turn_id=3)
    )

    with caplog.at_level("INFO", logger=LOGGER):
        gated.answer(Decision(action=Action.PLAY, play_id=PlayId(0)))
        await eventually(lambda: session.version == 4)

    assert [event.cmd_id for event in (await rig.harness.log(match))[3:]] == ["c-1"]
    overtaken = [line for line in logged(caplog, "INFO") if "was overtaken" in line]
    assert len(overtaken) == 1
    assert session.state == rival.state
    assert [(d.user_id, d.side, d.turn_id) for d in rig.notifier.notified] == [
        (ALICE.id, WHITE, 4)
    ]
    await rig.sessions.close()


@run_async
async def test_a_stale_command_after_another_writer_resyncs_the_session() -> None:
    rig = SessionRig(dice=ScriptedDice((3, 1)))
    match = await rig.harness.against_bot()
    session = await rig.session(match)
    await rig.submit(ALICE_PLAYS, match, StartNextGame(), turn_id=1)
    await rig.harness.handle_turn_command.execute(
        ALICE_PLAYS, rig.command(match, ChoosePlay(play_id=PlayId(1)), turn_id=3)
    )

    with pytest.raises(StaleTurnError):
        await rig.submit(ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(0)), turn_id=3)

    assert session.version == 4
    assert [(d.user_id, d.side, d.turn_id) for d in session.pending] == [
        (RANDOM.id, BLACK, 4)
    ]
    assert rig.notifier.notified[-1] == session.pending[0]
    await rig.sessions.close()


@run_async
async def test_a_duplicate_of_another_writer_s_command_resyncs_the_session() -> None:
    rig = SessionRig(dice=ScriptedDice((3, 1)))
    match = await rig.harness.against_bot()
    session = await rig.session(match)
    await rig.submit(ALICE_PLAYS, match, StartNextGame(), turn_id=1)
    await rig.harness.handle_turn_command.execute(
        ALICE_PLAYS,
        rig.command(match, ChoosePlay(play_id=PlayId(1)), turn_id=3, cmd_id="x"),
    )

    again = await rig.submit(
        ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(1)), turn_id=3, cmd_id="x"
    )

    assert again.duplicate
    assert (session.version, session.pending[0].user_id) == (4, RANDOM.id)
    assert rig.notifier.notified[-1] == session.pending[0]
    await rig.sessions.close()


class BrokenOnceDice:
    """Dice that fail the first time they are rolled, then roll as scripted."""

    def __init__(self, *rolls: tuple[DieFace, DieFace]) -> None:
        self.broken = True
        self.rolls = ScriptedDice(*rolls)

    def roll(self) -> Dice:
        if self.broken:
            self.broken = False
            msg = "the dice fell off the table"
            raise RuntimeError(msg)
        return self.rolls.roll()


@run_async
async def test_a_command_of_the_session_s_own_that_fails_is_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    bot = scripted_bot()
    rig = SessionRig(dice=BrokenOnceDice((3, 1)), agents={RANDOM.id: bot})
    match = await rig.harness.against_bot()

    with caplog.at_level("INFO", logger=LOGGER):
        session = await rig.session(match)
        await eventually(lambda: bool(logged(caplog, "ERROR")))
    opened = await rig.submit(ALICE_PLAYS, match, StartNextGame(), turn_id=1)

    assert logged(caplog, "ERROR") == [
        f"match {match}: a command the session sent itself failed; nothing changed"
    ]
    assert opened.version == session.version == 3
    await rig.sessions.close()


@run_async
async def test_a_notifier_that_fails_is_logged_and_the_session_carries_on(
    caplog: pytest.LogCaptureFixture,
) -> None:
    rig = SessionRig(dice=ScriptedDice((3, 1)))
    match = await rig.harness.hot_seat()
    await rig.session(match)
    rig.notifier.failing = True

    with caplog.at_level("INFO", logger=LOGGER):
        opened = await rig.submit(ALICE_PLAYS, match, StartNextGame(), turn_id=1)
        await eventually(lambda: bool(logged(caplog, "ERROR")))
    rig.notifier.failing = False
    played = await rig.submit(
        ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(0)), turn_id=opened.version
    )

    assert logged(caplog, "ERROR") == [
        f"match {match}: the session failed after a command, and carries on"
    ]
    assert rig.notifier.notified[-1].turn_id == played.version
    await rig.sessions.close()


# --------------------------------------------------------------------- lifecycle

SHORT_IDLE: Final = 0.05
"""Seconds: an idle timeout the tests wait out."""


@run_async
async def test_an_idle_session_retires_and_the_next_command_rebuilds_it() -> None:
    rig = SessionRig(dice=ScriptedDice((3, 1)), idle_timeout=SHORT_IDLE)
    match = await rig.harness.hot_seat()
    retired = await rig.session(match)
    await rig.submit(ALICE_PLAYS, match, StartNextGame(), turn_id=1)

    await eventually(lambda: match not in rig.sessions.active)

    assert retired.closed
    assert_no_tasks_left()
    played = await rig.submit(
        ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(0)), turn_id=3
    )
    rebuilt = await rig.session(match)
    assert rebuilt is not retired
    assert (rebuilt.version, played.version) == (4, 4)
    with pytest.raises(MatchSessionClosedError):
        await retired.submit(ALICE_PLAYS, rig.command(match, RollDice(), turn_id=4))
    await rig.sessions.close()


@run_async
async def test_a_session_whose_agent_is_deciding_does_not_retire() -> None:
    gated = GatedAgent()
    rig = SessionRig(
        dice=ScriptedDice((1, 3)), agents={RANDOM.id: gated}, idle_timeout=SHORT_IDLE
    )
    match = await rig.harness.against_bot()
    session = await rig.session(match)
    await eventually(lambda: gated.waiting is not None)

    await asyncio.sleep(SHORT_IDLE * 6)

    assert match in rig.sessions.active
    gated.answer(Decision(action=Action.PLAY, play_id=PlayId(0)))
    await eventually(lambda: match not in rig.sessions.active)
    assert session.version == 4
    assert [(d.user_id, d.turn_id) for d in rig.notifier.notified] == [(ALICE.id, 4)]
    assert_no_tasks_left()


@run_async
async def test_stopping_answers_every_waiting_sender_and_leaves_no_task() -> None:
    meter = OverlapMeter()
    rig = SessionRig(dice=ScriptedDice((3, 1)), wrap=meter.wrap)
    match = await rig.harness.hot_seat()
    await rig.session(match)
    meter.hold()
    running = asyncio.create_task(
        rig.submit(ALICE_PLAYS, match, StartNextGame(), turn_id=1)
    )
    await eventually(lambda: meter.held == 1)
    waiting = asyncio.create_task(
        rig.submit(ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(0)), turn_id=3)
    )
    await asyncio.sleep(0)

    await rig.sessions.close()

    answers = await asyncio.gather(running, waiting, return_exceptions=True)
    assert [type(answer) for answer in answers] == [MatchSessionClosedError] * 2
    assert len(await rig.harness.log(match)) == 1
    assert_no_tasks_left()


@run_async
async def test_stopping_cancels_an_agent_that_is_deciding() -> None:
    gated = GatedAgent()
    rig = SessionRig(dice=ScriptedDice((1, 3)), agents={RANDOM.id: gated})
    match = await rig.harness.against_bot()
    session = await rig.session(match)
    await eventually(lambda: gated.waiting is not None)

    await session.stop()

    assert gated.waiting is None
    assert session.closed
    assert_no_tasks_left()
    await session.stop()  # stopping again does nothing
    with pytest.raises(MatchSessionClosedError, match="shutting down"):
        await session.submit(ALICE_PLAYS, rig.command(match, RollDice(), turn_id=3))
    await rig.sessions.close()


@run_async
async def test_a_session_refuses_another_match_s_command_and_a_second_start() -> None:
    rig = SessionRig()
    match = await rig.harness.hot_seat()
    other = await rig.harness.hot_seat()
    session = await rig.session(match)

    with pytest.raises(ValueError, match="sent to the session of match"):
        await session.submit(
            ALICE_PLAYS, rig.command(other, StartNextGame(), turn_id=1)
        )
    with pytest.raises(RuntimeError, match="already been started"):
        session.start()
    await rig.sessions.close()


@run_async
async def test_stopping_while_the_session_s_own_command_runs_records_nothing() -> None:
    meter = OverlapMeter()
    rig = SessionRig(
        dice=ScriptedDice((3, 1)), agents={RANDOM.id: scripted_bot()}, wrap=meter.wrap
    )
    match = await rig.harness.against_bot()
    meter.hold()
    await rig.session(match)  # the session starts the first game itself
    await eventually(lambda: meter.held == 1)

    await rig.sessions.close()

    assert len(await rig.harness.log(match)) == 1
    assert_no_tasks_left()
