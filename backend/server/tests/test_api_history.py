"""A guest's history and the replay of a match over REST (spec BG-44, U008).

The matches are played through the use cases, with seeded dice, and read back through
the API: the history is the guest's own, newest first, page by page, and the replay's
last frame is the match the snapshot endpoint serves.
"""

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from server_api import api_for, client_for, sign_in, store_session
from server_builders import (
    ALICE,
    BOB,
    MONEY_JACOBY,
    RANDOM,
    THREE_POINTS,
    principal,
    run_async,
)
from server_fakes import RecordingAnalyser
from server_harness import Harness
from server_replays import play_match

import backgammon_protocol as wire
from backgammon_engine import Phase, Side
from backgammon_server.api.sessions import SESSION_COOKIE_NAME
from backgammon_server.application.identity import User
from backgammon_server.application.ids import MatchId
from backgammon_server.infrastructure.dice import SeededDiceSource

HISTORY = "/api/v1/me/matches"
ALICE_VIEW = {"id": "alice", "display_name": "Alice", "kind": "guest"}
RANDOM_VIEW = {"id": "bot-random", "display_name": "Bot-Random", "kind": "bot"}
FRAME_SIZE = 3


@pytest.fixture
def harness() -> Harness:
    return Harness(dice=SeededDiceSource(2026))


@pytest.fixture
def client(harness: Harness) -> TestClient:
    alice = client_for(api_for(harness))
    sign_in(harness, ALICE, alice)
    return alice


async def sign_in_here(harness: Harness, user: User, client: TestClient) -> None:
    """Give ``user`` a session and ``client`` its cookie, from inside a running loop."""
    stored = await store_session(harness, user)
    client.cookies.set(SESSION_COOKIE_NAME, stored.secret)


def replay_of(match: str) -> str:
    return f"/api/v1/matches/{match}/replay"


async def finished_match_against_the_bot(harness: Harness) -> MatchId:
    """Play a 3-point match against the Random bot to its end, half an hour long."""
    match = await harness.against_bot(settings=THREE_POINTS)
    harness.clock.advance(timedelta(minutes=30))
    players = {Side.WHITE: principal(ALICE), Side.BLACK: principal(RANDOM)}
    final = await play_match(
        harness.handle_turn_command, harness.database.unit_of_work, match, players
    )
    assert final.phase is Phase.MATCH_OVER
    return match


# --------------------------------------------------------------------- the history


def test_a_new_guest_has_an_empty_history(harness: Harness) -> None:
    newcomer = client_for(api_for(harness))
    newcomer.post("/api/v1/guest-sessions")

    response = newcomer.get(HISTORY)

    assert response.status_code == 200
    assert response.json() == {"matches": [], "next_cursor": None}


@run_async
async def test_the_history_lists_matches_newest_first_with_what_a_line_says(
    harness: Harness, client: TestClient
) -> None:
    against_bot = await harness.against_bot(settings=THREE_POINTS)
    harness.clock.advance(timedelta(minutes=1))
    hot_seat = await harness.hot_seat(MONEY_JACOBY)

    response = client.get(HISTORY)

    assert response.status_code == 200
    scores = {"white": 0, "black": 0}
    assert response.json() == {
        "matches": [
            {
                "match_id": hot_seat,
                "seats": {"white": ALICE_VIEW, "black": ALICE_VIEW},
                "opponent": None,
                "format": {"type": "money", "jacoby": True},
                "score": scores,
                "status": "in_progress",
                "winner": None,
                "result": None,
                "started_at": "2026-12-24T12:01:00Z",
                "finished_at": None,
            },
            {
                "match_id": against_bot,
                "seats": {"white": ALICE_VIEW, "black": RANDOM_VIEW},
                "opponent": RANDOM_VIEW,
                "format": {"type": "match", "length": 3},
                "score": scores,
                "status": "in_progress",
                "winner": None,
                "result": None,
                "started_at": "2026-12-24T12:00:00Z",
                "finished_at": None,
            },
        ],
        "next_cursor": None,
    }
    wire.MatchHistory.model_validate_json(response.text)


