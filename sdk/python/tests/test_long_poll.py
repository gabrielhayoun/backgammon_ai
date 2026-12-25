"""The long-poll transport: a poll to receive, a POST to send (BG-51, F007)."""

import pytest
from sdk_builders import MATCH, ack, decision, roll

from backgammon_bot.long_poll import MAX_POLL_WAIT, LongPollTransport
from backgammon_protocol import BotAckMessage, BotDecision, CommandMessage

pytestmark = pytest.mark.anyio


class FakePolls:
    """The REST pair as the transport sees it: what a poll lists and a send says."""

    def __init__(self, listed: tuple[BotDecision, ...] = ()) -> None:
        self.listed = listed
        self.waits: list[int] = []
        self.sent: list[tuple[str, CommandMessage]] = []

    async def poll(self, wait: int) -> tuple[BotDecision, ...]:
        self.waits.append(wait)
        return self.listed

    async def send(self, match_id: str, command: CommandMessage) -> BotAckMessage:
        self.sent.append((match_id, command))
        return ack(match_id, command.cmd_id)


async def test_a_poll_transport_does_not_push() -> None:
    assert LongPollTransport(FakePolls()).pushes_decisions is False


async def test_receiving_is_one_poll_for_the_longest_wait_by_default() -> None:
    owed = (decision("play", turn_id=3),)
    api = FakePolls(owed)

    assert await LongPollTransport(api).receive() == owed
    assert api.waits == [MAX_POLL_WAIT]


async def test_a_poll_waits_as_long_as_it_is_told() -> None:
    api = FakePolls()

    assert await LongPollTransport(api, wait=5).receive() == ()
    assert api.waits == [5]


async def test_sending_is_one_post() -> None:
    api = FakePolls()
    command = roll()

    answer = await LongPollTransport(api).send(MATCH, command)

    assert answer.cmd_id == command.cmd_id
    assert api.sent == [(MATCH, command)]


async def test_there_is_no_connection_to_open_or_close() -> None:
    transport = LongPollTransport(FakePolls())

    await transport.connect()
    await transport.close()
    await transport.close()


@pytest.mark.parametrize("wait", [0, -1, MAX_POLL_WAIT + 1])
def test_a_wait_the_server_would_refuse_or_a_poll_that_spins_is_refused(
    wait: int,
) -> None:
    with pytest.raises(ValueError, match="1 to 30"):
        LongPollTransport(FakePolls(), wait=wait)
