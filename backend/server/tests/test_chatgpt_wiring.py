"""ChatGPT in the product, through the composition root (spec BG-84, I001 to I004).

With a fake client and a manual clock: the two ChatGPT bots in the catalogue beside the
Claude bots, whole matches through the match sessions with a usage record and a comment
per call, the live switch, ChatGPT's own switch, the day's budget shared with Claude,
the deadline and a restart, and, without a client, nothing about ChatGPT but the
stand-ins that finish its stored matches. No test reaches the network.
"""

import asyncio
import logging
import sys
from datetime import UTC, datetime
from typing import Final

import pytest
from ai_test_claude import LastPlayClaude
from fastapi.testclient import TestClient
from server_builders import ONE_POINT, run_async
from server_paid import CostlyClient, LastPlayGpt, Rig, said_in
from server_sessions import ScriptedPerson

from backgammon_ai.llm.agent import FallbackReason, LlmCall
from backgammon_ai.llm.client import TokenUsage
from backgammon_ai.llm.pricing import PRICES
from backgammon_engine import Phase, PlayMade
from backgammon_server.application import (
    AgainstBot,
    BotNotFoundError,
    BotUnavailableError,
    Difficulty,
    ExhibitionSeat,
    FallbackNotice,
    GuestSession,
    MatchId,
    NewExhibition,
    NewMatch,
    PendingDecision,
    SeatOptions,
    TooManyMatchesError,
    TurnAction,
    UserId,
)
from backgammon_server.infrastructure.llm import (
    CLAUDE_MODELS,
    OPENAI,
    OPENAI_MODELS,
    PAID_MODELS,
    MeteredSeat,
    StandbySeat,
)
from backgammon_server.infrastructure.memory import InMemoryDatabase
from backgammon_server.infrastructure.settings import Settings
from backgammon_server.main import (
    built_in_bots,
    call_bound,
    catalogue_bot_ids,
    create_app,
    openai_client_from,
    standby_entries,
    start_application,
    usage_of,
)

RANDOM: Final = UserId("bot-random")
LUNA: Final = UserId("bot-gpt-6-luna")
ASTRA: Final = UserId("bot-gpt-6-3-astra")
GPT_IDS: Final = (LUNA, ASTRA)
HAIKU: Final = UserId("bot-claude-haiku-5-5")
OPUS: Final = UserId("bot-claude-opus-5-5")
CLAUDE_IDS: Final = (HAIKU, UserId("bot-claude-sonnet-5-5"), OPUS)
NOON: Final = datetime(2026, 12, 25, 12, 0, tzinfo=UTC)
DEVELOPMENT: Final = {"BG_ENV": "development", "BG_COOKIE_SECURE": "false"}


def users_of_rig(rig: Rig) -> list[UserId]:
    """The seeded bots, last five: Claude's and then ChatGPT's, key or no key."""
    return [user.id for user in rig.app.bots][-5:]


# --------------------------------------------------------------------- the models


def test_the_chatgpt_bots_are_one_for_each_gpt_model_of_the_price_table() -> None:
    assert [model.bot_id for model in OPENAI_MODELS] == list(GPT_IDS)
    assert [model.display_name for model in OPENAI_MODELS] == [
        "GPT-6 Luna",
        "GPT-6.3 Astra",
    ]
    assert {model.model for model in OPENAI_MODELS} == {
        name for name in PRICES if name.startswith("gpt-")
    }
    assert {model.provider for model in OPENAI_MODELS} == {OPENAI} == {"openai"}
    assert all(model.model in PRICES for model in PAID_MODELS)
    assert (*CLAUDE_MODELS, *OPENAI_MODELS) == PAID_MODELS
    assert len({model.bot_id for model in PAID_MODELS}) == len(PAID_MODELS)


def test_a_call_s_bound_follows_the_models_own_price() -> None:
    assert call_bound("gpt-6-luna") == pytest.approx(0.0105)
    assert call_bound("gpt-6.3-astra") == pytest.approx(0.84)


# --------------------------------------------------------------------- catalogue


