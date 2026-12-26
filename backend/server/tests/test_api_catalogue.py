"""``GET /api/v1/bots`` and starting a match against a bot of the catalogue.

Spec BG-63, I001: the list needs no cookie and is in order of strength; a request names
its opponent by a catalogue id (or the legacy ``random``); the three refusals have their
own codes.
"""

import asyncio
from datetime import date

import pytest
from fastapi.testclient import TestClient
from server_api import api_for, client_for
from server_builders import RANDOM, a_user
from server_fakes import FakeCatalogue
from server_harness import Harness

import backgammon_protocol as wire
from backgammon_server.application import (
    BotRating,
    MatchId,
    PubEvalRecord,
    RatingsRun,
    UserId,
    UserKind,
)

BOTS = "/api/v1/bots"
MATCHES = "/api/v1/matches"
HEURISTIC = a_user("bot-heuristic", kind=UserKind.BOT)
TD = a_user("bot-td-1ply", kind=UserKind.BOT)
TD2 = a_user("bot-td-2ply", kind=UserKind.BOT)
RATING = BotRating(
    fibs_rating=2067.81,
    matches_played=500,
    matches_won=412,
    vs_pubeval=PubEvalRecord(games=1000, points_per_game=0.512, low=0.431, high=0.593),
)
RUN = RatingsRun(
    as_of=date(2026, 12, 25),
    match_length=5,
    matches=1500,
    matches_per_pair=100,
    cube=True,
)


def ladder(
    *,
    unavailable: tuple[UserId, ...] = (),
    ratings: dict[UserId, BotRating] | None = None,
    run: RatingsRun | None = None,
    most_bot_matches: int = 1000,
) -> Harness:
    """Return a harness whose catalogue lists four bots, stored as users."""
    harness = Harness(
        most_bot_matches=most_bot_matches,
        catalogue=FakeCatalogue(
            RANDOM.id,
            HEURISTIC.id,
            TD.id,
            TD2.id,
            unavailable=unavailable,
            ratings=ratings,
            run=run,
            analysing=(TD.id, TD2.id),
        ),
    )

    async def store() -> None:
        async with harness.database.unit_of_work() as uow:
            for bot in (HEURISTIC, TD, TD2):
                await uow.users.add(bot)
            await uow.commit()

    asyncio.run(store())
    return harness


def request(opponent: str) -> dict[str, object]:
    """A request for a 3-point match against ``opponent``."""
    return {
        "opponent": opponent,
        "format": {"type": "match", "length": 3},
        "difficulty": None,
    }


def guest(client: TestClient) -> None:
    """Make the client a guest."""
    assert client.post("/api/v1/guest-sessions").status_code == 201


# ------------------------------------------------------------------- the list


def test_the_list_needs_no_session_and_answers_the_bots_weakest_first() -> None:
    client = client_for(api_for(ladder()))

    response = client.get(BOTS)

    assert response.status_code == 200
    catalogue = wire.BotCatalogue.model_validate_json(response.text)
    assert [(bot.id, bot.rung) for bot in catalogue.bots] == [
        ("bot-random", 1),
        ("bot-heuristic", 2),
        ("bot-td-1ply", 3),
        ("bot-td-2ply", 4),
    ]
    assert all(bot.available and bot.rating is None for bot in catalogue.bots)
    assert catalogue.ratings_run is None


def test_each_bot_says_whether_it_comments_analyses_or_says_nothing() -> None:
    client = client_for(api_for(ladder()))

    bots = client.get(BOTS).json()["bots"]

    assert {bot["id"]: bot["commentary"] for bot in bots} == {
        "bot-random": "none",
        "bot-heuristic": "none",
        "bot-td-1ply": "analysis",
        "bot-td-2ply": "analysis",
    }


def test_a_rated_bot_carries_its_rating_and_an_unavailable_one_says_so() -> None:
    harness = ladder(unavailable=(TD2.id,), ratings={TD.id: RATING}, run=RUN)
    client = client_for(api_for(harness))

    body = client.get(BOTS).json()

    bots = {bot["id"]: bot for bot in body["bots"]}
    assert bots["bot-td-1ply"]["rating"] == {
        "fibs_rating": 2067.81,
        "matches_played": 500,
        "matches_won": 412,
        "vs_pubeval": {
            "games": 1000,
            "points_per_game": 0.512,
            "low": 0.431,
            "high": 0.593,
        },
    }
    assert body["ratings_run"] == {
        "as_of": "2026-12-25",
        "match_length": 5,
        "matches": 1500,
        "matches_per_pair": 100,
        "cube": True,
    }
    assert bots["bot-random"]["rating"] is None
    assert (bots["bot-td-2ply"]["available"], bots["bot-td-1ply"]["available"]) == (
        False,
        True,
    )


def test_the_list_only_reads() -> None:
    client = client_for(api_for(ladder()))

    methods = {
        client.request(method, BOTS, json={}).status_code
        for method in ("POST", "PUT", "PATCH", "DELETE")
    }

    assert methods == {405}


# ------------------------------------------------------------------- starting


@pytest.mark.parametrize(
    ("opponent", "black"),
    [
        ("random", "bot-random"),
        ("bot-random", "bot-random"),
        ("bot-td-1ply", "bot-td-1ply"),
    ],
)
def test_a_guest_starts_a_match_against_a_bot_by_its_id(
    opponent: str, black: str
) -> None:
    client = client_for(api_for(ladder()))
    guest(client)

    response = client.post(MATCHES, json=request(opponent))

    assert response.status_code == 201
    seats = response.json()["seats"]
    assert (seats["white"]["kind"], seats["black"]["id"]) == ("guest", black)


def test_an_id_that_is_no_bot_of_the_catalogue_is_422_not_found() -> None:
    client = client_for(api_for(ladder()))
    guest(client)

    response = client.post(MATCHES, json=request("bob"))

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "NOT_FOUND"
    assert "the built-in bots are: bot-random, bot-heuristic" in body["message"]


def test_a_bot_that_cannot_play_is_409_bot_unavailable_and_nothing_starts() -> None:
    harness = ladder(unavailable=(TD2.id,))
    client = client_for(api_for(harness))
    guest(client)

    response = client.post(MATCHES, json=request("bot-td-2ply"))

    assert response.status_code == 409
    assert response.json()["code"] == "BOT_UNAVAILABLE"
    assert "is not available" in response.json()["message"]
    assert asyncio.run(harness.record(harness_match_id())) is None


def test_too_many_matches_against_bots_is_409_limit_reached() -> None:
    client = client_for(api_for(ladder(most_bot_matches=1)))
    guest(client)
    assert client.post(MATCHES, json=request("bot-td-1ply")).status_code == 201

    response = client.post(MATCHES, json=request("bot-heuristic"))

    assert response.status_code == 409
    assert response.json()["code"] == "LIMIT_REACHED"
    assert "against bots" in response.json()["message"]


def test_hot_seat_ignores_the_limit_and_the_catalogue() -> None:
    harness = ladder(most_bot_matches=1, unavailable=(TD.id,))
    client = client_for(api_for(harness))
    guest(client)
    assert client.post(MATCHES, json=request("bot-random")).status_code == 201

    response = client.post(MATCHES, json=request("hot_seat"))

    assert response.status_code == 201


def harness_match_id() -> MatchId:
    """The id of the first match a harness creates."""
    return MatchId("match-1")
