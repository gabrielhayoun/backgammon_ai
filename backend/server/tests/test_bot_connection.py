"""A bot socket's life when its store or its commands fail (spec BG-50, I005, Q008).

The ``TestClient`` sockets of ``test_bot_socket.py`` cover the protocol; these tests
make the store fail under a socket: a token check that cannot reach the store, a
handshake whose verifier breaks, a command that fails inside the server.
"""

import asyncio
import logging
from collections.abc import Mapping

import pytest
from server_bot_api import (
    TO_THREE,
    BotApiRig,
    a_random_bot,
    an_answer,
    answers,
    bearer,
    bot_hello,
    bot_match,
    connect_bot,
    envelope,
    is_decision,
    issued,
)
from server_builders import RANDOM, run_async
from server_fakes import ScriptedDice
from server_sessions import eventually

from backgammon_protocol import (
    BotDecision,
    BotErrorMessage,
    BotServerMessage,
    MatchSnapshot,
    parse_bot_server_message,
)
from backgammon_server.api.bot_connection import BotConnection, BotConnectionPorts
from backgammon_server.api.connection import CloseCode
from backgammon_server.api.errors import INTERNAL_ERROR_MESSAGE
from backgammon_server.api.paths import BOT_PREFIX
from backgammon_server.application import AuthenticatedBot, VerifyBotToken


class FlakyVerifier(VerifyBotToken):
    """Verifies tokens, except that the store fails for the first ``failures`` calls."""

    def __init__(self, inner: VerifyBotToken, *, failures: int) -> None:
        self.inner = inner
        self.failures = failures
        self.calls = 0

    async def execute(self, presented: str) -> AuthenticatedBot:
        self.calls += 1
        if self.calls <= self.failures:
            msg = "the store does not answer"
            raise RuntimeError(msg)
        return await self.inner.execute(presented)


class SilentSocket:
    """A socket whose client says nothing until it leaves."""

    def __init__(self) -> None:
        self.incoming: asyncio.Queue[Mapping[str, object]] = asyncio.Queue()
        self.closes: list[tuple[int, str | None]] = []

    async def receive(self) -> Mapping[str, object]:
        return await self.incoming.get()

    async def send_text(self, data: str) -> None:
        raise AssertionError(data)

    async def close(self, code: int = 1000, reason: str | None = None) -> None:
        self.closes.append((code, reason))

    def leave(self) -> None:
        self.incoming.put_nowait({"type": "websocket.disconnect", "code": 1000})


@run_async
async def test_a_token_check_the_store_fails_keeps_the_socket_open_and_logs_why(
    caplog: pytest.LogCaptureFixture,
) -> None:
    rig = BotApiRig()
    bot = await rig.issue()
    caller = await rig.verify_bot_token.execute(bot.token)
    flaky = FlakyVerifier(rig.verify_bot_token, failures=2)
    socket = SilentSocket()
    connection = BotConnection(
        socket,
        caller=caller,
        presented=bot.token,
        ports=BotConnectionPorts(
            feed=rig.bots.feed,
            sessions=rig.match_sessions,
            list_decisions=rig.list_bot_decisions,
            verify=flaky,
            calls=rig.bot_calls,
            token_check_interval=0.001,
        ),
    )

    with caplog.at_level(logging.WARNING):
        serving = asyncio.create_task(connection.serve())
        await eventually(lambda: flaky.calls >= 4)
        socket.leave()
        await serving

    assert socket.closes == []
    assert f"the bot socket of {bot.user_id}: its token could not be checked" in (
        caplog.text
    )
    assert bot.token not in caplog.text
    await rig.match_sessions.close()


class RecordingSocket(SilentSocket):
    """A socket whose client sends frames, and whose sends are read as the protocol."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[BotServerMessage] = []

    async def send_text(self, data: str) -> None:
        self.sent.append(parse_bot_server_message(data))

    def frame(self, text: str) -> None:
        """Let the client send a text frame."""
        self.incoming.put_nowait({"type": "websocket.receive", "text": text})


@run_async
async def test_a_decision_is_sent_once_however_often_its_match_changes() -> None:
    rig = BotApiRig(dice=ScriptedDice((3, 1)))
    bot = await rig.issue()
    caller = await rig.verify_bot_token.execute(bot.token)
    await rig.start_bot_match.execute(caller.principal, bot_match())
    await eventually(lambda: rig.bots.feed.followed(bot.user_id) == 0)
    socket = RecordingSocket()
    connection = BotConnection(
        socket,
        caller=caller,
        presented=bot.token,
        ports=BotConnectionPorts(
            feed=rig.bots.feed,
            sessions=rig.match_sessions,
            list_decisions=rig.list_bot_decisions,
            verify=rig.verify_bot_token,
            calls=rig.bot_calls,
        ),
    )
    serving = asyncio.create_task(connection.serve())
    socket.frame(bot_hello().model_dump_json())
    await eventually(lambda: len(socket.sent) == 1)
    (decision,) = await rig.list_bot_decisions.execute(caller.principal)

    connection.notify(decision)
    connection.notify(decision)
    socket.frame("not json")
    await eventually(lambda: len(socket.sent) == 2)

    sent, probe = socket.sent
    assert isinstance(sent, BotDecision)
    assert sent.turn_id == decision.turn_id
    assert isinstance(probe, BotErrorMessage)
    socket.leave()
    await serving
    await rig.match_sessions.close()


def test_a_handshake_whose_verifier_fails_is_closed_as_a_failure_and_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    rig = BotApiRig()
    with rig.client() as client, caplog.at_level(logging.ERROR):
        bot = issued(client, rig)
        rig.verify_bot_token = FlakyVerifier(rig.verify_bot_token, failures=1)

        with connect_bot(client, bot.token) as peer:
            closed = peer.closed()

    assert closed == (CloseCode.INTERNAL_ERROR, CloseCode.INTERNAL_ERROR.reason)
    assert "a bot socket could not be admitted" in caplog.text
    assert bot.token not in caplog.text


def test_a_command_that_fails_inside_the_server_is_answered_without_detail(
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Black opens and the Random bot plays its opening; the bot's roll then finds a
    # dice source that has run out, as a broken one would.
    rig = BotApiRig(dice=ScriptedDice((1, 3)), agents={RANDOM.id: a_random_bot()})
    with rig.client() as client, caplog.at_level(logging.ERROR):
        bot = issued(client, rig)
        response = client.post(
            f"{BOT_PREFIX}/matches",
            json={"opponent": RANDOM.id, "format": TO_THREE},
            headers=bearer(bot.token),
        )
        match = MatchSnapshot.model_validate_json(response.content)

        with connect_bot(client, bot.token) as peer:
            peer.send(bot_hello())
            turn = peer.read_until(is_decision)[-1]
            assert isinstance(turn, BotDecision)
            command = an_answer(turn)
            peer.send(envelope(match.match_id, command))
            answer = peer.read_until(answers(command.cmd_id))[-1]

    assert isinstance(answer, BotErrorMessage)
    assert (answer.code, answer.message) == ("INTERNAL_ERROR", INTERNAL_ERROR_MESSAGE)
    assert f"a command for match {match.match_id} failed" in caplog.text