@run_async
async def test_with_both_clients_the_chatgpt_bots_follow_the_claude_bots() -> None:
    rig = Rig(LastPlayClaude(), openai_client=LastPlayGpt())

    listing = await rig.app.list_bot_catalogue.execute()
    paid = [bot for bot in listing.bots if bot.metered]

    assert [bot.id for bot in paid] == [*CLAUDE_IDS, *GPT_IDS]
    assert [bot.display_name for bot in paid][-2:] == ["GPT-6 Luna", "GPT-6.3 Astra"]
    assert [bot.rung for bot in paid] == [12, 13, 14, 15, 16]
    assert {
        (bot.difficulties, bot.default_difficulty, bot.available, bot.commentary)
        for bot in paid
    } == {(("easy", "medium", "hard"), "medium", True, "comment")}
    assert users_of_rig(rig) == [*CLAUDE_IDS, *GPT_IDS]
    await rig.stop()


@run_async
async def test_with_only_an_openai_client_only_the_chatgpt_bots_are_listed() -> None:
    rig = Rig(None, openai_client=LastPlayGpt())
    await rig.app.match_sessions.sweep()

    listing = await rig.app.list_bot_catalogue.execute()

    assert [bot.id for bot in listing.bots if bot.metered] == list(GPT_IDS)
    assert [bot.rung for bot in listing.bots if bot.metered] == [12, 13]
    assert await rig.app.catalogue.find(HAIKU) is None
    assert users_of_rig(rig) == [*CLAUDE_IDS, *GPT_IDS]
    await rig.stop()


@run_async
async def test_with_only_a_claude_client_no_chatgpt_bot_is_listed() -> None:
    rig = Rig(LastPlayClaude())
    await start_guest(rig)

    listing = await rig.app.list_bot_catalogue.execute()

    assert [bot.id for bot in listing.bots if bot.metered] == list(CLAUDE_IDS)
    assert await rig.app.catalogue.find(LUNA) is None
    await rig.stop()


@run_async
async def test_without_a_client_chatgpt_is_unknown_and_unlisted_but_seeded() -> None:
    rig = Rig(None)
    guest = await start_guest(rig)

    listing = await rig.app.list_bot_catalogue.execute()

    assert not [bot for bot in listing.bots if bot.metered]
    assert await rig.app.catalogue.find(LUNA) is None
    assert users_of_rig(rig) == [*CLAUDE_IDS, *GPT_IDS]
    with pytest.raises(BotNotFoundError):
        await rig.app.start_match.execute(
            guest.principal,
            NewMatch(settings=ONE_POINT, opponent=AgainstBot(bot_id=LUNA)),
        )
    await rig.stop()


@run_async
async def test_the_default_difficulty_is_the_chatgpt_setting_not_claudes() -> None:
    rig = Rig(
        LastPlayClaude(),
        openai_client=LastPlayGpt(),
        settings=Settings(openai_difficulty="hard", claude_difficulty="easy"),
    )

    gpt = await rig.app.catalogue.find(ASTRA)
    claude = await rig.app.catalogue.find(OPUS)

    assert gpt is not None
    assert claude is not None
    assert (gpt.default_difficulty, claude.default_difficulty) == ("hard", "easy")
    await rig.stop()


async def start_guest(rig: Rig) -> GuestSession:
    """Start the server and make a guest."""
    await start_application(rig.app)
    return await rig.app.create_guest.execute()


# ------------------------------------------------------------------ the guards


@pytest.mark.parametrize(
    ("settings", "claude_listed", "gpt_listed"),
    [
        (Settings(openai_kill_switch=True), True, False),
        (Settings(claude_kill_switch=True), False, False),
        (Settings(llm_daily_budget_usd=0.0), False, False),
    ],
    ids=["chatgpt-switch", "the-live-switch-s-initial-value", "no-budget"],
)
@run_async
async def test_the_switches_and_the_budget_hide_the_bots_they_guard(
    settings: Settings, claude_listed: bool, gpt_listed: bool
) -> None:
    rig = Rig(LastPlayClaude(), openai_client=LastPlayGpt(), settings=settings)
    guest = await start_guest(rig)

    listing = await rig.app.list_bot_catalogue.execute()
    found = await rig.app.catalogue.find(ASTRA)

    listed = {bot.id for bot in listing.bots if bot.metered}
    assert (set(CLAUDE_IDS) <= listed, bool(listed & set(GPT_IDS))) == (
        claude_listed,
        gpt_listed,
    )
    assert found is not None
    assert not found.available
    with pytest.raises(BotUnavailableError):
        await rig.app.start_match.execute(
            guest.principal,
            NewMatch(settings=ONE_POINT, opponent=AgainstBot(bot_id=ASTRA)),
        )
    await rig.stop()


