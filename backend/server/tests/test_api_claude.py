"""Claude over REST: the catalogue's entries and a start with a difficulty (I002).

The app is the real one over a fake Claude client: ``GET /api/v1/bots`` lists the three
Claude bots with their levels, ``POST /api/v1/matches`` stores the chosen difficulty,
refuses a second Claude match with ``LIMIT_REACHED``, and a switched-off Claude with
``BOT_UNAVAILABLE``.
"""

import asyncio
from collections.abc import Iterator
from typing import Final

import pytest
from ai_test_claude import LastPlayClaude
from fastapi.testclient import TestClient

from backgammon_server.application import MatchId
from backgammon_server.infrastructure.memory import InMemoryDatabase
from backgammon_server.infrastructure.ratings import Ratings
from backgammon_server.infrastructure.settings import Settings
from backgammon_server.main import build_application, create_app

DEVELOPMENT: Final = {"BG_ENV": "development", "BG_COOKIE_SECURE": "false"}
MATCHES: Final = "/api/v1/matches"


def against(opponent: str, difficulty: str | None) -> dict[str, object]:
    return {
        "opponent": opponent,
        "format": {"type": "match", "length": 1},
        "difficulty": difficulty,
    }


class Served:
    """The app over one in-memory database, with a fake Claude client."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.database = InMemoryDatabase()
        self.app = create_app(
            DEVELOPMENT,
            application=build_application(
                database=self.database,
                ratings=Ratings(),
                settings=settings,
                claude_client=LastPlayClaude(),
            ),
        )

    def difficulties(self, match_id: str) -> tuple[object, object]:
        async def read() -> tuple[object, object]:
            async with self.database.unit_of_work() as uow:
                record = await uow.matches.get(MatchId(match_id))
            assert record is not None
            return record.seats.white_difficulty, record.seats.black_difficulty

        return asyncio.run(read())


@pytest.fixture
def served() -> Iterator[tuple[Served, TestClient]]:
    server = Served()
    with TestClient(server.app) as client:
        client.post("/api/v1/guest-sessions")
        yield server, client


def test_the_catalogue_lists_claude_with_its_levels(
    served: tuple[Served, TestClient],
) -> None:
    _, client = served

    bots = client.get("/api/v1/bots").json()["bots"]

    claude = [bot for bot in bots if bot["difficulties"]]
    assert [bot["id"] for bot in claude] == [
        "bot-claude-haiku-5-5",
        "bot-claude-sonnet-5-5",
        "bot-claude-opus-5-5",
    ]
    assert {
        (tuple(bot["difficulties"]), bot["default_difficulty"], bot["available"])
        for bot in claude
    } == {(("easy", "medium", "hard"), "medium", True)}
    ladder = [bot for bot in bots if not bot["difficulties"]]
    assert {bot["default_difficulty"] for bot in ladder} == {None}


def test_a_start_keeps_the_difficulty_it_chose(
    served: tuple[Served, TestClient],
) -> None:
    server, client = served

    response = client.post(MATCHES, json=against("bot-claude-opus-5-5", "hard"))

    assert response.status_code == 201
    assert server.difficulties(response.json()["match_id"]) == (None, "hard")


def test_a_start_without_a_difficulty_keeps_the_default(
    served: tuple[Served, TestClient],
) -> None:
    server, client = served

    response = client.post(MATCHES, json=against("bot-claude-haiku-5-5", None))

    assert response.status_code == 201
    assert server.difficulties(response.json()["match_id"]) == (None, "medium")


def test_a_second_claude_match_is_409_limit_reached(
    served: tuple[Served, TestClient],
) -> None:
    _, client = served
    client.post(MATCHES, json=against("bot-claude-opus-5-5", None))

    response = client.post(MATCHES, json=against("bot-claude-sonnet-5-5", "easy"))

    assert response.status_code == 409
    assert response.json()["code"] == "LIMIT_REACHED"


@pytest.mark.parametrize("difficulty", ["brutal", "Hard", 3])
def test_a_difficulty_that_is_none_of_the_three_is_422(
    served: tuple[Served, TestClient], difficulty: object
) -> None:
    _, client = served

    response = client.post(MATCHES, json=against("bot-claude-opus-5-5", difficulty))  # type: ignore[arg-type]

    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_MESSAGE"


def test_a_switched_off_claude_is_unlisted_and_409_bot_unavailable() -> None:
    server = Served(Settings(claude_kill_switch=True))
    with TestClient(server.app) as client:
        client.post("/api/v1/guest-sessions")

        bots = client.get("/api/v1/bots").json()["bots"]
        response = client.post(MATCHES, json=against("bot-claude-opus-5-5", None))

    assert not [bot for bot in bots if bot["difficulties"]]
    assert response.status_code == 409
    assert response.json()["code"] == "BOT_UNAVAILABLE"
