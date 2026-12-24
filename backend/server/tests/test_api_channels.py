"""The hub of match channels: presence, deliveries nobody follows, failed handshakes.

Spec BG-24, U008 and U010. Routing between connections is shown end to end in
``test_match_socket.py``; these are the hub's other duties.
"""

import logging

import pytest
from server_builders import ALICE, BOB, FIVE_POINTS, RANDOM, principal
from server_fakes import ScriptedDice
from server_sockets import (
    SocketRig,
    connect,
    decisions,
    hello,
    in_app,
    is_decision,
    seqs,
    sign_in,
)

from backgammon_protocol import PresenceMessage, PresenceStatus
from backgammon_server.api.channels import presence_of
from backgammon_server.api.connection import CloseCode
from backgammon_server.application import (
    CmdId,
    GetParticipation,
    HotSeat,
    MatchId,
    NewMatch,
    Participation,
    Player,
    Principal,
    StartNextGame,
    TurnCommand,
    TurnId,
    UserId,
)

ALICE_PLAYER = Player.of(ALICE)
BOB_PLAYER = Player.of(BOB)
RANDOM_PLAYER = Player.of(RANDOM)


@pytest.mark.parametrize(
    ("white", "black", "connected", "white_status", "black_status"),
    [
        (ALICE_PLAYER, BOB_PLAYER, (), "offline", "offline"),
        (ALICE_PLAYER, BOB_PLAYER, (ALICE.id,), "online", "offline"),
        (ALICE_PLAYER, BOB_PLAYER, (BOB.id, ALICE.id), "online", "online"),
        (ALICE_PLAYER, RANDOM_PLAYER, (), "offline", "online"),
        (RANDOM_PLAYER, ALICE_PLAYER, (ALICE.id,), "online", "online"),
        (ALICE_PLAYER, ALICE_PLAYER, (ALICE.id,), "online", "online"),
        (ALICE_PLAYER, ALICE_PLAYER, (UserId("eve"),), "offline", "offline"),
    ],
    ids=[
        "nobody",
        "white",
        "both",
        "a-bot-is-always-there",
        "a-bot-and-its-person",
        "hot-seat",
        "a-stranger-counts-for-nothing",
    ],
)
def test_a_seat_is_online_when_its_player_is_connected_or_is_a_bot(
    white: Player,
    black: Player,
    connected: tuple[UserId, ...],
    white_status: PresenceStatus,
    black_status: PresenceStatus,
) -> None:
    assert presence_of(white, black, connected) == PresenceMessage(
        type="presence", white=white_status, black=black_status
    )


def test_what_happened_before_anyone_connected_arrives_through_the_catch_up() -> None:
    rig = SocketRig(dice=ScriptedDice((3, 1)))
    alice = principal(ALICE)
    with rig.client() as client:
        sign_in(client, rig, ALICE)
        started = in_app(
            client,
            rig.start_match.execute,
            alice,
            NewMatch(settings=FIVE_POINTS, opponent=HotSeat()),
        )
        start = TurnCommand(
            match_id=started.match_id,
            cmd_id=CmdId("before-anyone-connected"),
            turn_id=TurnId(1),
            action=StartNextGame(),
        )
        in_app(client, rig.match_sessions.submit, alice, start)

        with connect(client, started.match_id) as peer:
            peer.send(hello())
            messages = peer.read_until(is_decision)

    assert seqs(messages) == [1, 2, 3]
    (decision,) = decisions(messages)
    assert (decision.turn_id, decision.side, decision.kind) == (3, "white", "play")


class BrokenParticipation(GetParticipation):
    """Finds no place for anyone: the store behind it is broken."""

    async def execute(self, principal: Principal, match_id: MatchId) -> Participation:
        msg = f"cannot seat {principal.user_id} in {match_id}: the store is on fire"
        raise RuntimeError(msg)


def test_a_handshake_that_fails_is_logged_and_closed_as_an_internal_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    rig = SocketRig()
    with rig.client() as client:
        sign_in(client, rig, ALICE)
        match = in_app(client, rig.harness.hot_seat)
        rig.get_participation = BrokenParticipation(
            unit_of_work=rig.harness.unit_of_work
        )

        with caplog.at_level(logging.ERROR), connect(client, match) as alice:
            closed = alice.closed()

    assert closed == (CloseCode.INTERNAL_ERROR, CloseCode.INTERNAL_ERROR.reason)
    assert "a socket could not be admitted" in caplog.text
    assert "the store is on fire" in caplog.text
