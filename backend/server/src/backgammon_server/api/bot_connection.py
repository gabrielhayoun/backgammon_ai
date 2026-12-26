"""An outside bot's socket to all its matches (BG-50, spec Q008).

A :class:`BotConnection` serves one ``/ws/bot`` socket that the handshake has admitted
(:class:`~backgammon_server.api.bot_channels.BotChannels`). It is a
:class:`~backgammon_server.api.connection.SocketConnection`, like a browser's: the
same reader, sender, bounded queue, frame limit and close codes.

- The **reader** takes the bot's frames: ``hello`` (the protocol's version, then every
  decision the bot owes, again on each later ``hello``) and ``command`` envelopes. A
  command goes through the match's session
  (:class:`~backgammon_server.application.MatchSessions`) under the same rules as a
  browser's, after two checks: the token is verified again, so that a revocation holds
  from the very next command, which is never applied; and the call is counted against
  the token's rate. The reader takes the next frame once it has queued the command's
  ``ack`` or ``error``.
- The **sender** turns a listing into the decisions the bot owes in all its matches,
  and a notice that a match changed into the decisions the bot owes in that match, read
  from the match's session. It sends each decision once: never one whose turn id is not
  above the last one it sent for that match.
- A **watcher** verifies the token every ``token_check_interval`` seconds, and closes
  the socket with 4401 once the operator has revoked it, even when the bot is silent.
"""

import asyncio
import logging
from collections.abc import Coroutine
from dataclasses import dataclass
from typing import Final

from backgammon_protocol import (
    PROTOCOL_VERSION,
    BotCommandMessage,
    BotDecision,
    BotHelloMessage,
    CommandId,
    CommandMessage,
    InvalidMessageError,
    parse_bot_client_message,
)
from backgammon_server.api.bearer import count_call
from backgammon_server.api.bot_feed import BotFeed
from backgammon_server.api.commands import (
    bot_ack_message,
    bot_error_message,
    bot_hello_first_message,
    error_message,
    invalid_frame_message,
    turn_command,
    unsupported_version_message,
)
from backgammon_server.api.connection import (
    SEND_QUEUE_LIMIT,
    CloseCode,
    FrameSocket,
    SocketConnection,
)
from backgammon_server.api.errors import refusal_for
from backgammon_server.api.views import bot_decision_view
from backgammon_server.application import (
    AuthenticatedBot,
    AuthenticationError,
    ListBotDecisions,
    MatchId,
    MatchSessionClosedError,
    MatchSessions,
    PendingDecision,
    RateLimitedError,
    RateLimiter,
    TurnId,
    VerifyBotToken,
)
from backgammon_server.application.logs import bind, event
from backgammon_server.application.metrics import NO_METRICS, Metrics, SocketKind

__all__ = [
    "REFUSED_BOT_REASON",
    "TOKEN_CHECK_INTERVAL",
    "BotConnection",
    "BotConnectionPorts",
]

_LOGGER: Final = logging.getLogger(__name__)

TOKEN_CHECK_INTERVAL: Final = 30.0
"""Seconds between two checks of an open bot socket's token: a revoked token's silent
socket is closed within this time (spec BG-50, R002)."""

REFUSED_BOT_REASON: Final = "no valid bot token: ask the operator for one"
"""The bot socket's reason for 4401: a bot holds a token, not a session."""


@dataclass(frozen=True, slots=True)
class _Listing:
    """Send every decision the bot owes, in all its matches."""


@dataclass(frozen=True, slots=True)
class _Changed:
    """Send the decisions the bot owes in a match the bus says has changed."""

    match_id: MatchId


