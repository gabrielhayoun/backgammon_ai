"""The bot socket ``/ws/bot``, through Starlette's ``TestClient`` (spec BG-50, I005).

Each test opens one client in a ``with`` block over a ``BotApiRig``, has the operator's
use cases issue a token, and talks to the socket as a bot would, with its Bearer
token. Every frame the server sends is read with the protocol's bot parser.
"""

import json
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Final

import pytest
from fastapi.testclient import TestClient
from server_bot_api import (
    TO_THREE,
    BotApiRig,
    BotPeer,
    IssuedBot,
    a_double,
    an_answer,
    answers,
    bearer,
    bot_hello,
    connect_bot,
    envelope,
    is_decision,
    issued,
)
from server_builders import ALICE, RANDOM
from server_fakes import ScriptedDice
from server_sessions import GatedAgent, eventually
from server_sockets import command_id, in_app, roll

from backgammon_ai.decisions import Action, Decision
from backgammon_engine import PlayId
from backgammon_protocol import (
    PROTOCOL_VERSION,
    BotAckMessage,
    BotDecision,
    BotErrorMessage,
    MatchSnapshot,
)
from backgammon_server.api.bot_connection import REFUSED_BOT_REASON
from backgammon_server.api.connection import MAX_FRAME_SIZE, CloseCode
from backgammon_server.api.paths import BOT_PREFIX
from backgammon_server.api.sessions import SESSION_COOKIE_NAME
from backgammon_server.application import MatchId

BLACK_OPENS: Final = (1, 3)
"""An opening roll that Black, the Random bot, wins."""


def start(client: TestClient, bot: IssuedBot) -> MatchSnapshot:
    """Start a 3-point match against the Random bot, as the bot, over REST."""
    response = client.post(
        f"{BOT_PREFIX}/matches",
        json={"opponent": RANDOM.id, "format": TO_THREE},
        headers=bearer(bot.token),
    )
    assert response.status_code == 201, response.text
    return MatchSnapshot.model_validate_json(response.content)


def greeted(peer: BotPeer) -> BotDecision:
    """Say hello, and return the first decision the socket sends."""
    peer.send(bot_hello())
    decision = peer.read_until(is_decision)[-1]
    assert isinstance(decision, BotDecision)
    return decision


def refused_handshake(
    client: TestClient,
    token: str | None,
    *,
    headers: dict[str, str] | None = None,
    path: str = "/ws/bot",
) -> tuple[int, str]:
    """Open a bot socket and return the close the server answers it with."""
    with connect_bot(client, token, headers=headers, path=path) as peer:
        return peer.closed()


# --------------------------------------------------------------------- the handshake


@pytest.mark.parametrize(
    "authorization",
    [None, "Basic c3BhcnJpbmc=", "Bearer", "Bearer not-a-token"],
    ids=["none", "another-scheme", "no-token", "malformed"],
)
def test_a_socket_without_a_valid_token_is_closed_with_4401(
    authorization: str | None,
) -> None:
    rig = BotApiRig()
    headers = {} if authorization is None else {"authorization": authorization}
    with rig.client() as client:
        closed = refused_handshake(client, None, headers=headers)

    assert closed == (CloseCode.NOT_AUTHENTICATED, REFUSED_BOT_REASON)


def test_a_revoked_token_gets_no_socket() -> None:
    rig = BotApiRig()
    with rig.client() as client:
        bot = issued(client, rig)
        in_app(client, rig.revoke, bot.token)

        closed = refused_handshake(client, bot.token)

    assert closed[0] == CloseCode.NOT_AUTHENTICATED


def test_the_socket_ignores_cookies_and_the_query_string() -> None:
    rig = BotApiRig()
    with rig.client() as client:
        bot = issued(client, rig)
        session = in_app(client, rig.sign_in, ALICE)

        with_cookie = refused_handshake(
            client, None, headers={"cookie": f"{SESSION_COOKIE_NAME}={session}"}
        )
        with_query = refused_handshake(
            client, None, path=f"/ws/bot?token={bot.token}&access_token={bot.token}"
        )

    assert with_cookie[0] == with_query[0] == CloseCode.NOT_AUTHENTICATED


def test_the_match_socket_ignores_a_bot_s_token() -> None:
    rig = BotApiRig()
    with rig.client() as client:
        bot = issued(client, rig)
        match = start(client, bot)

        with client.websocket_connect(
            f"/ws/matches/{match.match_id}", headers=bearer(bot.token)
        ) as socket:
            message = socket.receive()

    assert message["type"] == "websocket.close"
    assert message["code"] == CloseCode.NOT_AUTHENTICATED


