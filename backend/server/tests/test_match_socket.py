"""The match channel end to end, through Starlette's ``TestClient`` (spec BG-24).

I001 to I012 and I015. Each test opens one client in a ``with`` block over a
``SocketRig``, signs users in, sets matches up in the app's event loop, and talks to
the socket as a browser would. Every frame the server sends is parsed with the
protocol, so each test also checks that the server speaks the contract.
"""

import functools
import logging
import random
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from server_builders import ADMIN, ALICE, BOB, MONEY_JACOBY, RANDOM
from server_fakes import ScriptedDice
from server_sessions import InstantAgent
from server_sockets import (
    BROWSER,
    Peer,
    SocketRig,
    answers,
    command_id,
    connect,
    decisions,
    hello,
    in_app,
    is_decision,
    is_presence,
    play_on,
    ready,
    roll,
    seqs,
    sign_in,
    submit_play,
    two_people,
)
from starlette.websockets import WebSocketDisconnect

from backgammon_ai.policies import RandomPolicy
from backgammon_engine import DieFace
from backgammon_protocol import (
    PROTOCOL_VERSION,
    AckMessage,
    DecisionRequiredMessage,
    ErrorMessage,
    EventMessage,
    HelloMessage,
    OfferDoubleMessage,
    PresenceMessage,
    ReadyMessage,
    SnapshotMessage,
)
from backgammon_server.api.app import create_api
from backgammon_server.api.connection import MAX_FRAME_SIZE, CloseCode
from backgammon_server.api.errors import INTERNAL_ERROR_MESSAGE
from backgammon_server.api.feed import REPLAY_LIMIT
from backgammon_server.api.sessions import SessionCookie
from backgammon_server.application import MAX_OPENING_ROLLS, MatchId, User
from backgammon_server.infrastructure.dice import SeededDiceSource

ONLINE = PresenceMessage(type="presence", white="online", black="online")
BLACK_AWAY = PresenceMessage(type="presence", white="online", black="offline")
WHITE_AWAY = PresenceMessage(type="presence", white="offline", black="online")

WHITE_OPENS: tuple[DieFace, DieFace] = (3, 1)
"""An opening roll that White wins, with 3-1."""


def a_hot_seat_match(client: TestClient, rig: SocketRig) -> MatchId:
    """Sign Alice in, and start a hot-seat match of hers."""
    sign_in(client, rig, ALICE)
    return in_app(client, rig.harness.hot_seat)


def probe(peer: Peer) -> ErrorMessage:
    """Send a frame the server can only refuse, and return its answer.

    The answer comes after everything queued for the socket before the frame: a probe
    shows that nothing else was.
    """
    peer.send_text("not json")
    answer = peer.receive()
    assert isinstance(answer, ErrorMessage), answer
    assert (answer.code, answer.cmd_id) == ("INVALID_MESSAGE", None)
    return answer


# --------------------------------------------------------------------- the handshake


@pytest.mark.parametrize("origin", ["https://evil.example", "null"])
def test_a_page_from_an_origin_off_the_allowlist_gets_no_socket(
    origin: str, caplog: pytest.LogCaptureFixture
) -> None:
    rig = SocketRig()
    with rig.client() as client:
        match = a_hot_seat_match(client, rig)

        with (
            caplog.at_level(logging.WARNING),
            pytest.raises(WebSocketDisconnect) as refused,
            connect(client, match, origin=origin),
        ):
            pass

    # The app closes the socket before accepting it, which ASGI servers answer with
    # HTTP 403: the page never gets a socket, and the code never reaches it.
    assert refused.value.code == CloseCode.FORBIDDEN
    assert f"a socket from origin {origin!r} was refused" in caplog.text