@run_async
async def test_the_live_switch_hides_both_providers() -> None:
    rig = Rig(LastPlayClaude(), openai_client=LastPlayGpt())
    await start_guest(rig)

    rig.switch_now(on=True)
    listing = await rig.app.list_bot_catalogue.execute()

    assert not [bot for bot in listing.bots if bot.metered]
    rig.switch_now(on=False)
    listing = await rig.app.list_bot_catalogue.execute()
    assert [bot.id for bot in listing.bots if bot.metered] == [*CLAUDE_IDS, *GPT_IDS]
    await rig.stop()


@run_async
async def test_claudes_spend_counts_against_chatgpt_s_budget() -> None:
    rig = Rig(
        CostlyClient(),
        openai_client=LastPlayGpt(),
        settings=Settings(llm_daily_budget_usd=0.43),
    )
    match_id = await rig.start(HAIKU)

    await rig.play(match_id)  # three calls at $0.2 each: $0.6, past the $0.43
    await rig.app.usage_recorder.close()

    assert await rig.app.llm_guard.budget.spent_today() == pytest.approx(0.6)
    listing = await rig.app.list_bot_catalogue.execute()
    assert not [bot for bot in listing.bots if bot.metered]
    for bot_id in GPT_IDS:
        found = await rig.app.catalogue.find(bot_id)
        assert found is not None
        assert not found.available
    await rig.stop()


@run_async
async def test_chatgpt_s_spend_counts_against_claudes_budget() -> None:
    gpt = CostlyClient(model="gpt-6-luna", output_tokens=1_600_000)  # $0.8 a call
    rig = Rig(
        LastPlayClaude(), openai_client=gpt, settings=Settings(llm_daily_budget_usd=1.0)
    )
    match_id = await rig.start(LUNA)

    await rig.play(match_id)
    await rig.app.usage_recorder.close()

    assert (
        len(gpt.requests) == 2
    )  # $0.8, then $1.6: the third call's bound no longer fits
    assert rig.notices == [
        FallbackNotice(match_id=match_id, bot_id=LUNA, reason="budget_spent")
    ]
    opus = await rig.app.catalogue.find(OPUS)  # $0.8 spent: Opus's bound, $0.42, no
    assert opus is not None
    assert not opus.available
    await rig.stop()


@run_async
async def test_a_guest_has_one_paid_match_in_progress_whoever_serves_it() -> None:
    rig = Rig(LastPlayClaude(), openai_client=LastPlayGpt())
    await rig.start(OPUS)

    with pytest.raises(TooManyMatchesError, match=r"against Claude Opus 5\.5"):
        await rig.app.start_match.execute(
            rig.guest, NewMatch(settings=ONE_POINT, opponent=AgainstBot(bot_id=ASTRA))
        )
    await rig.stop()


# --------------------------------------------------------------------- matches


@run_async
async def test_a_guest_plays_chatgpt_to_the_end_with_a_record_per_call() -> None:
    client = LastPlayGpt()
    rig = Rig(None, openai_client=client)
    match_id = await rig.start(LUNA, "hard")

    phase = await rig.play(match_id)
    await rig.app.usage_recorder.close()

    records = rig.database.llm_usage._records
    assert phase is Phase.MATCH_OVER
    assert client.requests
    assert {request.model for request in client.requests} == {"gpt-6-luna"}
    assert {request.effort for request in client.requests} == {"high"}
    assert len(records) == len(client.requests)
    assert {
        (record.provider, record.model, record.match_id, record.outcome, record.effort)
        for record in records
    } == {("openai", "gpt-6-luna", match_id, "played", "high")}
    assert all(record.cost_usd > 0 and record.tokens is not None for record in records)
    assert rig.notices == []
    await rig.stop()


@run_async
async def test_gpt_s_comment_on_each_play_is_stored_and_the_replay_shows_it() -> None:
    client = LastPlayGpt()
    rig = Rig(None, openai_client=client)
    match_id = await rig.start(ASTRA)

    phase = await rig.play(match_id)

    assert phase is Phase.MATCH_OVER
    said = await said_in(rig, match_id)
    assert len(said) == len(client.requests) > 0  # one line per call that stood
    assert {(who, side, kind, text) for _, who, side, kind, text in said} == {
        (ASTRA, "black", "comment", "Last but not least.")
    }
    async with rig.database.unit_of_work() as uow:
        log = await uow.matches.events(match_id)
    assert {type(event.event) for event in log if event.commentary} == {PlayMade}
    replay = await rig.app.get_match_replay.execute(rig.guest, match_id, limit=500)
    assert [
        (frame.recorded.seq, [line.text for line in frame.recorded.commentary])
        for frame in replay.frames
        if frame.recorded.commentary
    ] == [(seq, ["Last but not least."]) for seq, *_ in said]
    assert rig.notices == []
    await rig.stop()


