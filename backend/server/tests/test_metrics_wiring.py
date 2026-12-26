"""The composition root's side of the metrics (spec BG-74, U001, U005, I001).

``create_app`` serves ``/metrics`` by the settings; ``build_application`` records into
the metrics it builds; and ``server_sampler`` reads the levels the events cannot give:
the database, the sessions, the pools and the day's spend.
"""

import asyncio
import socket
from datetime import datetime
from typing import Final, Literal, cast

import pytest
from fastapi.testclient import TestClient
from server_api import PLAIN_BASE_URL, SECURE_BASE_URL
from server_bot_api import bearer
from server_builders import NOW, run_async
from server_fakes import ManualClock
from server_metrics import GOOD_TOKEN, scraped
from server_sessions import SessionRig

from backgammon_ai.pool import PolicyPool
from backgammon_server.application import DailyBudget
from backgammon_server.application.metrics import NO_METRICS
from backgammon_server.infrastructure.memory import (
    InMemoryDatabase,
    InMemoryLlmUsageStore,
)
from backgammon_server.infrastructure.metrics import PrometheusMetrics
from backgammon_server.infrastructure.postgres import PostgresDatabase
from backgammon_server.infrastructure.settings import Settings, SettingsError
from backgammon_server.main import (
    Database,
    build_application,
    catalogue_bot_ids,
    create_app,
    server_sampler,
)

DEVELOPMENT: Final = {"BG_ENV": "development", "BG_COOKIE_SECURE": "false"}
PRODUCTION: Final = {
    "BG_METRICS_ENABLED": "true",
    "BG_METRICS_TOKEN": GOOD_TOKEN,
}


# ------------------------------------------------------------------ the settings


def test_a_development_server_serves_its_metrics_to_anyone_by_default() -> None:
    client = TestClient(create_app(DEVELOPMENT), base_url=PLAIN_BASE_URL)

    response = client.get("/metrics")

    assert response.status_code == 200
    assert "backgammon_database_up" in response.text


def test_a_development_server_with_a_token_asks_for_it() -> None:
    environ = {**DEVELOPMENT, "BG_METRICS_TOKEN": GOOD_TOKEN}
    client = TestClient(create_app(environ), base_url=PLAIN_BASE_URL)

    assert client.get("/metrics").status_code == 401
    assert client.get("/metrics", headers=bearer(GOOD_TOKEN)).status_code == 200


def test_a_production_server_serves_nothing_unless_asked() -> None:
    application = build_application(settings=Settings.from_environ({}))
    client = TestClient(
        create_app({}, application=application), base_url=SECURE_BASE_URL
    )

    assert application.metrics is NO_METRICS
    assert application.exposition is None
    assert client.get("/metrics").status_code == 404


def test_a_production_server_asked_for_metrics_serves_them_behind_its_token() -> None:
    application = build_application(settings=Settings.from_environ(PRODUCTION))
    client = TestClient(
        create_app(PRODUCTION, application=application), base_url=SECURE_BASE_URL
    )

    assert client.get("/metrics").status_code == 401
    assert client.get("/metrics", headers=bearer("x" * 30)).status_code == 401
    assert client.get("/metrics", headers=bearer(GOOD_TOKEN)).status_code == 200


def test_a_production_server_asked_for_metrics_without_a_token_does_not_start() -> None:
    with pytest.raises(SettingsError, match="BG_METRICS_TOKEN"):
        create_app({"BG_METRICS_ENABLED": "true"})


def test_metrics_turned_off_in_development_leave_no_route() -> None:
    environ = {**DEVELOPMENT, "BG_METRICS_ENABLED": "false"}
    application = build_application(settings=Settings.from_environ(environ))
    client = TestClient(
        create_app(environ, application=application), base_url=PLAIN_BASE_URL
    )

    assert application.exposition is None
    assert client.get("/metrics").status_code == 404


def test_an_application_built_with_metrics_but_an_environment_that_turns_them_off() -> (
    None
):
    on = build_application(settings=Settings.from_environ(DEVELOPMENT))
    environ = {**DEVELOPMENT, "BG_METRICS_ENABLED": "false"}
    client = TestClient(create_app(environ, application=on), base_url=PLAIN_BASE_URL)

    assert on.exposition is not None
    assert client.get("/metrics").status_code == 404


def test_an_application_takes_the_metrics_it_is_given() -> None:
    mine = PrometheusMetrics()

    application = build_application(metrics=mine)

    assert application.metrics is mine
    assert application.exposition is mine


