"""The Prometheus adapter of the metrics port (spec BG-74, U002).

Each test records through the port and reads what a scrape serves, parsed.
"""

import asyncio
import logging

import pytest
from prometheus_client import CONTENT_TYPE_LATEST
from server_metrics import ARENA, GUESTS, Scrape, a_call, a_sample, scraped

from backgammon_ai.llm.agent import Availability, FallbackReason
from backgammon_server.application.llm_usage import CALL_OUTCOMES, TokenCounts
from backgammon_server.application.metrics import FALLBACK_REASONS, Sample
from backgammon_server.infrastructure.metrics import PrometheusMetrics

BOTS = frozenset({"bot-random", "bot-td"})
MODELS = frozenset({"claude-haiku-5-5", "claude-opus-5-5"})


def adapter(sample: Sample | None = None) -> PrometheusMetrics:
    """Return an adapter that knows two bots and two models, and reads ``sample``."""

    async def sampler() -> Sample:
        assert sample is not None
        return sample

    return PrometheusMetrics(
        bots=BOTS, models=MODELS, sampler=None if sample is None else sampler
    )


def scrape(metrics: PrometheusMetrics) -> Scrape:
    """Scrape the adapter, and parse what it serves."""
    return scraped(asyncio.run(metrics.render()))


def test_a_request_is_counted_by_method_route_and_status_and_timed() -> None:
    metrics = adapter()

    metrics.request(method="GET", route="/api/v1/health", status=200, seconds=0.02)
    metrics.request(method="GET", route="/api/v1/health", status=200, seconds=0.3)
    metrics.request(method="POST", route="/api/v1/matches", status=409, seconds=1.5)
    got = scrape(metrics)

    assert (
        got.value(
            "backgammon_http_requests_total",
            method="GET",
            route="/api/v1/health",
            status="200",
        )
        == 2
    )
    assert (
        got.value(
            "backgammon_http_requests_total",
            method="POST",
            route="/api/v1/matches",
            status="409",
        )
        == 1
    )
    labels = {"method": "GET", "route": "/api/v1/health"}
    assert got.value("backgammon_http_request_duration_seconds_count", **labels) == 2
    assert got.value(
        "backgammon_http_request_duration_seconds_sum", **labels
    ) == pytest.approx(0.32)
    assert (
        got.value(
            "backgammon_http_request_duration_seconds_bucket", le="0.05", **labels
        )
        == 1
    )
    assert (
        got.value(
            "backgammon_http_request_duration_seconds_bucket", le="+Inf", **labels
        )
        == 2
    )


def test_a_method_nobody_defines_and_a_status_out_of_range_cannot_add_series() -> None:
    metrics = adapter()

    for method in ("PROPFIND", "get", "X" * 400, "\n"):
        metrics.request(method=method, route="unmatched", status=404, seconds=0.001)
    metrics.request(method="GET", route="unmatched", status=999, seconds=0.001)
    metrics.request(method="GET", route="unmatched", status=0, seconds=0.001)
    got = scrape(metrics)

    assert got.labels_of("backgammon_http_requests_total", "method") == {"other", "GET"}
    assert got.labels_of("backgammon_http_requests_total", "status") == {"404", "0"}


def test_the_route_of_the_single_page_app_is_not_an_empty_label() -> None:
    metrics = adapter()

    metrics.request(method="GET", route="", status=200, seconds=0.001)

    assert scrape(metrics).labels_of("backgammon_http_requests_total", "route") == {
        "static"
    }


def test_open_sockets_go_up_and_down_by_kind_and_each_close_is_counted_by_code() -> (
    None
):
    metrics = adapter()

    metrics.socket_opened("player")
    metrics.socket_opened("player")
    metrics.socket_opened("watcher")
    metrics.socket_opened("bot")
    metrics.socket_closed("player", 1000)
    metrics.socket_closed("bot", 4401)
    got = scrape(metrics)

    assert got.value("backgammon_sockets_open", kind="player") == 1
    assert got.value("backgammon_sockets_open", kind="watcher") == 1
    assert got.value("backgammon_sockets_open", kind="bot") == 0
    assert got.value("backgammon_socket_closes_total", kind="player", code="1000") == 1
    assert got.value("backgammon_socket_closes_total", kind="bot", code="4401") == 1


