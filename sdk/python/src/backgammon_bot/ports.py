"""The ports of the SDK: what the runner needs, and what the client and transports give.

The runner holds the rules (answer each decision once, send a command with the same id
until it is answered, wait as the server says) and knows only these protocols, so that
its tests run against in-memory fakes, and so that a client for another purpose, such as
the MCP server's, can use the client without it (PY102, Y104).
"""

from typing import Protocol

from backgammon_protocol import (
    BotAckMessage,
    BotDecision,
    BotMatchRequest,
    CommandMessage,
    MatchSnapshot,
    UserView,
)

__all__ = ["BotApi", "PollApi", "Transport"]


class Transport(Protocol):
    """One way to receive a bot's decisions and to send its commands.

    A transport raises the SDK's errors (:mod:`backgammon_bot.errors`) and nothing of
    the libraries it uses: :class:`~backgammon_bot.errors.ConnectionLostError` and
    :class:`~backgammon_bot.errors.TooManyCallsError` mean *try again*; the others do
    not.
    """

    @property
    def pushes_decisions(self) -> bool:
        """Whether the server sends each decision by itself (a socket).

        When it does not (a long-poll), every call to :meth:`receive` lists every
        decision the bot still owes, and a caller waits for its answers before it asks
        again, or it would be given the same decisions back.
        """

    async def connect(self) -> None:
        """Open the connection, and tell the server what the bot speaks.

        Called again after every loss of the connection.
        """

    async def receive(self) -> tuple[BotDecision, ...]:
        """Wait for decisions: the next one, or those a poll lists.

        A poll whose wait ran out lists none.

        :raises ConnectionLostError: If the connection was lost.
        """

    async def send(self, match_id: str, command: CommandMessage) -> BotAckMessage:
        """Send a command and wait for the server's answer to it.

        :param match_id: The match the command acts on.
        :param command: The command, with its ``cmd_id``; sending the same one again is
            safe, and the answer is then marked as a duplicate.
        :return: The ``ack``.
        :raises CommandRefusedError: If the server refused the command.
        :raises ConnectionLostError: If no answer came: send it again.
        :raises TooManyCallsError: If the token's rate is spent: send it again later.
        """

    async def close(self) -> None:
        """Close the connection; calling it again does nothing."""


class BotApi(Protocol):
    """What the runner asks of the Bot API's REST routes."""

    async def me(self) -> UserView:
        """Return the bot behind the token, which also checks the token.

        :raises TokenRejectedError: If the server does not accept the token.
        """

    async def start_match(self, request: BotMatchRequest) -> MatchSnapshot:
        """Start a match against a built-in bot, and return it."""

    async def match(self, match_id: str) -> MatchSnapshot:
        """Return one of the bot's matches as it stands."""


class PollApi(Protocol):
    """What a long-poll transport asks of the client: the two calls of the REST pair."""

    async def poll(self, wait: int) -> tuple[BotDecision, ...]:
        """List the decisions the bot owes, waiting up to ``wait`` seconds for one."""

    async def send(self, match_id: str, command: CommandMessage) -> BotAckMessage:
        """Send a command over REST and return its ``ack``."""