def test_the_token_is_in_no_repr_of_the_application_or_its_settings() -> None:
    settings = Settings.from_environ(PRODUCTION)
    application = build_application(settings=settings)

    assert GOOD_TOKEN not in repr(settings)
    assert GOOD_TOKEN not in repr(application)


def test_the_catalogue_bots_are_the_ladder_and_the_claude_models_only() -> None:
    ids = catalogue_bot_ids()

    assert "bot-random" in ids
    assert {"bot-claude-haiku-5-5", "bot-claude-opus-5-5"} <= ids
    assert "bot-outside" not in ids
    assert all(isinstance(bot, str) for bot in ids)


# ------------------------------------------------------------------ the sampler


class FailingUsage(InMemoryLlmUsageStore):
    """A record of calls whose store cannot be read."""

    async def spent(
        self,
        *,
        since: datetime,  # noqa: ARG002 (the store is gone, whatever it is asked)
        until: datetime,  # noqa: ARG002
    ) -> float:
        msg = "the store is gone"
        raise RuntimeError(msg)


def a_budget(
    usage: InMemoryLlmUsageStore | None = None, limit: float = 50.0
) -> DailyBudget:
    return DailyBudget(
        usage=InMemoryLlmUsageStore() if usage is None else usage,
        clock=ManualClock(NOW),
        limit_usd=limit,
    )


@run_async
async def test_the_sampler_reads_the_sessions_the_pools_and_the_budget() -> None:
    rig = SessionRig()
    pools: dict[Literal["guests", "arena"], PolicyPool] = {
        "guests": PolicyPool(workers=2),
        "arena": PolicyPool(workers=1),
    }
    sample = await server_sampler(
        database=InMemoryDatabase(),
        sessions=rig.sessions,
        pools=pools,
        budget=a_budget(),
    )()
    for pool in pools.values():
        pool.close()

    assert sample.storage == "memory"
    assert sample.database_up is True
    assert (sample.sessions, sample.exhibitions) == (0, 0)
    assert [(p.kind, p.workers, p.busy, p.queued) for p in sample.pools] == [
        ("guests", 2, 0, 0),
        ("arena", 1, 0, 0),
    ]
    assert (sample.llm_budget_usd, sample.llm_spent_usd) == (50.0, 0.0)


@run_async
async def test_the_sampler_counts_the_live_sessions() -> None:
    rig = SessionRig()
    match_id = await rig.harness.hot_seat()
    await rig.session(match_id)

    sample = await server_sampler(
        database=InMemoryDatabase(), sessions=rig.sessions, pools={}, budget=a_budget()
    )()

    assert sample.sessions == 1
    assert sample.pools == ()
    await rig.sessions.close()


@run_async
async def test_a_spend_the_store_cannot_give_is_left_out() -> None:
    sample = await server_sampler(
        database=InMemoryDatabase(),
        sessions=SessionRig().sessions,
        pools={},
        budget=a_budget(FailingUsage()),
    )()

    assert sample.llm_spent_usd is None
    assert sample.llm_budget_usd == 50.0


@run_async
async def test_a_database_that_does_not_answer_is_down_whatever_its_storage() -> None:
    with socket.socket() as closed:  # a port of this machine that nobody listens on
        closed.bind(("127.0.0.1", 0))
        port = closed.getsockname()[1]
    database = PostgresDatabase(f"postgresql://backgammon:pw-hidden@127.0.0.1:{port}/g")

    try:
        sample = await server_sampler(
            database=database,
            sessions=SessionRig().sessions,
            pools={},
            budget=a_budget(),
        )()
    finally:
        await database.dispose()

    assert (sample.storage, sample.database_up) == ("postgresql", False)


class Hanging:
    """A database whose ping never comes back."""

    async def ping(self) -> None:
        await asyncio.sleep(30)


@run_async
async def test_a_database_that_answers_too_slowly_is_down(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("backgammon_server.main.DATABASE_TIMEOUT", 0.05)

    sample = await server_sampler(
        database=cast(Database, Hanging()),
        sessions=SessionRig().sessions,
        pools={},
        budget=a_budget(),
    )()

    assert sample.database_up is False


def test_the_scrape_of_an_application_shows_the_sampled_levels() -> None:
    application = build_application(settings=Settings.from_environ(DEVELOPMENT))
    exposition = application.exposition
    assert exposition is not None

    got = scraped(asyncio.run(exposition.render()))

    assert got.value("backgammon_database_up", storage="memory") == 1
    assert got.number("backgammon_pool_workers", kind="guests") >= 1
    assert got.value("backgammon_llm_budget_usd") == 100
    assert got.value("backgammon_llm_budget_used_ratio") == 0
