"""The arena through the composition root: cost, the pools and the shutdown (BG-67).

I004: with a fake Claude client and a manual clock, a paid exhibition plays through the
same guards as a match against Claude: the kill switch and the day's budget refuse it, a
running one falls back when the budget is spent and the cap is never passed, and only so
many paid exhibitions play at once. An unpaid one plays in the arena's own pool, the
shutdown closes that pool, and ``create_app`` serves the arena and admits a watcher. No
test reaches the network.
"""

import asyncio
import random
from datetime import UTC, datetime
from typing import Final, override

import pytest
from ai_test_claude import LastPlayClaude, answer_text, listed_plays, reply
from fastapi.testclient import TestClient
from server_arena_app import ARENA, an_exhibition, sign_in, watch
from server_builders import ONE_POINT, awaiting_play, run_async
from server_fakes import CountingIds, ManualClock
from server_sessions import InstantAgent

from backgammon_ai.decisions import pending_decision
from backgammon_ai.errors import PoolClosedError
from backgammon_ai.llm.client import LlmClient, LlmReply, LlmRequest, TokenUsage
from backgammon_ai.policies import RandomPolicy
from backgammon_engine import MatchState, Phase
from backgammon_protocol import HelloMessage, WelcomeMessage
from backgammon_server.application import (
    BotUnavailableError,
    Difficulty,
    ExhibitionSeat,
    FallbackNotice,
    MatchId,
    NewExhibition,
    Principal,
    TooManyMatchesError,
    UserId,
)
from backgammon_server.infrastructure.dice import SeededDiceSource
from backgammon_server.infrastructure.memory import InMemoryDatabase
from backgammon_server.infrastructure.ratings import Ratings
from backgammon_server.infrastructure.settings import Settings
from backgammon_server.main import (
    Application,
    build_application,
    create_app,
    shutdown_application,
    start_application,
)

NOW: Final = datetime(2026, 12, 25, 12, 0, tzinfo=UTC)
EVER: Final = (datetime(2000, 1, 1, tzinfo=UTC), datetime(2100, 1, 1, tzinfo=UTC))
OPUS: Final = UserId("bot-claude-opus-5-5")
HAIKU: Final = UserId("bot-claude-haiku-5-5")
RANDOM: Final = UserId("bot-random")
HEURISTIC: Final = UserId("bot-heuristic")
DEVELOPMENT: Final = {"BG_ENV": "development", "BG_COOKIE_SECURE": "false"}
WAIT: Final = 60.0


class CostlyClaude(LlmClient):
    """Chooses the last play, and bills two-tenths of a dollar a call, as Opus."""

    def __init__(self) -> None:
        self.requests: list[LlmRequest] = []

    @override
    async def ask(self, request: LlmRequest) -> LlmReply:
        self.requests.append(request)
        last = len(listed_plays(request.message)) - 1
        return reply(answer_text(last), usage=TokenUsage(output_tokens=10_000))


def between(
    white: UserId, black: UserId, *, white_difficulty: Difficulty | None = None
) -> NewExhibition:
    return NewExhibition(
        settings=ONE_POINT,
        white=ExhibitionSeat(bot_id=white, difficulty=white_difficulty),
        black=ExhibitionSeat(bot_id=black),
    )


class Rig:
    """The wired server over one in-memory database, with a fake Claude client."""

    def __init__(self, client: LlmClient | None, settings: Settings) -> None:
        self.database = InMemoryDatabase()
        self.notices: list[FallbackNotice] = []
        self.app: Application = build_application(
            database=self.database,
            dice=SeededDiceSource(2026),
            clock=ManualClock(NOW),
            ids=CountingIds(),
            ratings=Ratings(),
            settings=settings,
            claude_client=client,
            notices=self.notices.append,
        )

    async def start(self) -> Principal:
        """Start the server, and return a new guest's principal."""
        await start_application(self.app)
        return await self.guest()

    async def guest(self) -> Principal:
        """Return a new guest's principal."""
        return (await self.app.create_guest.execute()).principal

    async def until_over(self, match_id: MatchId) -> MatchState:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + WAIT
        while loop.time() < deadline:
            async with self.database.unit_of_work() as uow:
                record = await uow.matches.get(match_id)
            assert record is not None
            if record.state.phase is Phase.MATCH_OVER:
                return record.state
            await asyncio.sleep(0.01)
        msg = f"match {match_id} did not end"
        raise AssertionError(msg)

    async def spent(self) -> float:
        since, until = EVER
        return await self.database.llm_usage.spent(since=since, until=until)


# --------------------------------------------------------------- a paid exhibition


