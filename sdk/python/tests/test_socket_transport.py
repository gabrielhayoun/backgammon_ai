"""The bot socket's transport, against a scripted server over real frames (U004)."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from http import HTTPStatus

import pytest
from sdk_builders import MATCH, ack, decision, error, play_command, roll
from sdk_rest import TOKEN
from sdk_socket import BrokenConnection, ScriptedSocket, Session, broken_connector
from websockets.asyncio.server import ServerConnection
from websockets.http11 import Request, Response

from backgammon_bot.errors import (
    CommandRefusedError,
    ConnectionLostError,
    InvalidServerUrlError,
    ProtocolViolationError,
    TokenRejectedError,
    TooManyCallsError,
    UnsupportedVersionError,
)
from backgammon_bot.socket_transport import PROTOCOL_VERSION, SocketTransport
from backgammon_protocol import BotCommandMessage, CommandMessage, WireModel

pytestmark = pytest.mark.anyio

DECIDE = decision("turn", turn_id=1)


async def hello_then(session: Session) -> None:
    """Read the client's ``hello``, as every connection must begin."""
    await session.recv()


def serving(
    *steps: Callable[[Session], Awaitable[None]],
) -> Callable[[Session], Awaitable[None]]:
    """Return a script that reads the ``hello`` and then runs ``steps`` in order."""

    async def script(session: Session) -> None:
        await hello_then(session)
        for step in steps:
            await step(session)
        await session.until_closed()

    return script


def pushing(*frames: WireModel) -> Callable[[Session], Awaitable[None]]:
    """Return a step that sends the messages."""

    async def step(session: Session) -> None:
        await session.say(*frames)

    return step


def closing(code: int, reason: str = "") -> Callable[[Session], Awaitable[None]]:
    """Return a step that closes the socket with ``code``."""

    async def step(session: Session) -> None:
        await session.close(code, reason)

    return step


async def answering(session: Session) -> None:
    """Answer the next command with an ``ack``."""
    envelope = BotCommandMessage.model_validate_json(await session.recv())
    await session.say(ack(envelope.match_id, envelope.command.cmd_id))


def refusing(
    code: str, retry_after: int | None = None
) -> Callable[[Session], Awaitable[None]]:
    """Return a step that answers the next command with an ``error``."""

    async def step(session: Session) -> None:
        envelope = BotCommandMessage.model_validate_json(await session.recv())
        await session.say(
            error(code, cmd_id=envelope.command.cmd_id, retry_after=retry_after)
        )

    return step


async def opened(server: ScriptedSocket, ack_timeout: float = 30.0) -> SocketTransport:
    """Return a transport connected to the scripted server."""
    transport = SocketTransport(server.url, TOKEN, ack_timeout=ack_timeout)
    await transport.connect()
    return transport


# --------------------------------------------------------------------- connecting


async def test_a_socket_is_a_pushing_transport() -> None:
    assert SocketTransport("ws://127.0.0.1:1/ws/bot", TOKEN).pushes_decisions is True


async def test_connecting_presents_the_bearer_token_and_says_hello_with_version_2() -> (
    None
):
    async with ScriptedSocket(serving()) as server:
        transport = await opened(server)
        await asyncio.sleep(0.05)
        await transport.close()

    assert server.headers[0]["authorization"] == f"Bearer {TOKEN}"
    assert "cookie" not in server.headers[0]
    assert json.loads(server.received[0]) == {
        "type": "hello",
        "protocol_version": PROTOCOL_VERSION,
    }
    assert PROTOCOL_VERSION == 2


async def test_connecting_again_replaces_the_connection() -> None:
    async with ScriptedSocket(serving(pushing(DECIDE))) as server:
        transport = await opened(server)
        await transport.connect()

        assert await transport.receive() == (DECIDE,)
        await transport.close()
        assert server.connections == 2


async def test_a_server_nobody_listens_on_is_a_lost_connection() -> None:
    transport = SocketTransport("ws://127.0.0.1:1/ws/bot", TOKEN)

    with pytest.raises(ConnectionLostError, match=r"127\.0\.0\.1"):
        await transport.connect()


@pytest.mark.parametrize("url", ["http://127.0.0.1:1/ws/bot", "nonsense"])
async def test_an_address_that_is_not_a_socket_url_is_refused(url: str) -> None:
    with pytest.raises(InvalidServerUrlError, match="ws://"):
        await SocketTransport(url, TOKEN).connect()


