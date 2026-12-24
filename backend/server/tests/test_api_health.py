"""The health check of the database: 200 while it answers, 503 when it does not.

Spec BG-36, U005. The probe stands in for the composition root's, which pings
PostgreSQL; without a probe, as over the in-memory store, the server is healthy.
"""

import asyncio

from fastapi import FastAPI
from fastapi.testclient import TestClient
from server_api import api_for, client_for
from server_builders import RANDOM
from server_harness import Harness

from backgammon_server.api.app import create_api
from backgammon_server.api.errors import add_error_handlers
from backgammon_server.api.health import DATABASE_TIMEOUT, health_router
from backgammon_server.api.sessions import SessionCookie

HEALTHY = {"status": "ok"}
DATABASE_DOWN = {
    "code": "INTERNAL_ERROR",
    "message": "the server is up, but its database does not answer",
}


class Probe:
    """A database probe that answers what it is told to, and counts the questions."""

    def __init__(self, *, answers: bool) -> None:
        self.answers = answers
        self.asked = 0

    async def __call__(self) -> bool:
        self.asked += 1
        return self.answers


def client_with(probe: Probe) -> TestClient:
    """Return a client of the API over the harness, whose health asks ``probe``."""
    api = create_api(
        Harness(),
        session_cookie=SessionCookie(secure=True),
        random_bot_id=RANDOM.id,
        database_probe=probe,
    )
    return client_for(api)


def test_a_server_without_a_database_is_healthy() -> None:
    response = client_for(api_for(Harness())).get("/api/v1/health")

    assert (response.status_code, response.json()) == (200, HEALTHY)


def test_the_health_check_asks_the_database_each_time() -> None:
    probe = Probe(answers=True)
    client = client_with(probe)

    first = client.get("/api/v1/health")
    second = client.get("/api/v1/health")

    assert (first.status_code, first.json()) == (200, HEALTHY)
    assert (second.status_code, second.json()) == (200, HEALTHY)
    assert probe.asked == 2


def test_a_database_that_does_not_answer_makes_the_server_unavailable() -> None:
    probe = Probe(answers=False)

    response = client_with(probe).get("/api/v1/health")

    assert (response.status_code, response.json()) == (503, DATABASE_DOWN)
    assert response.headers["content-type"] == "application/json"


def test_a_database_too_slow_to_answer_counts_as_down() -> None:
    async def never() -> bool:
        await asyncio.Event().wait()
        return True

    app = FastAPI()
    add_error_handlers(app)
    app.include_router(health_router(never, timeout=0.01))

    response = TestClient(app).get("/api/v1/health")

    assert (response.status_code, response.json()) == (503, DATABASE_DOWN)


def test_the_database_has_a_few_seconds_to_answer() -> None:
    assert DATABASE_TIMEOUT == 3.0
