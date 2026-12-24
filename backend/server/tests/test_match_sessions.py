"""The registry of match sessions: built lazily, rebuilt from the store, then closed.

Spec BG-22, U016 and U017. A "restart" is a new registry over the same in-memory
database, as a server that restarts over the same PostgreSQL database (M3) would be.
The sweep that resumes, at startup, the matches waiting on a bot: spec BG-36, U004.
"""

import asyncio
import logging
from dataclasses import replace
from typing import Final

import pytest
from ai_test_policies import ScriptedPolicy
from server_builders import (
    ALICE,
    BLACK,
    BOB,
    FIVE_POINTS,
    NOW,
    RANDOM,
    WHITE,
    created,
    match_over,
    principal,
    run_async,
)
from server_fakes import ScriptedDice
from server_sessions import (
    GatedAgent,
    InstantAgent,
    OverlapMeter,
    SessionRig,
    assert_no_tasks_left,
    eventually,
)

from backgammon_ai.decisions import Action, Decision
from backgammon_engine import (
    CreateMatch,
    MatchDecider,
    MatchState,
    Phase,
    PlayId,
    SeatId,
)
from backgammon_server.application.actions import (
    ChoosePlay,
    RollDice,
    StartNextGame,
)
from backgammon_server.application.errors import (
    MatchNotFoundError,
    MatchSessionClosedError,
    NotAParticipantError,
    UserNotFoundError,
)
from backgammon_server.application.ids import MatchId, UserId
from backgammon_server.application.match_sessions import MatchSessions
from backgammon_server.application.matches import MatchRecord, Seats
from backgammon_server.application.seats import AgentSeat, ClientSeat

ALICE_PLAYS: Final = principal(ALICE)
BOT_PLAYS: Final = principal(RANDOM)
STRANGER: Final = principal(BOB)
NOWHERE: Final = MatchId("no-such-match")


# --------------------------------------------------------------------- lazy builds


@run_async
async def test_a_match_has_no_session_until_it_is_first_used() -> None:
    rig = SessionRig()
    match = await rig.harness.hot_seat()

    assert rig.sessions.active == frozenset()
    await rig.sessions.pending_decisions(ALICE_PLAYS, match)
    assert rig.sessions.active == {match}
    await rig.sessions.close()


@run_async
async def test_concurrent_first_uses_build_one_session() -> None:
    meter = OverlapMeter()  # its units of work yield, so the builds could interleave
    rig = SessionRig(wrap=meter.wrap)
    match = await rig.harness.hot_seat()

    first, second = await asyncio.gather(rig.session(match), rig.session(match))

    assert first is second
    await rig.sessions.close()


@run_async
async def test_an_unknown_match_has_no_session() -> None:
    rig = SessionRig()

    with pytest.raises(MatchNotFoundError):
        await rig.sessions.pending_decisions(ALICE_PLAYS, NOWHERE)
    with pytest.raises(MatchNotFoundError):
        await rig.submit(ALICE_PLAYS, NOWHERE, StartNextGame(), turn_id=1)
    assert rig.sessions.active == frozenset()


def test_an_idle_timeout_is_a_positive_number_of_seconds() -> None:
    with pytest.raises(ValueError, match="positive number of seconds, not 0"):
        MatchSessions(ports=SessionRig().ports, agents={}, idle_timeout=0)


# --------------------------------------------------------------------- principals


@run_async
async def test_a_principal_is_given_its_own_decisions_and_a_stranger_none() -> None:
    rig = SessionRig()
    match = await rig.harness.against_bot()

    alice = await rig.sessions.pending_decisions(ALICE_PLAYS, match)
    bot = await rig.sessions.pending_decisions(BOT_PLAYS, match)
    stranger = await rig.sessions.pending_decisions(STRANGER, match)

    assert [(d.user_id, d.side) for d in alice] == [(ALICE.id, WHITE)]
    assert [(d.user_id, d.side) for d in bot] == [(RANDOM.id, BLACK)]
    assert stranger == ()
    with pytest.raises(NotAParticipantError):
        await rig.submit(STRANGER, match, StartNextGame(), turn_id=1)
    await rig.sessions.close()