def refused_with(
    status: HTTPStatus, headers: dict[str, str] | None = None
) -> Callable[[ServerConnection, Request], Response]:
    """Return a gate that refuses every handshake with ``status``."""

    def gate(connection: ServerConnection, _request: Request) -> Response:
        response = connection.respond(status, "refused\n")
        for name, value in (headers or {}).items():
            response.headers[name] = value
        return response

    return gate


@pytest.mark.parametrize(
    ("status", "headers", "error_type"),
    [
        (HTTPStatus.UNAUTHORIZED, None, TokenRejectedError),
        (HTTPStatus.TOO_MANY_REQUESTS, {"Retry-After": "4"}, TooManyCallsError),
        (HTTPStatus.TOO_MANY_REQUESTS, {}, TooManyCallsError),
        (HTTPStatus.SERVICE_UNAVAILABLE, None, ConnectionLostError),
    ],
)
async def test_a_handshake_a_proxy_refuses_is_mapped_like_a_rest_answer(
    status: HTTPStatus, headers: dict[str, str] | None, error_type: type[Exception]
) -> None:
    async with ScriptedSocket(serving(), gate=refused_with(status, headers)) as server:
        with pytest.raises(error_type) as raised:
            await SocketTransport(server.url, TOKEN).connect()

    if isinstance(raised.value, TooManyCallsError):
        assert raised.value.retry_after == (4.0 if headers else None)
    assert TOKEN not in str(raised.value)


# --------------------------------------------------------------------- receiving


async def test_decisions_arrive_in_order() -> None:
    second = decision("play", turn_id=2)
    async with ScriptedSocket(serving(pushing(DECIDE, second))) as server:
        transport = await opened(server)

        assert await transport.receive() == (DECIDE,)
        assert await transport.receive() == (second,)
        await transport.close()


async def test_decisions_that_came_before_a_close_are_delivered_before_the_close() -> (
    None
):
    async with ScriptedSocket(serving(pushing(DECIDE), closing(1012))) as server:
        transport = await opened(server)

        assert await transport.receive() == (DECIDE,)
        with pytest.raises(ConnectionLostError, match="1012"):
            await transport.receive()
        await transport.close()


# --------------------------------------------------------------------- sending


async def test_a_command_is_sent_in_an_envelope_and_answered_with_its_ack() -> None:
    command = roll(turn_id=1)
    async with ScriptedSocket(serving(answering)) as server:
        transport = await opened(server)

        answer = await transport.send(MATCH, command)
        await transport.close()

    assert answer.cmd_id == command.cmd_id
    assert answer.duplicate is False
    assert json.loads(server.received[1]) == {
        "type": "command",
        "match_id": MATCH,
        "command": {
            "type": "roll",
            "cmd_id": str(command.cmd_id),
            "turn_id": 1,
        },
    }


async def test_the_ack_may_come_after_the_decision_it_leads_to() -> None:
    command = roll()
    after = decision("play", turn_id=2)

    async def decision_then_ack(session: Session) -> None:
        envelope = BotCommandMessage.model_validate_json(await session.recv())
        await session.say(after, ack(envelope.match_id, envelope.command.cmd_id))

    async with ScriptedSocket(serving(decision_then_ack)) as server:
        transport = await opened(server)

        answer = await transport.send(MATCH, command)

        assert answer.cmd_id == command.cmd_id
        assert await transport.receive() == (after,)
        await transport.close()


async def test_the_ack_may_come_before_the_decision() -> None:
    command = roll()
    after = decision("play", turn_id=2)

    async def ack_then_decision(session: Session) -> None:
        envelope = BotCommandMessage.model_validate_json(await session.recv())
        await session.say(ack(envelope.match_id, envelope.command.cmd_id), after)

    async with ScriptedSocket(serving(ack_then_decision)) as server:
        transport = await opened(server)

        assert (await transport.send(MATCH, command)).cmd_id == command.cmd_id
        assert await transport.receive() == (after,)
        await transport.close()


async def test_a_resend_is_acknowledged_as_a_duplicate() -> None:
    command = play_command(play_id=1, turn_id=3)

    async def duplicate(session: Session) -> None:
        envelope = BotCommandMessage.model_validate_json(await session.recv())
        await session.say(
            ack(envelope.match_id, envelope.command.cmd_id, duplicate=True)
        )

    async with ScriptedSocket(serving(duplicate)) as server:
        transport = await opened(server)

        assert (await transport.send(MATCH, command)).duplicate is True
        await transport.close()


