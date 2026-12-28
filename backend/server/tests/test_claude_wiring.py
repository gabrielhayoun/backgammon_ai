"""Claude in the product, through the composition root (spec BG-65, I001).

With a fake client and a manual clock: the three Claude bots in the catalogue, whole
matches through the match sessions with a usage record per call, the kill switch and
the budget hiding Claude and handing running matches to the heuristic bot, the
difficulty kept across a restart, and, without a client, nothing about Claude but the
stand-ins that finish its stored matches. No test reaches the network.
"""

import logging
import sys
from dataclasses import replace
from datetime import UTC, datetime
from typing import Final, override

import pytest
from ai_test_claude import LastPlayClaude, answer_text, listed_plays, reply
from fastapi.testclient import TestClient
from server_builders import ONE_POINT, run_async
from server_fakes import CountingIds, ManualClock
from server_sessions import ScriptedPerson, play_client_seat

from backgammon_ai.llm.agent import FallbackReason, LlmCall
from backgammon_ai.llm.client import LlmClient, LlmReply, LlmRequest, TokenUsage
from backgammon_engine import Phase, PlayMade
from backgammon_server import main
from backgammon_server.application import (
    CALL_OUTCOMES,
    LLM_KILL_SWITCH,
    SWITCH_REFRESH,
    AgainstBot,
    BotNotFoundError,
    BotUnavailableError,
    FallbackNotice,
    MatchId,
    NewMatch,
    NotAParticipantError,
    OperatorSetting,
    PendingDecision,
    SeatOptions,
    TokenCounts,
    TooManyMatchesError,
    TurnAction,
    UserId,
)
from backgammon_server.infrastructure.dice import SeededDiceSource
from backgammon_server.infrastructure.llm import MeteredSeat, StandbySeat
from backgammon_server.infrastructure.memory import InMemoryDatabase
from backgammon_server.infrastructure.ratings import Ratings
from backgammon_server.infrastructure.settings import Settings
from backgammon_server.main import (
    Application,
    build_application,
    call_bound,
    claude_client_from,
    create_app,
    log_notice,
    shutdown_application,
    standby_entries,
    start_application,
    usage_of,
)

NOW: Final = datetime(2026, 12, 25, 12, 0, tzinfo=UTC)
HAIKU: Final = UserId("bot-claude-haiku-5-5")
SONNET: Final = UserId("bot-claude-sonnet-5-5")
OPUS: Final = UserId("bot-claude-opus-5-5")
CLAUDE_IDS: Final = (HAIKU, SONNET, OPUS)


class CostlyClaude(LlmClient):
    """Chooses the last play, and bills two-tenths of a dollar a call, as Opus."""

    def __init__(self) -> None:
        self.requests: list[LlmRequest] = []

    @override
    async def ask(self, request: LlmRequest) -> LlmReply:
        self.requests.append(request)
        last = len(listed_plays(request.message)) - 1
        return reply(answer_text(last), usage=TokenUsage(output_tokens=10_000))


class Rig:
    """The wired server over one in-memory database, with a fake Claude client."""

    def __init__(
        self,
        client: LlmClient | None,
        *,
        database: InMemoryDatabase | None = None,
        settings: Settings | None = None,
        clock: ManualClock | None = None,
    ) -> None:
        self.database = InMemoryDatabase() if database is None else database
        self.clock = ManualClock(NOW) if clock is None else clock
        self.notices: list[FallbackNotice] = []
        self.app: Application = build_application(
            database=self.database,
            dice=SeededDiceSource(2026),
            clock=self.clock,
            ids=CountingIds(),
            ratings=Ratings(),
            settings=settings,
            claude_client=client,
            notices=self.notices.append,
        )

    async def start(self, bot: UserId, difficulty: str | None = None) -> MatchId:
        await start_application(self.app)
        guest = await self.app.create_guest.execute()
        self.guest = guest.principal
        started = await self.app.start_match.execute(
            guest.principal,
            NewMatch(
                settings=ONE_POINT,
                opponent=AgainstBot(bot_id=bot, difficulty=difficulty),  # type: ignore[arg-type]
            ),
        )
        return started.match_id

    async def play(self, match_id: MatchId, answer: object = None) -> Phase:
        session = await self.app.match_sessions.session(match_id)
        await play_client_seat(
            self.app.match_sessions,
            session,
            self.guest,
            ScriptedPerson().answer if answer is None else answer,  # type: ignore[arg-type]
        )
        return session.state.phase

    def switch_now(self, *, on: bool) -> None:
        """Set the switch as the operator's command does, and let it be read."""
        self.database.operator_settings._settings[LLM_KILL_SWITCH] = OperatorSetting(
            key=LLM_KILL_SWITCH, value="true" if on else "false", updated_at=NOW
        )
        self.clock.advance(SWITCH_REFRESH)

    async def stop(self) -> None:
        await shutdown_application(self.app)


