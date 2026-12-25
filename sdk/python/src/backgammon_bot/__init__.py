"""The Python SDK of the backgammon platform: write a bot in a few lines (BG-51).

An outside bot plays through the platform's Bot API with a token that the operator
issues. The SDK does the plumbing, so a bot only decides:

- :class:`Bot`: what a bot author writes, one asynchronous method for each kind of
  decision, with defaults for all but :meth:`Bot.choose_play`;
- :class:`BotClient`: the Bot API's REST routes (:meth:`~BotClient.me`,
  :meth:`~BotClient.start_match`, :meth:`~BotClient.match`,
  :meth:`~BotClient.list_matches`, :meth:`~BotClient.match_detail`,
  :meth:`~BotClient.poll`, :meth:`~BotClient.send`), and the two transports to play
  through: the bot socket (:meth:`~BotClient.socket`) and the REST long-poll
  (:meth:`~BotClient.long_poll`);
- :class:`BotRunner`: it joins a bot to a transport, and keeps the rules that the Bot
  API asks of a client: it answers each decision once, gives each command a UUIDv7
  ``cmd_id`` and sends it again with the same id when an answer is lost, reconnects with
  a backoff, waits as the server says when a limit is reached, and starts matches
  against a built-in bot and tells when they are over.

A bot that plays three matches against the Random bot:

.. code-block:: python

    import asyncio
    import os
    import random

    from backgammon_bot import (
        Bot,
        BotClient,
        BotDecision,
        BotMatchRequest,
        BotRunner,
        MatchToPoints,
        PlayView,
    )


    class RandomBot(Bot):
        async def choose_play(self, decision: BotDecision) -> PlayView:
            return random.choice(decision.plays)


    async def main() -> None:
        async with BotClient(
            "http://localhost:8000", os.environ["BG_BOT_TOKEN"]
        ) as client:
            runner = BotRunner(RandomBot(), client, client.socket())
            request = BotMatchRequest(
                opponent="bot-random", format=MatchToPoints(type="match", length=3)
            )
            for result in await runner.play_matches(request, count=3):
                print(result)


    asyncio.run(main())

The SDK reaches the server only over the network and reads every reply with the models
of ``backgammon_protocol``, which it re-exports in part (ADR-002, ADR-006). It speaks
protocol version :data:`PROTOCOL_VERSION`.
"""

from backgammon_bot.backoff import Backoff
from backgammon_bot.bot import Bot
from backgammon_bot.client import BotClient
from backgammon_bot.errors import (
    BotSdkError,
    CommandRefusedError,
    ConnectionLostError,
    InvalidChoiceError,
    InvalidServerUrlError,
    ProtocolViolationError,
    TokenRejectedError,
    TooManyCallsError,
    UnsupportedVersionError,
)
from backgammon_bot.ids import uuid7
from backgammon_bot.long_poll import LongPollTransport
from backgammon_bot.ports import BotApi, PollApi, Transport
from backgammon_bot.runner import BotRunner, MatchResult, SeenTurns
from backgammon_bot.socket_transport import PROTOCOL_VERSION, SocketTransport
from backgammon_protocol import (
    BotDecision,
    BotMatchDetail,
    BotMatches,
    BotMatchRequest,
    BotMatchSummary,
    MatchFormat,
    MatchSnapshot,
    MatchToPoints,
    MoneySession,
    PlayView,
)

__all__ = [
    "PROTOCOL_VERSION",
    "Backoff",
    "Bot",
    "BotApi",
    "BotClient",
    "BotDecision",
    "BotMatchDetail",
    "BotMatchRequest",
    "BotMatchSummary",
    "BotMatches",
    "BotRunner",
    "BotSdkError",
    "CommandRefusedError",
    "ConnectionLostError",
    "InvalidChoiceError",
    "InvalidServerUrlError",
    "LongPollTransport",
    "MatchFormat",
    "MatchResult",
    "MatchSnapshot",
    "MatchToPoints",
    "MoneySession",
    "PlayView",
    "PollApi",
    "ProtocolViolationError",
    "SeenTurns",
    "SocketTransport",
    "TokenRejectedError",
    "TooManyCallsError",
    "Transport",
    "UnsupportedVersionError",
    "uuid7",
]