def test_a_close_code_a_client_chooses_is_counted_as_other() -> None:
    metrics = adapter()

    for code in (3000, 4999, 1234, -1, 70000):
        metrics.socket_closed("player", code)
    metrics.socket_closed("player", 1006)
    got = scrape(metrics)

    assert got.labels_of("backgammon_socket_closes_total", "code") == {"other", "1006"}
    assert got.value("backgammon_socket_closes_total", kind="player", code="other") == 5


def test_commands_are_counted_applied_repeated_and_refused_by_error_code() -> None:
    metrics = adapter()

    metrics.command_applied("RollDice", repeated=False)
    metrics.command_applied("RollDice", repeated=False)
    metrics.command_applied("RollDice", repeated=True)
    metrics.command_refused("STALE_TURN")
    metrics.command_refused("WRONG_PHASE")
    metrics.command_refused("STALE_TURN")
    got = scrape(metrics)

    assert (
        got.value("backgammon_commands_total", action="RollDice", outcome="applied")
        == 2
    )
    assert (
        got.value("backgammon_commands_total", action="RollDice", outcome="repeated")
        == 1
    )
    assert got.value("backgammon_commands_refused_total", error_code="STALE_TURN") == 2
    assert got.value("backgammon_commands_refused_total", error_code="WRONG_PHASE") == 1


def test_a_bots_decisions_are_timed_and_its_fallbacks_counted_by_reason() -> None:
    metrics = adapter()

    metrics.bot_decided("bot-td", 0.4, fallback=None)
    metrics.bot_decided("bot-td", 5.0, fallback="deadline")
    metrics.bot_decided("bot-random", 0.001, fallback=None)
    got = scrape(metrics)

    assert got.value("backgammon_bot_decision_seconds_count", bot_id="bot-td") == 2
    assert got.value(
        "backgammon_bot_decision_seconds_sum", bot_id="bot-td"
    ) == pytest.approx(5.4)
    assert got.value("backgammon_bot_decision_seconds_count", bot_id="bot-random") == 1
    assert (
        got.value("backgammon_bot_fallbacks_total", bot_id="bot-td", reason="deadline")
        == 1
    )
    assert (
        got.value("backgammon_bot_fallbacks_total", bot_id="bot-random", reason="x")
        is None
    )


def test_a_bot_the_catalogue_does_not_list_is_one_label_value_external() -> None:
    metrics = adapter()

    for index in range(50):
        metrics.bot_decided(f"bot-outside-{index}", 0.1, fallback=None)
    got = scrape(metrics)

    assert got.labels_of("backgammon_bot_decision_seconds_count", "bot_id") == {
        "external"
    }
    assert got.value("backgammon_bot_decision_seconds_count", bot_id="external") == 50


def test_a_fallback_reason_outside_the_known_words_is_counted_as_other() -> None:
    metrics = adapter()

    metrics.bot_decided("bot-td", 0.1, fallback="worker_lost")
    metrics.bot_decided("bot-td", 0.1, fallback="a reason " + "x" * 300)
    got = scrape(metrics)

    assert got.labels_of("backgammon_bot_fallbacks_total", "reason") == {
        "worker_lost",
        "other",
    }


def test_the_known_reasons_cover_what_the_agents_and_the_guards_report() -> None:
    reported = {reason.value for reason in FallbackReason}
    reported |= {a.value for a in Availability if a is not Availability.AVAILABLE}
    reported |= {outcome for outcome in CALL_OUTCOMES if outcome not in {"played"}}

    assert reported - {"deadline", "cancelled"} <= FALLBACK_REASONS
    assert {
        "deadline",
        "worker_lost",
        "policy_failed",
        "pool_closed",
    } <= FALLBACK_REASONS
    assert {"switched_off", "budget_spent", "not_configured"} <= FALLBACK_REASONS