@pytest.mark.parametrize(
    "origin", [BROWSER, None], ids=["an-allowed-page", "no-origin"]
)
def test_an_allowed_page_and_a_client_without_an_origin_connect(
    origin: str | None,
) -> None:
    rig = SocketRig()
    with rig.client() as client:
        match = a_hot_seat_match(client, rig)

        with connect(client, match, origin=origin) as alice:
            alice.send(hello())
            first = alice.receive()

    assert isinstance(first, EventMessage)
    assert first.seq == 1


def test_a_socket_without_a_session_cookie_is_closed_as_not_authenticated() -> None:
    rig = SocketRig()
    with rig.client() as client:
        match = a_hot_seat_match(client, rig)

        with connect(client, match, user=None) as nobody:
            closed = nobody.closed()

    assert closed == (CloseCode.NOT_AUTHENTICATED, CloseCode.NOT_AUTHENTICATED.reason)


def test_an_unknown_session_is_not_authenticated() -> None:
    rig = SocketRig()
    with rig.client() as client:
        match = a_hot_seat_match(client, rig)

        with connect(client, match, user=BOB) as bob:
            closed = bob.closed()

    assert closed[0] == CloseCode.NOT_AUTHENTICATED


def test_an_expired_session_is_not_authenticated() -> None:
    rig = SocketRig()
    with rig.client() as client:
        match = a_hot_seat_match(client, rig)
        rig.harness.clock.advance(timedelta(days=2))

        with connect(client, match) as alice:
            closed = alice.closed()

    assert closed[0] == CloseCode.NOT_AUTHENTICATED


@pytest.mark.parametrize("match_id", ["m-9", "not*an*id", "x" * 65])
def test_a_match_that_does_not_exist_is_not_found(match_id: str) -> None:
    rig = SocketRig()
    with rig.client() as client:
        sign_in(client, rig, ALICE)

        with connect(client, match_id) as alice:
            closed = alice.closed()

    assert closed == (CloseCode.NOT_FOUND, CloseCode.NOT_FOUND.reason)


@pytest.mark.parametrize("stranger", [BOB, ADMIN], ids=["a-player", "an-admin"])
def test_whoever_holds_no_seat_is_forbidden(stranger: User) -> None:
    rig = SocketRig()
    with rig.client() as client:
        match = a_hot_seat_match(client, rig)
        sign_in(client, rig, stranger)

        with connect(client, match, user=stranger) as them:
            closed = them.closed()

    assert closed == (CloseCode.FORBIDDEN, CloseCode.FORBIDDEN.reason)


# --------------------------------------------------------------------- hello


def test_hello_replays_the_log_then_tells_the_presence_and_the_decision() -> None:
    rig = SocketRig()
    with rig.client() as client:
        match = a_hot_seat_match(client, rig)

        with connect(client, match) as alice:
            alice.send(hello())
            event, presence, decision = alice.receive_many(3)

    assert isinstance(event, EventMessage)
    assert (event.seq, event.event.type, event.state.phase) == (
        1,
        "match_created",
        "game_over",
    )
    assert presence == ONLINE
    assert isinstance(decision, DecisionRequiredMessage)
    assert (decision.turn_id, decision.side, decision.kind, decision.actions) == (
        1,
        "white",
        "next_game",
        ("ready",),
    )


def test_a_command_is_acknowledged_after_its_events_and_the_next_decision_follows() -> (
    None
):
    rig = SocketRig(dice=ScriptedDice(WHITE_OPENS))
    with rig.client() as client:
        match = a_hot_seat_match(client, rig)

        with connect(client, match) as alice:
            alice.send(hello())
            alice.receive_many(3)
            start = ready(turn_id=1)
            alice.send(start)
            answered = alice.read_until(answers(start.cmd_id))
            if not decisions(answered):
                answered += alice.read_until(is_decision)

    assert seqs(answered) == [2, 3]
    events = [message for message in answered if isinstance(message, EventMessage)]
    assert [event.event.type for event in events] == ["game_started", "opening_rolled"]
    ack = next(message for message in answered if isinstance(message, AckMessage))
    assert ack == AckMessage(type="ack", cmd_id=start.cmd_id, duplicate=False)
    assert answered.index(ack) > answered.index(events[-1])
    (decision,) = decisions(answered)
    assert (decision.turn_id, decision.side, decision.kind) == (3, "white", "play")
    assert decision.graph is not None
    assert decision.actions == ("submit_play", "offer_resign")


