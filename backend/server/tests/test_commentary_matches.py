"""Commentary through the whole server: the socket, the store, the replay (BG-66, I001).

Whole exhibitions run in the real server over an in-memory database, as the arena runs
them: two Claude bots over a fake client, a network bot against the Random bot in a real
pool, and two silent bots. A watcher hears what the bots say with each event, in order,
the store keeps it beside the event, the replay shows it on the same frames, and a
reconnect is told what it missed. No test reaches the network.
"""

import re
from typing import Final

from ai_test_claude import LastPlayClaude
from fastapi.testclient import TestClient
from server_arena_app import (
    ARENA,
    ArenaApp,
    an_exhibition,
    hello_frame,
    is_event_of,
    sign_in,
    until_finished,
    watch,
)

from backgammon_protocol import CommentaryView, EventMessage
from backgammon_server.application import MatchId
from backgammon_server.infrastructure.settings import Settings

OPUS: Final = "bot-claude-opus-5-5"
HAIKU: Final = "bot-claude-haiku-5-5"
MATCHES: Final = "/api/v1/matches"
LAST_BUT_NOT_LEAST: Final = "Last but not least."


def heard(client: TestClient, match: str, *, after: int = 0) -> list[EventMessage]:
    """What a watcher is sent of an exhibition from ``after`` to the match's end."""
    with watch(client, match) as watcher:
        watcher.send(hello_frame(after))
        messages = watcher.receive_until(is_event_of("match_won"))
    return [message for message in messages if isinstance(message, EventMessage)]


def stored_commentary(served: ArenaApp, match: str) -> list[CommentaryView]:
    """Every line the store keeps for a match, as the wire writes it."""
    import asyncio  # noqa: PLC0415

    async def read() -> list[CommentaryView]:
        async with served.database.unit_of_work() as uow:
            log = await uow.matches.events(MatchId(match))
        return [
            CommentaryView(
                seq=line.seq,
                author=line.author,
                side=line.side.value,
                kind=line.kind,
                text=line.text,
            )
            for event in log
            for line in event.commentary
        ]

    return asyncio.run(read())


def replayed(client: TestClient, match: str) -> list[dict[str, object]]:
    """The frames of the match's replay, as the REST API writes them."""
    response = client.get(f"{MATCHES}/{match}/replay", params={"limit": 500})
    assert response.status_code == 200, response.text
    frames = response.json()["frames"]
    assert isinstance(frames, list)
    return frames


def test_a_watcher_hears_what_two_claudes_say_and_the_replay_and_store_agree() -> None:
    client_of_claude = LastPlayClaude()
    served = ArenaApp(
        settings=Settings(arena_pace=0.01),
        real_seats=True,
        claude_client=client_of_claude,
    )
    with served.client() as client:
        sign_in(client)
        match = client.post(ARENA, json=an_exhibition(OPUS, HAIKU)).json()["match_id"]
        sign_in(client)  # another guest watches, live then
        events = heard(client, match)
        until_finished(client, match)
        frames = replayed(client, match)
        stored = stored_commentary(served, match)

    said = [line for event in events for line in event.commentary]
    assert said == stored
    assert len(said) == len(client_of_claude.requests) > 0
    assert {(line.author, line.side) for line in said} == {
        (OPUS, "white"),
        (HAIKU, "black"),
    }
    assert {(line.kind, line.text) for line in said} == {
        ("comment", LAST_BUT_NOT_LEAST)
    }
    for event in events:  # every line comes with the play it belongs to
        assert all(line.seq == event.seq for line in event.commentary)
        if event.commentary:
            assert event.event.type == "play_made"
            assert event.commentary[0].side == event.event.side
    assert [frame["seq"] for frame in frames] == [event.seq for event in events]
    assert [frame["commentary"] for frame in frames] == [
        [line.model_dump(mode="json") for line in event.commentary] for event in events
    ]


def test_a_reconnect_with_its_last_seq_gets_the_commentary_of_what_it_missed() -> None:
    served = ArenaApp(
        settings=Settings(arena_pace=0), real_seats=True, claude_client=LastPlayClaude()
    )
    with served.client() as client:
        sign_in(client)
        match = client.post(ARENA, json=an_exhibition(OPUS, HAIKU)).json()["match_id"]
        until_finished(client, match)
        sign_in(client)
        whole = heard(client, match)
        commented = [event.seq for event in whole if event.commentary]
        assert len(commented) >= 2
        seen = commented[0]
        again = heard(client, match, after=seen)

    assert [event.seq for event in again] == [
        event.seq for event in whole if event.seq > seen
    ]
    assert [event.commentary for event in again] == [
        event.commentary for event in whole if event.seq > seen
    ]
    assert seen not in {event.seq for event in again}
    assert commented[1] in {event.seq for event in again if event.commentary}


def test_the_network_bots_say_their_own_numbers_and_the_random_bot_says_nothing() -> (
    None
):
    served = ArenaApp(settings=Settings(arena_pace=0), real_seats=True)
    with served.client() as client:
        sign_in(client)
        match = client.post(
            ARENA, json=an_exhibition("bot-td-0ply", "bot-random", length=1)
        ).json()["match_id"]
        until_finished(client, match)
        sign_in(client)
        events = heard(client, match)
        frames = replayed(client, match)

    said = [line for event in events for line in event.commentary]
    assert said
    assert {(line.author, line.side, line.kind) for line in said} == {
        ("bot-td-0ply", "white", "analysis")
    }
    template = re.compile(r"TD 0-ply: wins \d{1,3}%, gammon \d{1,3}%")
    assert all(template.fullmatch(line.text) for line in said)
    assert sum(1 for frame in frames if frame["commentary"]) == len(said)


def test_bots_that_do_not_comment_leave_the_commentary_empty_everywhere() -> None:
    served = ArenaApp(settings=Settings(arena_pace=0))
    with served.client() as client:
        sign_in(client)
        match = client.post(ARENA, json=an_exhibition()).json()["match_id"]
        until_finished(client, match)
        sign_in(client)
        events = heard(client, match)
        frames = replayed(client, match)
        stored = stored_commentary(served, match)

    assert len(events) > 3
    assert all(event.commentary == () for event in events)
    assert all(frame["commentary"] == [] for frame in frames)
    assert stored == []