# --------------------------------------------------------------------- seats


@run_async
async def test_a_bot_with_an_agent_gets_an_agent_seat_and_a_person_never_does() -> None:
    bot = InstantAgent(ScriptedPolicy())
    rig = SessionRig(dice=ScriptedDice((3, 1)), agents={RANDOM.id: bot, ALICE.id: bot})
    against_the_bot = await rig.harness.against_bot()
    hot_seat = await rig.harness.hot_seat()

    bot_match = await rig.session(against_the_bot)
    alone = await rig.session(hot_seat)

    assert bot_match.seats.white == ClientSeat(user_id=ALICE.id)
    assert bot_match.seats.black == AgentSeat(principal=BOT_PLAYS, agent=bot)
    assert (alone.seats.white, alone.seats.black) == (ClientSeat(user_id=ALICE.id),) * 2
    await rig.sessions.close()


@run_async
async def test_a_seat_whose_bot_user_is_missing_cannot_be_built() -> None:
    ghost = UserId("ghost")
    rig = SessionRig(agents={ghost: InstantAgent(ScriptedPolicy())})
    match = MatchId("haunted")
    decider = MatchDecider()
    create = CreateMatch(
        settings=FIVE_POINTS, white=SeatId("alice"), black=SeatId(ghost)
    )
    (creation,) = decider.decide(None, create)
    # Only corrupt data seats a user who does not exist, so the row is written by hand.
    async with rig.harness.database.unit_of_work() as uow:
        await uow.matches.add(
            MatchRecord(
                match_id=match,
                seats=Seats(white=ALICE.id, black=ghost),
                state=decider.evolve(None, creation),
                version=1,
                created_at=NOW,
                updated_at=NOW,
            )
        )
        await uow.matches.append(
            match, (creation,), expected_version=0, cmd_id=None, recorded_at=NOW
        )
        await uow.commit()

    with pytest.raises(UserNotFoundError, match="ghost, who does not exist"):
        await rig.session(match)
    assert rig.sessions.active == frozenset()


# --------------------------------------------------------------------- closing


@run_async
async def test_a_closed_registry_refuses_work_and_closing_again_does_nothing() -> None:
    rig = SessionRig()
    match = await rig.harness.hot_seat()
    await rig.session(match)

    await rig.sessions.close()
    await rig.sessions.close()

    assert rig.sessions.closed
    assert rig.sessions.active == frozenset()
    with pytest.raises(MatchSessionClosedError, match="shutting down"):
        await rig.submit(ALICE_PLAYS, match, StartNextGame(), turn_id=1)
    with pytest.raises(MatchSessionClosedError):
        await rig.sessions.pending_decisions(ALICE_PLAYS, match)
    assert_no_tasks_left()


@run_async
async def test_a_build_that_ends_after_the_registry_closed_starts_nothing() -> None:
    meter = OverlapMeter()
    rig = SessionRig(wrap=meter.wrap)
    match = await rig.harness.hot_seat()
    building = asyncio.create_task(rig.session(match))
    await asyncio.sleep(0)  # the build waits in its unit of work

    await rig.sessions.close()

    with pytest.raises(MatchSessionClosedError):
        await building
    assert rig.sessions.active == frozenset()
    assert_no_tasks_left()


# --------------------------------------------------------------------- rebuilds