def test_a_later_hello_replays_what_followed_its_seq_and_the_decision_again() -> None:
    rig = SocketRig(dice=ScriptedDice(WHITE_OPENS))
    with rig.client() as client:
        match = a_hot_seat_match(client, rig)

        with connect(client, match) as alice:
            alice.send(hello())
            alice.receive_many(3)
            start = ready(turn_id=1)
            alice.send(start)
            alice.read_until(answers(start.cmd_id))
            alice.send(hello(last_seq=1))
            again = alice.read_until(is_decision)

    assert seqs(again) == [2, 3]
    assert again[2] == ONLINE
    (decision,) = decisions(again)
    assert (decision.turn_id, decision.kind) == (3, "play")


def test_a_hello_after_a_long_gap_gets_the_snapshot_and_up_to_200_events_replay() -> (
    None
):
    rig = SocketRig(dice=SeededDiceSource(11))
    with rig.client() as client:
        sign_in(client, rig, ALICE)
        match = in_app(client, functools.partial(rig.harness.hot_seat, MONEY_JACOBY))
        version = in_app(
            client,
            functools.partial(play_on, rig.harness, match, until=REPLAY_LIMIT + 5),
        )

        with connect(client, match) as alice:
            alice.send(hello())
            from_scratch = alice.receive_many(3)
            alice.send(hello(last_seq=version - REPLAY_LIMIT))
            replayed = alice.receive_many(REPLAY_LIMIT + 2)
            alice.send(hello(last_seq=version - REPLAY_LIMIT - 1))
            one_too_many = alice.receive_many(3)
            alice.send(hello(last_seq=version + 7))
            beyond = alice.receive_many(3)

    for answer in (from_scratch, one_too_many, beyond):
        snapshot, presence, decision = answer
        assert isinstance(snapshot, SnapshotMessage)
        assert (snapshot.snapshot.match_id, snapshot.snapshot.seq) == (match, version)
        assert presence == ONLINE
        assert isinstance(decision, DecisionRequiredMessage)
        assert decision.turn_id == version
    assert seqs(replayed) == list(range(version - REPLAY_LIMIT + 1, version + 1))
    assert replayed[-2:-1] == [ONLINE]
    assert is_decision(replayed[-1])


def test_a_hello_with_the_current_seq_replays_nothing() -> None:
    rig = SocketRig()
    with rig.client() as client:
        match = a_hot_seat_match(client, rig)

        with connect(client, match) as alice:
            alice.send(hello(last_seq=1))
            presence, decision = alice.receive_many(2)

    assert presence == ONLINE
    assert is_decision(decision)


def test_the_first_hello_starts_the_game_against_a_bot_live() -> None:
    bot = InstantAgent(RandomPolicy(random.Random(5)))  # noqa: S311 - seeded game play
    rig = SocketRig(dice=SeededDiceSource(5), agents={RANDOM.id: bot})
    with rig.client() as client:
        sign_in(client, rig, ALICE)
        match = in_app(client, rig.harness.against_bot)

        with connect(client, match) as alice:
            alice.send(hello())
            messages = alice.read_until(is_decision)

    presences = [message for message in messages if is_presence(message)]
    assert presences == [ONLINE]
    assert seqs(messages) == list(range(1, len(seqs(messages)) + 1))
    assert seqs(messages)[:3] == [1, 2, 3]
    (decision,) = decisions(messages)
    assert decision.side == "white"
    assert decision.turn_id == seqs(messages)[-1]


# --------------------------------------------------------------------- commands


