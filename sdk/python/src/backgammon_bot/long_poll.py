"""The REST long-poll transport: a poll to receive, a POST to send (BG-51, F007).

``GET /api/v1/bot/decisions?wait=N`` answers every decision the bot owes now, waiting up
to N seconds for one when it owes none; ``POST /api/v1/bot/matches/{id}/commands`` sends
a command and answers its ``ack``. Nothing needs a socket, which suits a program behind
a proxy, and a tool call that cannot hold one (ADR-005).

The server lists *every* pending decision on each poll, so this transport does not push
(:attr:`LongPollTransport.pushes_decisions` is false): the runner waits for its answers
before it polls again, and the poll costs one call a decision, not a call a repeat.
"""

from typing import Final

from backgammon_bot.ports import PollApi
from backgammon_protocol import BotAckMessage, BotDecision, CommandMessage

__all__ = ["MAX_POLL_WAIT", "LongPollTransport"]

MAX_POLL_WAIT: Final = 30
"""The longest wait the server accepts for a poll, in seconds (ADR-005)."""


class LongPollTransport:
    """Receive decisions by long-polling, and send commands over REST.

    :param api: The client whose ``poll`` and ``send`` it calls.
    :param wait: Seconds each poll waits for a decision, from 1 to
        :data:`MAX_POLL_WAIT`.
    :raises ValueError: If ``wait`` is outside that range: a poll that does not wait
        would spin, and the server refuses a longer one.
    """

    __slots__ = ("_api", "_wait")

    def __init__(self, api: PollApi, *, wait: int = MAX_POLL_WAIT) -> None:
        """Keep the client and the wait."""
        if not 1 <= wait <= MAX_POLL_WAIT:
            msg = f"a poll waits from 1 to {MAX_POLL_WAIT} seconds, not {wait}"
            raise ValueError(msg)
        self._api = api
        self._wait = wait

    @property
    def pushes_decisions(self) -> bool:
        """Always false: the server only answers a poll."""
        return False

    async def connect(self) -> None:
        """Do nothing: REST holds no connection to open."""
        return None

    async def receive(self) -> tuple[BotDecision, ...]:
        """Poll once: every decision the bot owes, or none after the wait."""
        return await self._api.poll(self._wait)

    async def send(self, match_id: str, command: CommandMessage) -> BotAckMessage:
        """Post a command and return its ``ack``."""
        return await self._api.send(match_id, command)

    async def close(self) -> None:
        """Do nothing: there is no connection to close."""
        return None
