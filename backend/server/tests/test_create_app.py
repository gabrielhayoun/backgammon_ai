"""The app uvicorn serves: the settings, the server, the API and the match socket.

Spec BG-23, I008; the match socket and its allowed origins: spec BG-24, I014; the store
and the start: spec BG-36, U001, U003 and U008 (over PostgreSQL, in
``test_create_app_postgres``).
"""

import logging
import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from server_api import PLAIN_BASE_URL, SECURE_BASE_URL, parse_set_cookie
from server_builders import NOW
from server_fakes import CountingIds, ManualClock
from server_sockets import BROWSER, ClientView, Peer, hello, play_to_the_end
from starlette.websockets import WebSocketDisconnect

from backgammon_protocol import EventMessage
from backgammon_server.api.paths import match_channel_path
from backgammon_server.infrastructure.dice import SeededDiceSource
from backgammon_server.infrastructure.settings import Settings, SettingsError
from backgammon_server.main import RANDOM_BOT_ID, build_application, create_app

DEVELOPMENT = {"BG_ENV": "development", "BG_COOKIE_SECURE": "false"}
TO_THREE = {
    "opponent": "random",
    "format": {"type": "match", "length": 3},
    "difficulty": None,
}


def cookie_attributes(client: TestClient) -> set[str]:
    response = client.post("/api/v1/guest-sessions")
    assert response.status_code == 201
    return set(parse_set_cookie(response.headers["set-cookie"]).attributes)


def test_by_default_the_app_runs_in_production_with_secure_cookies() -> None:
    app = create_app({}, application=build_application())
    client = TestClient(app, base_url=SECURE_BASE_URL)

    assert "secure" in cookie_attributes(client)


def test_local_development_turns_secure_cookies_off() -> None:
    client = TestClient(create_app(DEVELOPMENT), base_url=PLAIN_BASE_URL)

    assert "secure" not in cookie_attributes(client)
    assert client.get("/api/v1/me").status_code == 200


def test_production_refuses_to_start_with_insecure_cookies() -> None:
    with pytest.raises(SettingsError, match="BG_COOKIE_SECURE=false"):
        create_app({"BG_COOKIE_SECURE": "false"})


@pytest.mark.parametrize("environ", [{}, {"BG_ENV": "production"}])
def test_production_refuses_to_start_without_a_database(
    environ: dict[str, str],
) -> None:
    with pytest.raises(SettingsError, match="BG_DATABASE_URL") as raised:
        create_app(environ)

    assert "BG_ENV=development" in str(raised.value)


