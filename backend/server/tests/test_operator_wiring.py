"""The composition root's bot wiring: the Bot API in the application, the operator's
use cases beside it, and no way in over HTTP (spec BG-49, F011, S004, U008)."""

import asyncio
import dataclasses
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from server_api import SECURE_BASE_URL
from server_builders import NOW, run_async
from server_fakes import CountingIds, ManualClock

from backgammon_server.application import (
    BotNotFoundError,
    CleanUpLlmUsage,
    IssueBotToken,
    ListBots,
    ReadLlmStatus,
    RegisterBot,
    RevokeBotToken,
    RevokedBotTokenError,
    SetLlmSwitch,
    SetUpBotMatch,
    UserKind,
    VerifyBotToken,
)
from backgammon_server.infrastructure.memory import InMemoryDatabase
from backgammon_server.infrastructure.postgres import PostgresDatabase
from backgammon_server.infrastructure.settings import Settings
from backgammon_server.infrastructure.tokens import RandomTokenSource
from backgammon_server.main import (
    RANDOM_BOT_ID,
    Application,
    Operator,
    build_application,
    build_operator,
    close_operator,
    create_app,
    start_application,
)

OPERATOR_USE_CASES = (
    RegisterBot,
    IssueBotToken,
    ListBots,
    RevokeBotToken,
    SetUpBotMatch,
    SetLlmSwitch,
    ReadLlmStatus,
    CleanUpLlmUsage,
)

DEVELOPMENT = {"BG_ENV": "development", "BG_COOKIE_SECURE": "false"}

BOT_API_PATHS = {
    "/api/v1/bot/me",
    "/api/v1/bot/decisions",
    "/api/v1/bot/matches",
    "/api/v1/bot/matches/{match_id}",
    "/api/v1/bot/matches/{match_id}/detail",
    "/api/v1/bot/matches/{match_id}/commands",
    "/ws/bot",
}
"""Every route of the Bot API (BG-50): none registers a bot or issues a token."""

CATALOGUE_PATH = "/api/v1/bots"
"""The one route outside the Bot API with ``bot`` in its path: the read-only list of the
built-in bots (BG-63)."""


@run_async
async def test_the_applications_verifier_and_the_operator_share_one_store() -> None:
    clock, ids = ManualClock(NOW), CountingIds()
    application = build_application(clock=clock, ids=ids)
    await start_application(application)
    operator = build_operator(database=application.database, clock=clock, ids=ids)

    bot = await operator.register_bot.execute("Sparring Partner")
    issued = await operator.issue_bot_token.execute(bot.id, label="laptop")

    assert isinstance(application.verify_bot_token, VerifyBotToken)
    caller = await application.verify_bot_token.execute(issued.secret)
    principal = caller.principal
    assert (principal.user_id, principal.kind) == (bot.id, UserKind.BOT)
    assert caller.token_id == issued.token.id

    await operator.revoke_bot_token.execute(issued.token.prefix)
    with pytest.raises(RevokedBotTokenError):
        await application.verify_bot_token.execute(issued.secret)


@run_async
async def test_the_applications_tokens_are_the_ones_it_is_given() -> None:
    clock, ids = ManualClock(NOW), CountingIds()
    tokens = RandomTokenSource()
    application = build_application(clock=clock, ids=ids, tokens=tokens)
    operator = build_operator(
        database=application.database, clock=clock, ids=ids, tokens=tokens
    )
    bot = await operator.register_bot.execute("Sparring Partner")

    issued = await operator.issue_bot_token.execute(bot.id)

    caller = await application.verify_bot_token.execute(issued.secret)
    assert caller.principal.user_id == bot.id


@run_async
async def test_the_operator_cannot_issue_a_token_to_a_built_in_bot() -> None:
    operator = build_operator(database=InMemoryDatabase(), clock=ManualClock(NOW))
    await operator.register_bot.execute("Sparring Partner")

    with pytest.raises(BotNotFoundError, match="built-in"):
        await operator.issue_bot_token.execute(RANDOM_BOT_ID)

    entries = await operator.list_bots.execute()
    assert [(entry.bot.display_name, entry.built_in) for entry in entries] == [
        ("Sparring Partner", False)
    ]


@run_async
async def test_by_default_the_operator_uses_random_ids_and_the_system_clock() -> None:
    operator = build_operator(database=InMemoryDatabase())

    bot = await operator.register_bot.execute("Sparring Partner")
    issued = await operator.issue_bot_token.execute(bot.id)

    assert len(bot.id) == 36
    assert issued.secret.startswith("bgb_")
    assert abs(issued.token.created_at - bot.created_at) < timedelta(seconds=5)


@run_async
async def test_closing_the_operator_disposes_of_its_postgresql_database() -> None:
    disposed: list[bool] = []

    class Disposable(PostgresDatabase):
        async def dispose(self) -> None:
            disposed.append(True)
            await super().dispose()

    database = Disposable("postgresql://backgammon@localhost/games")
    operator = build_operator(database=database)

    await close_operator(operator)

    assert isinstance(operator, Operator)
    assert disposed == [True]


