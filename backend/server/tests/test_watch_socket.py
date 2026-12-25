"""A watcher on an exhibition's socket, through the real server (spec BG-67, I002).

A session without a seat opens ``/ws/matches/{id}`` of an exhibition and says
``hello``: it gets ``welcome``, what it missed, the presence, then every event in order.
It cannot act: each command is refused with ``FORBIDDEN`` and nothing is applied. A
match that is no exhibition, a guessed id, a page of another origin and a connection
past the bounds are refused, each with its code. No test reaches the network.
"""

import time

import pytest
from server_arena_app import (
    ARENA,
    HEURISTIC_BOT_ID,
    ArenaApp,
    an_exhibition,
    hello_frame,
    is_event_of,
    sign_in,
    watch,
)
from server_sessions import GatedAgent
from server_sockets import command_id, ready, roll, submit_play
from starlette.websockets import WebSocketDisconnect

from backgammon_protocol import (
    ErrorMessage,
    EventMessage,
    OfferDoubleMessage,
    OfferResignMessage,
    PresenceMessage,
    RespondDoubleMessage,
    RespondResignMessage,
    SnapshotMessage,
    WelcomeMessage,
)
from backgammon_server.api.channels import TOO_MANY_WATCHERS
from backgammon_server.api.connection import CloseCode
from backgammon_server.application import UserId
from backgammon_server.infrastructure.settings import Settings
from backgammon_server.main import RANDOM_BOT_ID

MATCHES = "/api/v1/matches"
GATE_WAIT = 30.0


def gated() -> dict[UserId, GatedAgent]:
    """Agents that think until told to: the exhibition stops at its first decision."""
    return {RANDOM_BOT_ID: GatedAgent(), HEURISTIC_BOT_ID: GatedAgent()}


def until_thinking(agents: dict[UserId, GatedAgent]) -> None:
    """Wait until a gated agent has been asked, so that the match stands still."""
    deadline = time.monotonic() + GATE_WAIT
    while not any(agent.requests for agent in agents.values()):
        assert time.monotonic() < deadline, "no agent was asked to decide"
        time.sleep(0.01)


# --------------------------------------------------------------------- following


def test_a_watcher_follows_a_whole_exhibition_event_by_event() -> None:
    served = ArenaApp(settings=Settings(arena_pace=0.01))
    with served.client() as client:
        sign_in(client)
        match = client.post(ARENA, json=an_exhibition()).json()["match_id"]
        sign_in(client)  # another guest watches

        with watch(client, match) as watcher:
            watcher.send(hello_frame())
            heard = watcher.receive_until(is_event_of("match_won"))

        stored = served.events(match)

    assert isinstance(heard[0], WelcomeMessage)
    assert (heard[0].role, heard[0].perspective) == ("watcher", "white")
    assert (heard[0].white.id, heard[0].black.id) == ("bot-random", "bot-heuristic")
    assert {type(message) for message in heard} <= {
        WelcomeMessage,
        EventMessage,
        PresenceMessage,
        SnapshotMessage,
    }
    assert [type(message) for message in heard].count(PresenceMessage) == 1
    assert isinstance(heard[1], EventMessage)  # the catch-up comes before the presence
    seqs = [m.seq for m in heard if isinstance(m, EventMessage)]
    assert seqs == list(range(1, stored + 1))


def test_a_watcher_that_reconnects_with_its_last_seq_gets_only_what_is_newer() -> None:
    agents = gated()
    served = ArenaApp(agents=agents)
    with served.client() as client:
        sign_in(client)
        match = client.post(ARENA, json=an_exhibition(length=3)).json()["match_id"]
        until_thinking(agents)
        sign_in(client)

        with watch(client, match) as first:
            first.send(hello_frame())
            heard = first.receive_until(lambda m: isinstance(m, PresenceMessage))
        have = served.events(match)
        with watch(client, match) as second:
            second.send(hello_frame(have))
            second.send_text("not a message")
            after = second.receive_until(lambda m: isinstance(m, ErrorMessage))

    assert [type(m) for m in after] == [WelcomeMessage, PresenceMessage, ErrorMessage]
    assert after[-1].code == "INVALID_MESSAGE"  # type: ignore[union-attr]
    assert len([m for m in heard if isinstance(m, EventMessage)]) == have


# --------------------------------------------------------------------- acting


def test_every_command_a_watcher_sends_is_refused_and_nothing_is_applied() -> None:
    agents = gated()
    served = ArenaApp(agents=agents)
    with served.client() as client:
        sign_in(client)
        match = client.post(ARENA, json=an_exhibition(length=3)).json()["match_id"]
        until_thinking(agents)
        before = served.events(match)
        sign_in(client)
        commands = [
            roll(1),
            submit_play(1),
            ready(1),
            OfferDoubleMessage(type="offer_double", cmd_id=command_id(), turn_id=1),
            RespondDoubleMessage(
                type="respond_double", cmd_id=command_id(), turn_id=1, response="take"
            ),
            OfferResignMessage(
                type="offer_resign", cmd_id=command_id(), turn_id=1, level="single"
            ),
            RespondResignMessage(
                type="respond_resign", cmd_id=command_id(), turn_id=1, accept=True
            ),
        ]

        with watch(client, match) as watcher:
            watcher.send(hello_frame())
            watcher.receive_until(lambda m: isinstance(m, PresenceMessage))
            answers = []
            for command in commands:
                watcher.send(command)
                answers.append(watcher.receive())

        after = served.events(match)

    assert after == before
    assert all(isinstance(answer, ErrorMessage) for answer in answers)
    assert {answer.code for answer in answers if isinstance(answer, ErrorMessage)} == {
        "FORBIDDEN"
    }
    assert [
        answer.cmd_id for answer in answers if isinstance(answer, ErrorMessage)
    ] == [command.cmd_id for command in commands]