# --------------------------------------------------------------------- catalogue


@run_async
async def test_with_a_client_the_three_claude_bots_follow_the_ladder() -> None:
    rig = Rig(LastPlayClaude())

    listing = await rig.app.list_bot_catalogue.execute()
    claude = [bot for bot in listing.bots if bot.metered]

    assert [bot.id for bot in claude] == list(CLAUDE_IDS)
    assert [bot.display_name for bot in claude] == [
        "Claude Haiku 5.5",
        "Claude Sonnet 5.5",
        "Claude Opus 5.5",
    ]
    assert [bot.rung for bot in claude] == [12, 13, 14]
    assert {
        (bot.difficulties, bot.default_difficulty, bot.available, bot.commentary)
        for bot in claude
    } == {(("easy", "medium", "hard"), "medium", True, "comment")}
    assert [user.id for user in rig.app.bots][-3:] == list(CLAUDE_IDS)
    await rig.stop()


@run_async
async def test_the_default_difficulty_is_the_setting() -> None:
    rig = Rig(LastPlayClaude(), settings=Settings(claude_difficulty="hard"))

    bot = await rig.app.catalogue.find(OPUS)

    assert bot is not None
    assert bot.default_difficulty == "hard"
    await rig.stop()


@pytest.mark.parametrize(
    "settings",
    [Settings(claude_kill_switch=True), Settings(llm_daily_budget_usd=0.0)],
    ids=["switched-off", "no-budget"],
)
@run_async
async def test_the_switch_or_the_budget_hides_claude_and_refuses_a_start(
    settings: Settings,
) -> None:
    rig = Rig(LastPlayClaude(), settings=settings)
    await start_application(rig.app)
    guest = await rig.app.create_guest.execute()

    listing = await rig.app.list_bot_catalogue.execute()
    found = await rig.app.catalogue.find(SONNET)

    assert not [bot for bot in listing.bots if bot.metered]
    assert found is not None
    assert not found.available
    with pytest.raises(BotUnavailableError):
        await rig.app.start_match.execute(
            guest.principal,
            NewMatch(settings=ONE_POINT, opponent=AgainstBot(bot_id=SONNET)),
        )
    await rig.stop()


@run_async
async def test_without_a_client_claude_is_unknown_and_unlisted() -> None:
    rig = Rig(None)
    await start_application(rig.app)
    guest = await rig.app.create_guest.execute()

    listing = await rig.app.list_bot_catalogue.execute()

    assert not [bot for bot in listing.bots if bot.metered]
    assert await rig.app.catalogue.find(HAIKU) is None
    assert [user.id for user in rig.app.bots][-3:] == list(CLAUDE_IDS)
    with pytest.raises(BotNotFoundError):
        await rig.app.start_match.execute(
            guest.principal,
            NewMatch(settings=ONE_POINT, opponent=AgainstBot(bot_id=HAIKU)),
        )
    await rig.stop()


# --------------------------------------------------------------------- matches


@run_async
async def test_a_guest_plays_claude_to_the_end_with_a_record_per_call() -> None:
    client = LastPlayClaude()
    rig = Rig(client)
    match_id = await rig.start(HAIKU, "hard")

    phase = await rig.play(match_id)
    await rig.app.usage_recorder.close()

    records = rig.database.llm_usage._records
    assert phase is Phase.MATCH_OVER
    assert client.requests
    assert {request.model for request in client.requests} == {"claude-haiku-5-5"}
    assert {request.effort for request in client.requests} == {"high"}
    assert len(records) == len(client.requests)
    assert {(record.match_id, record.outcome, record.effort) for record in records} == {
        (match_id, "played", "high")
    }
    assert all(record.cost_usd > 0 and record.tokens is not None for record in records)
    assert rig.notices == []
    await rig.stop()


