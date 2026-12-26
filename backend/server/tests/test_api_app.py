"""The REST API's app: the health check, its documents, refusals and failures.

Spec BG-23: I001, and the routing refusals and failures of I006.
"""

import asyncio
import dataclasses
import logging

import pytest
from fastapi.testclient import TestClient
from server_api import api_for, client_for, sign_in
from server_builders import ALICE
from server_harness import Harness

from backgammon_server.api.errors import INTERNAL_ERROR_MESSAGE
from backgammon_server.application import (
    GetMatchSnapshot,
    MatchId,
    MatchSnapshot,
    Principal,
    Seats,
    UserId,
    UserNotFoundError,
)

FAILURE = {"code": "INTERNAL_ERROR", "message": INTERNAL_ERROR_MESSAGE}
TO_FIVE = {
    "opponent": "random",
    "format": {"type": "match", "length": 5},
    "difficulty": None,
}


class BrokenSnapshots(GetMatchSnapshot):
    """Reads no match: the store behind it is broken."""

    async def execute(self, principal: Principal, match_id: MatchId) -> MatchSnapshot:
        msg = f"{principal.display_name} asked for {match_id}: the store is on fire"
        raise RuntimeError(msg)


def client() -> TestClient:
    return client_for(api_for(Harness()))


def broken_harness() -> Harness:
    harness = Harness()
    harness.get_match_snapshot = BrokenSnapshots(unit_of_work=harness.unit_of_work)
    return harness


async def seat_a_ghost(harness: Harness, match_id: MatchId) -> None:
    """Corrupt a match: its Black seat names a user who does not exist."""
    record = await harness.record(match_id)
    assert record is not None
    ghost = Seats(white=record.seats.white, black=UserId("ghost"))
    async with harness.database.unit_of_work() as uow:
        await uow.matches.update(dataclasses.replace(record, seats=ghost))
        await uow.commit()


def test_the_health_check_answers_ok_without_a_session() -> None:
    response = client().get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["content-type"] == "application/json"


def test_an_unknown_path_is_refused_with_an_error_response() -> None:
    response = client().get("/api/v1/nowhere")

    assert response.status_code == 404
    assert response.json() == {
        "code": "NOT_FOUND",
        "message": "GET /api/v1/nowhere: Not Found",
    }


def test_a_method_a_route_refuses_is_answered_with_the_methods_it_accepts() -> None:
    response = client().delete("/api/v1/health")

    assert response.status_code == 405
    assert response.json() == {
        "code": "INVALID_MESSAGE",
        "message": "DELETE /api/v1/health: Method Not Allowed",
    }
    assert response.headers["allow"] == "GET"


def test_the_openapi_document_and_its_browser_are_served_under_the_api() -> None:
    api = client()

    document = api.get("/api/v1/openapi.json")
    browser = api.get("/api/v1/docs")

    assert document.status_code == 200
    assert document.json()["openapi"].startswith("3.1")
    assert browser.status_code == 200
    assert browser.headers["content-type"].startswith("text/html")
    assert "/api/v1/openapi.json" in browser.text


def test_nothing_is_served_outside_the_api() -> None:
    api = client()

    for path in ("/", "/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"):
        assert api.get(path).status_code == 404, path


def test_an_unexpected_exception_answers_500_without_revealing_it() -> None:
    harness = broken_harness()
    client = client_for(api_for(harness), raise_server_exceptions=False)
    sign_in(harness, ALICE, client)

    response = client.get("/api/v1/matches/match-1")

    assert response.status_code == 500
    assert response.json() == FAILURE
    assert "fire" not in response.text
    assert "Alice" not in response.text


def test_an_unexpected_exception_is_answered_with_500_and_logged_once(
    caplog: pytest.LogCaptureFixture,
) -> None:
    harness = broken_harness()
    client = client_for(api_for(harness))
    sign_in(harness, ALICE, client)

    with caplog.at_level(logging.ERROR):
        response = client.get("/api/v1/matches/match-1")

    assert response.status_code == 500
    assert response.json() == FAILURE
    (record,) = caplog.records
    assert record.name == "backgammon_server.api.request_log"
    assert record.getMessage() == (
        "GET /api/v1/matches/{match_id} failed with RuntimeError"
    )
    assert isinstance(record.exc_info, tuple)
    assert record.exc_info[0] is RuntimeError


def test_corrupt_data_answers_500_and_is_logged_with_its_traceback(
    caplog: pytest.LogCaptureFixture,
) -> None:
    harness = Harness()
    client = client_for(api_for(harness))
    sign_in(harness, ALICE, client)
    client.post("/api/v1/matches", json=TO_FIVE)
    asyncio.run(seat_a_ghost(harness, MatchId("match-1")))

    with caplog.at_level(logging.ERROR, logger="backgammon_server.api.errors"):
        response = client.get("/api/v1/matches/match-1")

    assert response.status_code == 500
    assert response.json() == FAILURE
    assert "ghost" not in response.text
    (record,) = caplog.records
    assert record.getMessage() == (
        "GET /api/v1/matches/{match_id} failed with UserNotFoundError"
    )
    assert isinstance(record.exc_info, tuple)
    assert record.exc_info[0] is UserNotFoundError