async def test_an_ack_nobody_waits_for_is_dropped() -> None:
    stray = roll()
    async with ScriptedSocket(
        serving(pushing(ack(MATCH, stray.cmd_id), DECIDE))
    ) as server:
        transport = await opened(server)

        assert await transport.receive() == (DECIDE,)
        await transport.close()


@pytest.mark.parametrize(
    ("code", "retry_after", "error_type"),
    [
        ("STALE_TURN", None, CommandRefusedError),
        ("WRONG_PHASE", None, CommandRefusedError),
        ("UNKNOWN_PLAY", None, CommandRefusedError),
        ("FORBIDDEN", None, CommandRefusedError),
        ("LIMIT_REACHED", 3, TooManyCallsError),
        ("INTERNAL_ERROR", None, ConnectionLostError),
    ],
)
async def test_an_error_names_the_command_it_refuses(
    code: str, retry_after: int | None, error_type: type[Exception]
) -> None:
    async with ScriptedSocket(serving(refusing(code, retry_after))) as server:
        transport = await opened(server)

        with pytest.raises(error_type) as raised:
            await transport.send(MATCH, roll())
        await transport.close()

    if isinstance(raised.value, CommandRefusedError):
        assert raised.value.code == code
    if isinstance(raised.value, TooManyCallsError):
        assert raised.value.retry_after == 3


async def test_a_command_that_is_never_answered_is_a_lost_connection() -> None:
    async with ScriptedSocket(serving()) as server:
        transport = await opened(server, ack_timeout=0.05)

        with pytest.raises(ConnectionLostError, match="no answer"):
            await transport.send(MATCH, roll())
        await transport.close()


async def test_sending_before_connecting_is_a_lost_connection() -> None:
    with pytest.raises(ConnectionLostError, match="not open"):
        await SocketTransport("ws://127.0.0.1:1/ws/bot", TOKEN).send(MATCH, roll())


async def test_sending_after_the_socket_closed_says_why() -> None:
    async with ScriptedSocket(serving(closing(4401))) as server:
        transport = await opened(server)
        with pytest.raises(TokenRejectedError):
            await transport.receive()

        with pytest.raises(TokenRejectedError):
            await transport.send(MATCH, roll())
        await transport.close()


# --------------------------------------------------------------------- closes


@pytest.mark.parametrize(
    ("code", "error_type"),
    [
        (4401, TokenRejectedError),
        (4426, UnsupportedVersionError),
        (4429, TooManyCallsError),
        (1009, ProtocolViolationError),
        (1011, ConnectionLostError),
        (1012, ConnectionLostError),
        (1013, ConnectionLostError),
        (1001, ConnectionLostError),
        (4000, ConnectionLostError),
    ],
)
async def test_a_close_code_says_what_the_bot_must_do(
    code: int, error_type: type[Exception]
) -> None:
    async with ScriptedSocket(serving(closing(code, "because"))) as server:
        transport = await opened(server)

        with pytest.raises(error_type) as raised:
            await transport.receive()
        with pytest.raises(error_type):
            await transport.receive()  # the close stays the answer
        await transport.close()

    if isinstance(raised.value, TooManyCallsError):
        assert raised.value.retry_after is None
    assert TOKEN not in str(raised.value)


async def test_a_close_with_no_code_is_a_lost_connection() -> None:
    async def script(session: Session) -> None:
        await hello_then(session)
        await session.close(1000)

    async with ScriptedSocket(script) as server:
        transport = await opened(server)

        with pytest.raises(ConnectionLostError, match="1000"):
            await transport.receive()
        await transport.close()


async def test_a_dropped_connection_is_a_lost_connection() -> None:
    async def script(session: Session) -> None:
        await hello_then(session)
        session.drop()

    async with ScriptedSocket(script) as server:
        transport = await opened(server)

        with pytest.raises(ConnectionLostError, match="1006"):
            await transport.receive()
        await transport.close()


async def test_a_close_ends_the_commands_that_wait_for_an_answer() -> None:
    async def close_on_command(session: Session) -> None:
        await session.recv()
        await session.close(4401)

    async with ScriptedSocket(serving(close_on_command)) as server:
        transport = await opened(server)

        with pytest.raises(TokenRejectedError):
            await transport.send(MATCH, roll())
        await transport.close()


