"""The composition root: every use case wired by hand, with production adapters."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from ai_test_policies import ScriptedPolicy
from server_builders import FIVE_POINTS, NOW, ONE_POINT, awaiting_play, run_async
from server_fakes import CountingIds, ManualClock
from server_sessions import ScriptedPerson, assert_no_tasks_left, play_client_seat

from backgammon_ai.decisions import pending_decision
from backgammon_ai.errors import PoolClosedError
from backgammon_ai.policies import HeuristicPolicy, RandomPolicy
from backgammon_ai.policy_agent import PolicyAgent
from backgammon_ai.pool import PolicyPool
from backgammon_engine import MatchCreated, OpeningRolled, Phase, PlayId
from backgammon_server.application import (
    AgainstBot,
    ChoosePlay,
    CmdId,
    HotSeat,
    MatchId,
    MatchSessionClosedError,
    NewMatch,
    PendingDecision,
    Player,
    RecordedEvent,
    Role,
    StartNextGame,
    TurnCommand,
    TurnId,
    User,
    UserKind,
)
from backgammon_server.infrastructure.dice import SeededDiceSource
from backgammon_server.main import (
    BOT_DEADLINE,
    RANDOM_BOT_ID,
    Application,
    build_application,
    built_in_agents,
    built_in_bots,
    shutdown_application,
)


class Listener:
    def __init__(self) -> None:
        self.received: list[tuple[MatchId, tuple[RecordedEvent, ...]]] = []

    async def on_events(
        self, match_id: MatchId, events: tuple[RecordedEvent, ...]
    ) -> None:
        self.received.append((match_id, events))


def test_the_built_in_bots_are_the_random_bot_user() -> None:
    assert built_in_bots(NOW) == (
        User(
            id=RANDOM_BOT_ID,
            kind=UserKind.BOT,
            display_name="Random",
            roles=frozenset({Role.PLAYER}),
            created_at=NOW,
        ),
    )


@run_async
async def test_a_guest_plays_the_random_bot_through_the_wired_use_cases() -> None:
    app = build_application(
        dice=SeededDiceSource(2026), clock=ManualClock(NOW), ids=CountingIds()
    )
    listener = Listener()
    app.events.add_listener(listener)

    guest = await app.create_guest.execute()
    alice = await app.resolve_principal.execute(guest.session.id)
    started = await app.start_match.execute(
        alice,
        NewMatch(settings=FIVE_POINTS, opponent=AgainstBot(bot_id=RANDOM_BOT_ID)),
    )
    opened = await app.handle_turn_command.execute(
        alice,
        TurnCommand(
            match_id=started.match_id,
            cmd_id=CmdId("c-1"),
            turn_id=started.turn_id,
            action=StartNextGame(),
        ),
    )
    snapshot = await app.get_match_snapshot.execute(alice, started.match_id)

    assert (guest.principal.user_id, started.match_id) == ("user-1", "match-1")
    assert started.black == Player(
        user_id=RANDOM_BOT_ID, display_name="Random", kind=UserKind.BOT
    )
    assert isinstance(opened.events[-1].event, OpeningRolled)
    assert (snapshot.state, snapshot.version) == (opened.state, opened.version)
    assert [type(events[0].event) for _, events in listener.received] == [
        MatchCreated,
        type(opened.events[0].event),
    ]


@run_async
async def test_seeded_dice_make_the_wired_server_reproducible() -> None:
    async def opening(seed: int) -> tuple[RecordedEvent, ...]:
        app = build_application(
            dice=SeededDiceSource(seed), clock=ManualClock(NOW), ids=CountingIds()
        )
        guest = await app.create_guest.execute()
        started = await app.start_match.execute(
            guest.principal, NewMatch(settings=FIVE_POINTS, opponent=HotSeat())
        )
        outcome = await app.handle_turn_command.execute(
            guest.principal,
            TurnCommand(
                match_id=started.match_id,
                cmd_id=CmdId("c-1"),
                turn_id=TurnId(1),
                action=StartNextGame(),
            ),
        )
        return outcome.events

    assert await opening(7) == await opening(7)


@run_async
async def test_by_default_the_server_uses_random_ids_and_the_system_clock() -> None:
    app: Application = build_application()
    before = datetime.now(UTC)

    guest = await app.create_guest.execute()

    assert uuid.UUID(guest.principal.user_id).version == 4
    assert len(guest.session.id) >= 43
    assert before <= guest.session.created_at <= datetime.now(UTC)
    assert guest.session.expires_at - guest.session.created_at == timedelta(days=30)


@run_async
async def test_by_default_the_server_draws_its_own_dice() -> None:
    app = build_application()
    guest = await app.create_guest.execute()
    started = await app.start_match.execute(
        guest.principal, NewMatch(settings=FIVE_POINTS, opponent=HotSeat())
    )

    opened = await app.handle_turn_command.execute(
        guest.principal,
        TurnCommand(
            match_id=started.match_id,
            cmd_id=CmdId("c-1"),
            turn_id=started.turn_id,
            action=StartNextGame(),
        ),
    )
    played = await app.handle_turn_command.execute(
        guest.principal,
        TurnCommand(
            match_id=started.match_id,
            cmd_id=CmdId("c-2"),
            turn_id=opened.turn_id,
            action=ChoosePlay(play_id=PlayId(0)),
        ),
    )

    assert played.version > opened.version


# --------------------------------------------------------------------- match sessions


class Seat:
    """A delivery layer's listener that writes down every pending decision."""

    def __init__(self) -> None:
        self.received: list[PendingDecision] = []

    async def on_decision(self, decision: PendingDecision) -> None:
        self.received.append(decision)