def test_a_handshake_past_the_token_s_rate_is_closed_with_4429() -> None:
    rig = BotApiRig(calls_per_minute=1)
    with rig.client() as client:
        bot = issued(client, rig)
        with connect_bot(client, bot.token):
            pass

        closed = refused_handshake(client, bot.token)

    assert closed == (CloseCode.LIMIT_REACHED, CloseCode.LIMIT_REACHED.reason)


def test_a_stopping_server_refuses_new_bot_sockets() -> None:
    rig = BotApiRig()
    with rig.client() as client:
        bot = issued(client, rig)
        rig.bots.close()

        closed = refused_handshake(client, bot.token)

    assert closed[0] == CloseCode.SERVICE_RESTART


# --------------------------------------------------------------------- hello


def test_hello_sends_the_decision_of_every_match_the_bot_plays() -> None:
    rig = BotApiRig(dice=ScriptedDice((3, 1), (3, 1)))
    with rig.client() as client:
        bot = issued(client, rig)
        first, second = start(client, bot), start(client, bot)

        with connect_bot(client, bot.token) as peer:
            peer.send(bot_hello())
            decisions = [peer.receive(), peer.receive()]

    assert {decision.match_id for decision in decisions if is_decision(decision)} == {
        first.match_id,
        second.match_id,
    }


def test_hello_names_a_version_the_server_speaks_or_the_socket_closes() -> None:
    rig = BotApiRig()
    with rig.client() as client:
        bot = issued(client, rig)

        with connect_bot(client, bot.token) as peer:
            peer.send(bot_hello(PROTOCOL_VERSION + 1))
            refused = peer.receive()
            peer.send_text("ignored: a close is queued")
            closed = peer.closed()

    assert isinstance(refused, BotErrorMessage)
    assert (refused.code, refused.match_id, refused.cmd_id) == (
        "UNSUPPORTED_PROTOCOL_VERSION",
        None,
        None,
    )
    assert closed == (
        CloseCode.UNSUPPORTED_PROTOCOL_VERSION,
        CloseCode.UNSUPPORTED_PROTOCOL_VERSION.reason,
    )


def test_a_second_hello_sends_the_pending_decisions_again() -> None:
    rig = BotApiRig(dice=ScriptedDice((3, 1)))
    with rig.client() as client:
        bot = issued(client, rig)
        start(client, bot)

        with connect_bot(client, bot.token) as peer:
            first = greeted(peer)
            again = greeted(peer)

    assert again == first


# --------------------------------------------------------------------- commands


def test_a_command_is_acknowledged_and_the_next_decision_follows_by_itself() -> None:
    rig = BotApiRig(dice=ScriptedDice((3, 1), (5, 2)))
    with rig.client() as client:
        bot = issued(client, rig)
        match = start(client, bot)

        with connect_bot(client, bot.token) as peer:
            play = greeted(peer)
            command = an_answer(play)
            peer.send(envelope(match.match_id, command))
            messages = peer.read_until(
                lambda message: (
                    isinstance(message, BotDecision) and message.turn_id > play.turn_id
                )
            )

    acks = [message for message in messages if isinstance(message, BotAckMessage)]
    assert acks == [
        BotAckMessage(
            type="ack", match_id=match.match_id, cmd_id=command.cmd_id, duplicate=False
        )
    ]
    following = messages[-1]
    assert isinstance(following, BotDecision)
    assert (following.match_id, following.kind) == (match.match_id, "turn")


def test_a_command_sent_again_is_a_duplicate_on_the_socket_and_over_rest() -> None:
    rig = BotApiRig(dice=ScriptedDice((3, 1)))
    with rig.client() as client:
        bot = issued(client, rig)
        match = start(client, bot)

        with connect_bot(client, bot.token) as peer:
            command = an_answer(greeted(peer))
            peer.send(envelope(match.match_id, command))
            peer.read_until(answers(command.cmd_id))
            peer.send(envelope(match.match_id, command))
            again = peer.read_until(answers(command.cmd_id))[-1]
        over_rest = client.post(
            f"{BOT_PREFIX}/matches/{match.match_id}/commands",
            content=command.model_dump_json(),
            headers={**bearer(bot.token), "content-type": "application/json"},
        )

    assert again == BotAckMessage(
        type="ack", match_id=match.match_id, cmd_id=command.cmd_id, duplicate=True
    )
    assert BotAckMessage.model_validate_json(over_rest.content).duplicate


