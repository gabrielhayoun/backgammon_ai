"""The app uvicorn serves, over PostgreSQL: a restart, its health, a failed start.

Spec BG-36, I005 to I007: what ``make api`` does with ``BG_DATABASE_URL`` set. Each app
runs its lifespan inside ``TestClient``'s own event loop, as uvicorn's would: it seeds
the Random bot, sweeps, serves, then shuts down and disposes of the database.
"""

import logging
import socket
import time
from collections.abc import Callable
from typing import Any, Final

import pytest
from fastapi.testclient import TestClient
from server_api import PLAIN_BASE_URL
from server_postgres import POSTGRES

from backgammon_server.api.sessions import SESSION_COOKIE_NAME
from backgammon_server.infrastructure.postgres import StorageError
from backgammon_server.main import create_app

DEVELOPMENT: Final = {"BG_ENV": "development", "BG_COOKIE_SECURE": "false"}
TO_THREE: Final = {"opponent": "random", "format": {"type": "match", "length": 3}}
HIDDEN: Final = "s3cret-pw"
"""A password that no message may show."""

WAIT: Final = 30.0
"""Seconds a test waits for the server to do what it must: far more than it takes."""


def over(url: str) -> dict[str, str]:
    """Return the development settings, over the database at ``url``."""
    return DEVELOPMENT | {"BG_DATABASE_URL": url}


def eventually_get(
    client: TestClient, path: str, condition: Callable[[Any], bool]
) -> Any:
    """GET ``path`` until its JSON body meets ``condition``, and return that body."""
    deadline = time.monotonic() + WAIT
    while True:
        body = client.get(path).json()
        if condition(body):
            return body
        assert time.monotonic() < deadline, f"{path} never met the condition: {body}"
        time.sleep(0.01)


def released_port() -> int:
    """Return a port of this machine that nothing listens on: just released."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
    return port


def test_a_restarted_app_knows_its_guest_and_its_bot_starts_their_match(
    database_url: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    with TestClient(create_app(over(database_url)), base_url=PLAIN_BASE_URL) as client:
        me = client.post("/api/v1/guest-sessions").json()
        started = client.post("/api/v1/matches", json=TO_THREE)
        health = client.get("/api/v1/health")
        cookie = client.cookies[SESSION_COOKIE_NAME]
    assert started.status_code == 201
    assert started.json()["seq"] == 1  # nobody connected: the bot never started

    with TestClient(create_app(over(database_url)), base_url=PLAIN_BASE_URL) as client:
        client.cookies.set(SESSION_COOKIE_NAME, cookie)
        again = client.get("/api/v1/me")
        resumed = eventually_get(
            client, started.headers["location"], lambda body: body["seq"] >= 3
        )

    assert (health.status_code, health.json()) == (200, {"status": "ok"})
    assert again.json() == me
    assert resumed["match_id"] == started.json()["match_id"]
    assert resumed["seats"] == started.json()["seats"]
    assert resumed["state"]["game"] is not None  # the sweep let the bot start the game
    logged = [record.getMessage() for record in caplog.records]
    assert (
        logged.count("the server keeps its data in PostgreSQL (BG_DATABASE_URL)") == 2
    )
    assert "the server is ready: 1 built-in bots added, 0 matches resumed" in logged
    assert "the server is ready: 0 built-in bots added, 1 matches resumed" in logged
    assert not [message for message in logged if ":backgammon@" in message]


def test_the_health_check_answers_503_once_the_database_is_gone(
    database_url: str, caplog: pytest.LogCaptureFixture
) -> None:
    with TestClient(create_app(over(database_url)), base_url=PLAIN_BASE_URL) as client:
        up = client.get("/api/v1/health")
        POSTGRES.drop(database_url)
        down = client.get("/api/v1/health")

    assert (up.status_code, up.json()) == (200, {"status": "ok"})
    assert down.status_code == 503
    assert down.json() == {
        "code": "INTERNAL_ERROR",
        "message": "the server is up, but its database does not answer",
    }
    (warning,) = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert warning.getMessage().startswith(
        "the database does not answer the health check: the database failed: "
    )


def test_an_app_whose_database_does_not_answer_does_not_start() -> None:
    url = f"postgresql://backgammon:{HIDDEN}@127.0.0.1:{released_port()}/games"
    app = create_app(over(url))

    with (
        pytest.raises(StorageError) as raised,
        TestClient(app, base_url=PLAIN_BASE_URL),
    ):
        pass  # the startup fails before the app serves anything

    assert str(raised.value).startswith("the database failed: OperationalError:")
    assert HIDDEN not in str(raised.value)