@run_async
async def test_a_finished_match_says_who_won_and_when_it_ended(
    harness: Harness, client: TestClient
) -> None:
    match = await finished_match_against_the_bot(harness)

    (summary,) = client.get(HISTORY).json()["matches"]

    assert summary["match_id"] == match
    assert summary["status"] == "finished"
    assert summary["winner"] in {"white", "black"}
    assert summary["result"] == ("won" if summary["winner"] == "white" else "lost")
    assert max(summary["score"].values()) >= 3
    assert summary["started_at"] == "2026-12-24T12:00:00Z"
    assert summary["finished_at"] == "2026-12-24T12:30:00Z"


@run_async
async def test_the_cursor_pages_the_history_to_its_end(
    harness: Harness, client: TestClient
) -> None:
    matches = []
    for _ in range(5):
        matches.append(await harness.hot_seat())
        harness.clock.advance(timedelta(minutes=1))

    pages = []
    cursor = None
    while True:
        response = client.get(
            HISTORY, params={"limit": 2} | ({"cursor": cursor} if cursor else {})
        )
        assert response.status_code == 200
        page = response.json()
        pages.append([summary["match_id"] for summary in page["matches"]])
        cursor = page["next_cursor"]
        if cursor is None:
            break

    newest_first = list(reversed(matches))
    assert pages == [newest_first[:2], newest_first[2:4], newest_first[4:]]


@run_async
async def test_a_guest_lists_only_its_own_matches(
    harness: Harness, client: TestClient
) -> None:
    await harness.hot_seat()
    bob = client_for(api_for(harness))
    await sign_in_here(harness, BOB, bob)

    assert bob.get(HISTORY).json() == {"matches": [], "next_cursor": None}
    assert len(client.get(HISTORY).json()["matches"]) == 1


def test_the_history_needs_a_session(harness: Harness) -> None:
    response = client_for(api_for(harness)).get(HISTORY)

    assert response.status_code == 401
    assert response.json()["code"] == "NOT_AUTHENTICATED"


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"limit": "many"},
        {"cursor": ""},
        {"cursor": "not a cursor!"},
        {"cursor": "bm9wZQ"},
        {"cursor": "x" * 201},
    ],
    ids=["zero", "too-many", "not-a-number", "empty", "not-base64", "garbage", "long"],
)
def test_an_invalid_page_request_is_refused(
    client: TestClient, params: dict[str, Any]
) -> None:
    response = client.get(HISTORY, params=params)

    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_MESSAGE"


# --------------------------------------------------------------------- the replay


@run_async
async def test_a_replay_ends_with_the_match_the_snapshot_serves(
    harness: Harness, client: TestClient
) -> None:
    match = await finished_match_against_the_bot(harness)
    snapshot = client.get(f"/api/v1/matches/{match}").json()

    frames: list[dict[str, Any]] = []
    after = 0
    while True:
        response = client.get(replay_of(match), params={"after": after, "limit": 500})
        assert response.status_code == 200
        replay = wire.MatchReplay.model_validate_json(response.text)
        frames += response.json()["frames"]
        if replay.next_after is None:
            break
        after = replay.next_after

    assert [frame["seq"] for frame in frames] == list(range(1, snapshot["seq"] + 1))
    assert frames[0]["event"]["type"] == "match_created"
    assert frames[-1]["event"]["type"] == "match_won"
    assert frames[-1]["state"] == snapshot["state"]
    assert replay.version == snapshot["seq"]
    assert replay.status == "finished"
    assert replay.seats == wire.SeatsView.model_validate(snapshot["seats"])
    assert replay.settings == wire.SettingsView.model_validate(
        snapshot["state"]["settings"]
    )


@run_async
async def test_a_replay_is_paged_by_after_and_limit(
    harness: Harness, client: TestClient
) -> None:
    match = await finished_match_against_the_bot(harness)

    first = client.get(replay_of(match), params={"limit": FRAME_SIZE}).json()
    second = client.get(
        replay_of(match), params={"after": first["next_after"], "limit": FRAME_SIZE}
    ).json()
    beyond = client.get(replay_of(match), params={"after": first["version"]}).json()

    assert [frame["seq"] for frame in first["frames"]] == [1, 2, 3]
    assert first["next_after"] == 3
    assert [frame["seq"] for frame in second["frames"]] == [4, 5, 6]
    assert beyond["frames"] == []
    assert beyond["next_after"] is None