async def said_in(
    rig: Rig, match_id: MatchId
) -> list[tuple[int, object, str, str, str]]:
    """What the bots said in a match: the event, the author, the side, the kind and
    the text of each line, in the order of the log."""
    async with rig.database.unit_of_work() as uow:
        log = await uow.matches.events(match_id)
    return [
        (line.seq, line.author, line.side.value, line.kind, line.text)
        for event in log
        for line in event.commentary
    ]


@run_async
async def test_claudes_comment_on_each_play_is_stored_and_the_replay_shows_it() -> None:
    client = LastPlayClaude()
    rig = Rig(client)
    match_id = await rig.start(HAIKU)

    phase = await rig.play(match_id)

    assert phase is Phase.MATCH_OVER
    said = await said_in(rig, match_id)
    assert len(said) == len(client.requests) > 0  # one line per call that stood
    assert {(who, side, kind, text) for _, who, side, kind, text in said} == {
        (HAIKU, "black", "comment", "Last but not least.")
    }
    async with rig.database.unit_of_work() as uow:
        log = await uow.matches.events(match_id)
    assert {type(event.event) for event in log if event.commentary} == {PlayMade}
    assert all(
        event.commentary[0].seq == event.seq for event in log if event.commentary
    )
    replay = await rig.app.get_match_replay.execute(rig.guest, match_id, limit=500)
    assert [
        (frame.recorded.seq, [line.text for line in frame.recorded.commentary])
        for frame in replay.frames
        if frame.recorded.commentary
    ] == [(seq, ["Last but not least."]) for seq, *_ in said]
    assert rig.notices == []
    await rig.stop()


@run_async
async def test_a_stranger_reads_no_commentary_of_a_guests_match() -> None:
    rig = Rig(LastPlayClaude())
    match_id = await rig.start(HAIKU)
    await rig.play(match_id)
    stranger = (await rig.app.create_guest.execute()).principal

    with pytest.raises(NotAParticipantError):
        await rig.app.get_match_replay.execute(stranger, match_id)
    with pytest.raises(NotAParticipantError):
        await rig.app.catch_up.execute(stranger, match_id, after=0, most=200)
    await rig.stop()


@run_async
async def test_the_switch_notice_is_stored_once_at_the_play_it_took_effect() -> None:
    client = LastPlayClaude()
    rig = Rig(client)
    match_id = await rig.start(OPUS)
    person = ScriptedPerson()
    flipped: list[int] = []

    def answer(decision: PendingDecision) -> TurnAction:
        if client.requests and not flipped:
            flipped.append(len(client.requests))
            rig.switch_now(on=True)
        return person.answer(decision)

    await rig.play(match_id, answer)

    said = await said_in(rig, match_id)
    notices = [line for line in said if line[3] == "notice"]
    comments = [line for line in said if line[3] == "comment"]
    assert len(comments) == flipped[0]  # Claude said a line for each call it made
    (notice,) = notices  # and the notice came once, however many plays followed
    assert notice[1:4] == (OPUS, "black", "notice")
    assert notice[4].startswith("Claude Opus 5.5 is switched off by the operator")
    assert notice[0] > max(line[0] for line in comments)
    async with rig.database.unit_of_work() as uow:
        log = await uow.matches.events(match_id)
    assert isinstance(next(e for e in log if e.seq == notice[0]).event, PlayMade)
    await rig.stop()


@run_async
async def test_the_budget_notice_is_stored_once_after_the_calls_that_were_paid() -> (
    None
):
    client = CostlyClaude()
    rig = Rig(client, settings=Settings(llm_daily_budget_usd=0.43))
    match_id = await rig.start(HAIKU)

    await rig.play(match_id)

    said = await said_in(rig, match_id)
    assert [line[3] for line in said] == ["comment"] * 3 + ["notice"]
    assert said[-1][4].startswith("Claude Haiku 5.5 is resting: the day's budget")
    await rig.stop()