def opened(alice: Peer, start: ReadyMessage | None = None) -> int:
    """Say hello in a new hot-seat match where White opens, start its first game with
    ``start``, and return the turn id of White's first play."""
    alice.send(hello())
    alice.receive_many(3)
    start = start or ready(turn_id=1)
    alice.send(start)
    answered = alice.read_until(answers(start.cmd_id))
    if not decisions(answered):
        answered += alice.read_until(is_decision)
    (decision,) = decisions(answered)
    return decision.turn_id


def test_a_command_sent_again_is_a_duplicate_and_changes_nothing() -> None:
    rig = SocketRig(dice=ScriptedDice(WHITE_OPENS))
    with rig.client() as client:
        match = a_hot_seat_match(client, rig)

        with connect(client, match) as alice:
            start = ready(turn_id=1)
            opened(alice, start)
            alice.send(start)
            again = alice.receive()
            probe(alice)
        log = in_app(client, rig.harness.log, match)

    assert again == AckMessage(type="ack", cmd_id=start.cmd_id, duplicate=True)
    assert [recorded.seq for recorded in log] == [1, 2, 3]


def test_a_command_for_a_decision_already_taken_is_a_stale_turn() -> None:
    rig = SocketRig(dice=ScriptedDice(WHITE_OPENS))
    with rig.client() as client:
        match = a_hot_seat_match(client, rig)

        with connect(client, match) as alice:
            opened(alice)
            late = roll(turn_id=1)
            alice.send(late)
            refused = alice.receive()

    assert isinstance(refused, ErrorMessage)
    assert (refused.cmd_id, refused.code) == (late.cmd_id, "STALE_TURN")
    assert "acts on turn 1, but the match is at turn 3" in refused.message


def test_an_action_the_rules_refuse_gets_the_engine_s_code() -> None:
    rig = SocketRig(dice=ScriptedDice(WHITE_OPENS))
    with rig.client() as client:
        match = a_hot_seat_match(client, rig)

        with connect(client, match) as alice:
            play_turn = opened(alice)
            double = OfferDoubleMessage(
                type="offer_double", cmd_id=command_id(), turn_id=play_turn
            )
            alice.send(double)
            wrong_phase = alice.receive()
            no_such_play = submit_play(play_turn, play_id=9_999)
            alice.send(no_such_play)
            unknown = alice.receive()

    assert isinstance(wrong_phase, ErrorMessage)
    assert (wrong_phase.cmd_id, wrong_phase.code) == (double.cmd_id, "WRONG_PHASE")
    assert isinstance(unknown, ErrorMessage)
    assert (unknown.cmd_id, unknown.code) == (no_such_play.cmd_id, "UNKNOWN_PLAY")


def test_a_command_that_fails_is_logged_and_answered_without_detail(
    caplog: pytest.LogCaptureFixture,
) -> None:
    tie: tuple[DieFace, DieFace] = (4, 4)
    rig = SocketRig(dice=ScriptedDice(*[tie] * MAX_OPENING_ROLLS))
    with rig.client() as client:
        match = a_hot_seat_match(client, rig)

        with connect(client, match) as alice:
            alice.send(hello())
            alice.receive_many(3)
            start = ready(turn_id=1)
            with caplog.at_level(logging.ERROR):
                alice.send(start)
                failed = alice.receive()
            probe(alice)

    assert failed == ErrorMessage(
        type="error",
        cmd_id=start.cmd_id,
        code="INTERNAL_ERROR",
        message=INTERNAL_ERROR_MESSAGE,
    )
    assert f"match {match}: a command of alice failed" in caplog.text


def test_a_command_before_hello_is_refused_and_not_run() -> None:
    rig = SocketRig(dice=ScriptedDice(WHITE_OPENS))
    with rig.client() as client:
        match = a_hot_seat_match(client, rig)

        with connect(client, match) as alice:
            early = ready(turn_id=1)
            alice.send(early)
            refused = alice.receive()
            alice.send(hello())
            after = alice.receive_many(3)
        log = in_app(client, rig.harness.log, match)

    assert isinstance(refused, ErrorMessage)
    assert (refused.cmd_id, refused.code) == (early.cmd_id, "INVALID_MESSAGE")
    assert "hello" in refused.message
    assert seqs(after) == [1]
    assert len(log) == 1


