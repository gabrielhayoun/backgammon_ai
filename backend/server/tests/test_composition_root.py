"""The composition root: every use case wired by hand, with production adapters.

The store each environment gets, the seeding of the built-in bots, and the start that
resumes the bots' matches: spec BG-36, U001 to U003.
"""

import dataclasses
import logging
import socket
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from ai_test_policies import ScriptedPolicy
from server_builders import FIVE_POINTS, NOW, ONE_POINT, awaiting_play, run_async
from server_fakes import CountingIds, ManualClock, RecordingAnalyser
from server_sessions import (
    ScriptedPerson,
    assert_no_tasks_left,
    eventually,
    play_client_seat,
)

from backgammon_ai.decisions import pending_decision
from backgammon_ai.errors import PoolClosedError
from backgammon_ai.policies import HeuristicPolicy, RandomPolicy
from backgammon_ai.policy_agent import PolicyAgent
from backgammon_ai.pool import PolicyPool
from backgammon_ai.td import ChampionPolicy, ModelFileError, ModelPolicy
from backgammon_engine import MatchCreated, OpeningRolled, Phase, PlayId
from backgammon_server import main
from backgammon_server.application import (
    AgainstBot,
    BotRating,
    ChoosePlay,
    CmdId,
    HotSeat,
    MatchId,
    MatchSessionClosedError,
    NewMatch,
    PendingDecision,
    Player,
    Principal,
    RatingsRun,
    RecordedEvent,
    Role,
    SeatOptions,
    SessionPolicy,
    StartNextGame,
    TurnCommand,
    TurnId,
    User,
    UserId,
    UserKind,
)
from backgammon_server.infrastructure import catalogue as catalogue_module
from backgammon_server.infrastructure.analysis import TDPositionAnalyser
from backgammon_server.infrastructure.catalogue import BotTuning
from backgammon_server.infrastructure.commentary import AnalysingSeat
from backgammon_server.infrastructure.dice import SeededDiceSource
from backgammon_server.infrastructure.memory import InMemoryDatabase
from backgammon_server.infrastructure.postgres import PostgresDatabase
from backgammon_server.infrastructure.ratings import Ratings, read_ratings
from backgammon_server.infrastructure.settings import Settings, SettingsError
from backgammon_server.main import (
    BOT_DEADLINE,
    COOKIE_CALLS_PER_MINUTE,
    MATCH_STARTS_PER_HOUR,
    RANDOM_BOT_ID,
    Application,
    build_application,
    built_in_agents,
    built_in_bots,
    database_for,
    database_probe,
    seed_users,
    session_policy,
    shutdown_application,
    start_application,
)

HIDDEN = "s3cret-pw"
"""A password that no message may show."""


class Listener:
    def __init__(self) -> None:
        self.received: list[tuple[MatchId, tuple[RecordedEvent, ...]]] = []

    async def on_events(
        self, match_id: MatchId, events: tuple[RecordedEvent, ...]
    ) -> None:
        self.received.append((match_id, events))


LADDER_IDS = (
    "bot-random",
    "bot-heuristic",
    "bot-pubeval",
    "bot-heuristic-1ply",
    "bot-td-0ply",
    "bot-td-1ply",
    "bot-td-2ply",
)
"""The built-in bots, weakest first (spec BG-63, Q001)."""

VARIANT_IDS = (
    "bot-td-expert-80-0ply",
    "bot-td-expert-deep-0ply",
    "bot-td-expert-80-1ply",
    "bot-td-expert-deep-1ply",
)
"""The bots of the TD variants, beside the ladder, weakest first (spec BG-88, Q007)."""

CLAUDE_IDS = ("bot-claude-haiku-5-5", "bot-claude-sonnet-5-5", "bot-claude-opus-5-5")
"""The Claude bots, one per model, seeded with or without a key (spec BG-65, Q001)."""

GPT_IDS = ("bot-gpt-6-luna", "bot-gpt-6-3-astra")
"""The ChatGPT bots, one per model, seeded with or without a key (spec BG-84, Q004)."""


