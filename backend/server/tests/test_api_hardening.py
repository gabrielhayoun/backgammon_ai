"""The guest session's hardening, through HTTP (spec BG-52: I003, I004, I005).

Unsafe cookie requests need an allowed ``Origin``; a session in use slides, and the
response that extends it sets the cookie again; guest creation, cookie calls and match
starts are limited. The app is BG-23's over the harness: the real use cases and store,
a manual clock and counted ids.
"""

import asyncio
import logging
from datetime import timedelta
from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient
from server_api import api_for, client_for, parse_set_cookie, sign_in
from server_bot_api import BotApiRig, bearer, issued
from server_builders import ALICE, BOB
from server_fakes import ScriptedDice
from server_harness import Harness

from backgammon_server.application import SessionPolicy, UserId

GUEST_SESSIONS = "/api/v1/guest-sessions"
ME = "/api/v1/me"
MATCHES = "/api/v1/matches"
HISTORY = "/api/v1/me/matches"
TO_FIVE = {
    "opponent": "random",
    "format": {"type": "match", "length": 5},
    "difficulty": None,
}

PAGE = "https://play.example.com"
"""The page the server allows."""

EVIL = "https://evil.example"
DAY = timedelta(days=1)
POLICY = SessionPolicy(lifetime=30 * DAY, renewal=DAY)


def app_client(harness: Harness) -> TestClient:
    """Return a client of the API that allows :data:`PAGE`, over HTTPS."""
    return client_for(api_for(harness, allowed_origins=[PAGE]))


def users_in(harness: Harness) -> int:
    """Count the guests the API created: the harness counts their ids ``user-N``."""

    async def count() -> int:
        async with harness.database.unit_of_work() as uow:
            found = [await uow.users.get(UserId(f"user-{n}")) for n in range(1, 50)]
        return len([user for user in found if user is not None])

    return asyncio.run(count())


# --------------------------------------------------------------------- the Origin check


@pytest.mark.parametrize(
    "origin", [EVIL, "null", "http://play.example.com", PAGE + "/"]
)
@pytest.mark.parametrize(
    ("path", "body"),
    [(GUEST_SESSIONS, None), (MATCHES, TO_FIVE)],
    ids=["guest", "match"],
)
def test_an_unsafe_request_from_a_page_that_is_not_allowed_is_forbidden(
    path: str, body: dict[str, object] | None, origin: str
) -> None:
    harness = Harness(dice=ScriptedDice((3, 1)))
    client = app_client(harness)
    sign_in(harness, ALICE, client)

    response = client.post(path, json=body, headers={"origin": origin})

    assert response.status_code == HTTPStatus.FORBIDDEN
    assert response.json()["code"] == "FORBIDDEN"
    assert "BG_ALLOWED_ORIGINS" in response.json()["message"]
    assert "set-cookie" not in response.headers


def test_a_cross_site_form_can_no_longer_replace_a_guest_s_cookie() -> None:
    harness = Harness()
    client = app_client(harness)

    refused = client.post(GUEST_SESSIONS, headers={"origin": EVIL})

    assert refused.status_code == 403
    assert "set-cookie" not in refused.headers
    assert users_in(harness) == 0


def test_the_origin_is_checked_before_the_session_is_read() -> None:
    client = app_client(Harness())

    response = client.post(MATCHES, json=TO_FIVE, headers={"origin": EVIL})

    assert response.status_code == 403  # not 401: nothing was learned about the cookie


@pytest.mark.parametrize("origin", [PAGE, None], ids=["an-allowed-page", "no-origin"])
def test_an_allowed_page_and_a_client_without_an_origin_may_change_things(
    origin: str | None,
) -> None:
    harness = Harness(dice=ScriptedDice((3, 1)))
    client = app_client(harness)
    headers = {} if origin is None else {"origin": origin}

    created = client.post(GUEST_SESSIONS, headers=headers)
    started = client.post(MATCHES, json=TO_FIVE, headers=headers)

    assert (created.status_code, started.status_code) == (201, 201)


@pytest.mark.parametrize("path", [ME, HISTORY, GUEST_SESSIONS])
def test_a_safe_request_may_come_from_anywhere(path: str) -> None:
    harness = Harness()
    client = app_client(harness)
    sign_in(harness, ALICE, client)

    response = client.get(path, headers={"origin": EVIL})

    assert response.status_code in {200, 405}
    assert response.status_code != HTTPStatus.FORBIDDEN


def test_a_refused_origin_is_logged_with_the_origin_and_never_the_cookie(
    caplog: pytest.LogCaptureFixture,
) -> None:
    harness = Harness()
    client = app_client(harness)
    stored = sign_in(harness, ALICE, client)

    with caplog.at_level(logging.WARNING, logger="backgammon_server.api.origins"):
        client.post(GUEST_SESSIONS, headers={"origin": EVIL})

    (record,) = caplog.records
    assert EVIL in record.getMessage()
    assert "BG_ALLOWED_ORIGINS" in record.getMessage()
    assert stored.secret not in caplog.text


