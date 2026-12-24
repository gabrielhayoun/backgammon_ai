"""Complete matches through the match sessions, the Random bot thinking in real workers.

Spec BG-22, I001, I002 and I004. A scripted person plays a client seat: it acts only on
the decisions its session holds for it, as a browser that learns them from the notices
would. The bot's seat is a ``PolicyAgent`` on a real one-worker ``PolicyPool``, shared
by the module and closed by its fixture, as BG-20's tests share theirs: a success
deadline that no healthy decision comes near, and a policy far slower than a short
deadline where the fallback must decide, so no outcome depends on timing.
"""

import random
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Final

import pytest
from ai_test_policies import ScriptedPolicy, SlowPolicy
from server_builders import (
    ALICE,
    DECIDER,
    ONE_POINT,
    RANDOM,
    THREE_POINTS,
    principal,
    run_async,
)
from server_fakes import ScriptedDice
from server_sessions import (
    InstantAgent,
    ScriptedPerson,
    SessionRig,
    assert_no_tasks_left,
    eventually,
    play_client_seat,
)

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import pending_decision
from backgammon_ai.policies import RandomPolicy
from backgammon_ai.policy_agent import PolicyAgent
from backgammon_ai.pool import PolicyPool
from backgammon_engine import (
    CubeOffered,
    CubeTaken,
    MatchState,
    MatchWon,
    Phase,
    PlayMade,
    ResignOffered,
    ResignRejected,
    Side,
)
from backgammon_server.application.match_session import MatchSession
from backgammon_server.application.matches import RecordedEvent
from backgammon_server.application.seats import ActingSeat, ClientSeat, acting_seats
from backgammon_server.infrastructure.dice import SeededDiceSource

GENEROUS: Final = 60.0
"""Seconds: a deadline no healthy decision comes near, even on a cold pool."""

SHORT: Final = 0.25
"""Seconds: a deadline the slow policy always misses."""

FOREVER: Final = 60.0
"""Seconds a stuck policy would think if nothing stopped it."""

ALICE_PLAYS: Final = principal(ALICE)
POLICY_AGENT: Final = "backgammon_ai.policy_agent"


@pytest.fixture(scope="module")
def pool() -> Iterator[PolicyPool]:
    """Return a one-worker pool shared by the module."""
    with PolicyPool(workers=1) as shared:
        yield shared


def random_bot(seed: int) -> RandomPolicy:
    """Return the Random bot's policy, seeded."""
    return RandomPolicy(random.Random(seed))  # noqa: S311 - seeded game play


def folded(log: tuple[RecordedEvent, ...]) -> MatchState:
    """The match that ``log`` records."""
    state = DECIDER.fold(recorded.event for recorded in log)
    assert state is not None
    return state


@dataclass(frozen=True, slots=True)
class Played:
    """A match played to its end through a session."""

    rig: SessionRig
    session: MatchSession
    log: tuple[RecordedEvent, ...]


async def play_against(bot: Agent, *, seed: int) -> Played:
    """Play a 3-point match between a scripted Alice and ``bot``, with seeded dice.

    Alice doubles at her first chance and offers to resign a single game once; she
    rolls and plays the first legal play otherwise.
    """
    rig = SessionRig(dice=SeededDiceSource(seed), agents={RANDOM.id: bot})
    match = await rig.harness.against_bot(settings=THREE_POINTS)
    session = await rig.session(match)
    person = ScriptedPerson(doubles=True, resigns=True)

    await play_client_seat(rig.sessions, session, ALICE_PLAYS, person.answer)

    await rig.sessions.close()
    return Played(rig=rig, session=session, log=await rig.harness.log(match))


@run_async
async def test_a_person_plays_a_match_against_the_random_bot_thinking_in_the_pool(
    pool: PolicyPool,
) -> None:
    bot = PolicyAgent(
        random_bot(2026), pool=pool, fallback=random_bot(7), deadline=GENEROUS
    )

    played = await play_against(bot, seed=2026)

    final = folded(played.log)
    assert final.phase is Phase.MATCH_OVER
    assert final.winner is not None
    assert final.score.of(final.winner) >= 3
    assert played.log[-1].event == MatchWon(winner=final.winner)
    assert (played.session.state, played.session.version) == (final, len(played.log))
    kinds = [type(recorded.event) for recorded in played.log]
    assert kinds.index(CubeOffered) < kinds.index(CubeTaken)
    assert kinds.index(ResignOffered) < kinds.index(ResignRejected)
    notified = played.rig.notifier.notified
    alice = ClientSeat(user_id=ALICE.id)
    assert notified
    assert all(
        ActingSeat(side=decision.side, seat=alice)
        in acting_seats(decision.state, played.session.seats)
        for decision in notified
    )
    assert_no_tasks_left()


@run_async
async def test_the_pool_decides_exactly_as_the_policy_does_in_process(
    pool: PolicyPool,
) -> None:
    pooled = PolicyAgent(
        random_bot(11), pool=pool, fallback=random_bot(7), deadline=GENEROUS
    )

    through_the_pool = await play_against(pooled, seed=11)
    in_process = await play_against(InstantAgent(random_bot(11)), seed=11)

    assert folded(in_process.log).phase is Phase.MATCH_OVER
    assert through_the_pool.log == in_process.log


@run_async
async def test_a_bot_that_misses_its_deadline_plays_its_fallback_s_choice(
    pool: PolicyPool, caplog: pytest.LogCaptureFixture
) -> None:
    slow = PolicyAgent(
        SlowPolicy(FOREVER, ScriptedPolicy(play=-1)),
        pool=pool,
        fallback=ScriptedPolicy(play=0),
        deadline=SHORT,
    )
    rig = SessionRig(dice=ScriptedDice((1, 3)), agents={RANDOM.id: slow})
    match = await rig.harness.against_bot()

    with caplog.at_level("WARNING", logger=POLICY_AGENT):
        session = await rig.session(match)
        await eventually(lambda: bool(session.pending))

    log = await rig.harness.log(match)
    request = pending_decision(folded(log[:3]))  # Black won the opening with 3-1
    assert request is not None
    assert len(request.plays) > 1
    (play,) = [
        recorded.event for recorded in log if isinstance(recorded.event, PlayMade)
    ]
    assert play.side is Side.BLACK
    assert play.play == request.plays[0]
    fallbacks = [record for record in caplog.records if record.name == POLICY_AGENT]
    assert len(fallbacks) == 1  # the pool may log its new executor too: timing says
    assert [(d.user_id, d.turn_id) for d in session.pending] == [(ALICE.id, 4)]
    await rig.sessions.close()
    assert_no_tasks_left()


@run_async
async def test_a_person_plays_a_hot_seat_match_alone_through_the_session() -> None:
    rig = SessionRig(dice=SeededDiceSource(31))
    match = await rig.harness.hot_seat(settings=ONE_POINT)
    session = await rig.session(match)

    sent = await play_client_seat(
        rig.sessions, session, ALICE_PLAYS, ScriptedPerson().answer
    )

    log = await rig.harness.log(match)
    assert folded(log).phase is Phase.MATCH_OVER
    assert len(log) == session.version
    assert sent == len({recorded.cmd_id for recorded in log if recorded.cmd_id})
    assert {decision.side for decision in rig.notifier.notified} == set(Side)
    assert {decision.user_id for decision in rig.notifier.notified} == {ALICE.id}
    await rig.sessions.close()