@run_async
async def test_a_match_in_progress_replays_the_events_so_far(
    harness: Harness, client: TestClient
) -> None:
    match = await harness.hot_seat()

    replay = client.get(replay_of(match)).json()

    assert replay["status"] == "in_progress"
    assert replay["version"] == 1
    assert [frame["event"]["type"] for frame in replay["frames"]] == ["match_created"]
    assert replay["next_after"] is None


@run_async
async def test_only_the_holder_of_a_seat_replays_a_match(
    harness: Harness, client: TestClient
) -> None:
    match = await harness.hot_seat()
    other = client_for(api_for(harness))
    await sign_in_here(harness, BOB, other)

    response = other.get(replay_of(match))

    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"
    assert client.get(replay_of(match)).status_code == 200


def test_a_replay_of_an_unknown_match_is_not_found(client: TestClient) -> None:
    response = client.get(replay_of("nope"))

    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"


def test_a_replay_needs_a_session(harness: Harness) -> None:
    response = client_for(api_for(harness)).get(replay_of("match-1"))

    assert response.status_code == 401


@pytest.mark.parametrize(
    "params",
    [{"after": -1}, {"limit": 0}, {"limit": 501}, {"after": "x"}, {"limit": "x"}],
)
def test_an_invalid_replay_page_is_refused(
    client: TestClient, params: dict[str, Any]
) -> None:
    response = client.get(replay_of("match-1"), params=params)

    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_MESSAGE"


def test_a_match_id_that_is_not_an_identifier_is_refused(client: TestClient) -> None:
    assert client.get(replay_of("a b")).status_code == 422


def read_whole_replay(client: TestClient, match: str) -> list[dict[str, Any]]:
    """Read every page of a replay, checking each against the wire's model."""
    frames: list[dict[str, Any]] = []
    after = 0
    while True:
        response = client.get(replay_of(match), params={"after": after, "limit": 500})
        assert response.status_code == 200
        replay = wire.MatchReplay.model_validate_json(response.text)
        frames += response.json()["frames"]
        if replay.next_after is None:
            return frames
        after = replay.next_after


@run_async
async def test_a_replay_carries_the_analysis_of_each_frame_that_shows_a_position() -> (
    None
):
    harness = Harness(dice=SeededDiceSource(2026), analyser=RecordingAnalyser())
    alice = client_for(api_for(harness))
    await sign_in_here(harness, ALICE, alice)
    match = await finished_match_against_the_bot(harness)
    winner = alice.get(f"/api/v1/matches/{match}").json()["state"]["winner"]

    frames = read_whole_replay(alice, match)

    assert frames[0]["event"]["type"] == "match_created"
    assert [frame["analysis"] for frame in frames[:2]] == [None, None]
    assert frames[2]["analysis"] is not None
    assert frames[-1]["event"]["type"] == "match_won"
    ending = frames[-1]["analysis"][winner]
    assert (ending["win"], ending["equity"] > 0) == (1.0, True)
    other = "black" if winner == "white" else "white"
    assert frames[-1]["analysis"][other]["win"] == 0.0
    starts = [frame for frame in frames if frame["event"]["type"] == "game_started"]
    assert starts
    assert all(frame["analysis"] is None for frame in starts)


@run_async
async def test_an_analyser_that_cannot_answer_leaves_the_replay_as_it_was() -> None:
    harness = Harness(
        dice=SeededDiceSource(2026), analyser=RecordingAnalyser(answers=False)
    )
    alice = client_for(api_for(harness))
    await sign_in_here(harness, ALICE, alice)
    match = await finished_match_against_the_bot(harness)

    frames = read_whole_replay(alice, match)

    assert frames[-1]["event"]["type"] == "match_won"
    assert all(frame["analysis"] is None for frame in frames)
