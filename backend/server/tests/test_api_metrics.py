"""``GET /metrics`` and what the delivery layer records (spec BG-74, U005, I001).

The endpoint's rules (off, open in development, behind a token), and what each kind of
request, socket and refusal adds to the metrics.
"""

import hmac
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from prometheus_client import CONTENT_TYPE_LATEST
from server_api import api_for, client_for, sign_in, store_session
from server_bot_api import BotApiRig, bearer, bot_hello, connect_bot, envelope, issued
from server_bot_api import answers as bot_answers
from server_builders import ALICE, RANDOM
from server_fakes import ScriptedDice
from server_harness import Harness
from server_metrics import GOOD_TOKEN, RecordingMetrics, scraped
from server_sessions import eventually
from server_sockets import (
    SocketRig,
    connect,
    hello,
    in_app,
    ready,
    roll,
)

from backgammon_engine import DieFace
from backgammon_protocol import BotDecision
from backgammon_server.api import connection
from backgammon_server.api.connection import CloseCode
from backgammon_server.api.paths import BOT_PREFIX
from backgammon_server.api.request_log import REQUEST_ID_HEADER
from backgammon_server.api.spa import mount_single_page_app
from backgammon_server.infrastructure.metrics import _CLOSE_CODES, PrometheusMetrics

WHITE_OPENS: tuple[DieFace, DieFace] = (3, 1)


def served(token: str | None = None) -> tuple[TestClient, PrometheusMetrics]:
    """Return a client of an app that serves its metrics, and the metrics behind it."""
    metrics = PrometheusMetrics(bots={"bot-random"}, models={"claude-haiku-5-5"})
    app = api_for(Harness(), metrics=metrics, exposition=metrics, metrics_token=token)
    return client_for(app, secure=False), metrics


# ---------------------------------------------------------------- the endpoint


def test_without_metrics_the_route_does_not_exist() -> None:
    client = client_for(api_for(Harness()), secure=False)

    response = client.get("/metrics")

    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"
    assert "backgammon" not in response.text


def test_with_the_metrics_off_the_single_page_app_does_not_answer_the_route(
    tmp_path: Path,
) -> None:
    (tmp_path / "index.html").write_text("<html>the app</html>")
    app = api_for(Harness())
    mount_single_page_app(app, tmp_path)
    client = client_for(app, secure=False)

    response = client.get("/metrics")

    assert response.status_code == 404
    assert "the app" not in response.text
    assert client.get("/matches/some-match").text == "<html>the app</html>"


def test_a_server_that_asks_for_no_token_serves_the_text_format_to_anyone() -> None:
    client, _ = served()
    client.get("/api/v1/health")

    response = client.get("/metrics")

    assert response.status_code == 200
    assert response.headers["content-type"] == CONTENT_TYPE_LATEST
    assert CONTENT_TYPE_LATEST.startswith("text/plain; version=")
    got = scraped(response.text)
    assert (
        got.value(
            "backgammon_http_requests_total",
            method="GET",
            route="/api/v1/health",
            status="200",
        )
        == 1
    )


def test_the_route_is_outside_the_api_prefix_and_the_openapi_document() -> None:
    client, _ = served()

    assert "/metrics" not in client.get("/api/v1/openapi.json").text
    assert client.get("/api/v1/metrics").status_code == 404


def test_a_server_with_a_token_serves_the_one_that_presents_it() -> None:
    client, _ = served(GOOD_TOKEN)

    response = client.get("/metrics", headers=bearer(GOOD_TOKEN))

    assert response.status_code == 200
    assert "backgammon_http_requests_total" in response.text
    assert GOOD_TOKEN not in response.text