def test_a_stale_command_and_an_illegal_one_get_their_codes() -> None:
    rig = BotApiRig(dice=ScriptedDice((3, 1)))
    with rig.client() as client:
        bot = issued(client, rig)
        match = start(client, bot)

        with connect_bot(client, bot.token) as peer:
            play = greeted(peer)
            late = roll(play.turn_id - 1)
            peer.send(envelope(match.match_id, late))
            stale = peer.read_until(answers(late.cmd_id))[-1]
            double = a_double(play)
            peer.send(envelope(match.match_id, double))
            illegal = peer.read_until(answers(double.cmd_id))[-1]

    assert isinstance(stale, BotErrorMessage)
    assert (stale.code, stale.match_id) == ("STALE_TURN", match.match_id)
    assert isinstance(illegal, BotErrorMessage)
    assert illegal.code == "WRONG_PHASE"


def test_a_command_for_another_s_match_is_forbidden() -> None:
    rig = BotApiRig(dice=ScriptedDice((3, 1)))
    with rig.client() as client:
        bot, other = issued(client, rig), issued(client, rig, "Other")
        match = start(client, bot)

        with connect_bot(client, other.token) as peer:
            peer.send(bot_hello())
            command = roll(1)
            peer.send(envelope(match.match_id, command))
            answer = peer.read_until(answers(command.cmd_id))[-1]

    assert isinstance(answer, BotErrorMessage)
    assert answer.code == "FORBIDDEN"


def test_a_command_before_hello_is_refused_and_not_run() -> None:
    rig = BotApiRig(dice=ScriptedDice((3, 1)))
    with rig.client() as client:
        bot = issued(client, rig)
        match = start(client, bot)

        with connect_bot(client, bot.token) as peer:
            command = roll(1)
            peer.send(envelope(match.match_id, command))
            answer = peer.receive()

    assert isinstance(answer, BotErrorMessage)
    assert (answer.code, answer.match_id, answer.cmd_id) == (
        "INVALID_MESSAGE",
        match.match_id,
        command.cmd_id,
    )
    assert "hello" in answer.message


def test_a_frame_that_is_no_bot_message_is_refused_with_its_readable_ids() -> None:
    rig = BotApiRig()
    with rig.client() as client:
        bot = issued(client, rig)
        cmd_id = command_id()

        with connect_bot(client, bot.token) as peer:
            peer.send_text(
                json.dumps(
                    {
                        "type": "command",
                        "match_id": "m-1",
                        "command": {"type": "roll", "cmd_id": str(cmd_id)},
                    }
                )
            )
            readable = peer.receive()
            peer.send_text("not json")
            unreadable = peer.receive()

    assert isinstance(readable, BotErrorMessage)
    assert (readable.code, readable.match_id, readable.cmd_id) == (
        "INVALID_MESSAGE",
        "m-1",
        cmd_id,
    )
    assert isinstance(unreadable, BotErrorMessage)
    assert (unreadable.match_id, unreadable.cmd_id) == (None, None)


def test_a_frame_longer_than_the_limit_closes_the_socket() -> None:
    rig = BotApiRig()
    with rig.client() as client:
        bot = issued(client, rig)

        with connect_bot(client, bot.token) as peer:
            peer.send_text("x" * (MAX_FRAME_SIZE + 1))
            closed = peer.closed()

    assert closed[0] == CloseCode.MESSAGE_TOO_BIG


def test_a_command_past_the_token_s_rate_is_refused_with_its_wait() -> None:
    rig = BotApiRig(dice=ScriptedDice((3, 1)), calls_per_minute=2)
    with rig.client() as client:
        bot = issued(client, rig)
        response = client.post(
            f"{BOT_PREFIX}/matches",
            json={"opponent": RANDOM.id, "format": TO_THREE},
            headers=bearer(bot.token),
        )
        match = MatchSnapshot.model_validate_json(response.content)
        rig.harness.clock.advance(timedelta(seconds=61))

        with connect_bot(client, bot.token) as peer:
            play = greeted(peer)
            command = an_answer(play)
            peer.send(envelope(match.match_id, command))
            refused = peer.read_until(answers(command.cmd_id))[-1]
            peer.send(bot_hello())
            hello_refused = peer.receive()
        _, version = in_app(client, rig.harness.current, MatchId(match.match_id))

    assert isinstance(refused, BotErrorMessage)
    assert (refused.code, refused.match_id, refused.retry_after) == (
        "LIMIT_REACHED",
        match.match_id,
        60,
    )
    assert isinstance(hello_refused, BotErrorMessage)
    assert (hello_refused.code, hello_refused.match_id) == ("LIMIT_REACHED", None)
    assert version == play.turn_id


