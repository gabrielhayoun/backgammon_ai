"""Guest sessions and the current user (spec BG-23: I002, I003)."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from server_api import api_for, client_for, parse_set_cookie, sign_in
from server_builders import ADMIN, BOB, RANDOM
from server_harness import Harness

from backgammon_server.application import User

GUEST_SESSIONS = "/api/v1/guest-sessions"
ME = "/api/v1/me"

FIRST_GUEST = {"id": "user-1", "display_name": "Guest ER-1", "kind": "guest"}
"""The first guest of a harness, whose ids are counted: ``user-1``, ``session-1``."""


@pytest.fixture
def harness() -> Harness:
    return Harness()


@pytest.fixture
def client(harness: Harness) -> TestClient:
    return client_for(api_for(harness))


# --------------------------------------------------------------------- guest sessions


def test_a_guest_visit_creates_a_guest_and_sets_its_session_cookie(
    client: TestClient,
) -> None:
    response = client.post(GUEST_SESSIONS)

    assert response.status_code == 201
    assert response.json() == FIRST_GUEST
    cookie = parse_set_cookie(response.headers["set-cookie"])
    assert (cookie.name, cookie.value) == ("bg_session", "session-1")
    assert cookie.attributes == {
        "httponly": "",
        "max-age": "2592000",
        "path": "/",
        "samesite": "lax",
        "secure": "",
    }


def test_local_development_sets_the_same_cookie_without_secure() -> None:
    client = client_for(api_for(Harness(), secure=False), secure=False)

    response = client.post(GUEST_SESSIONS)

    cookie = parse_set_cookie(response.headers["set-cookie"])
    assert "secure" not in cookie.attributes
    assert client.get(ME).json() == FIRST_GUEST


def test_the_guest_is_a_real_user_behind_its_cookie(client: TestClient) -> None:
    created = client.post(GUEST_SESSIONS).json()

    assert client.get(ME).json() == created


def test_a_guest_visit_with_a_valid_session_keeps_it(client: TestClient) -> None:
    first = client.post(GUEST_SESSIONS)

    again = client.post(GUEST_SESSIONS)

    assert again.status_code == 200
    assert again.json() == first.json()
    assert "set-cookie" not in again.headers
    assert client.get(ME).json() == FIRST_GUEST


def test_two_browsers_become_two_guests(harness: Harness, client: TestClient) -> None:
    other = client_for(api_for(harness))

    first = client.post(GUEST_SESSIONS).json()
    second = other.post(GUEST_SESSIONS).json()

    assert first["id"] != second["id"]
    assert client.get(ME).json() == first
    assert other.get(ME).json() == second


def test_an_unknown_session_gets_a_new_guest(client: TestClient) -> None:
    client.cookies.set("bg_session", "session-nobody")

    response = client.post(GUEST_SESSIONS)

    assert response.status_code == 201
    assert parse_set_cookie(response.headers["set-cookie"]).value == "session-1"
    assert client.get(ME).json() == FIRST_GUEST


def test_an_expired_session_gets_a_new_guest(
    harness: Harness, client: TestClient
) -> None:
    client.post(GUEST_SESSIONS)
    harness.clock.advance(timedelta(days=30))

    response = client.post(GUEST_SESSIONS)

    assert response.status_code == 201
    assert response.json()["id"] == "user-2"
    assert parse_set_cookie(response.headers["set-cookie"]).value == "session-2"


# --------------------------------------------------------------------- me


@pytest.mark.parametrize("user", [BOB, ADMIN, RANDOM], ids=lambda user: user.id)
def test_me_is_the_user_behind_the_session(
    harness: Harness, client: TestClient, user: User
) -> None:
    sign_in(harness, user, client)

    response = client.get(ME)

    assert response.status_code == 200
    assert response.json() == {
        "id": user.id,
        "display_name": user.display_name,
        "kind": user.kind.value,
    }


def test_me_without_a_session_is_not_authenticated(client: TestClient) -> None:
    response = client.get(ME)

    assert response.status_code == 401
    assert response.json() == {
        "code": "NOT_AUTHENTICATED",
        "message": "the request carries no session cookie: start a guest session "
        "with POST /api/v1/guest-sessions",
    }


def test_me_with_an_unknown_session_is_not_authenticated(client: TestClient) -> None:
    client.cookies.set("bg_session", "session-nobody")

    response = client.get(ME)

    assert response.status_code == 401
    assert response.json()["code"] == "NOT_AUTHENTICATED"
    assert "no session matches this id" in response.json()["message"]


def test_me_with_an_expired_session_is_not_authenticated(
    harness: Harness, client: TestClient
) -> None:
    client.post(GUEST_SESSIONS)
    harness.clock.advance(timedelta(days=30))

    response = client.get(ME)

    assert response.status_code == 401
    assert response.json() == {
        "code": "NOT_AUTHENTICATED",
        "message": "the session expired at 2027-01-23T12:00:00+00:00",
    }


def test_a_secure_cookie_never_travels_over_plain_http(harness: Harness) -> None:
    secure = client_for(api_for(harness))
    secure.post(GUEST_SESSIONS)
    plain = client_for(api_for(harness), secure=False)
    plain.cookies = secure.cookies

    assert plain.get(ME).status_code == 401
    assert secure.get(ME).status_code == 200