# --------------------------------------------------------------------- frames


@pytest.mark.parametrize(
    ("frame", "readable"),
    [
        ("not json", False),
        ("[1, 2]", False),
        ('{"type": "jump"}', False),
        ('{"type": "roll", "cmd_id": "01a2a7ec-2200-7000-8000-0000000000ff"}', True),
        (
            '{"type": "roll", "cmd_id": "01a2a7ec-2200-7000-8000-0000000000ff", '
            '"turn_id": "1"}',
            True,
        ),
    ],
)
def test_a_frame_that_is_no_client_message_is_refused_with_its_readable_id(
    frame: str, readable: bool
) -> None:
    rig = SocketRig()
    with rig.client() as client:
        match = a_hot_seat_match(client, rig)

        with connect(client, match) as alice:
            alice.send_text(frame)
            refused = alice.receive()
            alice.send(hello())
            after = alice.receive_many(3)

    assert isinstance(refused, ErrorMessage)
    assert refused.code == "INVALID_MESSAGE"
    assert refused.message.startswith("not a valid client message")
    expected = command_id(0xFF) if readable else None
    assert refused.cmd_id == expected
    assert seqs(after) == [1]


def test_a_binary_frame_of_json_is_read_like_text() -> None:
    rig = SocketRig()
    with rig.client() as client:
        match = a_hot_seat_match(client, rig)

        with connect(client, match) as alice:
            alice.send_bytes(hello().model_dump_json().encode())
            after = alice.receive_many(3)

    assert seqs(after) == [1]
    assert after[1:2] == [ONLINE]


def test_a_frame_longer_than_the_limit_closes_the_socket() -> None:
    rig = SocketRig()
    with rig.client() as client:
        match = a_hot_seat_match(client, rig)

        with connect(client, match) as alice:
            alice.send_text(" " * MAX_FRAME_SIZE)
            longest = alice.receive()
            alice.send_text(" " * (MAX_FRAME_SIZE + 1))
            closed = alice.closed()

    assert isinstance(longest, ErrorMessage)
    assert longest.code == "INVALID_MESSAGE"
    assert closed == (CloseCode.MESSAGE_TOO_BIG, CloseCode.MESSAGE_TOO_BIG.reason)


def test_a_hello_in_another_protocol_version_is_refused_then_the_socket_closes() -> (
    None
):
    rig = SocketRig()
    with rig.client() as client:
        match = a_hot_seat_match(client, rig)

        with connect(client, match) as alice:
            alice.send(hello(version=PROTOCOL_VERSION + 1))
            refused = alice.receive()
            closed = alice.closed()

    assert isinstance(refused, ErrorMessage)
    assert (refused.cmd_id, refused.code) == (None, "UNSUPPORTED_PROTOCOL_VERSION")
    assert (
        f"protocol version {PROTOCOL_VERSION}, not {PROTOCOL_VERSION + 1}"
        in refused.message
    )
    assert closed == (
        CloseCode.UNSUPPORTED_PROTOCOL_VERSION,
        CloseCode.UNSUPPORTED_PROTOCOL_VERSION.reason,
    )


# --------------------------------------------------------------------- two people


