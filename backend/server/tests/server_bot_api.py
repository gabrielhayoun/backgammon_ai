"""Helpers for the Bot API's tests: outside bots, their matches, and the wired app.

The tests import this module as ``server_bot_api``. Outside bots are users of kind bot
that no agent decides for: their seats are client seats, like a browser's (BG-22 Q007).
The Random bot of ``server_builders`` is the built-in bot they play.

A :class:`BotApiRig` wires the server as the composition root does, over BG-21's
:class:`~server_harness.Harness`: the real use cases, match sessions, buses, operator
use cases and token source over an in-memory database, with a manual clock, counted
ids, scripted or seeded dice and in-process agents, and the app with its match channels
and its Bot API. A :class:`BotPeer` is a test's end of one bot socket: it reads every
frame through the protocol's parser, with a bounded wait.
"""

import random
from collections.abc import AsyncIterator, Callable, Collection, Iterator, Mapping
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from datetime import timedelta
from typing import Final
from uuid import UUID

import anyio
from fastapi import FastAPI
from fastapi.testclient import TestClient
from server_api import PLAIN_BASE_URL, store_session
from server_builders import FIVE_POINTS, RANDOM, a_user
from server_fakes import FakeCatalogue
from server_harness import Harness
from server_sessions import InstantAgent
from server_sockets import BROWSER, WAIT, SocketClosedError, command_id, in_app
from starlette.testclient import WebSocketTestSession
from starlette.types import Message

from backgammon_ai.agent import Agent
from backgammon_ai.policies import RandomPolicy
from backgammon_engine import MatchSettings
from backgammon_protocol import (
    PROTOCOL_VERSION,
    BotAckMessage,
    BotCommandMessage,
    BotDecision,
    BotErrorMessage,
    BotHelloMessage,
    BotServerMessage,
    CommandMessage,
    OfferDoubleMessage,
    ReadyMessage,
    RespondDoubleMessage,
    RespondResignMessage,
    RollMessage,
    SubmitPlayMessage,
    WireModel,
    parse_bot_server_message,
)
from backgammon_server.api.app import create_api
from backgammon_server.api.bot_channels import BotChannels
from backgammon_server.api.bot_connection import TOKEN_CHECK_INTERVAL
from backgammon_server.api.channels import MatchChannels
from backgammon_server.api.connection import SEND_QUEUE_LIMIT
from backgammon_server.api.paths import BOT_CHANNEL_PATH
from backgammon_server.api.sessions import SessionCookie
from backgammon_server.application.bot_decisions import ListBotDecisions
from backgammon_server.application.catalogue import ListBotCatalogue
from backgammon_server.application.catch_up import CatchUp
from backgammon_server.application.get_bot_match import GetBotMatch
from backgammon_server.application.handle_turn_command import HandleTurnCommand
from backgammon_server.application.identity import User, UserKind
from backgammon_server.application.ids import UserId
from backgammon_server.application.list_bot_matches import ListBotMatches
from backgammon_server.application.match_session import SessionPorts
from backgammon_server.application.match_sessions import MatchSessions
from backgammon_server.application.metrics import NO_METRICS, Metrics
from backgammon_server.application.operator_bots import (
    IssueBotToken,
    RegisterBot,
    RevokeBotToken,
)
from backgammon_server.application.participation import GetParticipation
from backgammon_server.application.ports import DiceSource, UnitOfWorkFactory
from backgammon_server.application.set_up_bot_match import SetUpBotMatch
from backgammon_server.application.start_bot_match import (
    MAX_MATCHES_IN_PROGRESS,
    StartBotMatch,
)
from backgammon_server.application.start_match import (
    AgainstBot,
    NewMatch,
    StartMatch,
)
from backgammon_server.application.verify_bot_token import VerifyBotToken
from backgammon_server.infrastructure.decisions import LocalDecisionBus
from backgammon_server.infrastructure.events import LocalEventBus
from backgammon_server.infrastructure.limits import InMemoryRateLimiter
from backgammon_server.infrastructure.tokens import RandomTokenSource

SPARRING = a_user("bot-sparring", kind=UserKind.BOT)
"""An outside bot: no agent decides for it."""

OTHER_BOT = a_user("bot-other", kind=UserKind.BOT)
"""Another outside bot."""

CALLS_PER_MINUTE: Final = 1200
"""The rig's rate for each token, as the composition root's."""

