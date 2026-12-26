"""The observability profile's files, checked against the server (spec BG-74, I003).

Docker is not needed: the Compose file, Prometheus's configuration, the alert rules and
Grafana's provisioning are parsed, the profile's shape is checked (loopback ports that
clash with nothing, pinned images, the default stack untouched), and every metric that
the dashboard and the rules name is looked up in the registry of the server, so that
they cannot drift from the code (Q014).
"""

import json
import re
from pathlib import Path
from typing import Final

import pytest
import yaml  # type: ignore[import-untyped]

from backgammon_server.infrastructure.metrics import PrometheusMetrics
from backgammon_server.infrastructure.settings import Settings

ROOT: Final = Path(__file__).resolve().parents[3]
OBSERVABILITY: Final = ROOT / "observability"
PROMETHEUS: Final = OBSERVABILITY / "prometheus" / "prometheus.yml"
ALERTS: Final = OBSERVABILITY / "prometheus" / "alerts.yml"
DATASOURCE: Final = (
    OBSERVABILITY / "grafana" / "provisioning" / "datasources" / "prometheus.yml"
)
PROVIDER: Final = (
    OBSERVABILITY / "grafana" / "provisioning" / "dashboards" / "backgammon.yml"
)
DASHBOARD: Final = OBSERVABILITY / "grafana" / "dashboards" / "backgammon.json"
COMPOSE: Final = ROOT / "compose.yaml"

TAKEN_PORTS: Final = {3000, 3100, 8000, 8001, 55432}
"""The ports the project's other services use: the frontend, its browser suite, the API,
the docs and the database."""

ALERTS_EXPECTED: Final = {
    "BackendDown",
    "DatabaseDown",
    "BotFallbackRateHigh",
    "BotDecisionSlow",
    "PaidModelDecisionSlow",
    "ErrorRateRising",
    "LlmBudgetAbove80Percent",
}
SECTIONS_EXPECTED: Final = {
    "Requests",
    "Sockets and matches",
    "Bots",
    "The pool and the database",
    "The paid model",
    "The arena",
    "The process",
}
PROMQL_WORDS: Final = frozenset(
    {"and", "or", "unless", "bool", "inf", "nan", "group_left", "group_right"}
)
"""The words of PromQL that are neither a metric, nor a function, nor a label."""

SCRAPED_BY_PROMETHEUS: Final = frozenset({"up"})
"""A series Prometheus writes for every target it scrapes: not the server's."""

SUFFIXES: Final = ("_total", "_bucket", "_count", "_sum", "_created")


def read_yaml(path: Path) -> dict[str, object]:
    """Parse a YAML file whose top level is a mapping."""
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict), f"{path.name} is not a YAML mapping"
    return {str(key): value for key, value in loaded.items()}


def mapping(value: object) -> dict[str, object]:
    """Narrow a parsed value to a mapping."""
    assert isinstance(value, dict)
    return {str(key): item for key, item in value.items()}


def sequence(value: object) -> list[object]:
    """Narrow a parsed value to a list."""
    assert isinstance(value, list)
    return value


def promql_names(expression: str) -> set[str]:
    """Return the metric names a PromQL expression refers to.

    Strings, label matchers, ranges, the label lists of ``by`` and ``on``, ``offset``
    and Grafana's variables are taken out; so are the functions and aggregations (a name
    followed by a parenthesis) and PromQL's own words. What is left is a series name.
    """
    text = re.sub(r'"(?:[^"\\]|\\.)*"', '""', expression)
    text = re.sub(r"\{[^}]*\}", "", text)
    text = re.sub(r"\[[^\]]*\]", "", text)
    text = re.sub(
        r"\b(?:by|without|on|ignoring|group_left|group_right)\s*\([^)]*\)", "", text
    )
    text = re.sub(r"\boffset\s+\S+", "", text)
    text = re.sub(r"\$\w+", "", text)
    names = set(re.findall(r"[A-Za-z_:][A-Za-z0-9_:]*", text))
    functions = set(re.findall(r"([A-Za-z_:][A-Za-z0-9_:]*)\s*\(", text))
    return names - functions - PROMQL_WORDS