@run_async
async def test_the_live_switch_flipped_mid_match_hands_the_plays_to_the_heuristic() -> (
    None
):
    client = LastPlayGpt()
    rig = Rig(None, openai_client=client)
    match_id = await rig.start(ASTRA)
    person = ScriptedPerson()
    flipped: list[int] = []

    def answer(decision: PendingDecision) -> TurnAction:
        if client.requests and not flipped:
            flipped.append(len(client.requests))
            rig.switch_now(on=True)
        return person.answer(decision)

    phase = await rig.play(match_id, answer)

    assert phase is Phase.MATCH_OVER
    assert len(client.requests) == flipped[0]
    assert rig.notices == [
        FallbackNotice(match_id=match_id, bot_id=ASTRA, reason="switched_off")
    ]
    said = await said_in(rig, match_id)
    (notice,) = [line for line in said if line[3] == "notice"]  # once, however long
    assert notice[1:4] == (ASTRA, "black", "notice")
    assert notice[4].startswith("GPT-6.3 Astra is switched off by the operator")
    assert len([line for line in said if line[3] == "comment"]) == flipped[0]
    await rig.stop()


@run_async
async def test_the_budget_spent_mid_match_says_so_once_in_the_commentary() -> None:
    gpt = CostlyClient(model="gpt-6-luna", output_tokens=800_000)  # $0.4 a call
    rig = Rig(None, openai_client=gpt, settings=Settings(llm_daily_budget_usd=1.0))
    match_id = await rig.start(LUNA)

    await rig.play(match_id)

    said = await said_in(rig, match_id)
    assert [line[3] for line in said] == ["comment"] * 3 + ["notice"]  # $0.4, 0.8, 1.2
    assert said[-1][4].startswith("GPT-6 Luna is resting: the day's budget")
    await rig.stop()


@run_async
async def test_chatgpt_off_on_its_own_takes_a_stored_match_to_the_heuristic() -> None:
    database = InMemoryDatabase()
    first = Rig(None, openai_client=LastPlayGpt(), database=database)
    match_id = await first.start(ASTRA)
    guest = first.guest
    await first.stop()
    claude = LastPlayClaude()
    gpt = LastPlayGpt()
    second = Rig(
        claude,
        openai_client=gpt,
        database=database,
        settings=Settings(openai_kill_switch=True),
    )
    await start_application(second.app)
    second.guest = guest

    phase = await second.play(match_id)

    assert phase is Phase.MATCH_OVER
    assert not gpt.requests  # no call: the switch was on from the start
    assert second.notices == [
        FallbackNotice(match_id=match_id, bot_id=ASTRA, reason="switched_off")
    ]
    listing = await second.app.list_bot_catalogue.execute()
    assert [bot.id for bot in listing.bots if bot.metered] == list(CLAUDE_IDS)
    await second.stop()


@run_async
async def test_a_call_past_the_deadline_is_dropped_and_recorded_at_its_bound() -> None:
    client = LastPlayGpt(delay=5.0)
    rig = Rig(None, openai_client=client, settings=Settings(llm_deadline=0.05))
    match_id = await rig.start(LUNA)

    phase = await rig.play(match_id)
    await rig.app.usage_recorder.close()

    records = rig.database.llm_usage._records
    assert phase is Phase.MATCH_OVER
    assert records
    assert {(record.provider, record.model, record.outcome) for record in records} == {
        ("openai", "gpt-6-luna", "deadline")
    }
    assert [record.cost_usd for record in records] == [pytest.approx(0.0105)] * len(
        records
    )
    await rig.stop()


@run_async
async def test_a_restart_keeps_the_match_s_difficulty_as_chatgpt_s_effort() -> None:
    database = InMemoryDatabase()
    first = Rig(None, openai_client=LastPlayGpt(), database=database)
    match_id = await first.start(ASTRA, "easy")
    guest = first.guest
    await first.stop()
    client = LastPlayGpt()
    second = Rig(None, openai_client=client, database=database)
    await start_application(second.app)
    second.guest = guest

    phase = await second.play(match_id)

    assert phase is Phase.MATCH_OVER
    assert {request.effort for request in client.requests} == {"low"}
    assert {request.model for request in client.requests} == {"gpt-6.3-astra"}
    await second.stop()