def test_only_the_acting_seat_hears_its_decision() -> None:
    rig = SocketRig(dice=ScriptedDice(WHITE_OPENS))
    with rig.client() as client:
        sign_in(client, rig, ALICE, BOB)
        match = in_app(client, two_people, rig.harness)

        with connect(client, match) as alice, connect(client, match, user=BOB) as bob:
            alice.send(hello())
            alice_first = alice.receive_many(3)
            bob.send(hello())
            bob_first = bob.receive_many(3)
            alice_hears_bob = alice.receive()
            start = ready(turn_id=1)
            alice.send(start)
            alice_after = alice.read_until(answers(start.cmd_id))
            if not decisions(alice_after):
                alice_after += alice.read_until(is_decision)
            bob_after = bob.receive_many(2)
            probe(bob)

    assert seqs(alice_first) == seqs(bob_first) == [1]
    assert (alice_first[1], bob_first[1], alice_hears_bob) == (
        BLACK_AWAY,
        ONLINE,
        ONLINE,
    )
    (white_ready,) = decisions(alice_first)
    (black_ready,) = decisions(bob_first)
    assert (white_ready.side, white_ready.kind) == ("white", "next_game")
    assert (black_ready.side, black_ready.kind) == ("black", "next_game")
    (play,) = decisions(alice_after)
    assert (play.side, play.kind, play.turn_id) == ("white", "play", 3)
    assert seqs(alice_after) == seqs(bob_after) == [2, 3]


def test_presence_follows_the_holders_connecting_and_leaving() -> None:
    rig = SocketRig()
    with rig.client() as client:
        sign_in(client, rig, ALICE, BOB)
        match = in_app(client, two_people, rig.harness)

        with connect(client, match, user=BOB) as bob:
            bob.send(hello())
            alone = bob.receive_many(3)[1]
            with connect(client, match) as alice:
                alice.send(hello())
                together = alice.receive_many(3)[1]
                bob_hears_alice = bob.receive()
            bob_hears_alice_leave = bob.receive()
            with connect(client, match, user=BOB) as second_tab:
                second_tab.send(hello())
                in_the_second_tab = second_tab.receive_many(3)[1]
                probe(bob)

    assert (alone, together, bob_hears_alice) == (WHITE_AWAY, ONLINE, ONLINE)
    assert bob_hears_alice_leave == WHITE_AWAY
    assert in_the_second_tab == WHITE_AWAY


def test_the_bot_s_seat_is_always_online() -> None:
    rig = SocketRig()
    with rig.client() as client:
        sign_in(client, rig, ALICE)
        match = in_app(client, rig.harness.against_bot)

        with connect(client, match) as alice:
            alice.send(hello(last_seq=1))
            presence = alice.read_until(is_presence)[-1]

    assert presence == ONLINE


# --------------------------------------------------------------------- shutdown


def test_closing_the_channels_closes_every_socket_and_refuses_new_ones() -> None:
    rig = SocketRig()

    async def close_the_channels() -> None:
        rig.channels.close()

    with rig.client() as client:
        match = a_hot_seat_match(client, rig)

        with connect(client, match) as alice:
            alice.send(hello())
            alice.receive_many(3)
            in_app(client, close_the_channels)
            closed = alice.closed()
        with connect(client, match) as late:
            refused = late.closed()

    restart = (CloseCode.SERVICE_RESTART, CloseCode.SERVICE_RESTART.reason)
    assert closed == refused == restart


@pytest.mark.parametrize("message", [ready(turn_id=1), hello()], ids=["ready", "hello"])
def test_a_frame_after_the_sessions_closed_closes_the_socket_for_a_restart(
    message: ReadyMessage | HelloMessage,
) -> None:
    rig = SocketRig()
    with rig.client() as client:
        match = a_hot_seat_match(client, rig)

        with connect(client, match) as alice:
            alice.send(hello())
            alice.receive_many(3)
            in_app(client, rig.match_sessions.close)
            alice.send(message)
            closed = alice.until_closed()

    assert closed == (CloseCode.SERVICE_RESTART, CloseCode.SERVICE_RESTART.reason)


def test_the_socket_leaves_the_openapi_document_as_it_was() -> None:
    rig = SocketRig()
    rest_only = create_api(
        rig, session_cookie=SessionCookie(secure=False), random_bot_id=RANDOM.id
    )

    document = rig.app.openapi()

    assert document == rest_only.openapi()
    assert not any(path.startswith("/ws") for path in document["paths"])