def alert_rules() -> list[dict[str, object]]:
    """Return every alert rule of the rules file."""
    groups = sequence(read_yaml(ALERTS)["groups"])
    return [
        mapping(rule) for group in groups for rule in sequence(mapping(group)["rules"])
    ]


def dashboard_panels() -> list[dict[str, object]]:
    """Return every panel of the dashboard, the rows' included."""
    panels = sequence(json.loads(DASHBOARD.read_text(encoding="utf-8"))["panels"])
    found: list[dict[str, object]] = []
    for panel in panels:
        parsed = mapping(panel)
        found.append(parsed)
        found.extend(mapping(inner) for inner in sequence(parsed.get("panels", [])))
    return found


def dashboard_expressions() -> list[str]:
    """Return the query of every target of the dashboard."""
    return [
        str(mapping(target)["expr"])
        for panel in dashboard_panels()
        for target in sequence(panel.get("targets", []))
    ]


def families(names: set[str]) -> set[str]:
    """Return the metric families of sample names: a suffix stripped."""
    return {
        next((n.removesuffix(s) for s in SUFFIXES if n.endswith(s)), n) for n in names
    }


# ------------------------------------------------------------- the extractor


def test_the_extractor_finds_series_and_ignores_the_rest_of_a_query() -> None:
    expression = (
        "histogram_quantile(0.95, sum by (le, bot_id)"
        ' (rate(a_bucket{x=~"b.*"}[$__rate_interval])))'
        " / on (bot_id) group_left sum without (z) (b_total offset 1h) > 0.2"
        " and up == 1"
    )

    assert promql_names(expression) == {"a_bucket", "b_total", "up"}


def test_the_extractor_sees_a_misspelled_series() -> None:
    names = promql_names("sum(rate(backgammon_http_requests[5m]))")

    assert names == {"backgammon_http_requests"}
    assert names - PrometheusMetrics().sample_names()


# ------------------------------------------------------------------ parsing


@pytest.mark.parametrize("path", [PROMETHEUS, ALERTS, DATASOURCE, PROVIDER, COMPOSE])
def test_every_yaml_file_parses(path: Path) -> None:
    assert read_yaml(path)


def test_the_dashboard_is_json_with_a_title_a_uid_and_panels() -> None:
    dashboard = json.loads(DASHBOARD.read_text(encoding="utf-8"))

    assert dashboard["title"] == "Backgammon AI"
    assert dashboard["uid"] == "backgammon-overview"
    assert dashboard["panels"]


# ------------------------------------------------------------------ the profile


def services() -> dict[str, dict[str, object]]:
    """Return the Compose file's services."""
    return {
        name: mapping(service)
        for name, service in mapping(read_yaml(COMPOSE)["services"]).items()
    }


def test_prometheus_and_grafana_are_in_the_observability_profile_alone() -> None:
    found = services()

    assert found["prometheus"]["profiles"] == ["observability"]
    assert found["grafana"]["profiles"] == ["observability"]


def test_the_default_stack_starts_what_it_started_before() -> None:
    found = services()

    unprofiled = {name for name, service in found.items() if "profiles" not in service}
    assert unprofiled == {"db", "migrate", "app"}


def test_the_default_stack_has_no_dependency_on_the_profile() -> None:
    for name in ("db", "migrate", "app"):
        depends = services()[name].get("depends_on", {})
        assert not {"prometheus", "grafana"} & set(
            mapping(depends) if isinstance(depends, dict) else sequence(depends)
        )


@pytest.mark.parametrize(
    ("service", "default"), [("prometheus", 9090), ("grafana", 3300)]
)
def test_a_profile_service_is_published_on_loopback_on_a_port_nothing_else_uses(
    service: str, default: int
) -> None:
    (published,) = sequence(services()[service]["ports"])

    found = re.fullmatch(r"127\.0\.0\.1:\$\{(\w+):-(\d+)\}:(\d+)", str(published))
    assert found is not None, f"{published} is not a loopback binding with a default"
    assert int(found.group(2)) == default
    assert default not in TAKEN_PORTS