@run_async
async def test_the_switch_flipped_mid_match_hands_the_plays_to_the_heuristic_bot() -> (
    None
):
    client = LastPlayClaude()
    rig = Rig(client)
    match_id = await rig.start(OPUS)
    person = ScriptedPerson()
    calls_at_the_flip: list[int] = []

    def answer(decision: PendingDecision) -> TurnAction:
        if client.requests and not calls_at_the_flip:
            calls_at_the_flip.append(len(client.requests))
            rig.switch_now(on=True)
        return person.answer(decision)

    phase = await rig.play(match_id, answer)

    assert phase is Phase.MATCH_OVER
    assert calls_at_the_flip
    assert len(client.requests) == calls_at_the_flip[0]
    assert rig.notices == [
        FallbackNotice(match_id=match_id, bot_id=OPUS, reason="switched_off")
    ]
    listing = await rig.app.list_bot_catalogue.execute()
    assert not [bot for bot in listing.bots if bot.metered]
    await rig.stop()


@run_async
async def test_the_budget_spent_mid_match_hands_the_rest_to_the_heuristic_bot() -> None:
    client = CostlyClaude()
    rig = Rig(client, settings=Settings(llm_daily_budget_usd=0.43))
    match_id = await rig.start(HAIKU)

    phase = await rig.play(match_id)
    await rig.app.usage_recorder.close()

    assert phase is Phase.MATCH_OVER
    assert len(client.requests) == 3
    assert rig.notices == [
        FallbackNotice(match_id=match_id, bot_id=HAIKU, reason="budget_spent")
    ]
    assert await rig.app.llm_guard.budget.spent_today() == pytest.approx(0.6)
    found = await rig.app.catalogue.find(HAIKU)
    assert found is not None
    assert not found.available
    await rig.stop()


@run_async
async def test_a_guest_has_one_claude_match_in_progress_at_a_time() -> None:
    rig = Rig(LastPlayClaude())
    await rig.start(SONNET)

    with pytest.raises(TooManyMatchesError, match=r"against Claude Sonnet 5\.5"):
        await rig.app.start_match.execute(
            rig.guest, NewMatch(settings=ONE_POINT, opponent=AgainstBot(bot_id=OPUS))
        )
    await rig.app.start_match.execute(
        rig.guest,
        NewMatch(settings=ONE_POINT, opponent=AgainstBot(bot_id=main.RANDOM_BOT_ID)),
    )
    await rig.stop()


@run_async
async def test_a_restart_keeps_the_match_s_difficulty() -> None:
    database = InMemoryDatabase()
    first = Rig(LastPlayClaude(), database=database)
    match_id = await first.start(SONNET, "easy")
    guest = first.guest
    await first.stop()
    client = LastPlayClaude()
    second = Rig(client, database=database)
    await start_application(second.app)
    second.guest = guest

    phase = await second.play(match_id)

    async with database.unit_of_work() as uow:
        record = await uow.matches.get(match_id)
    assert record is not None
    assert (record.seats.white_difficulty, record.seats.black_difficulty) == (
        None,
        "easy",
    )
    assert phase is Phase.MATCH_OVER
    assert {request.effort for request in client.requests} == {"low"}
    await second.stop()


@run_async
async def test_without_a_client_a_stored_claude_match_is_played_by_the_heuristic() -> (
    None
):
    database = InMemoryDatabase()
    first = Rig(LastPlayClaude(), database=database)
    match_id = await first.start(OPUS)
    guest = first.guest
    await first.stop()
    second = Rig(None, database=database)
    await start_application(second.app)
    second.guest = guest

    phase = await second.play(match_id)

    assert phase is Phase.MATCH_OVER
    assert second.notices == [
        FallbackNotice(match_id=match_id, bot_id=OPUS, reason="not_configured")
    ]
    await second.stop()


@run_async
async def test_the_seats_are_built_per_match_with_its_difficulty() -> None:
    rig = Rig(LastPlayClaude())
    seating = rig.app.match_sessions._seating

    seat = seating.agent(HAIKU, SeatOptions(difficulty="easy", match_id=MatchId("m")))
    standby = Rig(None).app.match_sessions._seating.agent(HAIKU, SeatOptions())

    assert isinstance(seat, MeteredSeat)
    assert isinstance(standby, StandbySeat)
    assert seating.bot_ids()[-3:] == CLAUDE_IDS
    await rig.stop()


# --------------------------------------------------------------------- pieces


def test_without_a_key_there_is_no_client() -> None:
    assert claude_client_from({}) is None
    assert claude_client_from({"BG_ANTHROPIC_API_KEY": "   "}) is None


