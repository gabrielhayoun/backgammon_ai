"""An outside bot starts a match against a built-in bot (spec BG-50, F009, U003, Q007).

The use case runs over BG-22's ``SessionRig``: the real use cases, sessions and
in-memory database, with scripted dice and in-process agents for the built-in bots.
"""

import asyncio
import random
from dataclasses import replace

import pytest
from server_bot_api import OTHER_BOT, SPARRING, add_users, bot_match
from server_builders import (
    ALICE,
    FIVE_POINTS,
    NOW,
    RANDOM,
    match_over,
    principal,
    run_async,
)
from server_fakes import FakeCatalogue, ScriptedDice
from server_sessions import InstantAgent, OverlapMeter, SessionRig, eventually

from backgammon_ai.policies import RandomPolicy
from backgammon_engine import (
    DieFace,
    GameStarted,
    MatchCreated,
    OpeningRolled,
    Phase,
    Side,
)
from backgammon_server.application.catalogue import Catalogue
from backgammon_server.application.errors import (
    BotNotFoundError,
    BotUnavailableError,
    MatchSessionClosedError,
    RoleRequiredError,
    TooManyMatchesError,
)
from backgammon_server.application.ids import UserId
from backgammon_server.application.start_bot_match import (
    MAX_MATCHES_IN_PROGRESS,
    StartBotMatch,
)
from backgammon_server.application.start_match import AgainstBot, HotSeat, NewMatch

SPARRING_PLAYS = principal(SPARRING)


def a_rig(*, meter: OverlapMeter | None = None, rolls: int = 0) -> SessionRig:
    """The rig, with the Random bot deciding in-process, and White opening ``rolls``
    times with 3-1 (a roll each opening)."""
    bot = InstantAgent(RandomPolicy(random.Random(1)))  # noqa: S311 - seeded game play
    openings: list[tuple[DieFace, DieFace]] = [(3, 1)] * rolls
    return SessionRig(
        dice=ScriptedDice(*openings),
        agents={RANDOM.id: bot},
        wrap=None if meter is None else meter.wrap,
    )


def starts(
    rig: SessionRig,
    *,
    most: int = MAX_MATCHES_IN_PROGRESS,
    catalogue: Catalogue | None = None,
) -> StartBotMatch:
    """The use case over the rig, with the Random bot as the only built-in bot unless
    another catalogue is given."""
    harness = rig.harness
    return StartBotMatch(
        unit_of_work=harness.unit_of_work,
        publisher=harness.publisher,
        clock=harness.clock,
        ids=harness.ids,
        sessions=rig.sessions,
        catalogue=FakeCatalogue(RANDOM.id) if catalogue is None else catalogue,
        most_in_progress=most,
    )


@run_async
async def test_a_bot_starts_a_match_against_the_random_bot_and_plays_white() -> None:
    rig = a_rig(rolls=1)
    await add_users(rig.harness, SPARRING)

    snapshot = await starts(rig).execute(SPARRING_PLAYS, bot_match())

    assert (snapshot.white.user_id, snapshot.black.user_id) == (SPARRING.id, RANDOM.id)
    assert (snapshot.version, snapshot.state.phase) == (1, Phase.GAME_OVER)
    log = await rig.harness.log(snapshot.match_id)
    assert isinstance(log[0].event, MatchCreated)
    await rig.sessions.close()


@run_async
async def test_the_match_s_session_starts_its_first_game_at_once() -> None:
    rig = a_rig(rolls=1)
    await add_users(rig.harness, SPARRING)

    snapshot = await starts(rig).execute(SPARRING_PLAYS, bot_match())

    assert snapshot.match_id in rig.sessions.active
    await eventually(lambda: bool(rig.notifier.to(SPARRING.id)))
    (decision,) = rig.notifier.to(SPARRING.id)
    assert (decision.side, decision.state.phase) == (Side.WHITE, Phase.AWAITING_PLAY)
    events = [recorded.event for recorded in await rig.harness.log(snapshot.match_id)]
    assert [type(event) for event in events] == [
        MatchCreated,
        GameStarted,
        OpeningRolled,
    ]
    await rig.sessions.close()


@run_async
async def test_the_bot_may_ask_for_any_format_people_have() -> None:
    rig = a_rig()
    await add_users(rig.harness, SPARRING)
    money = NewMatch(
        settings=replace(FIVE_POINTS, length=None, crawford=False, jacoby=True),
        opponent=AgainstBot(bot_id=RANDOM.id),
    )

    snapshot = await starts(rig).execute(SPARRING_PLAYS, money)

    assert snapshot.state.settings.length is None
    assert snapshot.state.settings.jacoby
    await rig.sessions.close()