def test_a_command_before_hello_is_asked_for_hello_first() -> None:
    agents = gated()
    served = ArenaApp(agents=agents)
    with served.client() as client:
        sign_in(client)
        match = client.post(ARENA, json=an_exhibition()).json()["match_id"]
        sign_in(client)

        with watch(client, match) as watcher:
            watcher.send(roll(1))
            answer = watcher.receive()

    assert isinstance(answer, ErrorMessage)
    assert (answer.code, "has not said hello" in answer.message) == (
        "INVALID_MESSAGE",
        True,
    )


# --------------------------------------------------------------------- who may watch


def test_a_guests_own_match_is_never_watched_by_anyone_else() -> None:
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

        with watch(client, own) as stranger:
            code, reason = stranger.closed()

    assert code == CloseCode.FORBIDDEN
    assert reason == CloseCode.FORBIDDEN.reason


def test_a_guessed_or_malformed_match_id_has_no_watchers() -> None:
    served = ArenaApp()
    with served.client() as client:
        sign_in(client)

        with watch(client, "m-guess") as guessed:
            first = guessed.closed()
        with watch(client, "x" * 200) as long:
            second = long.closed()

    assert first[0] == second[0] == CloseCode.NOT_FOUND


def test_a_socket_without_a_session_is_refused_even_for_an_exhibition() -> None:
    served = ArenaApp()
    with served.client() as client:
        sign_in(client)
        match = client.post(ARENA, json=an_exhibition()).json()["match_id"]

        client.cookies.clear()

        with watch(client, match, cookie=False) as nobody:
            code, _ = nobody.closed()

    assert code == CloseCode.NOT_AUTHENTICATED


def test_a_page_of_another_origin_gets_no_socket_to_an_exhibition() -> None:
    served = ArenaApp()
    with served.client() as client:
        sign_in(client)
        match = client.post(ARENA, json=an_exhibition()).json()["match_id"]
        sign_in(client)

        with (
            pytest.raises(WebSocketDisconnect) as refused,
            watch(client, match, origin="https://evil.example"),
        ):
            pass

    assert refused.value.code == CloseCode.FORBIDDEN


def test_channels_without_watchers_refuse_a_stranger_to_an_exhibition() -> None:
    served = ArenaApp(watching=False)
    with served.client() as client:
        sign_in(client)
        match = client.post(ARENA, json=an_exhibition()).json()["match_id"]
        sign_in(client)

        with watch(client, match) as stranger:
            code, _ = stranger.closed()

    assert code == CloseCode.FORBIDDEN


# --------------------------------------------------------------------- the bounds


def test_a_match_has_so_many_watchers_and_no_more_until_one_leaves() -> None:
    agents = gated()
    served = ArenaApp(agents=agents, watchers_per_match=1)
    with served.client() as client:
        sign_in(client)
        match = client.post(ARENA, json=an_exhibition(length=3)).json()["match_id"]
        until_thinking(agents)
        sign_in(client)

        with watch(client, match) as first:
            first.send(hello_frame())
            assert isinstance(first.receive(), WelcomeMessage)
            with watch(client, match) as second:
                code, reason = second.closed()
        deadline = time.monotonic() + GATE_WAIT
        while True:  # the first one left: its place is free once the server notices
            with watch(client, match) as third:
                third.send(hello_frame())
                message = third.receive()
            if isinstance(message, WelcomeMessage) or time.monotonic() > deadline:
                break
            time.sleep(0.02)

    assert (code, reason) == (CloseCode.LIMIT_REACHED, TOO_MANY_WATCHERS)
    assert isinstance(message, WelcomeMessage)


def test_a_client_address_has_so_many_watchers_across_the_matches() -> None:
    agents = gated()
    served = ArenaApp(
        agents=agents,
        settings=Settings(arena_pace=0, arena_matches=2),
        watchers_per_client=1,
    )
    with served.client() as client:
        sign_in(client)
        one = client.post(ARENA, json=an_exhibition(length=3)).json()["match_id"]
        sign_in(client)
        two = client.post(ARENA, json=an_exhibition(length=3)).json()["match_id"]
        until_thinking(agents)

        with watch(client, one) as first:
            first.send(hello_frame())
            assert isinstance(first.receive(), WelcomeMessage)
            with watch(client, two) as second:
                code, reason = second.closed()

    assert (code, reason) == (CloseCode.LIMIT_REACHED, TOO_MANY_WATCHERS)
