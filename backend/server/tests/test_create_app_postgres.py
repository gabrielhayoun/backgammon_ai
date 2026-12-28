"""The app uvicorn serves, over PostgreSQL: a restart, its health, a failed start.

Spec BG-36, I005 to I007: what ``make api`` does with ``BG_DATABASE_URL`` set. Each app
runs its lifespan inside ``TestClient``'s own event loop, as uvicorn's would: it seeds
the Random bot, sweeps, serves, then shuts down and disposes of the database.
"""

import hashlib
import logging
import socket
import time
from collections.abc import Callable
from datetime import timedelta
from typing import Any, Final

import psycopg
import pytest
from fastapi.testclient import TestClient
from server_api import PLAIN_BASE_URL, parse_set_cookie
from server_builders import NOW
from server_fakes import ManualClock
from server_postgres import POSTGRES

from backgammon_server.api.sessions import SESSION_COOKIE_NAME
from backgammon_server.infrastructure.postgres import PostgresDatabase, StorageError
from backgammon_server.infrastructure.settings import Settings
from backgammon_server.main import build_application, create_app

DEVELOPMENT: Final = {"BG_ENV": "development", "BG_COOKIE_SECURE": "false"}
TO_THREE: Final = {
    "opponent": "random",
    "format": {"type": "match", "length": 3},
    "difficulty": None,
}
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
    assert (
        "the server is ready: 14 built-in bots added, 11 of 11 available, "
        "0 matches resumed"
    ) in logged
    assert (
        "the server is ready: 0 built-in bots added, 11 of 11 available, "
        "1 matches resumed"
    ) in logged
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
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    health, request = warnings  # the check's own line, then the 503's request line
    assert health.name == "backgammon_server.main"
    assert health.getMessage().startswith(
        "the database does not answer the health check: the database failed: "
    )
    assert request.name == "backgammon_server.api.request_log"
    assert request.getMessage().startswith("GET /api/v1/health 503 in ")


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


def test_a_restarted_app_still_lists_the_guests_matches_and_replays_them(
    database_url: str,
) -> None:
    """Spec BG-44, I005: the history is the guest's, and it outlives the server."""
    with TestClient(create_app(over(database_url)), base_url=PLAIN_BASE_URL) as client:
        client.post("/api/v1/guest-sessions")
        started = client.post("/api/v1/matches", json=TO_THREE).json()
        cookie = client.cookies[SESSION_COOKIE_NAME]
        before = client.get("/api/v1/me/matches").json()

    with TestClient(create_app(over(database_url)), base_url=PLAIN_BASE_URL) as client:
        client.cookies.set(SESSION_COOKIE_NAME, cookie)
        history = client.get("/api/v1/me/matches").json()
        replay = eventually_get(
            client,
            f"/api/v1/matches/{started['match_id']}/replay",
            lambda body: body["version"] >= 3,
        )
        snapshot = client.get(f"/api/v1/matches/{started['match_id']}").json()

        stranger = TestClient(client.app, base_url=PLAIN_BASE_URL)
        stranger.post("/api/v1/guest-sessions")
        theirs = stranger.get("/api/v1/me/matches").json()
        refused = stranger.get(f"/api/v1/matches/{started['match_id']}/replay")

    (line,) = before["matches"]
    assert (line["match_id"], line["status"], line["result"]) == (
        started["match_id"],
        "in_progress",
        None,
    )
    assert line["opponent"] == started["seats"]["black"]
    assert history["matches"][0]["match_id"] == started["match_id"]
    assert replay["frames"][-1]["state"] == snapshot["state"]
    assert replay["frames"][-1]["seq"] == snapshot["seq"] == replay["version"]
    assert theirs == {"matches": [], "next_cursor": None}
    assert refused.status_code == 403


def test_the_sessions_table_holds_only_hashes_and_a_session_in_use_slides(
    database_url: str,
) -> None:
    """Spec BG-52, I002, I004: the hash is what is stored, and the extension lands."""
    clock = ManualClock(NOW)
    settings = Settings.from_environ(
        over(database_url)
        | {"BG_SESSION_LIFETIME_DAYS": "10", "BG_SESSION_RENEWAL_HOURS": "24"}
    )
    application = build_application(
        database=PostgresDatabase(database_url), clock=clock, settings=settings
    )

    def stored() -> list[tuple[str, object]]:
        with psycopg.connect(database_url) as connection:
            rows = connection.execute("SELECT token_hash, expires_at FROM sessions")
            return list(rows.fetchall())

    with TestClient(
        create_app(over(database_url), application=application),
        base_url=PLAIN_BASE_URL,
    ) as client:
        created = client.post("/api/v1/guest-sessions")
        secret = parse_set_cookie(created.headers["set-cookie"]).value
        first = stored()
        clock.advance(timedelta(days=2))
        slid = client.get("/api/v1/me")
        second = stored()

    assert [row[0] for row in first] == [hashlib.sha256(secret.encode()).hexdigest()]
    assert secret not in str(first) + str(second)
    assert first[0][1] == NOW + timedelta(days=10)
    assert parse_set_cookie(slid.headers["set-cookie"]).value == secret
    assert second[0][1] == NOW + timedelta(days=12)