def test_the_built_in_bots_are_the_ladder_the_variants_then_the_paid_bots() -> None:
    bots = built_in_bots(NOW)

    assert [bot.id for bot in bots] == [
        *LADDER_IDS,
        *VARIANT_IDS,
        *CLAUDE_IDS,
        *GPT_IDS,
    ]
    assert bots[0] == User(
        id=RANDOM_BOT_ID,
        kind=UserKind.BOT,
        display_name="Random",
        roles=frozenset({Role.PLAYER}),
        created_at=NOW,
    )
    assert {(bot.kind, bot.roles, bot.owner_id, bot.created_at) for bot in bots} == {
        (UserKind.BOT, frozenset({Role.PLAYER}), None, NOW)
    }


@run_async
async def test_a_guest_plays_the_random_bot_through_the_wired_use_cases() -> None:
    app = build_application(
        dice=SeededDiceSource(2026), clock=ManualClock(NOW), ids=CountingIds()
    )
    await start_application(app)
    listener = Listener()
    app.events.add_listener(listener)

    guest = await app.create_guest.execute()
    alice = await app.resolve_principal.execute(guest.grant.secret)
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


async def a_match_with_its_first_game_open(
    app: Application,
) -> tuple[Principal, MatchId]:
    """Start a match against the Random bot and open its first game."""
    await start_application(app)
    guest = await app.create_guest.execute()
    alice = await app.resolve_principal.execute(guest.grant.secret)
    started = await app.start_match.execute(
        alice,
        NewMatch(settings=FIVE_POINTS, opponent=AgainstBot(bot_id=RANDOM_BOT_ID)),
    )
    await app.handle_turn_command.execute(
        alice,
        TurnCommand(
            match_id=started.match_id,
            cmd_id=CmdId("c-1"),
            turn_id=started.turn_id,
            action=StartNextGame(),
        ),
    )
    return alice, started.match_id


@run_async
async def test_by_default_a_replay_is_analysed_by_the_champion() -> None:
    app = build_application(dice=SeededDiceSource(2026), ids=CountingIds())
    alice, match = await a_match_with_its_first_game_open(app)

    replay = await app.get_match_replay.execute(alice, match)

    assert isinstance(app.analyser, TDPositionAnalyser)
    assert 3 in replay.analysis
    assert 1 not in replay.analysis
    assert 0.0 < replay.analysis[3].white.win < 1.0
    await shutdown_application(app)


@run_async
async def test_a_given_analyser_is_the_one_the_replay_asks() -> None:
    analyser = RecordingAnalyser()
    app = build_application(
        dice=SeededDiceSource(2026), ids=CountingIds(), analyser=analyser
    )
    alice, match = await a_match_with_its_first_game_open(app)

    replay = await app.get_match_replay.execute(alice, match)

    assert app.analyser is analyser
    assert analyser.calls
    assert 3 in replay.analysis
    await shutdown_application(app)


@run_async
async def test_without_a_champion_the_server_builds_and_replays_carry_no_analysis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(main, "champion_analyser", lambda: None)
    app = build_application(dice=SeededDiceSource(2026), ids=CountingIds())
    alice, match = await a_match_with_its_first_game_open(app)

    replay = await app.get_match_replay.execute(alice, match)

    assert app.analyser is None
    assert replay.analysis == {}
    assert len(replay.frames) >= 3
    await shutdown_application(app)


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
    assert len(guest.grant.secret) >= 43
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


def test_every_bot_thinks_in_the_pool_within_a_deadline_with_a_fallback() -> None:
    with PolicyPool(workers=1) as pool:
        agents = built_in_agents(pool)

    assert list(agents) == [*LADDER_IDS, *VARIANT_IDS]
    random_bot = agents[RANDOM_BOT_ID]
    assert isinstance(random_bot, PolicyAgent)
    assert isinstance(random_bot.policy, RandomPolicy)
    for agent in agents.values():
        assert isinstance(agent, PolicyAgent)
        assert agent.pool is pool
        assert isinstance(agent.fallback, HeuristicPolicy)
        assert agent.deadline == BOT_DEADLINE == 5.0