def test_with_a_key_the_client_is_built_on_the_sdk_without_a_call() -> None:
    client = claude_client_from({"BG_ANTHROPIC_API_KEY": "test-placeholder-not-a-key"})

    assert type(client).__name__ == "AnthropicClaudeClient"


def test_a_key_without_the_extra_is_logged_and_offers_no_claude(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setitem(sys.modules, "backgammon_ai.llm.environment", None)

    with caplog.at_level(logging.WARNING):
        client = claude_client_from({"BG_ANTHROPIC_API_KEY": "test-placeholder"})

    assert client is None
    assert "the llm extra is not installed" in caplog.text
    assert "test-placeholder" not in caplog.text


def test_a_call_s_bound_is_two_attempts_at_the_dearest_input_and_the_output_cap() -> (
    None
):
    assert call_bound("claude-opus-5-5") == pytest.approx(0.42)
    assert call_bound("claude-sonnet-5-5") == pytest.approx(0.21)
    assert call_bound("claude-haiku-5-5") == pytest.approx(0.0105)


def a_call(**changes: object) -> LlmCall:
    call = LlmCall(
        model="claude-haiku-5-5",
        effort="medium",
        usage=TokenUsage(
            input_tokens=326,
            output_tokens=234,
            cache_write_tokens=0,
            cache_read_tokens=1337,
        ),
        play_id=None,
        latency=2.2524,
        cost_usd=0.000163,
    )
    return replace(call, **changes)  # type: ignore[arg-type]


def test_a_call_s_record_holds_its_tokens_cost_latency_and_match() -> None:
    record = usage_of(
        a_call(), asked="claude-haiku-5-5", match_id=MatchId("m-1"), at=NOW
    )

    assert record.recorded_at == NOW
    assert (record.provider, record.model, record.outcome) == (
        "anthropic",
        "claude-haiku-5-5",
        "played",
    )
    assert record.tokens == TokenCounts(input=326, output=234, cache_read=1337)
    assert (record.cost_usd, record.latency_ms) == (0.000163, 2252)
    assert (record.match_id, record.effort) == ("m-1", "medium")


def test_a_call_that_brought_nothing_back_costs_its_bound_only_if_it_timed_out() -> (
    None
):
    def record(reason: FallbackReason) -> tuple[str, float]:
        call = a_call(usage=None, cost_usd=None, fallback=reason, latency=None)
        made = usage_of(call, asked="claude-opus-5-5", match_id=None, at=NOW)
        assert (made.tokens, made.latency_ms) == (None, None)
        return made.outcome, made.cost_usd

    timed_out = record(FallbackReason.TIMEOUT)
    assert timed_out[0] == "timeout"
    assert timed_out[1] == pytest.approx(0.42)
    assert record(FallbackReason.API_ERROR) == ("api_error", 0.0)


def test_every_fallback_reason_is_an_outcome_and_another_is_an_api_error() -> None:
    assert {reason.value for reason in FallbackReason} <= set(CALL_OUTCOMES)
    assert main._outcome("something new") == "api_error"


def test_a_notice_is_logged_with_its_match_bot_and_reason(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="backgammon_server.main"):
        log_notice(
            FallbackNotice(match_id=MatchId("m-9"), bot_id=OPUS, reason="budget_spent")
        )

    assert (
        "match m-9: bot-claude-opus-5-5 falls back to the heuristic bot (budget_spent)"
        in caplog.text
    )


@run_async
async def test_the_stand_ins_are_metered_hidden_and_never_available() -> None:
    entries = standby_entries(log_notice)

    assert [entry.id for entry in entries] == list(CLAUDE_IDS)
    assert {(entry.metered, entry.hidden_when_unavailable) for entry in entries} == {
        (True, True)
    }
    assert [await entry.available() for entry in entries] == [False, False, False]


def test_create_app_offers_claude_when_the_environment_holds_a_key() -> None:
    environ = {
        "BG_ENV": "development",
        "BG_COOKIE_SECURE": "false",
        "BG_ANTHROPIC_API_KEY": "test-placeholder-not-a-key",
    }

    with TestClient(create_app(environ)) as client:
        body = client.get("/api/v1/bots").json()

    assert [bot["id"] for bot in body["bots"]][-3:] == list(CLAUDE_IDS)
    assert "test-placeholder" not in str(body)