def test_a_paid_call_is_counted_with_its_tokens_by_kind_and_its_cost() -> None:
    metrics = adapter()

    metrics.llm_call(a_call(cost=0.01))
    metrics.llm_call(a_call(cost=0.02, outcome="timeout", tokens=None))
    got = scrape(metrics)
    labels = {"provider": "anthropic", "model": "claude-haiku-5-5"}

    assert got.value("backgammon_llm_calls_total", outcome="played", **labels) == 1
    assert got.value("backgammon_llm_calls_total", outcome="timeout", **labels) == 1
    assert got.value("backgammon_llm_cost_usd_total", **labels) == pytest.approx(0.03)
    assert got.value("backgammon_llm_tokens_total", kind="input", **labels) == 100
    assert got.value("backgammon_llm_tokens_total", kind="output", **labels) == 20
    assert got.value("backgammon_llm_tokens_total", kind="cache_write", **labels) == 5
    assert got.value("backgammon_llm_tokens_total", kind="cache_read", **labels) == 300


def test_a_model_the_server_does_not_price_is_other_and_a_snapshot_is_its_model() -> (
    None
):
    metrics = adapter()

    metrics.llm_call(a_call(model="claude-opus-5-5-20261201"))
    metrics.llm_call(a_call(model="claude-opus-5-5-20261202"))
    metrics.llm_call(a_call(model="some-model-nobody-knows"))
    metrics.llm_call(a_call(model="x" * 500, tokens=TokenCounts()))
    got = scrape(metrics)

    assert got.labels_of("backgammon_llm_calls_total", "model") == {
        "claude-opus-5-5",
        "other",
    }
    assert (
        got.value(
            "backgammon_llm_calls_total",
            provider="anthropic",
            model="claude-opus-5-5",
            outcome="played",
        )
        == 2
    )


def test_exhibitions_are_counted_started_by_cost_class_and_finished() -> None:
    metrics = adapter()

    metrics.exhibition_started(paid=False)
    metrics.exhibition_started(paid=False)
    metrics.exhibition_started(paid=True)
    metrics.exhibition_finished()
    got = scrape(metrics)

    assert got.value("backgammon_arena_exhibitions_started_total", paid="false") == 2
    assert got.value("backgammon_arena_exhibitions_started_total", paid="true") == 1
    assert got.value("backgammon_arena_exhibitions_finished_total") == 1


def test_the_levels_are_read_at_the_scrape() -> None:
    got = scrape(adapter(a_sample()))

    assert got.value("backgammon_database_up", storage="postgresql") == 1
    assert got.value("backgammon_match_sessions_active") == 3
    assert got.value("backgammon_arena_exhibitions_running") == 1
    assert got.value("backgammon_pool_workers", kind="guests") == GUESTS.workers
    assert got.value("backgammon_pool_busy_workers", kind="guests") == GUESTS.busy
    assert got.value("backgammon_pool_queued_decisions", kind="guests") == GUESTS.queued
    assert got.value("backgammon_pool_workers", kind="arena") == ARENA.workers
    assert got.value("backgammon_llm_budget_usd") == 100
    assert got.value("backgammon_llm_spent_today_usd") == 25
    assert got.value("backgammon_llm_budget_used_ratio") == pytest.approx(0.25)


def test_a_database_that_does_not_answer_is_zero_and_memory_is_its_own_storage() -> (
    None
):
    down = scrape(adapter(a_sample(database_up=False)))
    memory = scrape(adapter(a_sample(storage="memory")))

    assert down.value("backgammon_database_up", storage="postgresql") == 0
    assert memory.value("backgammon_database_up", storage="memory") == 1


def test_a_spend_that_could_not_be_read_leaves_its_gauges_out_of_the_scrape() -> None:
    got = scrape(adapter(a_sample(llm_spent_usd=None)))

    assert got.value("backgammon_llm_budget_usd") == 100
    assert got.value("backgammon_llm_spent_today_usd") is None
    assert got.value("backgammon_llm_budget_used_ratio") is None