@pytest.mark.parametrize(
    "headers",
    [
        pytest.param({}, id="no header"),
        pytest.param(bearer("not-the-token-at-all-x"), id="wrong token"),
        pytest.param(bearer(GOOD_TOKEN[:-1]), id="token one short"),
        pytest.param(bearer(GOOD_TOKEN + "x"), id="token one long"),
        pytest.param({"authorization": f"Basic {GOOD_TOKEN}"}, id="other scheme"),
        pytest.param({"authorization": GOOD_TOKEN}, id="no scheme"),
        pytest.param({"authorization": "Bearer"}, id="no token after the scheme"),
        pytest.param({"x-metrics-token": GOOD_TOKEN}, id="token in another header"),
    ],
)
def test_anyone_else_gets_the_same_401_with_a_bearer_challenge(
    headers: dict[str, str],
) -> None:
    client, _ = served(GOOD_TOKEN)

    response = client.get("/metrics", headers=headers)

    assert response.status_code == 401
    assert response.json()["code"] == "NOT_AUTHENTICATED"
    assert response.headers["www-authenticate"] == 'Bearer realm="metrics"'
    assert GOOD_TOKEN not in response.text
    assert "backgammon_" not in response.text


def test_a_cookie_and_a_query_string_never_stand_for_the_token() -> None:
    harness = Harness()
    metrics = PrometheusMetrics()
    app = api_for(
        harness, metrics=metrics, exposition=metrics, metrics_token=GOOD_TOKEN
    )
    client = client_for(app, secure=False)
    sign_in(harness, ALICE, client)
    assert client.get("/api/v1/me").status_code == 200, "the session is a good one"

    by_session = client.get("/metrics")
    by_query = client.get("/metrics", params={"token": GOOD_TOKEN})
    by_cookie_value = client.get("/metrics", headers={"cookie": f"token={GOOD_TOKEN}"})

    assert by_session.status_code == 401
    assert by_query.status_code == 401
    assert by_cookie_value.status_code == 401


def test_the_token_is_compared_in_constant_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    compared: list[tuple[bytes, bytes]] = []
    real = hmac.compare_digest

    def spy(left: bytes, right: bytes) -> bool:
        compared.append((left, right))
        return real(left, right)

    monkeypatch.setattr("backgammon_server.api.metrics.hmac.compare_digest", spy)
    client, _ = served(GOOD_TOKEN)

    client.get("/metrics", headers=bearer(GOOD_TOKEN))
    client.get("/metrics", headers=bearer("short"))

    assert len(compared) == 2
    assert all(len(left) == len(right) == 32 for left, right in compared)  # digests


def test_the_scrapes_own_request_is_in_the_metrics_it_serves() -> None:
    client, metrics = served(GOOD_TOKEN)

    client.get("/metrics", headers=bearer(GOOD_TOKEN))
    client.get("/metrics")
    text = client.get("/metrics", headers=bearer(GOOD_TOKEN)).text

    got = scraped(text)
    assert (
        got.value(
            "backgammon_http_requests_total",
            method="GET",
            route="/metrics",
            status="200",
        )
        == 1
    )
    assert (
        got.value(
            "backgammon_http_requests_total",
            method="GET",
            route="/metrics",
            status="401",
        )
        == 1
    )
    assert metrics.sample_names()


# ------------------------------------------------------------------- requests


def test_a_request_is_recorded_by_its_template_and_a_stranger_path_is_unmatched() -> (
    None
):
    metrics = RecordingMetrics()
    client = client_for(api_for(Harness(), metrics=metrics), secure=False)

    client.get("/api/v1/matches/some-match-id", headers={REQUEST_ID_HEADER: "x" * 400})
    client.get("/api/v1/nowhere/at/all")
    client.request("PROPFIND", "/api/v1/health")

    assert metrics.of("request") == [
        ("GET", "/api/v1/matches/{match_id}", 401),
        ("GET", "unmatched", 404),
        ("PROPFIND", "/api/v1/health", 405),
    ]


def test_an_unhandled_failure_is_recorded_as_a_500() -> None:
    metrics = RecordingMetrics()
    app = api_for(Harness(), metrics=metrics)

    @app.get("/boom")
    async def boom() -> None:
        msg = "the store is on fire"
        raise RuntimeError(msg)

    response = client_for(app, secure=False).get("/boom")

    assert response.status_code == 500
    assert metrics.of("request") == [("GET", "/boom", 500)]


# -------------------------------------------------------------------- sockets