@pytest.mark.parametrize("service", ["prometheus", "grafana"])
def test_a_profile_service_runs_a_pinned_image(service: str) -> None:
    image = str(services()[service]["image"])

    assert re.fullmatch(r"[a-z/]+:v?\d+\.\d+\.\d+", image), f"{image} is not pinned"
    assert image.split(":")[1] not in {"latest", "main"}


@pytest.mark.parametrize("service", ["prometheus", "grafana"])
def test_every_file_a_profile_service_mounts_is_in_the_repository(service: str) -> None:
    mounts = [
        str(volume)
        for volume in sequence(services()[service]["volumes"])
        if str(volume).startswith("./")
    ]

    assert mounts
    for mount in mounts:
        source = mount.split(":")[0]
        assert (ROOT / source).exists(), (
            f"{source} is mounted but not in the repository"
        )
        assert mount.endswith(":ro"), f"{source} is mounted writable"


def test_the_profile_services_declare_their_volumes() -> None:
    declared = set(mapping(read_yaml(COMPOSE)["volumes"]))

    assert {"prometheus-data", "grafana-data"} <= declared


def test_the_app_passes_the_metrics_settings_through() -> None:
    environment = mapping(services()["app"]["environment"])

    assert "BG_METRICS_ENABLED" in environment
    assert "BG_METRICS_TOKEN" in environment


def test_the_make_targets_start_and_stop_the_profile_and_the_default_ones_do_not() -> (
    None
):
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")

    assert "observability-up:" in makefile
    assert "observability-down:" in makefile
    recipes = dict(re.findall(r"^([a-z-]+):[^\n]*\n((?:\t[^\n]*\n)+)", makefile, re.M))
    assert "--profile observability" in recipes["observability-up"]
    assert "--profile observability" in recipes["observability-down"]
    for default in ("docker-up", "docker-down", "db-up", "db-down"):
        assert "observability" not in recipes[default]


# --------------------------------------------------------------- Prometheus


def test_prometheus_scrapes_the_apps_metrics_and_loads_the_rules_it_mounts() -> None:
    config = read_yaml(PROMETHEUS)
    (job,) = (mapping(job) for job in sequence(config["scrape_configs"]))
    (target,) = sequence(mapping(sequence(job["static_configs"])[0])["targets"])

    assert job["metrics_path"] == "/metrics"
    assert target == "app:8000"
    assert config["rule_files"] == ["/etc/prometheus/alerts.yml"]
    mounts = " ".join(str(v) for v in sequence(services()["prometheus"]["volumes"]))
    assert "./observability/prometheus/alerts.yml:/etc/prometheus/alerts.yml" in mounts
    assert (
        "./observability/prometheus/prometheus.yml:/etc/prometheus/prometheus.yml"
        in mounts
    )


def test_there_is_no_alert_manager() -> None:
    assert "alerting" not in read_yaml(PROMETHEUS)
    assert "alertmanager" not in str(services()).lower()


# -------------------------------------------------------------------- the rules


def test_the_rules_are_the_five_of_the_ticket_and_their_two_neighbours() -> None:
    assert {str(rule["alert"]) for rule in alert_rules()} == ALERTS_EXPECTED


def test_every_rule_has_an_expression_a_wait_a_severity_and_words() -> None:
    for rule in alert_rules():
        assert str(rule["expr"]).strip(), rule["alert"]
        assert str(rule["for"]).endswith("m"), rule["alert"]
        assert mapping(rule["labels"])["severity"] in {"warning", "critical"}
        annotations = mapping(rule["annotations"])
        assert annotations["summary"]
        assert annotations["description"]


def rule_named(name: str) -> str:
    """Return the expression of the rule ``name``."""
    return next(str(rule["expr"]) for rule in alert_rules() if rule["alert"] == name)


def test_the_deadlines_in_the_rules_are_the_settings_defaults() -> None:
    settings = Settings()

    assert re.search(
        rf"\)\s*>\s*{settings.bot_deadline:g}\s*$",
        rule_named("BotDecisionSlow").strip(),
    )
    assert re.search(
        rf"\)\s*>\s*{settings.llm_deadline:g}\s*$",
        rule_named("PaidModelDecisionSlow").strip(),
    )