def test_the_deadline_and_the_budget_are_the_tuning_given() -> None:
    with PolicyPool(workers=1) as pool:
        agents = built_in_agents(pool, BotTuning(deadline=3.0, budget=2.0))

    seat = agents[UserId("bot-td-2ply")]
    assert isinstance(seat, PolicyAgent)
    assert seat.deadline == 3.0
    assert isinstance(seat.policy, ChampionPolicy)
    assert seat.policy.budget == 2.0


@run_async
async def test_a_guest_plays_the_random_bot_to_the_end_through_the_match_sessions() -> (
    None
):
    app = build_application(
        dice=SeededDiceSource(2026), clock=ManualClock(NOW), ids=CountingIds()
    )
    await start_application(app)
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


# --------------------------------------------------------------------- the store


def test_in_development_without_a_database_url_the_data_stays_in_memory() -> None:
    database = database_for(Settings.from_environ({"BG_ENV": "development"}))

    assert isinstance(database, InMemoryDatabase)
    assert database_probe(database) is None


@pytest.mark.parametrize(
    "environ",
    [{}, {"BG_ENV": "production"}, {"BG_ENV": "production", "BG_DATABASE_URL": ""}],
    ids=["by default", "named", "empty url"],
)
def test_production_refuses_to_run_without_a_database_url(
    environ: dict[str, str],
) -> None:
    settings = Settings.from_environ(environ)

    with pytest.raises(SettingsError) as raised:
        database_for(settings)

    assert str(raised.value) == (
        "the server cannot run with these settings: BG_DATABASE_URL: production "
        "keeps its data in PostgreSQL, so set it, or set BG_ENV=development to keep "
        "everything in memory"
    )


def test_a_database_url_names_the_postgresql_database_without_connecting() -> None:
    url = f"postgresql://backgammon:{HIDDEN}@127.0.0.1:1/games"

    database = database_for(Settings.from_environ({"BG_DATABASE_URL": url}))

    assert isinstance(database, PostgresDatabase)
    assert database_probe(database) is not None


