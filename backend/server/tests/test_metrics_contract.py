"""The metrics, their labels and the operator's page keep in step (spec BG-74, I003).

ADR-018 (decision 9) says which fields may be a label and which never: the registry's
labels are checked against it, and the operator's page
(``.knowledge/00-getting-started/05-reading-the-metrics.md``) against the registry.
"""

import asyncio
import re
from pathlib import Path
from typing import Final

import pytest
from server_metrics import a_call, a_sample, scraped

from backgammon_server.application.metrics import Sample
from backgammon_server.infrastructure.metrics import PrometheusMetrics
from backgammon_server.main import catalogue_bot_ids

PAGE: Final = (
    Path(__file__).resolve().parents[3]
    / ".knowledge"
    / "00-getting-started"
    / "05-reading-the-metrics.md"
)
ADR: Final = (
    Path(__file__).resolve().parents[3]
    / ".knowledge"
    / "artifacts"
    / "architecture"
    / "ADR-018-observability.md"
)

ALLOWED_LABELS: Final = {
    "method",
    "route",
    "status",
    "error_code",
    "kind",
    "code",
    "action",
    "reason",
    "outcome",
    "provider",
    "model",
    "fallback",
    "paid",
    "storage",
    "bot_id",
}
"""ADR-018's list of the fields that may be labels."""

NEVER_LABELS: Final = {
    "request_id",
    "connection_id",
    "match_id",
    "command_id",
    "user_id",
    "white",
    "black",
    "turn_id",
    "origin",
    "path",
    "session",
    "token",
    "address",
}
"""ADR-018's list of the fields that are never labels, and the values clients choose."""


async def a_sampler() -> Sample:
    """Read the levels of a healthy server."""
    return a_sample()


def busy() -> PrometheusMetrics:
    """Return metrics that have recorded one of everything, and read their levels."""
    metrics = PrometheusMetrics(bots=catalogue_bot_ids(), models={"claude-haiku-5-5"})
    metrics.sample_with(a_sampler)
    metrics.request(method="GET", route="/api/v1/health", status=200, seconds=0.1)
    metrics.socket_opened("player")
    metrics.socket_closed("player", 1000)
    metrics.command_applied("RollDice", repeated=False)
    metrics.command_refused("STALE_TURN")
    metrics.bot_decided("bot-random", 0.1, fallback="deadline")
    metrics.llm_call(a_call())
    metrics.exhibition_started(paid=True)
    metrics.exhibition_finished()
    return metrics


def test_the_adr_says_what_this_test_assumes_of_labels() -> None:
    text = ADR.read_text(encoding="utf-8")

    for name in ALLOWED_LABELS | {"request_id", "match_id", "user_id"}:
        assert f"`{name}`" in text


def test_every_label_of_the_registry_is_one_adr_018_allows() -> None:
    got = scraped(asyncio.run(busy().render()))
    labels = {
        key
        for series in got.series
        if series.name.startswith("backgammon_")
        for key, _ in series.labels
    } - {"le"}

    assert labels <= ALLOWED_LABELS, sorted(labels - ALLOWED_LABELS)
    assert not labels & NEVER_LABELS
    assert labels >= {"method", "route", "status", "kind", "code", "bot_id", "model"}


@pytest.fixture(scope="module")
def page() -> str:
    """The operator's page."""
    return PAGE.read_text(encoding="utf-8")


def families() -> list[str]:
    """Return each metric of the project as the page names it: a counter ends in
    ``_total``, a histogram has no suffix."""
    names = PrometheusMetrics().sample_names()
    return sorted(
        name
        for name in names
        if name.startswith("backgammon_")
        and not name.endswith(("_created", "_bucket", "_sum", "_count"))
    ) + sorted(
        name.removesuffix("_bucket")
        for name in names
        if name.startswith("backgammon_") and name.endswith("_bucket")
    )


@pytest.mark.parametrize("name", families())
def test_the_page_documents_every_metric_of_the_registry(name: str, page: str) -> None:
    assert f"`{name}`" in page


def test_the_page_names_no_metric_the_registry_lacks(page: str) -> None:
    names = PrometheusMetrics().sample_names()
    known = names | {name.removesuffix("_bucket") for name in names}
    named = set(re.findall(r"`(backgammon_[a-z_]+)`", page))

    assert named
    assert not named - known, sorted(named - known)


def test_the_page_lists_the_settings_and_the_make_targets(page: str) -> None:
    for text in (
        "BG_METRICS_ENABLED",
        "BG_METRICS_TOKEN",
        "make observability-up",
        "make observability-down",
        "BG_PROMETHEUS_PORT",
        "BG_GRAFANA_PORT",
    ):
        assert text in page


def test_the_page_is_in_the_chapter_index() -> None:
    index = (PAGE.parent / "index.md").read_text(encoding="utf-8")

    assert "## 05-reading-the-metrics.md - Reading the Metrics" in index