@run_async
async def test_without_a_client_a_stored_chatgpt_match_is_played_by_the_heuristic() -> (
    None
):
    database = InMemoryDatabase()
    first = Rig(None, openai_client=LastPlayGpt(), database=database)
    match_id = await first.start(ASTRA)
    guest = first.guest
    await first.stop()
    second = Rig(LastPlayClaude(), database=database)
    await start_application(second.app)
    second.guest = guest

    phase = await second.play(match_id)

    assert phase is Phase.MATCH_OVER
    assert second.notices == [
        FallbackNotice(match_id=match_id, bot_id=ASTRA, reason="not_configured")
    ]
    said = await said_in(second, match_id)
    (notice,) = said
    assert notice[4].startswith("GPT-6.3 Astra cannot be called on this server")
    await second.stop()


@run_async
async def test_the_seats_are_built_per_match_for_each_provider() -> None:
    rig = Rig(LastPlayClaude(), openai_client=LastPlayGpt())
    seating = rig.app.match_sessions._seating
    options = SeatOptions(difficulty="easy", match_id=MatchId("m"))

    seat = seating.agent(ASTRA, options)
    standby = Rig(LastPlayClaude()).app.match_sessions._seating.agent(ASTRA, options)

    assert isinstance(seat, MeteredSeat)
    assert isinstance(standby, StandbySeat)
    assert seating.bot_ids()[-5:] == (*CLAUDE_IDS, *GPT_IDS)
    await rig.stop()


# ----------------------------------------------------------------------- the arena


