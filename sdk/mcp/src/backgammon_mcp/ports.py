"""The port of the MCP server: what it asks of the Bot API's client (BG-61, PY102).

The tools reach the platform only through the Bot API, with the bot's token, and they
ask it through this protocol, which the SDK's :class:`~backgammon_bot.client.BotClient`
satisfies as it stands. The server's tests answer it with an in-memory fake, and nothing
here knows how the calls are made: not the token, not HTTP. All its methods are
asynchronous (PZ113).

A client raises the SDK's errors (:mod:`backgammon_bot.errors`) and nothing else:
:class:`~backgammon_bot.errors.ConnectionLostError` means the call may be made again,
and :class:`~backgammon_bot.errors.TooManyCallsError` that it may, after the wait it
names.
"""

from typing import Protocol

from backgammon_protocol import (
    BotAckMessage,
    BotDecision,
    BotMatchDetail,
    BotMatches,
    BotMatchRequest,
    CommandMessage,
    MatchSnapshot,
    UserView,
)

__all__ = ["BotGateway"]


class BotGateway(Protocol):
    """The Bot API's routes the tools use."""

    async def me(self) -> UserView:
        """Return the bot behind the token, which also checks the token.

        :raises TokenRejectedError: If the server does not accept it.
        """

    async def list_matches(
        self, *, limit: int = 20, cursor: str | None = None
    ) -> BotMatches:
        """List the bot's matches, newest first, a page at a time."""

    async def start_match(self, request: BotMatchRequest) -> MatchSnapshot:
        """Start a match against a built-in bot, and return it as it was created.

        :raises CommandRefusedError: ``NOT_FOUND`` if the opponent is not a built-in
            bot, whose message names the ones that are; ``LIMIT_REACHED`` if the bot
            already plays as many matches as it may.
        """

    async def match_detail(self, match_id: str) -> BotMatchDetail:
        """Read one match: its view, and the decision the bot owes in it, if any.

        :raises CommandRefusedError: ``NOT_FOUND`` if the bot holds no seat in it.
        """

    async def poll(self, wait: int) -> tuple[BotDecision, ...]:
        """List the decisions the bot owes, in every match.

        When it owes none, waits up to ``wait`` seconds for one; the list is then empty
        if the wait ran out.
        """

    async def send(self, match_id: str, command: CommandMessage) -> BotAckMessage:
        """Send a command and return its ``ack``.

        Sending the same command again, with the same ``cmd_id``, changes nothing.

        :raises CommandRefusedError: If the server refuses it; its ``code`` says why.
        :raises ConnectionLostError: If no answer came: send it again.
        """
