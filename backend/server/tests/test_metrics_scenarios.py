"""The metrics, end to end, over the real app (spec BG-74, I001, I002).

The app is the composition root's own, over an in-memory database and a fake Claude
client. One scenario plays a match over a socket, runs an exhibition between two Claude
bots, and reads ``/metrics`` with the token: every family is there, and the facts of
the play are in it. The other creates a hundred matches and shows that the number of
series does not grow with them (ADR-018, decision 9).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Final

import pytest
from ai_test_claude import LastPlayClaude
from fastapi.testclient import TestClient
from server_arena_app import an_exhibition, until_finished
from server_bot_api import bearer
from server_metrics import GOOD_TOKEN, Scrape, scraped
from server_sockets import BROWSER, Peer, answers, hello, is_decision, ready, roll

from backgammon_ai.llm.pricing import PRICES
from backgammon_server.api.paths import match_channel_path
from backgammon_server.api.sessions import SESSION_COOKIE_NAME
from backgammon_server.infrastructure.dice import SeededDiceSource
from backgammon_server.infrastructure.memory import InMemoryDatabase
from backgammon_server.infrastructure.ratings import Ratings
from backgammon_server.infrastructure.settings import Settings
from backgammon_server.main import build_application, create_app

ENVIRON: Final = {
    "BG_ENV": "development",
    "BG_COOKIE_SECURE": "false",
    "BG_ARENA_PACE": "0",
    "BG_METRICS_TOKEN": GOOD_TOKEN,
}
HOT_SEAT: Final = {
    "opponent": "hot_seat",
    "format": {"type": "match", "length": 3},
    "difficulty": None,
}


def served_app(environ: dict[str, str] | None = None) -> TestClient:
    """Return a client of the real app, over a fake Claude, not yet started."""
    variables = ENVIRON if environ is None else environ
    return TestClient(
        create_app(
            variables,
            application=build_application(
                database=InMemoryDatabase(),
                ratings=Ratings(),
                dice=SeededDiceSource(3),
                settings=Settings.from_environ(variables),
                claude_client=LastPlayClaude(),
            ),
        )
    )


def a_guest_with_a_match(client: TestClient) -> str:
    """Make the client a new guest, start a hot-seat match of the guest's, return it."""
    client.cookies.clear()
    assert client.post("/api/v1/guest-sessions").status_code in {200, 201}
    response = client.post("/api/v1/matches", json=HOT_SEAT)
    assert response.status_code == 201, response.text
    return str(response.json()["match_id"])


@contextmanager
def socket(client: TestClient, match_id: str) -> Iterator[Peer]:
    """Open the match's socket as the client's current guest would, from a page."""
    headers = {
        "cookie": f"{SESSION_COOKIE_NAME}={client.cookies.get(SESSION_COOKIE_NAME)}",
        "origin": BROWSER,
    }
    with client.websocket_connect(
        match_channel_path(match_id), headers=headers
    ) as opened:
        yield Peer(opened)


def play_a_command_and_a_late_one(client: TestClient, match_id: str) -> None:
    """Start the match's game over its socket, then send a command that is late."""
    with socket(client, match_id) as peer:
        peer.send(hello())
        peer.read_until(is_decision)
        start = ready(turn_id=1)
        peer.send(start)
        peer.read_until(answers(start.cmd_id))
        late = roll(turn_id=1)
        peer.send(late)
        peer.read_until(answers(late.cmd_id))


def scrape(client: TestClient) -> Scrape:
    """Read the metrics with the token."""
    response = client.get("/metrics", headers=bearer(GOOD_TOKEN))
    assert response.status_code == 200, response.text
    return scraped(response.text)


def test_a_match_a_claude_exhibition_and_the_levels_are_in_the_metrics() -> None:
    with served_app() as client:
        match = a_guest_with_a_match(client)
        play_a_command_and_a_late_one(client, match)
        started = client.post(
            "/api/v1/arena/matches",
            json=an_exhibition("bot-claude-haiku-5-5", "bot-claude-sonnet-5-5"),
        )
        assert started.status_code == 201, started.text
        until_finished(client, started.json()["match_id"])
        got = scrape(client)

    # What happened to the match.
    assert got.value(
        "backgammon_commands_total", action="StartNextGame", outcome="applied"
    )
    assert got.value("backgammon_commands_refused_total", error_code="STALE_TURN") == 1
    assert got.labels_of("backgammon_socket_closes_total", "kind") == {"player"}
    assert got.labels_of("backgammon_socket_closes_total", "code") <= {
        "1000",
        "1001",
        "1005",
        "1006",
    }
    assert got.value("backgammon_sockets_open", kind="player") == 0
    assert (
        got.value(
            "backgammon_http_requests_total",
            method="POST",
            route="/api/v1/matches",
            status="201",
        )
        == 1
    )
    # What happened to the exhibition, and to the paid calls it made.
    assert got.value("backgammon_arena_exhibitions_started_total", paid="true") == 1
    assert got.value("backgammon_arena_exhibitions_finished_total") == 1
    assert got.value("backgammon_arena_exhibitions_running") == 0
    assert got.labels_of("backgammon_bot_decision_seconds_count", "bot_id") == {
        "bot-claude-haiku-5-5",
        "bot-claude-sonnet-5-5",
    }
    calls = got.labels_of("backgammon_llm_calls_total", "model")
    assert calls, "the fake client was called"
    assert calls <= set(PRICES), "a model is a model the server prices, or other"
    assert got.labels_of("backgammon_llm_tokens_total", "kind") == {
        "input",
        "output",
        "cache_read",
        "cache_write",
    }
    assert got.labels_of("backgammon_llm_cost_usd_total", "provider") == {"anthropic"}
    # The levels, read at the scrape.
    assert got.value("backgammon_database_up", storage="memory") == 1
    assert got.number("backgammon_match_sessions_active") >= 1
    assert got.number("backgammon_pool_workers", kind="guests") >= 1
    assert got.value("backgammon_pool_busy_workers", kind="arena") == 0
    assert got.value("backgammon_pool_queued_decisions", kind="arena") == 0
    assert got.value("backgammon_llm_budget_usd") == 100
    assert 0 < (got.value("backgammon_llm_spent_today_usd") or 0) < 100
    assert 0 < (got.value("backgammon_llm_budget_used_ratio") or 0) < 1
    # The process.
    assert "python_info" in got.names()