@dataclass(frozen=True, slots=True, kw_only=True)
class BotConnectionPorts:
    """What every bot socket uses.

    :param feed: The bots' decisions, which a socket follows from its first ``hello``.
    :param sessions: The match sessions every command goes through.
    :param list_decisions: Lists the decisions a bot owes across its matches.
    :param verify: Verifies the token again, before each command and on a timer.
    :param calls: Counts each token's calls (Q009).
    :param queue_limit: How many items a socket's queue holds.
    :param token_check_interval: Seconds between two checks of a socket's token.
    :param metrics: Counts the sockets and the commands they refuse (BG-74).
    """

    feed: BotFeed
    sessions: MatchSessions
    list_decisions: ListBotDecisions
    verify: VerifyBotToken
    calls: RateLimiter
    queue_limit: int = SEND_QUEUE_LIMIT
    token_check_interval: float = TOKEN_CHECK_INTERVAL
    metrics: Metrics = NO_METRICS


class BotConnection(SocketConnection[_Listing | _Changed]):
    """An outside bot's socket to all its matches.

    :param socket: The accepted socket.
    :param caller: The bot and its token, as the handshake verified them.
    :param presented: The token itself, kept to verify it again; it is never logged.
    :param ports: The feed, the sessions and the use cases it calls.
    """

    __slots__ = ("_caller", "_greeted", "_ports", "_presented", "_sent")

    def __init__(
        self,
        socket: FrameSocket,
        *,
        caller: AuthenticatedBot,
        presented: str,
        ports: BotConnectionPorts,
    ) -> None:
        """Keep the collaborators; nothing runs until :meth:`serve`."""
        super().__init__(socket, queue_limit=ports.queue_limit, metrics=ports.metrics)
        self._caller = caller
        self._presented = presented
        self._ports = ports
        self._greeted = False
        self._sent: dict[MatchId, TurnId] = {}

    def notify(self, decision: PendingDecision) -> None:
        """Queue a look at the match of a decision the bot now owes; never waits.

        :param decision: The decision, as the match's session announced it.
        """
        self._put(_Changed(decision.match_id))

    # --------------------------------------------------------------------- reader

    async def _handle(self, frame: str | bytes) -> bool:
        """Answer one frame; tell whether to read the next."""
        try:
            message = parse_bot_client_message(frame)
        except InvalidMessageError as error:
            self._say(
                bot_error_message(invalid_frame_message(error), match_id=error.match_id)
            )
            return True
        if isinstance(message, BotHelloMessage):
            return self._hello(message)
        return await self._command(message)

    def _hello(self, hello: BotHelloMessage) -> bool:
        """Send every decision the bot owes, and follow its decisions from now on."""
        if hello.protocol_version != PROTOCOL_VERSION:
            self._say(
                bot_error_message(
                    unsupported_version_message(hello.protocol_version), match_id=None
                )
            )
            self._close_after_queued(CloseCode.UNSUPPORTED_PROTOCOL_VERSION)
            return True
        if not self._counted(match_id=None, cmd_id=None):
            return True
        if not self._greeted:
            self._ports.feed.subscribe(self._caller.principal.user_id, self)
            self._greeted = True
        self._sent.clear()
        self._put(_Listing())
        return True

    async def _command(self, message: BotCommandMessage) -> bool:
        """Send a command through its match's session, and queue its answer."""
        match_id, command = message.match_id, message.command
        if not self._greeted:
            self._say(bot_hello_first_message(match_id, command.cmd_id))
            return True
        try:
            await self._ports.verify.execute(self._presented)
        except AuthenticationError:
            self.abort(CloseCode.NOT_AUTHENTICATED)
            return False
        if not self._counted(match_id=match_id, cmd_id=command.cmd_id):
            return True
        with bind(match_id=match_id, command_id=str(command.cmd_id)):
            return await self._submit(match_id, command)

    async def _submit(self, match_id: str, command: CommandMessage) -> bool:
        """Send the command through its match's session, inside its correlation."""
        try:
            outcome = await self._ports.sessions.submit(
                self._caller.principal, turn_command(MatchId(match_id), command)
            )
        except MatchSessionClosedError:
            self.abort(CloseCode.SERVICE_RESTART)
            return False
        except Exception as error:  # every refusal goes back to the command's sender
            refusal = refusal_for(error)
            self._ports.metrics.command_refused(refusal.error.code)
            user_id = self._user()
            if refusal.is_failure:
                _LOGGER.error(
                    "%s: a command for match %s failed",
                    self._label(),
                    match_id,
                    exc_info=error,
                    extra=event("command.failed", user_id=user_id),
                )
            else:
                _LOGGER.info(
                    "%s: a command for match %s was refused: %s",
                    self._label(),
                    match_id,
                    refusal.error.code,
                    extra=event(
                        "command.refused",
                        user_id=user_id,
                        error_code=refusal.error.code,
                    ),
                )
            self._say(
                bot_error_message(
                    error_message(command.cmd_id, refusal), match_id=match_id
                )
            )
            return True
        self._say(bot_ack_message(MatchId(match_id), command.cmd_id, outcome))
        return True

    def _counted(self, *, match_id: str | None, cmd_id: CommandId | None) -> bool:
        """Count the frame against the token's rate; refuse it once that is spent."""
        try:
            count_call(self._ports.calls, self._caller)
        except RateLimitedError as error:
            refusal = refusal_for(error)
            self._say(
                bot_error_message(
                    error_message(cmd_id, refusal),
                    match_id=match_id,
                    retry_after=refusal.retry_after,
                )
            )
            return False
        return True

    # --------------------------------------------------------------------- sender

    async def _render(self, item: _Listing | _Changed) -> list[BotDecision]:
        """Return the decisions to send for an item of the queue: the new ones only."""
        principal = self._caller.principal
        try:
            if isinstance(item, _Listing):
                decisions = await self._ports.list_decisions.execute(principal)
            else:
                decisions = await self._ports.sessions.pending_decisions(
                    principal, item.match_id
                )
        except MatchSessionClosedError:
            self.abort(CloseCode.SERVICE_RESTART)
            return []
        return [
            bot_decision_view(decision) for decision in decisions if self._new(decision)
        ]

    def _new(self, decision: PendingDecision) -> bool:
        """Tell whether a decision is newer than all sent for its match; remember it."""
        sent = self._sent.get(decision.match_id)
        if sent is not None and decision.turn_id <= sent:
            return False
        self._sent[decision.match_id] = decision.turn_id
        return True

    # --------------------------------------------------------------------- watcher

    async def _check_token(self) -> None:
        """Verify the token on a timer; close the socket once it is refused."""
        while True:
            await asyncio.sleep(self._ports.token_check_interval)
            try:
                await self._ports.verify.execute(self._presented)
            except AuthenticationError:
                self.abort(CloseCode.NOT_AUTHENTICATED)
                return
            except Exception:  # a store that fails now may answer at the next check
                _LOGGER.warning(
                    "%s: its token could not be checked; the socket stays open",
                    self._label(),
                    exc_info=True,
                    extra=event(
                        "socket.token_unchecked", kind="bot", user_id=self._user()
                    ),
                )

    # --------------------------------------------------------------------- hooks

    def _watchers(self) -> tuple[Coroutine[object, object, None], ...]:
        """Run the token's check beside the reader and the sender."""
        return (self._check_token(),)

    def _leave(self) -> None:
        """Stop following the bot's decisions."""
        if self._greeted:
            self._ports.feed.unsubscribe(self._caller.principal.user_id, self)

    def _label(self) -> str:
        """Name the connection: its bot."""
        return f"the bot socket of {self._caller.principal.user_id}"

    def _kind(self) -> SocketKind:
        """Say that this is a bot's socket."""
        return "bot"

    def _user(self) -> str:
        """Return the bot the socket serves."""
        return self._caller.principal.user_id

    def _reason(self, code: CloseCode) -> str:
        """Say why the socket closes; for 4401, that no valid token stands behind it."""
        return (
            REFUSED_BOT_REASON if code is CloseCode.NOT_AUTHENTICATED else code.reason
        )