async def until_over(rig: Rig, match_id: MatchId) -> Phase:
    """Wait until an exhibition is over, and return its phase."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + 60.0
    while loop.time() < deadline:
        async with rig.database.unit_of_work() as uow:
            record = await uow.matches.get(match_id)
        assert record is not None
        if record.state.phase is Phase.MATCH_OVER:
            return record.state.phase
        await asyncio.sleep(0.01)
    msg = f"match {match_id} did not end"
    raise AssertionError(msg)


def between(
    white: UserId, black: UserId, difficulty: Difficulty = "medium"
) -> NewExhibition:
    return NewExhibition(
        settings=ONE_POINT,
        white=ExhibitionSeat(bot_id=white, difficulty=difficulty),
        black=ExhibitionSeat(bot_id=black),
    )


@run_async
async def test_chatgpt_plays_claude_in_the_arena_and_each_call_names_its_provider() -> (
    None
):
    claude, gpt = LastPlayClaude(), LastPlayGpt()
    rig = Rig(claude, openai_client=gpt, settings=Settings(arena_pace=0))
    guest = (await start_guest(rig)).principal

    shown = await rig.app.start_exhibition.execute(guest, between(ASTRA, OPUS, "easy"))
    phase = await until_over(rig, shown.entry.match_id)
    await rig.app.usage_recorder.close()

    assert shown.paid
    assert phase is Phase.MATCH_OVER
    assert claude.requests
    assert gpt.requests
    assert {request.effort for request in gpt.requests} == {"low"}
    records = rig.database.llm_usage._records
    assert {(record.provider, record.model) for record in records} == {
        ("anthropic", "claude-opus-5-5"),
        ("openai", "gpt-6.3-astra"),
    }
    assert len(records) == len(claude.requests) + len(gpt.requests)
    await rig.stop()


@run_async
async def test_a_chatgpt_exhibition_counts_as_paid_and_obeys_the_arena_s_limit() -> (
    None
):
    settings = Settings(arena_pace=1.0, arena_matches=3, arena_paid_matches=1)
    rig = Rig(LastPlayClaude(), openai_client=LastPlayGpt(), settings=settings)
    first = (await start_guest(rig)).principal
    second = (await rig.app.create_guest.execute()).principal
    await rig.app.start_exhibition.execute(first, between(LUNA, RANDOM))

    with pytest.raises(TooManyMatchesError, match="with a paid model"):
        await rig.app.start_exhibition.execute(second, between(OPUS, RANDOM))
    await rig.stop()


# --------------------------------------------------------------------- pieces


def test_without_a_key_there_is_no_client() -> None:
    assert openai_client_from({}) is None
    assert openai_client_from({"BG_OPENAI_API_KEY": "   "}) is None
    assert openai_client_from({"BG_ANTHROPIC_API_KEY": "test-placeholder"}) is None


def test_with_a_key_the_client_is_built_on_the_sdk_without_a_call() -> None:
    client = openai_client_from({"BG_OPENAI_API_KEY": "test-placeholder-not-a-key"})

    assert type(client).__name__ == "OpenAIResponsesClient"


def test_a_key_without_the_extra_is_logged_by_name_and_offers_no_chatgpt(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setitem(sys.modules, "backgammon_ai.llm.environment", None)

    with caplog.at_level(logging.WARNING):
        client = openai_client_from({"BG_OPENAI_API_KEY": "test-placeholder"})

    assert client is None
    assert "BG_OPENAI_API_KEY is set, but the llm extra is not installed" in caplog.text
    assert "ChatGPT is not offered" in caplog.text
    assert "test-placeholder" not in caplog.text


def test_a_chatgpt_call_s_record_names_openai_and_its_model() -> None:
    call = LlmCall(
        model="gpt-6-luna",
        effort="low",
        usage=TokenUsage(input_tokens=326, output_tokens=234, cache_read_tokens=1337),
        latency=1.5,
        cost_usd=0.000163,
    )

    record = usage_of(
        call,
        provider=OPENAI,
        asked="gpt-6-luna",
        match_id=MatchId("m-1"),
        at=NOON,
    )

    assert (record.provider, record.model, record.outcome) == (
        "openai",
        "gpt-6-luna",
        "played",
    )
    assert (record.cost_usd, record.latency_ms, record.effort) == (
        0.000163,
        1500,
        "low",
    )


def test_a_timed_out_chatgpt_call_costs_its_own_models_bound() -> None:
    call = LlmCall(
        model="gpt-6.3-astra",
        effort="high",
        usage=None,
        fallback=FallbackReason.TIMEOUT,
    )

    record = usage_of(
        call, provider=OPENAI, asked="gpt-6.3-astra", match_id=None, at=NOON
    )

    assert (record.outcome, record.provider) == ("timeout", "openai")
    assert record.cost_usd == pytest.approx(0.84)


def test_the_stand_ins_cover_every_paid_bot_or_the_providers_named() -> None:
    every = standby_entries(lambda _notice: None)
    gpt = standby_entries(lambda _notice: None, OPENAI_MODELS)

    assert [entry.id for entry in every] == [*CLAUDE_IDS, *GPT_IDS]
    assert [entry.id for entry in gpt] == list(GPT_IDS)
    assert {(entry.metered, entry.hidden_when_unavailable) for entry in gpt} == {
        (True, True)
    }
    assert {entry.commentary for entry in gpt} == {"comment"}


def test_the_chatgpt_bots_are_seeded_and_counted_as_built_in_bots() -> None:
    seeded = {user.id for user in built_in_bots(datetime(2026, 12, 25, tzinfo=UTC))}

    assert set(GPT_IDS) <= seeded
    assert set(GPT_IDS) <= {UserId(name) for name in catalogue_bot_ids()}


def test_create_app_offers_chatgpt_when_the_environment_holds_a_key() -> None:
    environ = DEVELOPMENT | {"BG_OPENAI_API_KEY": "test-placeholder-not-a-key"}

    with TestClient(create_app(environ)) as client:
        body = client.get("/api/v1/bots").json()

    assert [bot["id"] for bot in body["bots"]][-2:] == list(GPT_IDS)
    assert not {bot["id"] for bot in body["bots"]} & set(CLAUDE_IDS)
    assert "test-placeholder" not in str(body)


def test_create_app_offers_both_providers_when_the_environment_holds_both_keys() -> (
    None
):
    environ = DEVELOPMENT | {
        "BG_ANTHROPIC_API_KEY": "test-placeholder-not-a-key",
        "BG_OPENAI_API_KEY": "test-placeholder-not-a-key-either",
        "BG_OPENAI_KILL_SWITCH": "false",
    }

    with TestClient(create_app(environ)) as client:
        body = client.get("/api/v1/bots").json()

    assert [bot["id"] for bot in body["bots"]][-5:] == [*CLAUDE_IDS, *GPT_IDS]


def test_create_app_with_chatgpt_switched_off_lists_only_claude() -> None:
    environ = DEVELOPMENT | {
        "BG_ANTHROPIC_API_KEY": "test-placeholder-not-a-key",
        "BG_OPENAI_API_KEY": "test-placeholder-not-a-key-either",
        "BG_OPENAI_KILL_SWITCH": "true",
    }

    with TestClient(create_app(environ)) as client:
        body = client.get("/api/v1/bots").json()

    assert [bot["id"] for bot in body["bots"]][-3:] == list(CLAUDE_IDS)