TO_THREE: Final = {"type": "match", "length": 3}
"""A 3-point match, as a request's format."""

# --------------------------------------------------------------------- values


async def add_users(harness: Harness, *users: User) -> None:
    """Store users in the harness's database, as the operator registers bots.

    :param harness: The harness.
    :param users: Users its database does not hold yet.
    """
    async with harness.database.unit_of_work() as uow:
        for user in users:
            await uow.users.add(user)
        await uow.commit()


def bot_match(settings: MatchSettings = FIVE_POINTS) -> NewMatch:
    """Return what a bot asks for to play the Random bot: a 5-point match by default."""
    return NewMatch(settings=settings, opponent=AgainstBot(bot_id=RANDOM.id))


def bearer(token: str) -> dict[str, str]:
    """Return the header that presents ``token``."""
    return {"authorization": f"Bearer {token}"}


def a_random_bot(seed: int = 1) -> InstantAgent:
    """Return the Random bot's agent: in-process, seeded."""
    return InstantAgent(RandomPolicy(random.Random(seed)))  # noqa: S311 - game play


# --------------------------------------------------------------------- the rig


@dataclass(frozen=True, slots=True)
class IssuedBot:
    """An outside bot the rig's operator registered, and its token.

    :param user_id: The bot's user.
    :param token: Its Bearer token.
    """

    user_id: UserId
    token: str


