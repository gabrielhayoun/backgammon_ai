"""One connection's life with a socket that stalls or fails (spec BG-24, U011).

The ``TestClient`` sockets of ``test_match_socket.py`` never stall: their sends go to an
unbounded stream. These tests serve a :class:`Connection` over a fake socket instead,
whose sends wait until the test lets them through or fail as a gone client's do, with
the real hub, sessions and catch-up of a ``SocketRig``.
"""

import asyncio
import logging
from collections.abc import Mapping

import pytest
from server_builders import ALICE, principal, run_async
from server_sessions import eventually
from server_sockets import SocketRig, hello, roll
from starlette.websockets import WebSocketDisconnect, WebSocketDisconnected

from backgammon_protocol import (
    PROTOCOL_VERSION,
    ErrorMessage,
    EventMessage,
    PresenceMessage,
    ServerMessage,
    WireModel,
    parse_server_message,
)
from backgammon_server.api.connection import CloseCode, Connection, ConnectionPorts
from backgammon_server.application import (
    CatchUp,
    MatchId,
    MatchSnapshot,
    MissedEvents,
    Principal,
)

ALICE_PLAYS = principal(ALICE)


class FakeSocket:
    """A socket the test feeds frames into, whose sends may stall or fail."""

    def __init__(self) -> None:
        self.incoming: asyncio.Queue[Mapping[str, object]] = asyncio.Queue()
        self.sent: list[ServerMessage] = []
        self.closes: list[tuple[int, str | None]] = []
        self.flowing = asyncio.Event()
        self.flowing.set()
        self.send_error: Exception | None = None
        self.close_error: Exception | None = None

    async def receive(self) -> Mapping[str, object]:
        return await self.incoming.get()

    async def send_text(self, data: str) -> None:
        await self.flowing.wait()
        if self.send_error is not None:
            raise self.send_error
        self.sent.append(parse_server_message(data))

    async def close(self, code: int = 1000, reason: str | None = None) -> None:
        self.closes.append((code, reason))
        if self.close_error is not None:
            raise self.close_error

    def frame(self, message: WireModel) -> None:
        """Let the client send a message."""
        self.incoming.put_nowait(
            {"type": "websocket.receive", "text": message.model_dump_json()}
        )

    def leave(self) -> None:
        """Let the client disconnect."""
        self.incoming.put_nowait({"type": "websocket.disconnect", "code": 1001})


class BrokenCatchUp(CatchUp):
    """Reads nothing: the store behind it is broken."""

    async def execute(
        self, principal: Principal, match_id: MatchId, *, after: int, most: int
    ) -> MissedEvents | MatchSnapshot:
        msg = (
            f"{principal.user_id} asked match {match_id} for up to {most} events "
            f"after {after}: the store is on fire"
        )
        raise RuntimeError(msg)


async def served(
    rig: SocketRig,
    socket: FakeSocket,
    *,
    queue_limit: int = 64,
    catch_up: CatchUp | None = None,
) -> tuple[MatchId, Connection, asyncio.Task[None]]:
    """Start a hot-seat match of Alice's, and serve her connection over ``socket``."""
    match = await rig.harness.hot_seat()
    connection = Connection(
        socket,
        principal=ALICE_PLAYS,
        participation=await rig.get_participation.execute(ALICE_PLAYS, match),
        ports=ConnectionPorts(
            hub=rig.channels,
            sessions=rig.match_sessions,
            catch_up=rig.catch_up if catch_up is None else catch_up,
            queue_limit=queue_limit,
        ),
    )
    return match, connection, asyncio.create_task(connection.serve())


@run_async
async def test_a_client_too_slow_to_keep_up_is_closed_to_catch_up_later(
    caplog: pytest.LogCaptureFixture,
) -> None:
    rig = SocketRig()
    socket = FakeSocket()
    socket.flowing.clear()
    match, _, serving = await served(rig, socket, queue_limit=3)
    socket.frame(hello())
    await eventually(lambda: match in rig.match_sessions.active)
    log = await rig.harness.log(match)

    with caplog.at_level(logging.INFO):
        for _ in range(5):
            await rig.channels.on_events(match, log)
        await serving

    assert socket.closes == [
        (CloseCode.TRY_AGAIN_LATER, CloseCode.TRY_AGAIN_LATER.reason)
    ]
    assert "fell 3 items behind" in caplog.text
    slow = [r for r in caplog.records if getattr(r, "event", "") == "socket.slow"]
    (closed,) = [
        r for r in caplog.records if getattr(r, "event", "") == "socket.closed"
    ]
    assert len(slow) == 1
    assert slow[0].fields["limit"] == 3  # type: ignore[attr-defined]
    assert closed.fields["code"] == CloseCode.TRY_AGAIN_LATER  # type: ignore[attr-defined]
    assert closed.fields["reason"] == "server_closed"  # type: ignore[attr-defined]
    await rig.match_sessions.close()