@run_async
async def test_a_person_may_not_start_a_bot_s_match() -> None:
    rig = a_rig()

    with pytest.raises(RoleRequiredError, match="is a person"):
        await starts(rig).execute(principal(ALICE), bot_match())

    async with rig.harness.database.unit_of_work() as uow:
        assert await uow.matches.unfinished() == ()


@pytest.mark.parametrize(
    "opponent",
    [
        AgainstBot(bot_id=OTHER_BOT.id),
        AgainstBot(bot_id=UserId("bot-nobody")),
        AgainstBot(bot_id=ALICE.id),
    ],
    ids=["an-outside-bot", "nobody", "a-person"],
)
@run_async
async def test_a_bot_plays_only_a_built_in_bot(opponent: AgainstBot) -> None:
    rig = a_rig()
    await add_users(rig.harness, SPARRING, OTHER_BOT)

    with pytest.raises(
        BotNotFoundError,
        match=f"no built-in bot has id {opponent.bot_id}.*bots are: {RANDOM.id}$",
    ):
        await starts(rig).execute(
            SPARRING_PLAYS, NewMatch(settings=FIVE_POINTS, opponent=opponent)
        )

    async with rig.harness.database.unit_of_work() as uow:
        assert await uow.matches.unfinished() == ()


@run_async
async def test_a_bot_that_cannot_play_is_refused_and_nothing_is_stored() -> None:
    rig = a_rig()
    await add_users(rig.harness, SPARRING)
    ladder = FakeCatalogue(RANDOM.id, UserId("bot-td-1ply"), unavailable={RANDOM.id})

    with pytest.raises(BotUnavailableError, match=rf"\({RANDOM.id}\) is not available"):
        await starts(rig, catalogue=ladder).execute(SPARRING_PLAYS, bot_match())

    async with rig.harness.database.unit_of_work() as uow:
        assert await uow.matches.unfinished() == ()


@run_async
async def test_a_bot_never_plays_itself_in_hot_seat() -> None:
    rig = a_rig()
    await add_users(rig.harness, SPARRING)

    with pytest.raises(BotNotFoundError, match="never plays itself in hot-seat"):
        await starts(rig).execute(
            SPARRING_PLAYS, NewMatch(settings=FIVE_POINTS, opponent=HotSeat())
        )


@run_async
async def test_a_bot_plays_at_most_its_limit_of_matches_at_once() -> None:
    rig = a_rig()
    await add_users(rig.harness, SPARRING)
    use_case = starts(rig, most=2)
    first = await use_case.execute(SPARRING_PLAYS, bot_match())
    await use_case.execute(SPARRING_PLAYS, bot_match())

    with pytest.raises(TooManyMatchesError, match="already plays 2 matches"):
        await use_case.execute(SPARRING_PLAYS, bot_match())

    record = await rig.harness.record(first.match_id)
    assert record is not None
    async with rig.harness.database.unit_of_work() as uow:
        await uow.matches.update(replace(record, state=match_over(), updated_at=NOW))
        await uow.commit()
    await use_case.execute(SPARRING_PLAYS, bot_match())
    await rig.sessions.close()


@run_async
async def test_concurrent_starts_never_pass_the_limit() -> None:
    meter = OverlapMeter()
    rig = a_rig(meter=meter)
    await add_users(rig.harness, SPARRING)
    use_case = starts(rig, most=2)

    outcomes = await asyncio.gather(
        *(use_case.execute(SPARRING_PLAYS, bot_match()) for _ in range(5)),
        return_exceptions=True,
    )

    refused = [outcome for outcome in outcomes if isinstance(outcome, Exception)]
    assert len(refused) == 3
    assert all(isinstance(outcome, TooManyMatchesError) for outcome in refused)
    async with rig.harness.database.unit_of_work() as uow:
        assert len(await uow.matches.unfinished(user_id=SPARRING.id)) == 2
    await rig.sessions.close()


@run_async
async def test_a_start_during_shutdown_keeps_the_match_for_the_bot_s_next_call() -> (
    None
):
    rig = a_rig()
    await add_users(rig.harness, SPARRING)
    await rig.sessions.close()

    with pytest.raises(MatchSessionClosedError):
        await starts(rig).execute(SPARRING_PLAYS, bot_match())

    async with rig.harness.database.unit_of_work() as uow:
        assert len(await uow.matches.unfinished(user_id=SPARRING.id)) == 1


@pytest.mark.parametrize("most", [0, -1])
def test_a_bot_may_play_at_least_one_match(most: int) -> None:
    with pytest.raises(ValueError, match="at least one match"):
        starts(a_rig(), most=most)