class BotApiRig:
    """The server wired as the composition root wires it, with the Bot API, and its app.

    :param dice: The dice source; scripted dice without a roll by default.
    :param agents: The agents of the built-in bots; the Random bot's, seeded, by
        default.
    :param calls_per_minute: Each token's rate.
    :param most_in_progress: How many matches a bot may play at once.
    :param unavailable: The built-in bots that cannot play now.
    :param token_check_interval: Seconds between two checks of a socket's token.
    :param queue_limit: How many items each socket's queue holds.
    :param wrap: Wraps the unit-of-work factory of the use cases and the sessions.
    :param metrics: What the use cases, the sessions and the sockets record to;
        nothing by default.
    """

    def __init__(  # noqa: PLR0913 (the rig's knobs, all keyword-only)
        self,
        *,
        dice: DiceSource | None = None,
        agents: Mapping[UserId, Agent] | None = None,
        calls_per_minute: int = CALLS_PER_MINUTE,
        most_in_progress: int = MAX_MATCHES_IN_PROGRESS,
        unavailable: Collection[UserId] = (),
        token_check_interval: float = TOKEN_CHECK_INTERVAL,
        queue_limit: int = SEND_QUEUE_LIMIT,
        wrap: Callable[[UnitOfWorkFactory], UnitOfWorkFactory] | None = None,
        metrics: Metrics = NO_METRICS,
    ) -> None:
        self.harness = harness = Harness(dice=dice, wrap=wrap)
        self.events = LocalEventBus()
        self.decisions = LocalDecisionBus()
        self.tokens = RandomTokenSource()
        self.agents = {RANDOM.id: a_random_bot()} if agents is None else dict(agents)
        self.create_guest = harness.create_guest
        self.resolve_principal = harness.resolve_principal
        self.get_match_snapshot = harness.get_match_snapshot
        self.list_my_matches = harness.list_my_matches
        self.get_match_replay = harness.get_match_replay
        self.guest_creations = harness.guest_creations
        self.session_calls = harness.session_calls
        self.match_starts = harness.match_starts
        unit_of_work, clock, ids = harness.unit_of_work, harness.clock, harness.ids
        self.catalogue = FakeCatalogue(*self.agents, unavailable=unavailable)
        self.list_bot_catalogue = ListBotCatalogue(catalogue=self.catalogue)
        self.start_match = StartMatch(
            unit_of_work=unit_of_work,
            publisher=self.events,
            clock=clock,
            ids=ids,
            catalogue=self.catalogue,
        )
        self.handle_turn_command = HandleTurnCommand(
            unit_of_work=unit_of_work,
            publisher=self.events,
            dice=harness.dice,
            clock=clock,
            metrics=metrics,
        )
        self.get_participation = GetParticipation(unit_of_work=unit_of_work)
        self.catch_up = CatchUp(unit_of_work=unit_of_work)
        self.match_sessions = MatchSessions(
            ports=SessionPorts(
                handle_turn_command=self.handle_turn_command,
                unit_of_work=unit_of_work,
                notifier=self.decisions,
                ids=ids,
                metrics=metrics,
            ),
            agents=self.agents,
        )
        self.verify_bot_token = VerifyBotToken(
            unit_of_work=unit_of_work, clock=clock, tokens=self.tokens
        )
        self.bot_calls = InMemoryRateLimiter(
            limit=calls_per_minute, window=timedelta(minutes=1), clock=clock
        )
        self.list_bot_decisions = ListBotDecisions(
            unit_of_work=unit_of_work, sessions=self.match_sessions
        )
        self.list_bot_matches = ListBotMatches(
            unit_of_work=unit_of_work, sessions=self.match_sessions
        )
        self.get_bot_match = GetBotMatch(
            unit_of_work=unit_of_work, sessions=self.match_sessions
        )
        self.set_up_bot_match = SetUpBotMatch(
            unit_of_work=unit_of_work,
            clock=clock,
            ids=ids,
            built_in=frozenset(self.agents),
        )
        self.start_bot_match = StartBotMatch(
            unit_of_work=unit_of_work,
            publisher=self.events,
            clock=clock,
            ids=ids,
            sessions=self.match_sessions,
            catalogue=self.catalogue,
            most_in_progress=most_in_progress,
        )
        self.register_bot = RegisterBot(unit_of_work=unit_of_work, clock=clock, ids=ids)
        self.issue_bot_token = IssueBotToken(
            unit_of_work=unit_of_work,
            clock=clock,
            ids=ids,
            tokens=self.tokens,
            built_in=frozenset(self.agents),
        )
        self.revoke_bot_token = RevokeBotToken(unit_of_work=unit_of_work, clock=clock)
        self.channels = MatchChannels(self, allowed_origins=(BROWSER,), metrics=metrics)
        self.bots = BotChannels(
            self,
            queue_limit=queue_limit,
            token_check_interval=token_check_interval,
            metrics=metrics,
        )
        self.events.add_listener(self.channels)
        self.decisions.add_listener(self.channels)
        self.decisions.add_listener(self.bots)
        self.app = create_api(
            self,
            session_cookie=SessionCookie(secure=False),
            random_bot_id=RANDOM.id,
            channels=self.channels,
            bots=self.bots,
            lifespan=self._lifespan,
            metrics=metrics,
        )

    def client(self) -> TestClient:
        """Return a test client of the app; open it in a ``with`` block."""
        return TestClient(self.app, base_url=PLAIN_BASE_URL)

    async def issue(self, name: str = "Sparring Partner") -> IssuedBot:
        """Register an outside bot, as the operator does, and issue it a token."""
        bot = await self.register_bot.execute(name)
        issued = await self.issue_bot_token.execute(bot.id)
        return IssuedBot(user_id=bot.id, token=issued.secret)

    async def revoke(self, token: str) -> None:
        """Revoke a token, as the operator does."""
        await self.revoke_bot_token.execute(token[:12])

    async def sign_in(self, user: User) -> str:
        """Give a person a session; return the session cookie's value."""
        return (await store_session(self.harness, user)).secret

    @asynccontextmanager
    async def _lifespan(self, _app: FastAPI) -> AsyncIterator[None]:
        """Close the channels, then the sessions, when the app stops."""
        try:
            yield
        finally:
            self.channels.close()
            self.bots.close()
            await self.match_sessions.close()


def issued(
    client: TestClient, rig: BotApiRig, name: str = "Sparring Partner"
) -> IssuedBot:
    """Register an outside bot and issue its token, in the app's event loop."""
    return in_app(client, rig.issue, name)


# --------------------------------------------------------------------- sockets