def test_a_budget_of_zero_has_a_ratio_of_zero_not_a_division() -> None:
    got = scrape(adapter(a_sample(llm_budget_usd=0.0, llm_spent_usd=0.0)))

    assert got.value("backgammon_llm_budget_used_ratio") == 0


def test_a_spend_past_the_cap_is_a_ratio_above_one() -> None:
    got = scrape(adapter(a_sample(llm_budget_usd=10.0, llm_spent_usd=12.5)))

    assert got.value("backgammon_llm_budget_used_ratio") == pytest.approx(1.25)


def test_without_a_sampler_the_events_are_served_and_no_level() -> None:
    metrics = adapter()
    metrics.exhibition_finished()
    got = scrape(metrics)

    assert got.value("backgammon_arena_exhibitions_finished_total") == 1
    assert got.value("backgammon_database_up", storage="postgresql") is None
    assert got.value("backgammon_match_sessions_active") is None


def test_a_sampler_that_fails_is_logged_and_the_rest_is_still_served(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def failing() -> Sample:
        msg = "the pool is gone"
        raise RuntimeError(msg)

    metrics = PrometheusMetrics(bots=BOTS, models=MODELS, sampler=failing)
    metrics.command_refused("STALE_TURN")

    with caplog.at_level(logging.WARNING):
        got = scrape(metrics)

    assert got.value("backgammon_commands_refused_total", error_code="STALE_TURN") == 1
    assert got.value("backgammon_match_sessions_active") is None
    [record] = [r for r in caplog.records if r.name.endswith("infrastructure.metrics")]
    assert record.levelno == logging.WARNING
    assert record.__dict__["event"] == "metrics.sample_failed"


def test_the_sampler_can_be_set_after_the_adapter_is_built() -> None:
    metrics = adapter()

    async def sampler() -> Sample:
        return a_sample(sessions=7)

    metrics.sample_with(sampler)

    assert scrape(metrics).value("backgammon_match_sessions_active") == 7


def test_the_process_the_platform_and_the_collector_of_garbage_are_served() -> None:
    names = scrape(adapter()).names()

    assert "python_info" in names
    assert "python_gc_collections_total" in names


def test_the_content_type_is_the_text_format_prometheus_reads() -> None:
    assert adapter().content_type == CONTENT_TYPE_LATEST
    assert adapter().content_type.startswith("text/plain")


def test_two_adapters_share_nothing() -> None:
    first, second = adapter(), adapter()

    first.exhibition_finished()

    assert scrape(first).value("backgammon_arena_exhibitions_finished_total") == 1
    assert scrape(second).value("backgammon_arena_exhibitions_finished_total") == 0


def test_the_names_of_every_sample_are_known_without_a_scrape() -> None:
    metrics = adapter(a_sample())
    names = metrics.sample_names()

    assert "backgammon_http_requests_total" in names
    assert {
        "backgammon_http_request_duration_seconds_bucket",
        "backgammon_http_request_duration_seconds_sum",
        "backgammon_http_request_duration_seconds_count",
    } <= names
    assert "backgammon_database_up" in names
    assert "backgammon_llm_budget_used_ratio" in names
    assert "process_resident_memory_bytes" in names
    assert "backgammon_http_requests" not in names


def test_every_sample_a_busy_server_serves_has_a_known_name() -> None:
    metrics = adapter(a_sample())
    metrics.request(method="GET", route="/x", status=200, seconds=0.1)
    metrics.socket_opened("player")
    metrics.socket_closed("player", 1000)
    metrics.command_applied("RollDice", repeated=False)
    metrics.command_refused("STALE_TURN")
    metrics.bot_decided("bot-td", 0.1, fallback="deadline")
    metrics.llm_call(a_call())
    metrics.exhibition_started(paid=True)
    metrics.exhibition_finished()

    served = {name for name in scrape(metrics).names() if not name.endswith("_created")}

    assert served <= metrics.sample_names()
    assert len({name for name in served if name.startswith("backgammon_")}) >= 25