def test_a_server_that_allows_no_page_refuses_every_browser_and_no_script() -> None:
    client = client_for(api_for(Harness()))

    assert client.post(GUEST_SESSIONS, headers={"origin": PAGE}).status_code == 403
    assert client.post(GUEST_SESSIONS).status_code == 201


def test_the_bot_api_ignores_the_origin_because_a_page_cannot_send_a_bearer_token() -> (
    None
):
    rig = BotApiRig(dice=ScriptedDice((3, 1)))
    with rig.client() as client:
        bot = issued(client, rig)

        response = client.post(
            "/api/v1/bot/matches",
            json={"opponent": "bot-random", "format": {"type": "match", "length": 1}},
            headers={**bearer(bot.token), "origin": EVIL},
        )

    assert response.status_code == 201


# --------------------------------------------------------------------- sliding


def test_a_session_in_use_slides_and_the_response_sets_the_cookie_again() -> None:
    harness = Harness(policy=POLICY)
    client = app_client(harness)
    created = client.post(GUEST_SESSIONS)
    secret = parse_set_cookie(created.headers["set-cookie"]).value
    harness.clock.advance(DAY)

    response = client.get(ME)

    assert response.status_code == 200
    cookie = parse_set_cookie(response.headers["set-cookie"])
    assert (cookie.name, cookie.value) == ("bg_session", secret)
    assert cookie.attributes == {
        "httponly": "",
        "max-age": str(30 * 24 * 60 * 60),
        "path": "/",
        "samesite": "lax",
        "secure": "",
    }


def test_a_session_used_again_inside_the_interval_gets_no_new_cookie() -> None:
    harness = Harness(policy=POLICY)
    client = app_client(harness)
    client.post(GUEST_SESSIONS)
    harness.clock.advance(DAY)
    assert "set-cookie" in client.get(ME).headers

    harness.clock.advance(DAY - timedelta(seconds=1))
    inside = client.get(ME)
    harness.clock.advance(timedelta(seconds=1))
    after = client.get(ME)

    assert "set-cookie" not in inside.headers
    assert "set-cookie" in after.headers


def test_a_guest_who_keeps_coming_back_keeps_its_session_for_years() -> None:
    harness = Harness(policy=POLICY)
    client = app_client(harness)
    me = client.post(GUEST_SESSIONS).json()

    for _ in range(100):
        harness.clock.advance(20 * DAY)
        assert client.get(ME).json() == me


def test_a_guest_who_stays_away_for_the_lifetime_loses_its_session() -> None:
    harness = Harness(policy=POLICY)
    client = app_client(harness)
    client.post(GUEST_SESSIONS)
    harness.clock.advance(30 * DAY)

    assert client.get(ME).status_code == 401


def test_posting_a_guest_session_with_a_session_due_slides_it_and_creates_nobody() -> (
    None
):
    harness = Harness(policy=POLICY)
    client = app_client(harness)
    first = client.post(GUEST_SESSIONS)
    harness.clock.advance(2 * DAY)

    again = client.post(GUEST_SESSIONS)

    assert again.status_code == 200
    assert again.json() == first.json()
    assert parse_set_cookie(again.headers["set-cookie"]).attributes["max-age"] == str(
        30 * 24 * 60 * 60
    )
    assert users_in(harness) == 1


def test_an_expired_session_is_replaced_by_a_new_guest_and_a_new_cookie() -> None:
    harness = Harness(policy=POLICY)
    client = app_client(harness)
    first = client.post(GUEST_SESSIONS)
    old = parse_set_cookie(first.headers["set-cookie"]).value
    harness.clock.advance(30 * DAY)
    assert client.get(ME).status_code == 401

    second = client.post(GUEST_SESSIONS)

    assert second.status_code == 201
    assert second.json()["id"] != first.json()["id"]
    assert parse_set_cookie(second.headers["set-cookie"]).value != old


def test_a_limited_call_that_slid_nothing_sets_no_cookie() -> None:
    harness = Harness(policy=POLICY, session_calls=1)
    client = app_client(harness)
    client.post(GUEST_SESSIONS)
    harness.clock.advance(DAY)
    assert client.get(ME).status_code == 200

    harness.clock.advance(timedelta(minutes=1))
    harness.session_calls.acquire("user-1")
    limited = client.get(ME)

    assert limited.status_code == 429
    assert "set-cookie" not in limited.headers


def test_a_refused_call_that_slid_the_session_still_sets_its_cookie() -> None:
    harness = Harness(policy=POLICY, session_calls=1)
    client = app_client(harness)
    client.post(GUEST_SESSIONS)
    harness.clock.advance(DAY)
    harness.session_calls.acquire("user-1")

    limited = client.get(ME)

    assert limited.status_code == 429
    assert "set-cookie" in limited.headers


def test_a_cookie_that_did_not_slide_is_never_written_on_other_responses() -> None:
    harness = Harness()
    client = app_client(harness)
    sign_in(harness, BOB, client)

    assert "set-cookie" not in client.get("/api/v1/health").headers
    assert "set-cookie" not in client.get("/api/v1/nowhere").headers


# --------------------------------------------------------------------- rate limits


