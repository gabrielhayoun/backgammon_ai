"""The app uvicorn serves: the settings, the server and the API (spec BG-23, I008)."""

import uuid

import pytest
from fastapi.testclient import TestClient
from server_api import PLAIN_BASE_URL, SECURE_BASE_URL, parse_set_cookie

from backgammon_server.infrastructure.settings import SettingsError
from backgammon_server.main import RANDOM_BOT_ID, build_application, create_app

DEVELOPMENT = {"BG_ENV": "development", "BG_COOKIE_SECURE": "false"}
TO_THREE = {"opponent": "random", "format": {"type": "match", "length": 3}}


def cookie_attributes(client: TestClient) -> set[str]:
    response = client.post("/api/v1/guest-sessions")
    assert response.status_code == 201
    return set(parse_set_cookie(response.headers["set-cookie"]).attributes)


def test_by_default_the_app_runs_in_production_with_secure_cookies() -> None:
    client = TestClient(create_app({}), base_url=SECURE_BASE_URL)

    assert "secure" in cookie_attributes(client)


def test_local_development_turns_secure_cookies_off() -> None:
    client = TestClient(create_app(DEVELOPMENT), base_url=PLAIN_BASE_URL)

    assert "secure" not in cookie_attributes(client)
    assert client.get("/api/v1/me").status_code == 200


def test_production_refuses_to_start_with_insecure_cookies() -> None:
    with pytest.raises(SettingsError, match="BG_COOKIE_SECURE=false"):
        create_app({"BG_COOKIE_SECURE": "false"})


def test_without_an_environment_the_app_reads_the_process_s_own(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name, value in DEVELOPMENT.items():
        monkeypatch.setenv(name, value)

    client = TestClient(create_app(), base_url=PLAIN_BASE_URL)

    assert "secure" not in cookie_attributes(client)


def test_a_guest_starts_a_match_against_the_built_in_random_bot() -> None:
    client = TestClient(create_app({}), base_url=SECURE_BASE_URL)
    me = client.post("/api/v1/guest-sessions").json()

    started = client.post("/api/v1/matches", json=TO_THREE)
    loaded = client.get(started.headers["location"])

    assert started.status_code == 201
    assert loaded.status_code == 200
    assert loaded.json() == started.json()
    assert loaded.json()["seats"] == {
        "white": me,
        "black": {"id": RANDOM_BOT_ID, "display_name": "Random", "kind": "bot"},
    }
    assert uuid.UUID(loaded.json()["match_id"]).version == 4


def test_stopping_the_app_shuts_the_server_down() -> None:
    application = build_application()
    app = create_app(DEVELOPMENT, application=application)

    with TestClient(app, base_url=PLAIN_BASE_URL) as client:
        assert client.get("/api/v1/health").status_code == 200
        assert not application.match_sessions.closed

    assert application.match_sessions.closed
