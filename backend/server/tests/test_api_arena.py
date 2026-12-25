"""The arena's REST routes, through the real server (spec BG-67, I003).

``POST /api/v1/arena/matches`` starts an exhibition between two bots, which plays itself
to its end; ``GET /api/v1/arena/matches`` lists them; anyone with a session reads an
exhibition and its replay, and nobody another guest's own match. The limits and the
guards refuse a start with 409, the hourly count with 429.
"""

from server_arena_app import (
    ARENA,
    BROWSER,
    ArenaApp,
    an_exhibition,
    sign_in,
    until_finished,
)

from backgammon_server.infrastructure.settings import Settings
from backgammon_server.main import EXHIBITION_STARTS_PER_HOUR

MATCHES = "/api/v1/matches"


def test_a_guest_starts_an_exhibition_which_is_listed_and_plays_to_its_end() -> None:
    served = ArenaApp()
    with served.client() as client:
        guest = sign_in(client)

        response = client.post(ARENA, json=an_exhibition())

        assert response.status_code == 201
        line = response.json()
        assert response.headers["location"] == f"{MATCHES}/{line['match_id']}"
        assert (line["white"]["id"], line["black"]["id"]) == (
            "bot-random",
            "bot-heuristic",
        )
        assert line["format"] == {"type": "match", "length": 1}
        assert (line["paid"], line["white_difficulty"]) == (False, None)
        assert served.record(line["match_id"]).exhibition_by == guest

        over = until_finished(client, line["match_id"])

        assert over["winner"] in {"white", "black"}
        assert over["finished_at"] is not None
        assert client.get(ARENA).json()["matches"][0]["match_id"] == line["match_id"]


def test_anyone_with_a_session_reads_an_exhibition_and_its_replay() -> None:
    served = ArenaApp()
    with served.client() as client:
        sign_in(client)
        match = client.post(ARENA, json=an_exhibition()).json()["match_id"]
        until_finished(client, match)

        sign_in(client)  # another guest, holding no seat
        snapshot = client.get(f"{MATCHES}/{match}")
        replay = client.get(f"{MATCHES}/{match}/replay", params={"limit": 500})

    assert snapshot.status_code == 200
    assert snapshot.json()["state"]["phase"] == "match_over"
    assert replay.status_code == 200
    frames = replay.json()["frames"]
    assert frames[0]["event"]["type"] == "match_created"
    assert [frame["seq"] for frame in frames] == list(range(1, len(frames) + 1))


def test_nobody_else_reads_a_guests_own_match() -> None:
    served = ArenaApp()
    with served.client() as client:
        sign_in(client)
        own = client.post(
            MATCHES,
            json={
                "opponent": "bot-random",
                "format": {"type": "match", "length": 1},
                "difficulty": None,
            },
        ).json()["match_id"]

        sign_in(client)

        assert client.get(f"{MATCHES}/{own}").status_code == 403
        assert client.get(f"{MATCHES}/{own}/replay").status_code == 403


def test_a_guest_has_one_exhibition_at_a_time_and_the_arena_holds_two() -> None:
    served = ArenaApp(settings=Settings(arena_pace=0.05, arena_matches=2))
    with served.client() as client:
        sign_in(client)
        client.post(ARENA, json=an_exhibition(length=9))

        again = client.post(ARENA, json=an_exhibition(length=9))
        sign_in(client)
        second = client.post(ARENA, json=an_exhibition(length=9))
        sign_in(client)
        third = client.post(ARENA, json=an_exhibition(length=9))

    assert again.status_code == 409
    assert again.json()["code"] == "LIMIT_REACHED"
    assert second.status_code == 201
    assert third.status_code == 409
    assert "already holds 2 exhibitions" in third.json()["message"]


def test_an_arena_set_to_no_match_is_closed() -> None:
    served = ArenaApp(settings=Settings(arena_matches=0))
    with served.client() as client:
        sign_in(client)

        response = client.post(ARENA, json=an_exhibition())

    assert response.status_code == 409
    assert response.json()["code"] == "LIMIT_REACHED"
    assert "the arena is closed" in response.json()["message"]


def test_a_bot_the_catalogue_does_not_know_is_422_not_found() -> None:
    served = ArenaApp()
    with served.client() as client:
        sign_in(client)

        response = client.post(ARENA, json=an_exhibition(white="bot-nope"))

    assert response.status_code == 422
    assert response.json()["code"] == "NOT_FOUND"


def test_a_body_that_is_not_an_exhibition_is_422_invalid_message() -> None:
    served = ArenaApp()
    with served.client() as client:
        sign_in(client)
        body = an_exhibition()
        del body["black"]

        missing = client.post(ARENA, json=body)
        brutal = client.post(ARENA, json=an_exhibition(white_difficulty="brutal"))
        too_many = client.get(ARENA, params={"limit": 51})
        none = client.get(ARENA, params={"limit": 0})

    assert [r.status_code for r in (missing, brutal, too_many, none)] == [422] * 4
    assert {r.json()["code"] for r in (missing, brutal, too_many, none)} == {
        "INVALID_MESSAGE"
    }


def test_without_a_session_the_arena_answers_401() -> None:
    served = ArenaApp()
    with served.client() as client:
        post = client.post(ARENA, json=an_exhibition())
        get = client.get(ARENA)

    assert (post.status_code, get.status_code) == (401, 401)
    assert {post.json()["code"], get.json()["code"]} == {"NOT_AUTHENTICATED"}


def test_a_page_of_another_origin_cannot_start_one_with_a_guests_cookie() -> None:
    served = ArenaApp()
    with served.client() as client:
        sign_in(client)

        refused = client.post(
            ARENA, json=an_exhibition(), headers={"Origin": "https://evil.example"}
        )
        allowed = client.post(ARENA, json=an_exhibition(), headers={"Origin": BROWSER})

    assert refused.status_code == 403
    assert refused.json()["code"] == "FORBIDDEN"
    assert allowed.status_code == 201


def test_the_hourly_count_of_starts_answers_429_with_retry_after() -> None:
    served = ArenaApp(settings=Settings(arena_pace=0.05, arena_matches=1))
    with served.client() as client:
        sign_in(client)
        answers = [
            client.post(ARENA, json=an_exhibition(length=9))
            for _ in range(EXHIBITION_STARTS_PER_HOUR + 1)
        ]

    assert [a.status_code for a in answers[:2]] == [201, 409]
    assert answers[-1].status_code == 429
    assert answers[-1].json()["code"] == "LIMIT_REACHED"
    assert int(answers[-1].headers["retry-after"]) > 0


def test_a_list_of_an_arena_where_nothing_played_is_empty_and_honours_its_limit() -> (
    None
):
    served = ArenaApp(settings=Settings(arena_pace=0.05, arena_matches=5))
    with served.client() as client:
        sign_in(client)
        empty = client.get(ARENA).json()
        for _ in range(2):
            client.post(ARENA, json=an_exhibition(length=9))
            sign_in(client)
        newest = client.get(ARENA, params={"limit": 1}).json()["matches"]
        both = client.get(ARENA).json()["matches"]

    assert empty == {"matches": []}
    assert len(newest) == 1
    assert both[0]["match_id"] == newest[0]["match_id"]
    assert len(both) == 2
