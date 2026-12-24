"""Starting a match and loading it (spec BG-23: I004, I005)."""

import asyncio

import pytest
from fastapi.testclient import TestClient
from server_api import api_for, client_for, sign_in
from server_builders import ADMIN, ALICE, BOB, RANDOM, SPECTATOR, principal
from server_fakes import ScriptedDice
from server_harness import Harness

import backgammon_protocol as wire
from backgammon_server.application import MatchId, StartNextGame, User

MATCHES = "/api/v1/matches"
TO_FIVE = {"opponent": "random", "format": {"type": "match", "length": 5}}
HOT_SEAT_MONEY = {"opponent": "hot_seat", "format": {"type": "money", "jacoby": True}}


@pytest.fixture
def harness() -> Harness:
    return Harness(dice=ScriptedDice((3, 1)))


@pytest.fixture
def client(harness: Harness) -> TestClient:
    return client_for(api_for(harness))


def guest(client: TestClient) -> object:
    """Make the client a guest, and return its user as the API wrote it."""
    user: object = client.post("/api/v1/guest-sessions").json()
    return user


def as_user(user: User) -> dict[str, str]:
    return {"id": user.id, "display_name": user.display_name, "kind": user.kind.value}


# --------------------------------------------------------------------- start a match


def test_a_guest_starts_a_match_against_the_random_bot(client: TestClient) -> None:
    me = guest(client)

    response = client.post(MATCHES, json=TO_FIVE)

    assert response.status_code == 201
    snapshot = response.json()
    assert snapshot["match_id"] == "match-1"
    assert snapshot["seq"] == 1
    assert snapshot["seats"] == {"white": me, "black": as_user(RANDOM)}
    assert snapshot["state"]["phase"] == "game_over"
    assert snapshot["state"]["game_number"] == 0
    assert snapshot["state"]["settings"] == {
        "length": 5,
        "crawford": True,
        "jacoby": False,
        "max_cube": 64,
        "variant": "standard",
    }
    assert response.headers["location"] == "/api/v1/matches/match-1"


def test_a_guest_starts_a_hot_seat_money_session(client: TestClient) -> None:
    me = guest(client)

    response = client.post(MATCHES, json=HOT_SEAT_MONEY)

    assert response.status_code == 201
    snapshot = response.json()
    assert snapshot["seats"] == {"white": me, "black": me}
    assert snapshot["state"]["settings"]["length"] is None
    assert snapshot["state"]["settings"]["crawford"] is False
    assert snapshot["state"]["settings"]["jacoby"] is True


def test_the_started_match_loads_as_it_was_answered(client: TestClient) -> None:
    guest(client)
    started = client.post(MATCHES, json=TO_FIVE)

    loaded = client.get(started.headers["location"])

    assert loaded.status_code == 200
    assert loaded.json() == started.json()
    assert wire.MatchSnapshot.model_validate_json(loaded.text).match_id == "match-1"


def test_starting_a_match_needs_a_session(client: TestClient) -> None:
    response = client.post(MATCHES, json=TO_FIVE)

    assert response.status_code == 401
    assert response.json()["code"] == "NOT_AUTHENTICATED"


@pytest.mark.parametrize("user", [SPECTATOR, RANDOM], ids=lambda user: user.id)
def test_only_a_person_who_plays_may_start_a_match(
    harness: Harness, client: TestClient, user: User
) -> None:
    sign_in(harness, user, client)

    response = client.post(MATCHES, json=TO_FIVE)

    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"
    assert user.display_name in response.json()["message"]


def asking(opponent: str = "random", **match_format: object) -> dict[str, object]:
    """Return a request body for ``opponent`` and a format with the given fields."""
    return {"opponent": opponent, "format": match_format}


@pytest.mark.parametrize(
    ("body", "field"),
    [
        (asking(type="match", length="5"), "length"),
        (asking(type="match", length=5.0), "length"),
        (asking(type="match", length=0), "length"),
        (asking(type="match", length=65), "length"),
        (asking(type="money", jacoby=1), "jacoby"),
        (asking("nobody", type="money", jacoby=True), "opponent"),
        (asking(type="both", length=5), "format"),
        (asking(type="match"), "length"),
        ({"format": {"type": "match", "length": 5}}, "opponent"),
        ({**TO_FIVE, "side": "black"}, "side"),
        ([TO_FIVE], "body"),
    ],
)
def test_an_invalid_body_is_refused_naming_its_field(
    client: TestClient, body: object, field: str
) -> None:
    guest(client)

    response = client.post(MATCHES, json=body)

    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_MESSAGE"
    assert field in response.json()["message"]