@run_async
async def test_closing_an_operator_over_memory_does_nothing() -> None:
    await close_operator(build_operator(database=InMemoryDatabase()))


def test_the_application_holds_no_operator_use_case() -> None:
    held = {field.name: field.type for field in dataclasses.fields(Application)}

    assert "verify_bot_token" in held
    for name, kind in held.items():
        assert kind not in OPERATOR_USE_CASES, name


def test_the_operator_holds_no_verifier_and_the_application_no_operator() -> None:
    operator_fields = {field.name for field in dataclasses.fields(Operator)}

    assert operator_fields == {
        "register_bot",
        "issue_bot_token",
        "list_bots",
        "revoke_bot_token",
        "set_up_bot_match",
        "clean_up_guests",
        "set_llm_switch",
        "read_llm_status",
        "clean_up_llm_usage",
        "database",
    }


def test_the_only_routes_about_bots_are_the_bot_api_s_and_none_issues_a_token() -> None:
    app = create_app(DEVELOPMENT)

    paths = set(app.openapi()["paths"]) | {
        app.url_path_for("bot_channel"),
        app.url_path_for("match_channel", match_id="{match_id}"),
    }
    methods = {
        (path, method)
        for path, operations in app.openapi()["paths"].items()
        for method in operations
        if path.startswith("/api/v1/bot")
    }

    assert {path for path in paths if "bot" in path.lower()} == {
        *BOT_API_PATHS,
        CATALOGUE_PATH,
    }
    assert not [path for path in paths if "token" in path.lower()]
    # The one creating request makes a match, never a bot or a token (spec BG-50).
    assert {(path, method) for path, method in methods if method != "get"} == {
        ("/api/v1/bot/matches", "post"),
        ("/api/v1/bot/matches/{match_id}/commands", "post"),
    }


def test_the_list_of_built_in_bots_is_read_only() -> None:
    app = create_app({}, application=build_application())
    with TestClient(app, base_url=SECURE_BASE_URL) as client:
        assert client.get(CATALOGUE_PATH).status_code == 200
        assert {
            client.request(method, CATALOGUE_PATH, json={}).status_code
            for method in ("POST", "PUT", "PATCH", "DELETE")
        } == {405}


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/api/v1/bots"),
        ("POST", "/api/v1/bots/user-1/tokens"),
        ("DELETE", "/api/v1/bots/user-1/tokens/bgb_abcdefgh"),
        ("POST", "/api/v1/bot-tokens"),
        ("POST", "/api/v1/me/bots"),
        ("PUT", "/api/v1/bots/user-1"),
    ],
)
def test_no_request_of_a_guest_can_register_a_bot_or_issue_a_token(
    method: str, path: str
) -> None:
    application = build_application()
    app = create_app({}, application=application)
    with TestClient(app, base_url=SECURE_BASE_URL) as client:
        assert client.post("/api/v1/guest-sessions").status_code == 201

        response = client.request(method, path, json={"display_name": "Mine"})

    assert response.status_code in {404, 405}
    operator = build_operator(database=application.database)
    entries = asyncio.run(operator.list_bots.execute())
    assert {entry.bot.id for entry in entries} == {bot.id for bot in application.bots}
    assert RANDOM_BOT_ID in {entry.bot.id for entry in entries}
    assert all(entry.tokens == () for entry in entries)


@run_async
async def test_the_operator_cleans_up_after_the_retention_the_settings_name() -> None:
    clock, ids = ManualClock(NOW), CountingIds()
    application = build_application(clock=clock, ids=ids)
    operator = build_operator(
        database=application.database,
        clock=clock,
        ids=ids,
        settings=Settings(guest_retention_days=10),
    )
    guest = await application.create_guest.execute()
    clock.advance(timedelta(days=30 + 9))

    kept = await operator.clean_up_guests.execute()
    clock.advance(timedelta(days=2))
    removed = await operator.clean_up_guests.execute()

    assert (kept.guests, removed.guests, removed.sessions) == (0, 1, 1)
    async with application.database.unit_of_work() as uow:
        assert await uow.users.get(guest.principal.user_id) is None


@run_async
async def test_by_default_the_operator_keeps_a_guest_thirty_days_past_its_session() -> (
    None
):
    clock, ids = ManualClock(NOW), CountingIds()
    application = build_application(clock=clock, ids=ids)
    operator = build_operator(database=application.database, clock=clock, ids=ids)
    await application.create_guest.execute()
    clock.advance(timedelta(days=60))

    assert (await operator.clean_up_guests.execute()).guests == 0
    clock.advance(timedelta(days=1))
    assert (await operator.clean_up_guests.execute()).guests == 1