def test_the_budget_rule_fires_above_80_percent() -> None:
    assert re.fullmatch(
        r"backgammon_llm_budget_used_ratio\s*>\s*0\.8",
        rule_named("LlmBudgetAbove80Percent").strip(),
    )


def test_the_two_decision_rules_split_the_paid_bots_from_the_built_in_ones() -> None:
    assert 'bot_id!~"bot-claude-.*"' in rule_named("BotDecisionSlow")
    assert 'bot_id=~"bot-claude-.*"' in rule_named("PaidModelDecisionSlow")


# ------------------------------------------------------------ the drift test


def known_series() -> set[str]:
    """Return every series a scrape of the server can hold, and Prometheus's own."""
    return set(PrometheusMetrics().sample_names()) | set(SCRAPED_BY_PROMETHEUS)


def test_every_metric_the_rules_name_is_in_the_registry() -> None:
    known = known_series()

    for rule in alert_rules():
        unknown = promql_names(str(rule["expr"])) - known
        assert not unknown, (
            f"{rule['alert']} names {sorted(unknown)}, which no code serves"
        )


def test_every_metric_the_dashboard_names_is_in_the_registry() -> None:
    known = known_series()
    expressions = dashboard_expressions()

    assert len(expressions) > 20
    for expression in expressions:
        unknown = promql_names(expression) - known
        assert not unknown, (
            f"{expression!r} names {sorted(unknown)}, which no code serves"
        )


def test_every_metric_of_the_server_is_shown_or_alerted_on() -> None:
    used = set()
    for expression in [
        *dashboard_expressions(),
        *(str(r["expr"]) for r in alert_rules()),
    ]:
        used |= promql_names(expression)
    served = {
        name
        for name in PrometheusMetrics().sample_names()
        if name.startswith("backgammon_")
    }

    assert families(served) <= families(used), sorted(families(served) - families(used))


# ------------------------------------------------------------ the dashboard


def test_the_dashboard_covers_what_the_ticket_asks() -> None:
    rows = {str(p["title"]) for p in dashboard_panels() if p["type"] == "row"}

    assert rows >= SECTIONS_EXPECTED


def test_the_panels_have_distinct_ids_and_query_the_provisioned_data_source() -> None:
    panels = dashboard_panels()
    ids = [panel["id"] for panel in panels]
    sources = mapping(sequence(read_yaml(DATASOURCE)["datasources"])[0])

    assert len(ids) == len(set(ids))
    for panel in panels:
        if panel["type"] == "row":
            continue
        assert mapping(panel["datasource"])["uid"] == sources["uid"]
        for target in sequence(panel["targets"]):
            assert mapping(mapping(target)["datasource"])["uid"] == sources["uid"]
            assert str(mapping(target)["expr"]).strip()


def test_the_panels_do_not_overlap_and_stay_in_the_grid() -> None:
    taken: set[tuple[int, int]] = set()
    for panel in dashboard_panels():
        place = mapping(panel["gridPos"])
        x, y, w, h = (int(str(place[key])) for key in ("x", "y", "w", "h"))
        assert x >= 0, panel["title"]
        assert x + w <= 24, panel["title"]
        for column in range(x, x + w):
            for line in range(y, y + h):
                assert (column, line) not in taken, f"{panel['title']} overlaps another"
                taken.add((column, line))


def test_grafana_provisions_its_source_and_dashboards_from_the_files_it_mounts() -> (
    None
):
    provider = mapping(sequence(read_yaml(PROVIDER)["providers"])[0])
    mounts = " ".join(str(v) for v in sequence(services()["grafana"]["volumes"]))

    assert mapping(provider["options"])["path"] == "/var/lib/grafana/dashboards"
    assert "./observability/grafana/dashboards:/var/lib/grafana/dashboards" in mounts
    assert "./observability/grafana/provisioning:/etc/grafana/provisioning" in mounts
    source = mapping(sequence(read_yaml(DATASOURCE)["datasources"])[0])
    assert source["url"] == "http://prometheus:9090"
    assert source["uid"] == "prometheus"