# --------------------------------------------------------------------- revocation


def test_a_command_after_a_revocation_closes_the_socket_and_is_never_applied() -> None:
    rig = BotApiRig(dice=ScriptedDice((3, 1)))
    with rig.client() as client:
        bot = issued(client, rig)
        match = start(client, bot)

        with connect_bot(client, bot.token) as peer:
            play = greeted(peer)
            in_app(client, rig.revoke, bot.token)
            peer.send(envelope(match.match_id, an_answer(play)))
            closed = peer.until_closed()

        _, version = in_app(client, rig.harness.current, MatchId(match.match_id))

    assert closed == (CloseCode.NOT_AUTHENTICATED, REFUSED_BOT_REASON)
    assert version == play.turn_id


def test_a_silent_socket_of_a_revoked_token_is_closed_by_the_check() -> None:
    rig = BotApiRig(token_check_interval=0.01)
    with rig.client() as client:
        bot = issued(client, rig)

        with connect_bot(client, bot.token) as peer:
            peer.send(bot_hello())
            in_app(client, rig.revoke, bot.token)
            closed = peer.until_closed()

    assert closed == (CloseCode.NOT_AUTHENTICATED, REFUSED_BOT_REASON)


def test_a_live_token_s_socket_stays_open_through_its_checks() -> None:
    gated = GatedAgent()
    rig = BotApiRig(
        dice=ScriptedDice(BLACK_OPENS),
        agents={RANDOM.id: gated},
        token_check_interval=0.01,
    )
    with rig.client() as client:
        bot = issued(client, rig)
        match = start(client, bot)

        with connect_bot(client, bot.token) as peer:
            peer.send(bot_hello())

            async def answer() -> None:
                gated.answer(Decision(action=Action.PLAY, play_id=PlayId(0)))

            in_app(client, wait_then, gated, answer)
            decision = peer.read_until(is_decision)[-1]

    assert isinstance(decision, BotDecision)
    assert (decision.match_id, decision.kind) == (match.match_id, "turn")


# --------------------------------------------------------------------- shutdown


def test_closing_the_bot_channels_closes_every_socket_for_a_restart() -> None:
    rig = BotApiRig()
    with rig.client() as client:
        bot = issued(client, rig)

        with connect_bot(client, bot.token) as peer:
            peer.send(bot_hello())
            in_app(client, eventually, lambda: rig.bots.feed.followed(bot.user_id) == 1)
            rig.bots.close()
            closed = peer.until_closed()

    assert closed[0] == CloseCode.SERVICE_RESTART
    assert rig.bots.feed.followed(bot.user_id) == 0


def test_a_command_after_the_sessions_closed_closes_the_socket_for_a_restart() -> None:
    rig = BotApiRig(dice=ScriptedDice((3, 1)))
    with rig.client() as client:
        bot = issued(client, rig)
        match = start(client, bot)

        with connect_bot(client, bot.token) as peer:
            play = greeted(peer)
            in_app(client, rig.match_sessions.close)
            peer.send(envelope(match.match_id, an_answer(play)))
            closed = peer.until_closed()

    assert closed[0] == CloseCode.SERVICE_RESTART


def test_a_hello_after_the_sessions_closed_closes_the_socket_for_a_restart() -> None:
    rig = BotApiRig(dice=ScriptedDice((3, 1)))
    with rig.client() as client:
        bot = issued(client, rig)
        start(client, bot)

        with connect_bot(client, bot.token) as peer:
            in_app(client, rig.match_sessions.close)
            peer.send(bot_hello())
            closed = peer.until_closed()

    assert closed[0] == CloseCode.SERVICE_RESTART


def test_a_client_that_leaves_ends_its_socket_quietly() -> None:
    rig = BotApiRig()
    with rig.client() as client:
        bot = issued(client, rig)

        with connect_bot(client, bot.token) as peer:
            peer.send(bot_hello())
            assert len(tuple(rig.bots.connections)) == 1

        assert tuple(rig.bots.connections) == ()


async def wait_then(gated: GatedAgent, then: Callable[[], Awaitable[None]]) -> None:
    """Wait until the gated agent is asked, then run ``then``."""
    await eventually(lambda: gated.waiting is not None)
    await then()