def test_the_random_bot_thinks_in_the_pool_within_a_deadline_with_a_fallback() -> None:
    with PolicyPool(workers=1) as pool:
        agents = built_in_agents(pool)

    random_bot = agents[RANDOM_BOT_ID]
    assert set(agents) == {RANDOM_BOT_ID}
    assert isinstance(random_bot, PolicyAgent)
    assert random_bot.pool is pool
    assert isinstance(random_bot.policy, RandomPolicy)
    assert isinstance(random_bot.fallback, HeuristicPolicy)
    assert random_bot.deadline == BOT_DEADLINE == 5.0


@run_async
async def test_a_guest_plays_the_random_bot_to_the_end_through_the_match_sessions() -> (
    None
):
    app = build_application(
        dice=SeededDiceSource(2026), clock=ManualClock(NOW), ids=CountingIds()
    )
    seat = Seat()
    app.decisions.add_listener(seat)
    guest = await app.create_guest.execute()
    started = await app.start_match.execute(
        guest.principal,
        NewMatch(settings=ONE_POINT, opponent=AgainstBot(bot_id=RANDOM_BOT_ID)),
    )

    session = await app.match_sessions.session(started.match_id)
    sent = await play_client_seat(
        app.match_sessions, session, guest.principal, ScriptedPerson().answer
    )

    assert session.state.phase is Phase.MATCH_OVER
    assert sent > 0
    assert seat.received
    assert {decision.user_id for decision in seat.received} == {guest.principal.user_id}
    snapshot = await app.get_match_snapshot.execute(guest.principal, started.match_id)
    assert (snapshot.state, snapshot.version) == (session.state, session.version)
    await shutdown_application(app)
    assert_no_tasks_left()


@run_async
async def test_shutting_down_closes_the_sessions_and_the_pool() -> None:
    app = build_application(dice=SeededDiceSource(7))
    guest = await app.create_guest.execute()
    started = await app.start_match.execute(
        guest.principal, NewMatch(settings=FIVE_POINTS, opponent=HotSeat())
    )
    await app.match_sessions.session(started.match_id)

    await shutdown_application(app)
    await shutdown_application(app)  # shutting down again does nothing

    assert app.match_sessions.closed
    with pytest.raises(MatchSessionClosedError):
        await app.match_sessions.pending_decisions(guest.principal, started.match_id)
    request = pending_decision(awaiting_play())
    assert request is not None
    with pytest.raises(PoolClosedError):
        await app.pool.decide(ScriptedPolicy(), request, deadline=1.0)
    assert_no_tasks_left()