class BotPeer:
    """A test's end of one bot socket: it sends messages and reads parsed frames.

    :param socket: The socket ``TestClient.websocket_connect`` opened.
    """

    def __init__(self, socket: WebSocketTestSession) -> None:
        self.socket = socket

    def send(self, message: WireModel) -> None:
        """Send a message, written as the protocol writes it."""
        self.socket.send_text(message.model_dump_json())

    def send_text(self, text: str) -> None:
        """Send a text frame as it is."""
        self.socket.send_text(text)

    def receive(self) -> BotServerMessage:
        """Read the next frame, which must be a valid bot server message.

        :raises SocketClosedError: If the server closed the socket instead.
        """
        raw = self._next()
        if raw["type"] == "websocket.close":
            raise SocketClosedError(raw.get("code", 1000), raw.get("reason") or "")
        return parse_bot_server_message(raw["text"])

    def read_until(
        self, last: Callable[[BotServerMessage], bool]
    ) -> list[BotServerMessage]:
        """Read frames up to the first for which ``last`` holds, that one included."""
        messages = [self.receive()]
        while not last(messages[-1]):
            messages.append(self.receive())
        return messages

    def closed(self) -> tuple[int, str]:
        """Read the close the server must send next, and return its code and reason."""
        raw = self._next()
        assert raw["type"] == "websocket.close", f"expected a close, got {raw}"
        return raw.get("code", 1000), raw.get("reason") or ""

    def until_closed(self) -> tuple[int, str]:
        """Read frames until the server closes the socket; return the close."""
        while True:
            try:
                self.receive()
            except SocketClosedError as closed:
                return closed.code, closed.reason

    def receive_within(self, seconds: float) -> BotServerMessage | None:
        """Read the next frame if one comes within ``seconds``; ``None`` otherwise.

        For a frame that may not come, such as a decision of a match that has ended.
        """
        socket = self.socket

        async def within() -> Message | None:
            with anyio.move_on_after(seconds):
                return await socket._send_rx.receive()
            return None

        raw = socket.portal.call(within)
        if raw is None:
            return None
        if raw["type"] == "websocket.close":
            raise SocketClosedError(raw.get("code", 1000), raw.get("reason") or "")
        return parse_bot_server_message(raw["text"])

    def _next(self) -> Message:
        """Return the app's next ASGI message to the socket, waiting at most WAIT s."""
        socket = self.socket

        async def within() -> Message:
            with anyio.fail_after(WAIT):
                return await socket._send_rx.receive()

        return socket.portal.call(within)


@contextmanager
def connect_bot(
    client: TestClient,
    token: str | None,
    *,
    headers: Mapping[str, str] | None = None,
    path: str = BOT_CHANNEL_PATH,
) -> Iterator[BotPeer]:
    """Open a bot socket as a bot does, with its Bearer token.

    :param client: The open test client.
    :param token: The token the upgrade request presents; ``None`` for none.
    :param headers: Further headers, such as a cookie.
    :param path: The socket's path, with a query string to show it is ignored.
    """
    sent = {**(bearer(token) if token is not None else {}), **(headers or {})}
    with client.websocket_connect(path, headers=sent) as socket:
        yield BotPeer(socket)


def bot_hello(version: int = PROTOCOL_VERSION) -> BotHelloMessage:
    """Return the bot socket's ``hello``."""
    return BotHelloMessage(type="hello", protocol_version=version)


def envelope(match_id: str, command: CommandMessage) -> BotCommandMessage:
    """Return a command for the bot socket: the command in its match's envelope."""
    return BotCommandMessage(type="command", match_id=match_id, command=command)


def answers(cmd_id: UUID) -> Callable[[BotServerMessage], bool]:
    """Return whether a message answers the command ``cmd_id``: its ack or its error."""

    def check(message: BotServerMessage) -> bool:
        return (
            isinstance(message, BotAckMessage | BotErrorMessage)
            and message.cmd_id == cmd_id
        )

    return check


def is_decision(message: BotServerMessage) -> bool:
    """Return whether a message is a ``decision``."""
    return isinstance(message, BotDecision)


def an_answer(decision: BotDecision) -> CommandMessage:
    """Return what a simple bot sends for ``decision``: it rolls, plays its first legal
    play, takes, accepts and is ready."""
    turn = decision.turn_id
    match decision.kind:
        case "turn":
            return RollMessage(type="roll", cmd_id=command_id(), turn_id=turn)
        case "play":
            assert decision.plays is not None
            return SubmitPlayMessage(
                type="submit_play",
                cmd_id=command_id(),
                turn_id=turn,
                play_id=decision.plays[0].id,
            )
        case "double":
            return RespondDoubleMessage(
                type="respond_double",
                cmd_id=command_id(),
                turn_id=turn,
                response="take",
            )
        case "resignation":
            return RespondResignMessage(
                type="respond_resign", cmd_id=command_id(), turn_id=turn, accept=True
            )
        case _:
            return ReadyMessage(type="ready", cmd_id=command_id(), turn_id=turn)


def a_double(decision: BotDecision) -> OfferDoubleMessage:
    """Return a double that answers a turn ``decision``."""
    return OfferDoubleMessage(
        type="offer_double", cmd_id=command_id(), turn_id=decision.turn_id
    )