def test_without_an_environment_the_app_reads_the_process_s_own(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name, value in DEVELOPMENT.items():
        monkeypatch.setenv(name, value)

    client = TestClient(create_app(), base_url=PLAIN_BASE_URL)

    assert "secure" not in cookie_attributes(client)


def test_a_guest_starts_a_match_against_the_built_in_random_bot() -> None:
    app = create_app({}, application=build_application())
    with TestClient(app, base_url=SECURE_BASE_URL) as client:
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


MAIN_LOGGER = "backgammon_server.main"


def test_without_a_database_the_app_warns_at_startup_that_nothing_survives(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with (
        caplog.at_level(logging.WARNING, logger="backgammon_server.main"),
        TestClient(create_app(DEVELOPMENT), base_url=PLAIN_BASE_URL) as client,
    ):
        assert client.get("/api/v1/health").json() == {"status": "ok"}

    assert [r.getMessage() for r in caplog.records if r.name == MAIN_LOGGER] == [
        "BG_DATABASE_URL is not set: the server keeps its matches, guests and "
        "sessions in memory, and nothing survives a restart"
    ]


def test_a_database_url_that_names_no_postgresql_database_is_refused() -> None:
    environ = {"BG_DATABASE_URL": "mysql://backgammon:s3cret-pw@db.example/games"}

    with pytest.raises(SettingsError, match="BG_DATABASE_URL") as raised:
        create_app(environ)

    assert "s3cret-pw" not in str(raised.value)


def test_stopping_the_app_shuts_the_server_down() -> None:
    application = build_application()
    app = create_app(DEVELOPMENT, application=application)

    with TestClient(app, base_url=PLAIN_BASE_URL) as client:
        assert client.get("/api/v1/health").status_code == 200
        assert not application.match_sessions.closed

    assert application.match_sessions.closed


# --------------------------------------------------------------------- the match socket


def a_match_of_a_new_guest(client: TestClient, length: int = 3) -> str:
    """Become a guest, start a match against Random, and return its id."""
    assert client.post("/api/v1/guest-sessions").status_code == 201
    started = client.post(
        "/api/v1/matches",
        json={
            "opponent": "random",
            "format": {"type": "match", "length": length},
            "difficulty": None,
        },
    )
    assert started.status_code == 201
    match_id: str = started.json()["match_id"]
    return match_id


def opens(client: TestClient, url: str, origin: str | None) -> bool:
    """Tell whether a socket opens on ``url`` from a page of ``origin``, and speaks."""
    headers = {} if origin is None else {"origin": origin}
    try:
        with client.websocket_connect(url, headers=headers) as socket:
            peer = Peer(socket)
            peer.send(hello())
            first = peer.receive()
    except WebSocketDisconnect:
        return False
    return isinstance(first, EventMessage) and first.seq == 1


def test_by_default_production_lets_no_browser_page_open_a_match_socket() -> None:
    app = create_app({}, application=build_application())
    with TestClient(app, base_url=SECURE_BASE_URL) as client:
        url = f"wss://testserver{match_channel_path(a_match_of_a_new_guest(client))}"

        assert not opens(client, url, BROWSER)
        assert opens(client, url, origin=None)


def test_development_lets_the_frontend_development_server_open_a_match_socket() -> None:
    with TestClient(create_app(DEVELOPMENT), base_url=PLAIN_BASE_URL) as client:
        url = match_channel_path(a_match_of_a_new_guest(client))

        assert opens(client, url, "http://localhost:3000")
        assert opens(client, url, "http://127.0.0.1:3000")
        assert not opens(client, url, "http://localhost:5173")


def test_the_origins_the_settings_name_are_the_ones_allowed() -> None:
    environ = DEVELOPMENT | {"BG_ALLOWED_ORIGINS": "https://play.example.com"}
    with TestClient(create_app(environ), base_url=PLAIN_BASE_URL) as client:
        url = match_channel_path(a_match_of_a_new_guest(client))

        assert opens(client, url, "https://play.example.com")
        assert not opens(client, url, BROWSER)


def test_a_guest_plays_a_whole_match_against_the_random_bot_in_the_pool() -> None:
    application = build_application(dice=SeededDiceSource(5))
    app = create_app(DEVELOPMENT, application=application)
    view = ClientView()

    with TestClient(app, base_url=PLAIN_BASE_URL) as client:
        url = match_channel_path(a_match_of_a_new_guest(client, length=1))
        with client.websocket_connect(url, headers={"origin": BROWSER}) as socket:
            peer = Peer(socket)
            peer.send(hello())
            sent = play_to_the_end(peer, view)

    assert view.over
    assert view.state is not None
    assert view.state.winner in {"white", "black"}
    assert all(view.answers[command.cmd_id][0].type == "ack" for command in sent)
    assert application.match_sessions.closed


# --------------------------------------------------------------------- BG-52, I006


def test_the_session_settings_reach_the_guests_cookie_and_the_guest_limit() -> None:
    environ = DEVELOPMENT | {
        "BG_SESSION_LIFETIME_DAYS": "7",
        "BG_SESSION_RENEWAL_HOURS": "6",
        "BG_GUEST_SESSIONS_PER_HOUR": "2",
    }
    app = create_app(environ)

    with TestClient(app, base_url=PLAIN_BASE_URL) as first:
        created = first.post("/api/v1/guest-sessions")
        TestClient(app, base_url=PLAIN_BASE_URL).post("/api/v1/guest-sessions")
        refused = TestClient(app, base_url=PLAIN_BASE_URL).post(
            "/api/v1/guest-sessions"
        )

    cookie = parse_set_cookie(created.headers["set-cookie"])
    assert cookie.attributes["max-age"] == str(7 * 24 * 60 * 60)
    assert refused.status_code == 429
    assert refused.json()["code"] == "LIMIT_REACHED"
    assert refused.headers["retry-after"] == "3600"


def test_the_origins_the_settings_name_guard_the_cookie_routes_too() -> None:
    with TestClient(create_app(DEVELOPMENT), base_url=PLAIN_BASE_URL) as client:
        refused = client.post(
            "/api/v1/guest-sessions", headers={"origin": "http://localhost:5173"}
        )
        allowed = client.post("/api/v1/guest-sessions", headers={"origin": BROWSER})
        started = client.post(
            "/api/v1/matches", json=TO_THREE, headers={"origin": BROWSER}
        )

    assert (refused.status_code, allowed.status_code, started.status_code) == (
        403,
        201,
        201,
    )


def test_by_default_production_lets_no_browser_page_change_anything() -> None:
    app = create_app({}, application=build_application())
    with TestClient(app, base_url=SECURE_BASE_URL) as client:
        browser = client.post("/api/v1/guest-sessions", headers={"origin": BROWSER})
        script = client.post("/api/v1/guest-sessions")

    assert (browser.status_code, script.status_code) == (403, 201)


def test_a_session_that_is_due_slides_in_the_app_the_settings_describe() -> None:
    clock = ManualClock(NOW)
    environ = DEVELOPMENT | {
        "BG_SESSION_LIFETIME_DAYS": "2",
        "BG_SESSION_RENEWAL_HOURS": "12",
    }
    application = build_application(
        clock=clock, ids=CountingIds(), settings=Settings.from_environ(environ)
    )
    app = create_app(environ, application=application)

    with TestClient(app, base_url=PLAIN_BASE_URL) as client:
        client.post("/api/v1/guest-sessions")
        within = client.get("/api/v1/me")
        clock.advance(timedelta(hours=12))
        due = client.get("/api/v1/me")

    assert "set-cookie" not in within.headers
    assert "set-cookie" in due.headers