@run_async
async def test_a_fresh_registry_over_the_same_store_resumes_the_match() -> None:
    rig = SessionRig(dice=ScriptedDice((3, 1), (5, 2)))
    match = await rig.harness.hot_seat()
    await rig.submit(ALICE_PLAYS, match, StartNextGame(), turn_id=1)
    await rig.submit(ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(0)), turn_id=3)
    before = await rig.sessions.pending_decisions(ALICE_PLAYS, match)

    await rig.restart()
    after = await rig.sessions.pending_decisions(ALICE_PLAYS, match)
    rolled = await rig.submit(ALICE_PLAYS, match, RollDice(), turn_id=after[0].turn_id)

    assert after == before
    assert [(d.side, d.turn_id) for d in after] == [(BLACK, 4)]
    assert rolled.version == 5
    await rig.sessions.close()


@run_async
async def test_a_bot_interrupted_by_a_restart_is_asked_again() -> None:
    gated = GatedAgent()
    rig = SessionRig(dice=ScriptedDice((1, 3)), agents={RANDOM.id: gated})
    match = await rig.harness.against_bot()
    await rig.session(match)
    await eventually(lambda: gated.waiting is not None)

    await rig.restart()
    assert gated.waiting is None
    session = await rig.session(match)
    await eventually(lambda: gated.waiting is not None)
    gated.answer(Decision(action=Action.PLAY, play_id=PlayId(0)))
    await eventually(lambda: bool(session.pending))

    first, second = gated.requests
    assert first.state == second.state
    assert session.version == 4
    assert session.pending[0].user_id == ALICE.id
    await rig.sessions.close()


@run_async
async def test_a_snapshot_behind_the_log_still_rebuilds_the_match_as_it_stands() -> (
    None
):
    rig = SessionRig(dice=ScriptedDice((3, 1)))
    match = await rig.harness.hot_seat()
    await rig.submit(ALICE_PLAYS, match, StartNextGame(), turn_id=1)
    played = await rig.submit(
        ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(0)), turn_id=3
    )
    await rig.restart()
    async with rig.harness.database.unit_of_work() as uow:
        record = await uow.matches.get(match)
        assert record is not None
        await uow.matches.update(replace(record, state=created(), version=1))
        await uow.commit()

    session = await rig.session(match)

    assert (session.state, session.version) == (played.state, played.version)
    await rig.sessions.close()


# --------------------------------------------------------------------- the sweep


async def write_match(
    rig: SessionRig, match_id: str, *, black: UserId, state: MatchState
) -> MatchId:
    """Store a match of Alice's by hand, its row in ``state``, its log a creation."""
    match = MatchId(match_id)
    create = CreateMatch(
        settings=FIVE_POINTS, white=SeatId("alice"), black=SeatId(black)
    )
    (creation,) = MatchDecider().decide(None, create)
    async with rig.harness.database.unit_of_work() as uow:
        await uow.matches.add(
            MatchRecord(
                match_id=match,
                seats=Seats(white=ALICE.id, black=black),
                state=state,
                version=1,
                created_at=NOW,
                updated_at=NOW,
            )
        )
        await uow.matches.append(
            match, (creation,), expected_version=0, cmd_id=None, recorded_at=NOW
        )
        await uow.commit()
    return match


@run_async
async def test_the_sweep_asks_a_bot_interrupted_mid_play_again() -> None:
    gated = GatedAgent()
    rig = SessionRig(dice=ScriptedDice((1, 3)), agents={RANDOM.id: gated})
    match = await rig.harness.against_bot()  # Black, the bot, wins the opening
    await rig.session(match)
    await eventually(lambda: gated.waiting is not None)
    await rig.restart()

    resumed = await rig.sessions.sweep()

    assert resumed == (match,)
    assert rig.sessions.active == {match}
    await eventually(lambda: gated.waiting is not None)
    first, second = gated.requests
    assert second.state == first.state
    gated.answer(Decision(action=Action.PLAY, play_id=PlayId(0)))
    session = await rig.session(match)
    await eventually(lambda: bool(session.pending))
    assert [(d.user_id, d.side) for d in session.pending] == [(ALICE.id, WHITE)]
    await rig.sessions.close()