def test_guest_creation_is_limited_per_client_address_with_retry_after() -> None:
    harness = Harness(guest_creations=2)
    browsers = [app_client(harness) for _ in range(3)]

    statuses = [browser.post(GUEST_SESSIONS).status_code for browser in browsers[:2]]
    refused = browsers[2].post(GUEST_SESSIONS)

    assert statuses == [201, 201]
    assert refused.status_code == HTTPStatus.TOO_MANY_REQUESTS
    assert refused.json()["code"] == "LIMIT_REACHED"
    assert refused.headers["retry-after"] == "3600"
    assert users_in(harness) == 2


def test_the_limit_of_one_address_leaves_the_others_alone_and_lifts_with_time() -> None:
    harness = Harness(guest_creations=1)
    app = api_for(harness)
    first = TestClient(app, base_url="https://testserver", client=("203.0.113.1", 1))
    second = TestClient(app, base_url="https://testserver", client=("203.0.113.2", 1))

    assert first.post(GUEST_SESSIONS).status_code == 201
    assert first.post(GUEST_SESSIONS).status_code == 200  # its cookie names a session
    refused = TestClient(
        app, base_url="https://testserver", client=("203.0.113.1", 2)
    ).post(GUEST_SESSIONS)
    assert refused.status_code == 429
    assert second.post(GUEST_SESSIONS).status_code == 201

    harness.clock.advance(timedelta(hours=1))
    again = TestClient(
        app, base_url="https://testserver", client=("203.0.113.1", 3)
    ).post(GUEST_SESSIONS)
    assert again.status_code == 201


def test_a_visit_that_finds_a_valid_session_is_not_counted_as_a_creation() -> None:
    harness = Harness(guest_creations=1)
    client = app_client(harness)
    client.post(GUEST_SESSIONS)

    statuses = {client.post(GUEST_SESSIONS).status_code for _ in range(10)}

    assert statuses == {200}


def test_the_addresses_of_one_ipv6_network_share_a_limit() -> None:
    harness = Harness(guest_creations=1)
    app = api_for(harness)
    one = TestClient(app, base_url="https://testserver", client=("2001:db8:1:2::1", 1))
    other = TestClient(
        app, base_url="https://testserver", client=("2001:db8:1:2::2", 1)
    )

    assert one.post(GUEST_SESSIONS).status_code == 201
    assert other.post(GUEST_SESSIONS).status_code == 429


def test_a_guest_s_cookie_calls_are_limited_per_minute_and_per_guest() -> None:
    harness = Harness(session_calls=3)
    app = api_for(harness)
    alice, bob = client_for(app), client_for(app)
    sign_in(harness, ALICE, alice)
    sign_in(harness, BOB, bob)

    statuses = [alice.get(ME).status_code for _ in range(4)]
    refused = alice.get(ME)

    assert statuses == [200, 200, 200, 429]
    assert refused.json()["code"] == "LIMIT_REACHED"
    assert int(refused.headers["retry-after"]) in range(1, 61)
    assert bob.get(ME).status_code == 200
    harness.clock.advance(timedelta(minutes=1))
    assert alice.get(ME).status_code == 200


def test_every_cookie_route_counts_against_the_same_guest_limit() -> None:
    harness = Harness(session_calls=2, dice=ScriptedDice((3, 1)))
    client = app_client(harness)
    sign_in(harness, ALICE, client)

    assert client.get(ME).status_code == 200
    assert client.get(HISTORY).status_code == 200
    assert client.get("/api/v1/matches/match-1").status_code == 429


def test_starting_matches_is_limited_per_hour_and_per_guest() -> None:
    harness = Harness(match_starts=2, dice=ScriptedDice((3, 1)))
    app = api_for(harness)
    alice, bob = client_for(app), client_for(app)
    sign_in(harness, ALICE, alice)
    sign_in(harness, BOB, bob)

    statuses = [alice.post(MATCHES, json=TO_FIVE).status_code for _ in range(3)]
    refused = alice.post(MATCHES, json=TO_FIVE)

    assert statuses == [201, 201, 429]
    assert refused.json()["code"] == "LIMIT_REACHED"
    assert refused.headers["retry-after"] == "3600"
    assert alice.get(ME).status_code == 200
    assert bob.post(MATCHES, json=TO_FIVE).status_code == 201
    harness.clock.advance(timedelta(hours=1))
    assert alice.post(MATCHES, json=TO_FIVE).status_code == 201


def test_a_refused_match_start_creates_no_match() -> None:
    harness = Harness(match_starts=1, dice=ScriptedDice((3, 1)))
    client = app_client(harness)
    sign_in(harness, ALICE, client)
    client.post(MATCHES, json=TO_FIVE)

    refused = client.post(MATCHES, json=TO_FIVE)

    assert refused.status_code == 429
    assert client.get("/api/v1/matches/match-2").status_code == 404


def test_the_limits_never_touch_the_health_check() -> None:
    harness = Harness(guest_creations=1, session_calls=1, match_starts=1)
    client = app_client(harness)

    assert {client.get("/api/v1/health").status_code for _ in range(5)} == {200}