@run_async
async def test_the_probe_of_a_database_that_does_not_answer_says_so_and_logs_why(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with socket.socket() as closed:  # a port of this machine that nobody listens on
        closed.bind(("127.0.0.1", 0))
        port = closed.getsockname()[1]
    database = PostgresDatabase(f"postgresql://backgammon:{HIDDEN}@127.0.0.1:{port}/g")
    probe = database_probe(database)
    assert probe is not None

    try:
        answered = await probe()
    finally:
        await database.dispose()

    assert answered is False
    (warning,) = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    assert warning.startswith(
        "the database does not answer the health check: the database failed: "
        "OperationalError:"
    )
    assert HIDDEN not in warning


def test_a_database_url_that_names_no_postgresql_database_is_refused() -> None:
    settings = Settings.from_environ(
        {"BG_DATABASE_URL": f"mysql://backgammon:{HIDDEN}@db.example/games"}
    )

    with pytest.raises(SettingsError) as raised:
        database_for(settings)

    message = str(raised.value)
    assert message.startswith(
        "the server cannot run with these settings: BG_DATABASE_URL: "
        "the database URL names 'mysql'"
    )
    assert HIDDEN not in message
    assert "db.example" not in message


def test_by_default_the_server_starts_over_an_empty_in_memory_database() -> None:
    app = build_application(clock=ManualClock(NOW))

    assert isinstance(app.database, InMemoryDatabase)
    assert app.bots == built_in_bots(NOW)


# --------------------------------------------------------------------- seeding


@run_async
async def test_seeding_adds_the_users_the_store_does_not_hold() -> None:
    database = InMemoryDatabase()
    bots = built_in_bots(NOW)

    added = await seed_users(database.unit_of_work, bots)

    assert added == bots
    async with database.unit_of_work() as uow:
        assert await uow.users.get(RANDOM_BOT_ID) == bots[0]


@run_async
async def test_seeding_again_adds_nothing_and_keeps_the_stored_users() -> None:
    first = built_in_bots(NOW)
    renamed = dataclasses.replace(
        first[0], display_name="Randy", created_at=NOW + timedelta(days=1)
    )
    database = InMemoryDatabase()
    await seed_users(database.unit_of_work, first)

    added = await seed_users(database.unit_of_work, (renamed,))

    assert added == ()
    async with database.unit_of_work() as uow:
        assert await uow.users.get(RANDOM_BOT_ID) == first[0]


# --------------------------------------------------------------------- start


@run_async
async def test_starting_in_memory_warns_that_nothing_survives_a_restart(
    caplog: pytest.LogCaptureFixture,
) -> None:
    app = build_application(clock=ManualClock(NOW))

    with caplog.at_level(logging.INFO, logger="backgammon_server.main"):
        await start_application(app)

    messages = [
        r.getMessage() for r in caplog.records if r.name == "backgammon_server.main"
    ]
    warnings = [
        r.getMessage()
        for r in caplog.records
        if r.levelno == logging.WARNING and r.name == "backgammon_server.main"
    ]
    assert warnings == [
        "BG_DATABASE_URL is not set: the server keeps its matches, guests and "
        "sessions in memory, and nothing survives a restart"
    ]
    assert (
        "the server is ready: 16 built-in bots added, 11 of 11 available, "
        "0 matches resumed" in messages
    )
    async with app.database.unit_of_work() as uow:
        assert await uow.users.get(RANDOM_BOT_ID) == built_in_bots(NOW)[0]
    await shutdown_application(app)


@run_async
async def test_a_restarted_server_resumes_the_matches_that_wait_on_a_bot() -> None:
    database = InMemoryDatabase()
    first = build_application(database=database, dice=SeededDiceSource(3))
    await start_application(first)
    guest = await first.create_guest.execute()
    started = await first.start_match.execute(
        guest.principal,
        NewMatch(settings=FIVE_POINTS, opponent=AgainstBot(bot_id=RANDOM_BOT_ID)),
    )
    await shutdown_application(first)  # nobody connected: the bot never started

    second = build_application(database=database, dice=SeededDiceSource(3))
    await start_application(second)

    assert second.match_sessions.active == {started.match_id}
    session = await second.match_sessions.session(started.match_id)
    await eventually(lambda: bool(session.pending))  # the bot started the game
    assert session.version >= 3
    assert {decision.user_id for decision in session.pending} == {
        guest.principal.user_id
    }
    await shutdown_application(second)
    assert_no_tasks_left()


# --------------------------------------------------------------------- BG-52


@run_async
async def test_the_settings_fix_how_long_a_session_lasts_and_how_it_slides() -> None:
    settings = Settings(session_lifetime_days=3, session_renewal_hours=12)
    clock = ManualClock(NOW)
    app = build_application(clock=clock, ids=CountingIds(), settings=settings)

    guest = await app.create_guest.execute()
    clock.advance(timedelta(hours=11))
    quiet = await app.resolve_principal.execute_and_renew(guest.grant.secret)
    clock.advance(timedelta(hours=1))
    slid = await app.resolve_principal.execute_and_renew(guest.grant.secret)

    assert guest.session.expires_at == NOW + timedelta(days=3)
    assert guest.grant.max_age == timedelta(days=3)
    assert quiet.grant is None
    assert slid.grant is not None
    assert slid.grant.max_age == timedelta(days=3)


def test_the_policy_is_the_one_the_settings_describe() -> None:
    policy = session_policy(Settings(session_lifetime_days=7, session_renewal_hours=2))

    assert (policy.lifetime, policy.renewal) == (timedelta(days=7), timedelta(hours=2))
    assert session_policy(Settings()) == SessionPolicy()


def test_the_guest_limit_is_the_setting_and_the_other_limits_are_the_constants() -> (
    None
):
    app = build_application(
        clock=ManualClock(NOW), settings=Settings(guest_sessions_per_hour=2)
    )

    assert [app.guest_creations.acquire("a") for _ in range(2)] == [None, None]
    assert app.guest_creations.acquire("a") == timedelta(hours=1)
    assert [app.session_calls.acquire("u") for _ in range(COOKIE_CALLS_PER_MINUTE)] == [
        None
    ] * COOKIE_CALLS_PER_MINUTE
    assert app.session_calls.acquire("u") == timedelta(minutes=1)
    assert [app.match_starts.acquire("u") for _ in range(MATCH_STARTS_PER_HOUR)] == [
        None
    ] * MATCH_STARTS_PER_HOUR
    assert app.match_starts.acquire("u") == timedelta(hours=1)


def test_a_real_game_stays_far_from_the_limits_of_the_cookie_routes() -> None:
    # The game itself goes over the socket, which these limits never count: a page
    # makes a handful of REST calls a game, and nobody starts a match a minute.
    assert COOKIE_CALLS_PER_MINUTE >= 600
    assert MATCH_STARTS_PER_HOUR >= 60
    assert Settings().guest_sessions_per_hour >= 120


# --------------------------------------------------------------------- the catalogue


@run_async
async def test_the_application_lists_the_ladder_with_the_ratings_it_is_given() -> None:
    rating = BotRating(
        fibs_rating=1700.0, matches_played=50, matches_won=30, vs_pubeval=None
    )
    run = RatingsRun(
        as_of=date(2026, 12, 25),
        match_length=5,
        matches=100,
        matches_per_pair=10,
        cube=True,
    )
    app = build_application(ratings=Ratings(bots={"td-1ply": rating}, run=run))

    listing = await app.list_bot_catalogue.execute()
    bots = listing.bots

    assert [bot.id for bot in bots] == [*LADDER_IDS, *VARIANT_IDS]
    assert [bot.rating for bot in bots].count(None) == 10
    assert next(bot for bot in bots if bot.id == "bot-td-1ply").rating == rating
    assert await app.catalogue.bots() == bots
    assert listing.ratings_run == run
    assert tuple(user.id for user in app.bots) == (
        *LADDER_IDS,
        *VARIANT_IDS,
        *CLAUDE_IDS,
        *GPT_IDS,
    )
    await shutdown_application(app)


@run_async
async def test_a_missing_ratings_report_is_logged_and_the_list_still_works(
    caplog: pytest.LogCaptureFixture, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main, "read_ratings", lambda: read_ratings(tmp_path / "none"))

    with caplog.at_level(logging.WARNING):
        app = build_application()
        listing = await app.list_bot_catalogue.execute()

    assert len(listing.bots) == 11
    assert {bot.rating for bot in listing.bots} == {None}
    assert listing.ratings_run is None
    assert "none cannot be read" in caplog.text
    await shutdown_application(app)


def test_the_variants_seats_play_their_own_models_and_say_no_numbers() -> None:
    app = build_application(ratings=Ratings())

    seat = app.match_sessions._seating.agent(
        UserId("bot-td-expert-deep-1ply"), SeatOptions()
    )

    # not an AnalysingSeat: the analysis is the champion's network's (spec BG-88, Q007)
    assert isinstance(seat, PolicyAgent)
    assert isinstance(seat.policy, ModelPolicy)
    assert (seat.policy.model, seat.policy.plies) == ("td-expert-deep", 1)
    assert seat.deadline == BOT_DEADLINE
    app.pool.close()


def test_the_settings_reach_the_pool_and_the_seats() -> None:
    app = build_application(
        settings=Settings(bot_deadline=3.0, bot_budget=2.0, pool_workers=2),
        ratings=Ratings(),
    )

    assert app.pool.workers == 2
    wrapped = app.match_sessions._seating.agent(UserId("bot-td-2ply"), SeatOptions())
    assert isinstance(wrapped, AnalysingSeat)  # the network bots say their numbers
    seat = wrapped.agent
    assert isinstance(seat, PolicyAgent)
    assert seat.deadline == 3.0
    assert isinstance(seat.policy, ChampionPolicy)
    assert seat.policy.budget == 2.0
    app.pool.close()


@run_async
async def test_the_start_up_says_how_many_bots_cannot_play(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(*_args: object) -> None:
        raise ModelFileError("weights.npz is missing")

    monkeypatch.setattr(catalogue_module, "champion_evaluator", broken)
    app = build_application(clock=ManualClock(NOW), ratings=Ratings())

    with caplog.at_level(logging.INFO, logger="backgammon_server.main"):
        await start_application(app)

    assert (
        "the server is ready: 16 built-in bots added, 4 of 11 available, "
        "0 matches resumed"
    ) in [r.getMessage() for r in caplog.records]
    await shutdown_application(app)