# ------------------------------------------------------------- errors without a command


@pytest.mark.parametrize(
    ("code", "retry_after", "error_type"),
    [
        ("LIMIT_REACHED", 5, TooManyCallsError),
        ("UNSUPPORTED_PROTOCOL_VERSION", None, UnsupportedVersionError),
        ("NOT_AUTHENTICATED", None, TokenRejectedError),
        ("INVALID_MESSAGE", None, ProtocolViolationError),
    ],
)
async def test_an_error_that_names_no_command_ends_the_wait_for_decisions(
    code: str, retry_after: int | None, error_type: type[Exception]
) -> None:
    refusal = error(code, match_id=None, cmd_id=None, retry_after=retry_after)
    async with ScriptedSocket(serving(pushing(refusal))) as server:
        transport = await opened(server)

        with pytest.raises(error_type) as raised:
            await transport.receive()
        await transport.close()

    if isinstance(raised.value, TooManyCallsError):
        assert raised.value.retry_after == 5


@pytest.mark.parametrize(
    "frame", ["not json", '{"type": "mystery"}', '{"type": "ack", "extra": 1}']
)
async def test_a_frame_the_models_refuse_is_a_protocol_violation_and_closes_the_socket(
    frame: str,
) -> None:
    async def script(session: Session) -> None:
        await hello_then(session)
        await session.say_text(frame)
        await session.until_closed()

    async with ScriptedSocket(script) as server:
        transport = await opened(server)

        with pytest.raises(ProtocolViolationError, match="bot server message"):
            await transport.receive()
        await transport.close()


# --------------------------------------------------------------------- closing


async def test_closing_twice_is_harmless_and_ends_a_waiting_receive() -> None:
    async with ScriptedSocket(serving()) as server:
        transport = await opened(server)
        waiting = asyncio.create_task(transport.receive())
        await asyncio.sleep(0.05)

        await transport.close()
        await transport.close()

        with pytest.raises(ConnectionLostError, match="closed"):
            await waiting


async def test_the_token_is_in_no_repr_and_no_message() -> None:
    transport = SocketTransport("ws://127.0.0.1:1/ws/bot", TOKEN)

    assert TOKEN not in repr(transport)
    with pytest.raises(ConnectionLostError) as raised:
        await transport.connect()
    assert TOKEN not in str(raised.value)


def test_the_commands_the_transport_sends_are_the_protocols() -> None:
    command: CommandMessage = roll()
    envelope = BotCommandMessage(type="command", match_id=MATCH, command=command)

    assert envelope.command == command


# --------------------------------------------------------------------- races and misuse


async def test_receiving_before_connecting_or_after_closing_says_it_is_not_open() -> (
    None
):
    transport = SocketTransport("ws://127.0.0.1:1/ws/bot", TOKEN)

    with pytest.raises(ConnectionLostError, match="not open"):
        await transport.receive()

    async with ScriptedSocket(serving()) as server:
        opened_transport = await opened(server)
        await opened_transport.close()
        with pytest.raises(ConnectionLostError, match="not open"):
            await opened_transport.receive()


async def test_an_error_for_a_command_nobody_waits_for_is_dropped() -> None:
    late = error("STALE_TURN", cmd_id=roll().cmd_id)
    async with ScriptedSocket(serving(pushing(late, DECIDE))) as server:
        transport = await opened(server)

        assert await transport.receive() == (DECIDE,)
        await transport.close()


async def test_a_hello_that_meets_a_closed_socket_ends_in_a_lost_connection() -> None:
    connection = BrokenConnection(ok_sends=0)
    transport = SocketTransport(
        "ws://x/ws/bot", TOKEN, connector=broken_connector(connection)
    )

    await transport.connect()

    with pytest.raises(ConnectionLostError, match="1006"):
        await transport.receive()
    await transport.close()


async def test_a_command_that_meets_a_closed_socket_is_a_lost_connection() -> None:
    connection = BrokenConnection(ok_sends=1)  # the hello goes, the command does not
    transport = SocketTransport(
        "ws://x/ws/bot", TOKEN, connector=broken_connector(connection)
    )
    await transport.connect()

    with pytest.raises(ConnectionLostError, match="closed while"):
        await transport.send(MATCH, roll())
    await transport.close()
