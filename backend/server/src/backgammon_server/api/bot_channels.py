"""The Bot API's live side: the bots' decisions, their sockets and their polls (BG-50).

:class:`BotChannels` is what the composition root builds for the Bot API, beside the
matches' channels (:class:`~backgammon_server.api.channels.MatchChannels`). It holds:

- the :class:`~backgammon_server.api.bot_feed.BotFeed`, which listens to the decision
  bus and hands each bot's decisions to its sockets and its waiting polls;
- the bots' sockets: :meth:`BotChannels.serve` admits a ``/ws/bot`` socket, then serves
  a :class:`~backgammon_server.api.bot_connection.BotConnection` until it ends.

The handshake reads the Bearer token of the upgrade request, and nothing else: no query
string and no cookie (ADR-010). It accepts the socket first, then closes it with a code
the bot can read, when the server is stopping (1012), when no valid token stands behind
the request (4401), or when the token has made all the calls its rate allows (4429). It
checks no ``Origin``: a browser cannot attach an ``Authorization`` header to a socket,
and cookies count for nothing here, so a hostile page has nothing to ride on.
"""

import logging
from collections.abc import Iterable
from typing import Final, Protocol

from fastapi import WebSocket

from backgammon_server.api.bearer import authenticate_bot, bearer_secret, count_call
from backgammon_server.api.bot_connection import (
    REFUSED_BOT_REASON,
    TOKEN_CHECK_INTERVAL,
    BotConnection,
    BotConnectionPorts,
)
from backgammon_server.api.bot_feed import BotFeed
from backgammon_server.api.connection import SEND_QUEUE_LIMIT, CloseCode
from backgammon_server.application import (
    AuthenticatedBot,
    AuthenticationError,
    GetBotMatch,
    GetMatchSnapshot,
    ListBotDecisions,
    ListBotMatches,
    MatchSessions,
    PendingDecision,
    RateLimitedError,
    RateLimiter,
    StartBotMatch,
    VerifyBotToken,
)
from backgammon_server.application.logs import event
from backgammon_server.application.metrics import NO_METRICS, Metrics

__all__ = ["BotChannels", "BotUseCases"]

_LOGGER: Final = logging.getLogger(__name__)


class BotUseCases(Protocol):
    """The use cases and the limiter the Bot API calls.

    The composition root's ``Application`` has them, and so does any test rig that
    wires them.
    """

    @property
    def verify_bot_token(self) -> VerifyBotToken:
        """Turns a Bearer token into the bot behind it."""

    @property
    def list_bot_decisions(self) -> ListBotDecisions:
        """Lists the decisions a bot owes across its matches."""

    @property
    def start_bot_match(self) -> StartBotMatch:
        """Starts a match between a bot and a built-in bot."""

    @property
    def get_match_snapshot(self) -> GetMatchSnapshot:
        """Reads a match."""

    @property
    def list_bot_matches(self) -> ListBotMatches:
        """Lists a bot's own matches, newest first (BG-60)."""

    @property
    def get_bot_match(self) -> GetBotMatch:
        """Reads one of a bot's matches in detail (BG-60)."""

    @property
    def match_sessions(self) -> MatchSessions:
        """The single writer of each match, which every command goes through."""

    @property
    def bot_calls(self) -> RateLimiter:
        """Counts each bot token's calls (Q009)."""


class BotChannels:
    """The bots' live side: their decisions, their sockets and their waiting polls.

    :param use_cases: The use cases and the limiter the Bot API calls.
    :param queue_limit: How many items each socket's queue holds.
    :param token_check_interval: Seconds between two checks of an open socket's token.
    :param metrics: Counts the sockets and the commands refused, over a socket or a
        REST call (BG-74).
    """

    __slots__ = ("_connections", "_ports", "closed", "feed", "metrics", "use_cases")

    def __init__(
        self,
        use_cases: BotUseCases,
        *,
        queue_limit: int = SEND_QUEUE_LIMIT,
        token_check_interval: float = TOKEN_CHECK_INTERVAL,
        metrics: Metrics = NO_METRICS,
    ) -> None:
        """Keep the use cases; no socket is open and no poll waits yet."""
        self.use_cases = use_cases
        self.metrics = metrics
        self.feed = BotFeed(use_cases.list_bot_decisions)
        self._ports = BotConnectionPorts(
            feed=self.feed,
            sessions=use_cases.match_sessions,
            list_decisions=use_cases.list_bot_decisions,
            verify=use_cases.verify_bot_token,
            calls=use_cases.bot_calls,
            queue_limit=queue_limit,
            token_check_interval=token_check_interval,
            metrics=metrics,
        )
        self._connections: set[BotConnection] = set()
        self.closed = False
        """Whether the channels have closed, because the server is stopping."""

    @property
    def connections(self) -> Iterable[BotConnection]:
        """The bots' open sockets."""
        return tuple(self._connections)

    async def on_decision(self, decision: PendingDecision) -> None:
        """Hand a decision the match sessions announce to its bot's sockets and polls.

        The composition root adds the channels to the decision bus.

        :param decision: The decision a client seat now owes.
        """
        await self.feed.on_decision(decision)

    async def serve(self, websocket: WebSocket) -> None:
        """Admit a bot's socket, and serve it until it ends.

        :param websocket: The socket, before its handshake completes.
        """
        presented = bearer_secret(websocket.headers.get("authorization"))
        await websocket.accept()
        admitted = await self._admit(presented)
        if self.closed:
            admitted = CloseCode.SERVICE_RESTART
        if isinstance(admitted, CloseCode):
            reason = (
                REFUSED_BOT_REASON
                if admitted is CloseCode.NOT_AUTHENTICATED
                else admitted.reason
            )
            _LOGGER.info(
                "a bot socket was refused with %d",
                admitted,
                extra=event(
                    "socket.refused", kind="bot", code=admitted, reason="admission"
                ),
            )
            await websocket.close(admitted, reason)
            return
        caller, token = admitted
        connection = BotConnection(
            websocket, caller=caller, presented=token, ports=self._ports
        )
        self._connections.add(connection)
        try:
            await connection.serve()
        finally:
            self._connections.discard(connection)

    def close(self) -> None:
        """Close every bot socket with 1012, refuse new ones, end the waiting polls.

        The server is stopping. Closing again does nothing more.
        """
        self.closed = True
        self.feed.close()
        for connection in tuple(self._connections):
            connection.abort(CloseCode.SERVICE_RESTART)

    async def _admit(
        self, presented: str | None
    ) -> tuple[AuthenticatedBot, str] | CloseCode:
        """Return the bot behind the handshake and its token, or why it is refused."""
        try:
            caller = await authenticate_bot(self.use_cases.verify_bot_token, presented)
            count_call(self.use_cases.bot_calls, caller)
        except AuthenticationError:
            return CloseCode.NOT_AUTHENTICATED
        except RateLimitedError:
            return CloseCode.LIMIT_REACHED
        except Exception:  # every failure closes the socket, and is logged
            _LOGGER.exception(
                "a bot socket could not be admitted",
                extra=event("socket.failed", kind="bot", reason="admission"),
            )
            return CloseCode.INTERNAL_ERROR
        # authenticate_bot refused a missing token, so the token is there.
        return caller, presented or ""