def test_a_match_socket_is_open_while_it_is_and_closes_with_its_code() -> None:
    metrics = RecordingMetrics()
    rig = SocketRig(dice=ScriptedDice(WHITE_OPENS), metrics=metrics)
    with rig.client() as client:
        in_app(client, store_session, rig.harness, ALICE)
        match = in_app(client, rig.harness.hot_seat)
        with connect(client, match) as alice:
            alice.send(hello())
            alice.receive_many(3)
            assert metrics.of("socket_opened") == [("player",)]
            assert metrics.of("socket_closed") == []
        in_app(client, eventually, lambda: bool(metrics.of("socket_closed")))

    [(kind, code)] = metrics.of("socket_closed")
    assert kind == "player"
    assert code in {1000, 1001, 1005, 1006}


def test_every_close_code_the_server_sends_is_a_label_of_its_own() -> None:
    assert {code.value for code in CloseCode} <= _CLOSE_CODES
    assert connection.ABNORMAL_CLOSE in _CLOSE_CODES


def test_a_command_the_match_refuses_is_counted_by_its_error_code() -> None:
    metrics = RecordingMetrics()
    rig = SocketRig(dice=ScriptedDice(WHITE_OPENS), metrics=metrics)
    with rig.client() as client:
        in_app(client, store_session, rig.harness, ALICE)
        match = in_app(client, rig.harness.hot_seat)
        with connect(client, match) as alice:
            alice.send(hello())
            alice.receive_many(3)
            start = ready(turn_id=1)
            alice.send(start)
            alice.read_until(lambda m: getattr(m, "cmd_id", None) == start.cmd_id)
            late = roll(turn_id=1)
            alice.send(late)
            alice.read_until(lambda m: getattr(m, "cmd_id", None) == late.cmd_id)

    assert metrics.of("command_applied") == [("StartNextGame", False)]
    assert metrics.of("command_refused") == [("STALE_TURN",)]


def test_a_bot_socket_and_a_bot_rest_command_are_counted_like_a_players() -> None:
    metrics = RecordingMetrics()
    rig = BotApiRig(dice=ScriptedDice(WHITE_OPENS), metrics=metrics)
    with rig.client() as client:
        bot = issued(client, rig)
        match = client.post(
            f"{BOT_PREFIX}/matches",
            json={"opponent": RANDOM.id, "format": {"type": "match", "length": 3}},
            headers=bearer(bot.token),
        ).json()["match_id"]
        with connect_bot(client, bot.token) as peer:
            peer.send(bot_hello())
            decision = peer.read_until(lambda m: isinstance(m, BotDecision))[-1]
            assert isinstance(decision, BotDecision)
            late = roll(decision.turn_id - 1)
            peer.send(envelope(match, late))
            peer.read_until(bot_answers(late.cmd_id))
            assert metrics.of("socket_opened") == [("bot",)]
        in_app(client, eventually, lambda: bool(metrics.of("socket_closed")))
        over_rest = client.post(
            f"{BOT_PREFIX}/matches/{match}/commands",
            content=json.dumps(
                json.loads(roll(decision.turn_id - 1).model_dump_json())
            ),
            headers={**bearer(bot.token), "content-type": "application/json"},
        )

    assert over_rest.status_code == 409
    assert metrics.of("command_refused") == [("STALE_TURN",), ("STALE_TURN",)]
    assert [kind for kind, _ in metrics.of("socket_closed")] == ["bot"]


def test_a_server_that_stops_makes_a_bot_rest_command_a_refusal() -> None:
    metrics = RecordingMetrics()
    rig = BotApiRig(dice=ScriptedDice(WHITE_OPENS), metrics=metrics)
    with rig.client() as client:
        bot = issued(client, rig)
        match = client.post(
            f"{BOT_PREFIX}/matches",
            json={"opponent": RANDOM.id, "format": {"type": "match", "length": 3}},
            headers=bearer(bot.token),
        ).json()["match_id"]
        decision = client.get(
            f"{BOT_PREFIX}/decisions", params={"wait": 10}, headers=bearer(bot.token)
        ).json()["decisions"][0]
        in_app(client, rig.match_sessions.close)
        response = client.post(
            f"{BOT_PREFIX}/matches/{match}/commands",
            content=json.dumps(json.loads(roll(decision["turn_id"]).model_dump_json())),
            headers={**bearer(bot.token), "content-type": "application/json"},
        )

    assert response.status_code == 503
    assert metrics.of("command_refused") == [("INTERNAL_ERROR",)]