@run_async
async def test_two_claudes_play_through_the_guards_and_every_call_is_recorded() -> None:
    client = CostlyClaude()
    rig = Rig(client, Settings(arena_pace=0))
    guest = await rig.start()

    shown = await rig.app.start_exhibition.execute(
        guest, between(OPUS, HAIKU, white_difficulty="hard")
    )
    state = await rig.until_over(shown.entry.match_id)

    assert shown.paid
    assert state.phase is Phase.MATCH_OVER
    assert (shown.entry.seats.white_difficulty, shown.entry.seats.black_difficulty) == (
        "hard",
        "medium",
    )
    since, until = EVER
    totals = await rig.database.llm_usage.totals(since=since, until=until)
    assert sum(total.calls for total in totals) == len(client.requests) > 0
    assert await rig.spent() > 0
    (listed,) = await rig.app.list_exhibitions.execute()
    assert listed.paid
    assert listed.finished
    await shutdown_application(rig.app)


@pytest.mark.parametrize(
    "settings",
    [
        Settings(arena_pace=0, claude_kill_switch=True),
        Settings(arena_pace=0, llm_daily_budget_usd=0.0),
    ],
    ids=["switched-off", "no-budget"],
)
@run_async
async def test_the_kill_switch_and_the_budget_refuse_a_paid_exhibition(
    settings: Settings,
) -> None:
    rig = Rig(LastPlayClaude(), settings)
    guest = await rig.start()

    with pytest.raises(BotUnavailableError):
        await rig.app.start_exhibition.execute(guest, between(OPUS, RANDOM))
    with pytest.raises(BotUnavailableError):
        await rig.app.start_exhibition.execute(guest, between(RANDOM, HAIKU))
    assert await rig.app.list_exhibitions.execute() == ()
    await shutdown_application(rig.app)


@run_async
async def test_a_budget_spent_mid_exhibition_hands_the_seats_to_the_heuristic() -> None:
    client = CostlyClaude()
    rig = Rig(client, Settings(arena_pace=0, llm_daily_budget_usd=1.0))
    guest = await rig.start()

    shown = await rig.app.start_exhibition.execute(guest, between(OPUS, OPUS))
    state = await rig.until_over(shown.entry.match_id)

    assert state.phase is Phase.MATCH_OVER  # the match went on to its end
    assert await rig.spent() <= 1.0  # and the cap was never passed
    assert 0 < len(client.requests) <= 5
    assert any(notice.reason == "budget_spent" for notice in rig.notices)
    await shutdown_application(rig.app)


@run_async
async def test_only_so_many_paid_exhibitions_play_at_once() -> None:
    settings = Settings(arena_pace=1.0, arena_matches=3, arena_paid_matches=1)
    rig = Rig(CostlyClaude(), settings)
    first = await rig.start()
    second = await rig.guest()
    await rig.app.start_exhibition.execute(first, between(OPUS, HAIKU))

    with pytest.raises(TooManyMatchesError, match="with a paid model"):
        await rig.app.start_exhibition.execute(second, between(HAIKU, OPUS))
    await shutdown_application(rig.app)


# --------------------------------------------------------------- the pools


@run_async
async def test_an_unpaid_exhibition_plays_in_the_arenas_pool() -> None:
    settings = Settings(arena_pace=0, claude_kill_switch=True, arena_workers=1)
    rig = Rig(LastPlayClaude(), settings)
    guest = await rig.start()

    shown = await rig.app.start_exhibition.execute(guest, between(RANDOM, HEURISTIC))
    state = await rig.until_over(shown.entry.match_id)

    assert state.phase is Phase.MATCH_OVER
    await shutdown_application(rig.app)


@run_async
async def test_the_shutdown_closes_the_arenas_pool_with_the_others() -> None:
    rig = Rig(None, Settings())
    await start_application(rig.app)
    request = pending_decision(awaiting_play())
    assert request is not None

    await shutdown_application(rig.app)

    assert rig.app.arena_pool is not rig.app.pool
    for pool in (rig.app.pool, rig.app.arena_pool):
        with pytest.raises(PoolClosedError):
            await pool.decide(RandomPolicy(random.Random(1)), request, deadline=1)  # noqa: S311


# --------------------------------------------------------------- create_app


def test_create_app_serves_the_arena_and_admits_a_watcher() -> None:
    application = build_application(
        database=InMemoryDatabase(),
        ratings=Ratings(),
        dice=SeededDiceSource(5),
        settings=Settings(arena_pace=0.01),
        agents={RANDOM: InstantAgent(RandomPolicy(random.Random(3)))},  # noqa: S311
    )
    app = create_app(DEVELOPMENT, application=application)
    with TestClient(app) as client:
        sign_in(client)
        match = client.post(
            ARENA, json=an_exhibition(white="bot-random", black="bot-random")
        ).json()["match_id"]
        sign_in(client)

        with watch(client, match, origin="http://localhost:3000") as watcher:
            watcher.send(HelloMessage(type="hello", protocol_version=2, last_seq=0))
            welcome = watcher.receive()
        listed = client.get(ARENA).json()["matches"]

    assert isinstance(welcome, WelcomeMessage)
    assert [line["match_id"] for line in listed] == [match]