@run_async
async def test_the_sweep_lets_a_bot_start_the_game_its_match_waits_for() -> None:
    rig = SessionRig(
        dice=ScriptedDice((3, 1)), agents={RANDOM.id: InstantAgent(ScriptedPolicy())}
    )
    match = await rig.harness.against_bot()  # created between games: the bot starts

    resumed = await rig.sessions.sweep()

    assert resumed == (match,)
    assert rig.sessions.active == {match}
    session = await rig.session(match)
    await eventually(lambda: bool(session.pending))
    assert session.version == 3  # the game started, and Alice won the opening roll
    assert session.pending[0].user_id == ALICE.id
    await rig.sessions.close()


@run_async
async def test_the_sweep_leaves_the_matches_that_wait_on_no_bot_lazy() -> None:
    gated = GatedAgent()
    rig = SessionRig(dice=ScriptedDice((3, 1)), agents={RANDOM.id: gated})
    waits_on_alice = await rig.harness.against_bot()
    session = await rig.session(waits_on_alice)  # the bot starts; Alice opens
    await eventually(lambda: bool(session.pending))
    await rig.restart()
    hot_seat = await rig.harness.hot_seat()
    over = await write_match(rig, "m-over", black=RANDOM.id, state=match_over())

    resumed = await rig.sessions.sweep()

    assert resumed == ()
    assert rig.sessions.active == frozenset()
    assert gated.requests == []
    pending = await rig.sessions.pending_decisions(ALICE_PLAYS, waits_on_alice)
    assert [(d.user_id, d.state.phase) for d in pending] == [
        (ALICE.id, Phase.AWAITING_PLAY)
    ]
    assert {hot_seat, over}.isdisjoint(rig.sessions.active)
    await rig.sessions.close()


@run_async
async def test_the_sweep_keeps_a_live_session_as_it_is() -> None:
    gated = GatedAgent()
    rig = SessionRig(dice=ScriptedDice((1, 3)), agents={RANDOM.id: gated})
    match = await rig.harness.against_bot()
    live = await rig.session(match)
    await eventually(lambda: gated.waiting is not None)

    resumed = await rig.sessions.sweep()

    assert resumed == ()
    assert await rig.session(match) is live
    assert len(gated.requests) == 1
    await rig.sessions.close()


@run_async
async def test_the_sweep_skips_a_match_it_cannot_load_and_resumes_the_others(
    caplog: pytest.LogCaptureFixture,
) -> None:
    ghost = UserId("ghost")
    bot = InstantAgent(ScriptedPolicy())
    rig = SessionRig(dice=ScriptedDice((3, 1)), agents={ghost: bot, RANDOM.id: bot})
    haunted = await write_match(rig, "haunted", black=ghost, state=created())
    match = await rig.harness.against_bot()

    resumed = await rig.sessions.sweep()

    assert resumed == (match,)
    assert rig.sessions.active == {match}
    (record,) = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert record.getMessage() == (
        f"match {haunted} cannot be resumed; it waits until its session is built"
    )
    assert isinstance(record.exc_info, tuple)
    assert isinstance(record.exc_info[1], UserNotFoundError)
    await rig.sessions.close()


@run_async
async def test_a_closed_registry_refuses_to_sweep() -> None:
    rig = SessionRig()
    await rig.sessions.close()

    with pytest.raises(MatchSessionClosedError):
        await rig.sessions.sweep()


@run_async
async def test_a_sweep_stops_when_the_registry_closes_meanwhile() -> None:
    meter = OverlapMeter()  # its units of work yield, so the close comes in between
    rig = SessionRig(
        wrap=meter.wrap, agents={RANDOM.id: InstantAgent(ScriptedPolicy())}
    )
    await rig.harness.against_bot()
    sweeping = asyncio.create_task(rig.sessions.sweep())
    await asyncio.sleep(0)  # the sweep waits in its unit of work

    await rig.sessions.close()

    with pytest.raises(MatchSessionClosedError):
        await sweeping
    assert rig.sessions.active == frozenset()
    assert_no_tasks_left()