@run_async
async def test_the_first_reason_to_abort_is_the_one_the_socket_closes_with() -> None:
    rig = SocketRig()
    socket = FakeSocket()
    _, connection, serving = await served(rig, socket)

    connection.abort(CloseCode.SERVICE_RESTART)
    connection.abort(CloseCode.TRY_AGAIN_LATER)
    connection.deliver_presence(
        PresenceMessage(type="presence", white="online", black="online")
    )
    await serving

    assert socket.closes == [
        (CloseCode.SERVICE_RESTART, CloseCode.SERVICE_RESTART.reason)
    ]
    assert socket.sent == []


@run_async
async def test_the_first_close_recorded_is_the_one_the_closed_line_tells(
    caplog: pytest.LogCaptureFixture,
) -> None:
    rig = SocketRig()
    socket = FakeSocket()
    _, connection, serving = await served(rig, socket)

    connection._record_close(1001, "client_left")
    connection.abort(CloseCode.SERVICE_RESTART)
    with caplog.at_level(logging.INFO):
        await serving

    (closed,) = [
        r for r in caplog.records if getattr(r, "event", "") == "socket.closed"
    ]
    assert closed.fields["code"] == 1001  # type: ignore[attr-defined]
    assert closed.fields["reason"] == "client_left"  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    "error",
    [WebSocketDisconnect(1006), WebSocketDisconnected("closed already")],
    ids=["gone", "closed"],
)
@run_async
async def test_closing_a_socket_whose_client_has_gone_ends_quietly(
    error: Exception,
) -> None:
    rig = SocketRig()
    socket = FakeSocket()
    socket.close_error = error
    _, connection, serving = await served(rig, socket)

    connection.abort(CloseCode.SERVICE_RESTART)
    await serving

    assert [code for code, _ in socket.closes] == [CloseCode.SERVICE_RESTART]


@run_async
async def test_a_failing_task_is_logged_and_closes_the_socket_as_an_internal_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    rig = SocketRig()
    socket = FakeSocket()
    broken = BrokenCatchUp(unit_of_work=rig.harness.unit_of_work)
    match, _, serving = await served(rig, socket, catch_up=broken)

    with caplog.at_level(logging.INFO):
        socket.frame(hello())
        await serving

    assert socket.closes == [
        (CloseCode.INTERNAL_ERROR, CloseCode.INTERNAL_ERROR.reason)
    ]
    assert f"match {match}: the connection of alice failed" in caplog.text
    assert "the store is on fire" in caplog.text
    events = [getattr(r, "event", "") for r in caplog.records]
    assert events.count("socket.failed") == 1
    (closed,) = [
        r for r in caplog.records if getattr(r, "event", "") == "socket.closed"
    ]
    assert closed.fields["code"] == CloseCode.INTERNAL_ERROR  # type: ignore[attr-defined]
    assert closed.fields["reason"] == "failed"  # type: ignore[attr-defined]
    await rig.match_sessions.close()


@run_async
async def test_a_client_that_left_while_the_sender_wrote_ends_without_a_close() -> None:
    rig = SocketRig()
    socket = FakeSocket()
    socket.send_error = WebSocketDisconnect(1006)
    _, _, serving = await served(rig, socket)

    socket.frame(hello())
    await serving

    assert (socket.sent, socket.closes) == ([], [])
    await rig.match_sessions.close()


@run_async
async def test_frames_that_follow_a_refused_hello_are_ignored_until_the_close() -> None:
    rig = SocketRig()
    socket = FakeSocket()
    socket.flowing.clear()
    _, _, serving = await served(rig, socket)

    socket.frame(hello(version=PROTOCOL_VERSION + 1))
    socket.frame(roll(turn_id=1))
    socket.frame(hello())
    await eventually(socket.incoming.empty)
    await asyncio.sleep(0)
    socket.flowing.set()
    await serving

    assert len(socket.sent) == 1
    refused = socket.sent[0]
    assert isinstance(refused, ErrorMessage)
    assert refused.code == "UNSUPPORTED_PROTOCOL_VERSION"
    assert socket.closes == [
        (
            CloseCode.UNSUPPORTED_PROTOCOL_VERSION,
            CloseCode.UNSUPPORTED_PROTOCOL_VERSION.reason,
        )
    ]


@run_async
async def test_a_frame_without_a_payload_is_an_invalid_message() -> None:
    rig = SocketRig()
    socket = FakeSocket()
    _, _, serving = await served(rig, socket)

    socket.incoming.put_nowait({"type": "websocket.receive"})
    socket.frame(hello())
    await eventually(lambda: len(socket.sent) >= 2)
    socket.leave()
    await serving

    refused, replayed = socket.sent[:2]
    assert isinstance(refused, ErrorMessage)
    assert (refused.code, refused.cmd_id) == ("INVALID_MESSAGE", None)
    assert isinstance(replayed, EventMessage)
    await rig.match_sessions.close()