@pytest.mark.parametrize(
    ("content", "content_type"),
    [(b"", "application/json"), (b"{", "application/json"), (b"{}", "text/plain")],
    ids=["empty", "malformed", "not-json"],
)
def test_a_body_that_is_not_json_is_refused(
    client: TestClient, content: bytes, content_type: str
) -> None:
    guest(client)

    response = client.post(
        MATCHES, content=content, headers={"content-type": content_type}
    )

    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_MESSAGE"
    assert response.json()["message"].startswith("body")


def test_an_invalid_body_without_a_session_is_not_authenticated(
    client: TestClient,
) -> None:
    response = client.post(MATCHES, json={"opponent": "nobody"})

    assert response.status_code == 401


def test_a_random_opponent_that_names_no_bot_is_refused(harness: Harness) -> None:
    client = client_for(api_for(harness, random_bot_id=ALICE.id))
    guest(client)

    response = client.post(MATCHES, json=TO_FIVE)

    assert response.status_code == 422
    assert response.json() == {"code": "NOT_FOUND", "message": "no bot has id alice"}


# --------------------------------------------------------------------- load a match


def test_a_match_loads_as_it_stands_after_its_opening_roll(
    harness: Harness, client: TestClient
) -> None:
    sign_in(harness, ALICE, client)
    client.post(MATCHES, json=TO_FIVE)
    match_id = MatchId("match-1")
    asyncio.run(harness.act(principal(ALICE), match_id, StartNextGame()))
    state, version = asyncio.run(harness.current(match_id))

    response = client.get(f"{MATCHES}/match-1")

    assert response.status_code == 200
    seats = wire.SeatsView(
        white=wire.UserView.model_validate(as_user(ALICE)),
        black=wire.UserView.model_validate(as_user(RANDOM)),
    )
    expected = wire.match_snapshot("match-1", version, seats, state)
    assert response.text == expected.model_dump_json()
    assert response.json()["state"]["game"]["dice"] == [3, 1]
    assert response.json()["state"]["phase"] == "awaiting_play"


def test_loading_a_match_needs_a_session(client: TestClient) -> None:
    response = client.get(f"{MATCHES}/match-1")

    assert response.status_code == 401
    assert response.json()["code"] == "NOT_AUTHENTICATED"


def test_a_match_is_forbidden_to_users_without_a_seat(
    harness: Harness, client: TestClient
) -> None:
    sign_in(harness, ALICE, client)
    client.post(MATCHES, json=TO_FIVE)
    stranger = client_for(api_for(harness))
    sign_in(harness, BOB, stranger)

    response = stranger.get(f"{MATCHES}/match-1")

    assert response.status_code == 403
    assert response.json() == {
        "code": "FORBIDDEN",
        "message": "Bob (bob) may not read match match-1: it holds no seat in it, "
        "and spectators arrive in M4",
    }


def test_an_admin_without_a_seat_may_load_any_match(
    harness: Harness, client: TestClient
) -> None:
    sign_in(harness, ALICE, client)
    started = client.post(MATCHES, json=TO_FIVE)
    admin = client_for(api_for(harness))
    sign_in(harness, ADMIN, admin)

    response = admin.get(f"{MATCHES}/match-1")

    assert response.status_code == 200
    assert response.json() == started.json()


def test_an_unknown_match_is_not_found(harness: Harness, client: TestClient) -> None:
    sign_in(harness, ALICE, client)

    response = client.get(f"{MATCHES}/match-9")

    assert response.status_code == 404
    assert response.json() == {
        "code": "NOT_FOUND",
        "message": "no match has id match-9",
    }


@pytest.mark.parametrize("match_id", ["a.b", "a%20b", "x" * 65])
def test_a_malformed_match_id_is_refused(
    harness: Harness, client: TestClient, match_id: str
) -> None:
    sign_in(harness, ALICE, client)

    response = client.get(f"{MATCHES}/{match_id}")

    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_MESSAGE"
    assert response.json()["message"].startswith("path.match_id")