def test_every_family_of_the_registry_is_served_with_its_help_and_type() -> None:
    with served_app() as client:
        text = client.get("/metrics", headers=bearer(GOOD_TOKEN)).text

    families = {
        line.split()[2] for line in text.splitlines() if line.startswith("# TYPE ")
    }
    assert {
        "backgammon_http_requests_total",
        "backgammon_http_request_duration_seconds",
        "backgammon_sockets_open",
        "backgammon_socket_closes_total",
        "backgammon_commands_total",
        "backgammon_commands_refused_total",
        "backgammon_bot_decision_seconds",
        "backgammon_bot_fallbacks_total",
        "backgammon_pool_workers",
        "backgammon_pool_busy_workers",
        "backgammon_pool_queued_decisions",
        "backgammon_database_up",
        "backgammon_match_sessions_active",
        "backgammon_arena_exhibitions_running",
        "backgammon_arena_exhibitions_started_total",
        "backgammon_arena_exhibitions_finished_total",
        "backgammon_llm_calls_total",
        "backgammon_llm_tokens_total",
        "backgammon_llm_cost_usd_total",
        "backgammon_llm_budget_usd",
        "backgammon_llm_spent_today_usd",
        "backgammon_llm_budget_used_ratio",
        "python_info",
    } <= families


def test_a_hundred_matches_do_not_grow_the_series() -> None:
    matches: list[str] = []
    secrets: list[str] = []

    def another(client: TestClient, number: int) -> None:
        """Start a match for a new guest; every fifth is played a little."""
        matches.append(a_guest_with_a_match(client))
        secrets.append(str(client.cookies.get(SESSION_COOKIE_NAME)))
        if number % 5 == 0:
            play_a_command_and_a_late_one(client, matches[-1])

    with served_app() as client:
        scrape(client)  # the scrape's own request has its series from the second on
        for number in range(20):
            another(client, number)
        after_twenty = scrape(client)
        for number in range(20, 100):
            another(client, number)
        after_a_hundred = scrape(client)

    assert len(set(matches)) == len(set(secrets)) == 100
    assert after_twenty.count() > 30
    assert after_a_hundred.count() == after_twenty.count()
    assert after_a_hundred.count("backgammon_") == after_twenty.count("backgammon_")
    assert {
        (s.name, tuple(key for key, _ in s.labels)) for s in after_a_hundred.series
    } == {(s.name, tuple(key for key, _ in s.labels)) for s in after_twenty.series}
    for hidden in (*matches, *secrets):
        assert hidden not in after_a_hundred.text
    assert (
        after_a_hundred.value(
            "backgammon_http_requests_total",
            method="POST",
            route="/api/v1/matches",
            status="201",
        )
        == 100
    )


def test_hostile_requests_add_no_series_either() -> None:
    def hostile(client: TestClient, numbers: range) -> None:
        for index in numbers:
            client.get(f"/api/v1/nowhere/{index}/secret-looking-path?token=abc{index}")
            client.request(f"BREW{index}", "/api/v1/health")

    with served_app() as client:
        scrape(client)  # the scrape's own request has its series from the second on
        hostile(client, range(20))
        after_twenty = scrape(client)
        hostile(client, range(20, 200))
        after_two_hundred = scrape(client)

    assert after_two_hundred.count() == after_twenty.count()
    assert after_two_hundred.labels_of("backgammon_http_requests_total", "method") >= {
        "other"
    }
    assert "secret-looking-path" not in after_two_hundred.text
    assert "abc199" not in after_two_hundred.text


@pytest.mark.parametrize("path", ["/metrics", "/api/v1/health"])
def test_the_scrape_and_the_probe_write_no_line_at_info(
    path: str, caplog: pytest.LogCaptureFixture
) -> None:
    with served_app() as client:
        caplog.clear()
        with caplog.at_level("INFO"):
            client.get(path, headers=bearer(GOOD_TOKEN))

    assert [
        r for r in caplog.records if r.__dict__.get("event") == "http.request"
    ] == []
