"""The decisions a bot owes across its matches (spec BG-50, F006, U003).

The use case runs over BG-22's ``SessionRig``: the real sessions over the in-memory
database. The Random bot decides through a gated agent, so a test chooses when it
answers, and a match can wait on the bot or on its opponent.
"""

import logging
import random

import pytest
from server_bot_api import SPARRING, add_users, bot_match
from server_builders import ALICE, FIVE_POINTS, NOW, RANDOM, principal, run_async
from server_fakes import FakeCatalogue, ScriptedDice
from server_sessions import (
    GatedAgent,
    InstantAgent,
    SessionRig,
    assert_no_tasks_left,
    eventually,
)

from backgammon_ai.policies import RandomPolicy
from backgammon_engine import Phase, Side
from backgammon_server.application.bot_decisions import ListBotDecisions
from backgammon_server.application.errors import (
    MatchSessionClosedError,
    RoleRequiredError,
)
from backgammon_server.application.ids import MatchId, UserId
from backgammon_server.application.matches import Player
from backgammon_server.application.start_bot_match import StartBotMatch
from backgammon_server.application.start_match import record_new_match

SPARRING_PLAYS = principal(SPARRING)


def listing(rig: SessionRig) -> ListBotDecisions:
    """The use case over the rig."""
    return ListBotDecisions(
        unit_of_work=rig.harness.unit_of_work, sessions=rig.sessions
    )


async def a_started_match(rig: SessionRig) -> MatchId:
    """Start a match between the outside bot (White) and the Random bot."""
    harness = rig.harness
    use_case = StartBotMatch(
        unit_of_work=harness.unit_of_work,
        publisher=harness.publisher,
        clock=harness.clock,
        ids=harness.ids,
        sessions=rig.sessions,
        catalogue=FakeCatalogue(RANDOM.id),
    )
    return (await use_case.execute(SPARRING_PLAYS, bot_match())).match_id


@run_async
async def test_a_bot_without_a_match_owes_nothing() -> None:
    rig = SessionRig()
    await add_users(rig.harness, SPARRING)

    assert await listing(rig).execute(SPARRING_PLAYS) == ()


@run_async
async def test_a_bot_owes_the_decision_its_match_waits_for() -> None:
    rig = SessionRig(dice=ScriptedDice((3, 1)), agents={RANDOM.id: GatedAgent()})
    await add_users(rig.harness, SPARRING)
    match = await a_started_match(rig)
    await eventually(lambda: bool(rig.notifier.to(SPARRING.id)))

    (decision,) = await listing(rig).execute(SPARRING_PLAYS)

    assert decision == rig.notifier.to(SPARRING.id)[-1]
    assert (decision.match_id, decision.side) == (match, Side.WHITE)
    assert decision.state.phase is Phase.AWAITING_PLAY
    await rig.sessions.close()


@run_async
async def test_a_match_that_waits_on_the_opponent_owes_the_bot_nothing() -> None:
    gated = GatedAgent()
    rig = SessionRig(dice=ScriptedDice((1, 3)), agents={RANDOM.id: gated})
    await add_users(rig.harness, SPARRING)
    await a_started_match(rig)
    await eventually(lambda: gated.waiting is not None)

    assert await listing(rig).execute(SPARRING_PLAYS) == ()
    await rig.sessions.close()


@run_async
async def test_the_listing_builds_the_sessions_a_restart_dropped() -> None:
    bot = InstantAgent(RandomPolicy(random.Random(2)))  # noqa: S311 - seeded game play
    rig = SessionRig(dice=ScriptedDice((3, 1)), agents={RANDOM.id: bot})
    await add_users(rig.harness, SPARRING)
    match = await a_started_match(rig)
    await eventually(lambda: bool(rig.notifier.to(SPARRING.id)))
    await rig.restart()

    (decision,) = await listing(rig).execute(SPARRING_PLAYS)

    assert match in rig.sessions.active
    assert decision.match_id == match
    await rig.sessions.close()


@run_async
async def test_every_match_s_decision_comes_oldest_match_first() -> None:
    rig = SessionRig(
        dice=ScriptedDice((3, 1), (3, 1)), agents={RANDOM.id: GatedAgent()}
    )
    await add_users(rig.harness, SPARRING)
    first = await a_started_match(rig)
    await eventually(lambda: len(rig.notifier.to(SPARRING.id)) == 1)
    second = await a_started_match(rig)
    await eventually(lambda: len(rig.notifier.to(SPARRING.id)) == 2)

    decisions = await listing(rig).execute(SPARRING_PLAYS)

    assert [decision.match_id for decision in decisions] == [first, second]
    await rig.sessions.close()


@run_async
async def test_a_person_may_not_list_a_bot_s_decisions() -> None:
    rig = SessionRig()

    with pytest.raises(RoleRequiredError, match="is a person"):
        await listing(rig).execute(principal(ALICE))


@run_async
async def test_a_match_that_cannot_be_loaded_is_logged_and_skipped(
    caplog: pytest.LogCaptureFixture,
) -> None:
    ghost = UserId("bot-ghost")
    rig = SessionRig(
        dice=ScriptedDice((3, 1)),
        agents={RANDOM.id: GatedAgent(), ghost: GatedAgent()},
    )
    await add_users(rig.harness, SPARRING)
    async with rig.harness.unit_of_work() as uow:
        await record_new_match(
            uow,
            match_id=MatchId("m-broken"),
            settings=FIVE_POINTS,
            white=Player.of(SPARRING),
            black=Player(user_id=ghost, display_name="Ghost", kind=SPARRING.kind),
            now=NOW,
        )
        await uow.commit()
    match = await a_started_match(rig)
    await eventually(lambda: bool(rig.notifier.to(SPARRING.id)))

    with caplog.at_level(logging.ERROR):
        decisions = await listing(rig).execute(SPARRING_PLAYS)

    assert [decision.match_id for decision in decisions] == [match]
    assert "match m-broken of bot bot-sparring cannot be loaded" in caplog.text
    await rig.sessions.close()


@run_async
async def test_a_listing_during_shutdown_says_so() -> None:
    rig = SessionRig(dice=ScriptedDice((3, 1)), agents={RANDOM.id: GatedAgent()})
    await add_users(rig.harness, SPARRING)
    await a_started_match(rig)
    await rig.sessions.close()

    with pytest.raises(MatchSessionClosedError):
        await listing(rig).execute(SPARRING_PLAYS)

    assert_no_tasks_left()
