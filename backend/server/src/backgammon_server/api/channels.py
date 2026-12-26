"""The live channels of the matches: the WebSocket route, its handshake, its fan-out.

A participant plays a match through ``/ws/matches/{match_id}`` (ADR-005). The handshake
of :meth:`MatchChannels.serve` admits a socket in this order, so that nothing is learned
before the step that may learn it:

1. a page whose ``Origin`` is not on the allowlist gets no socket at all: the handshake
   fails with HTTP 403 (cross-site WebSocket hijacking, :mod:`~.origins`);
2. the socket is accepted, then closed with a code when the session cookie names no
   valid session (4401), the match does not exist (4404), or the principal holds no
   seat in it (4403); a server that is stopping closes it with 1012;
3. an admitted socket is served by a :class:`~.connection.Connection` until it ends.

A socket whose principal holds no seat is a **watcher** when the match is an
exhibition between two built-in bots (BG-67, ADR-017), and refused with 4403 otherwise,
as before. A watcher is admitted only below the bounds of
:data:`MAX_WATCHERS_PER_MATCH` and :data:`MAX_WATCHERS_PER_CLIENT` (the client's
address, as the guest limits name it): past them the socket closes with 4429.

:class:`MatchChannels` is also the observer of the match sessions (Y221): the
composition root adds it as a listener of the application's event bus and decision
bus. Every batch of events a command commits reaches every connection of the match
that has said ``hello``, and every pending decision reaches the connections of the
seat's holder only. Neither listener ever waits: each puts the delivery on the
connection's own queue.

It keeps the presence of each match's seats too (:func:`presence_of`): a seat is online
while its holder has a connection that has said ``hello``, and a bot's seat always is;
every other connection hears of it whenever it changes.
"""

import logging
import re
from collections.abc import Collection, Iterable, Mapping
from types import MappingProxyType
from typing import Final, Protocol

from fastapi import APIRouter, WebSocket

from backgammon_protocol import (
    IDENTIFIER_PATTERN,
    MAX_IDENTIFIER_LENGTH,
    ErrorCode,
    PresenceMessage,
    PresenceStatus,
)
from backgammon_server.api.connection import (
    SEND_QUEUE_LIMIT,
    CloseCode,
    Connection,
    ConnectionPorts,
)
from backgammon_server.api.errors import refusal_for
from backgammon_server.api.limits import client_key
from backgammon_server.api.origins import MAX_LOGGED_ORIGIN, admits_origin
from backgammon_server.api.paths import MATCH_CHANNEL_PATH
from backgammon_server.api.sessions import SESSION_COOKIE_NAME, authenticate
from backgammon_server.application import (
    CatchUp,
    GetParticipation,
    GetWatching,
    MatchId,
    MatchSessions,
    NotAParticipantError,
    Participation,
    PendingDecision,
    Player,
    Principal,
    RecordedEvent,
    ResolvePrincipal,
    UserId,
    UserKind,
)
from backgammon_server.application.logs import bind, event
from backgammon_server.application.metrics import NO_METRICS, Metrics

__all__ = [
    "MAX_WATCHERS_PER_CLIENT",
    "MAX_WATCHERS_PER_MATCH",
    "ChannelUseCases",
    "MatchChannels",
    "match_channel_router",
    "presence_of",
]

_LOGGER: Final = logging.getLogger(__name__)

MAX_WATCHERS_PER_MATCH: Final = 100
"""How many watchers one match's channel serves at once."""

MAX_WATCHERS_PER_CLIENT: Final = 10
"""How many watchers one client address has open at once, across the matches."""

TOO_MANY_WATCHERS: Final = "too many watchers: reconnect later"
"""The close reason of a watcher past a bound."""

_CLOSE_CODES: Final[Mapping[ErrorCode, CloseCode]] = MappingProxyType(
    {
        "NOT_AUTHENTICATED": CloseCode.NOT_AUTHENTICATED,
        "FORBIDDEN": CloseCode.FORBIDDEN,
        "NOT_FOUND": CloseCode.NOT_FOUND,
    }
)
"""The close code of each refusal the handshake expects; any other is a failure."""


class ChannelUseCases(Protocol):
    """The use cases the match channels call.

    The composition root's ``Application`` has them, and so does any test rig that
    wires them.
    """

    @property
    def resolve_principal(self) -> ResolvePrincipal:
        """Turns the session cookie into a principal."""

    @property
    def get_participation(self) -> GetParticipation:
        """Checks that the principal holds a seat, and returns its place."""

    @property
    def catch_up(self) -> CatchUp:
        """Reads what a client missed."""

    @property
    def match_sessions(self) -> MatchSessions:
        """The single writer of each match, which every command goes through."""


def presence_of(
    white: Player, black: Player, connected: Collection[UserId]
) -> PresenceMessage:
    """Return the presence of a match's seats.

    :param white: The player of White.
    :param black: The player of Black.
    :param connected: The users with a connection to the match that has said ``hello``.
    :return: Each seat ``online`` when its player is connected, or is a bot: every bot
        decides in the server.

    >>> from backgammon_server.application import UserKind
    >>> alice = Player(
    ...     user_id=UserId("alice"), display_name="Alice", kind=UserKind.GUEST
    ... )
    >>> bot = Player(
    ...     user_id=UserId("bot-random"), display_name="Random", kind=UserKind.BOT
    ... )
    >>> presence = presence_of(alice, bot, connected=())
    >>> presence.white, presence.black
    ('offline', 'online')
    """
    return PresenceMessage(
        type="presence",
        white=_status(white, connected),
        black=_status(black, connected),
    )


def _status(player: Player, connected: Collection[UserId]) -> PresenceStatus:
    """Return whether a seat's player is there."""
    online = player.kind is UserKind.BOT or player.user_id in connected
    return "online" if online else "offline"


class _Room:
    """One match's connections that have said ``hello``, and its players."""

    __slots__ = ("black", "connections", "white")

    def __init__(self, participation: Participation) -> None:
        """Start with the match's players and no connection."""
        self.white = participation.white
        self.black = participation.black
        self.connections: list[Connection] = []

    def presence(self) -> PresenceMessage:
        """Return the presence of the match's seats now."""
        connected = {
            connection.user_id
            for connection in self.connections
            if not connection.watching
        }
        return presence_of(self.white, self.black, connected)


class MatchChannels:
    """The live channels of the matches: their sockets, their fan-out, their presence.

    :param use_cases: The use cases the channels call.
    :param allowed_origins: The origins whose pages may open a socket, in canonical
        form (the settings' ``BG_ALLOWED_ORIGINS``).
    :param queue_limit: How many items each connection's queue holds.
    :param watching: Admits a watcher to an exhibition (BG-67); without it no socket
        watches, and a stranger to a match is refused as always.
    :param watchers_per_match: How many watchers a match's channel serves at once.
    :param watchers_per_client: How many watchers one client address has open at once.
    :param metrics: Counts the sockets and the commands they refuse (BG-74).
    """

    __slots__ = (
        "_allowed_origins",
        "_connections",
        "_per_client",
        "_per_match",
        "_ports",
        "_rooms",
        "_use_cases",
        "_watchers",
        "_watching",
        "closed",
    )

    def __init__(  # noqa: PLR0913 (the use cases and the bounds, all keyword-only)
        self,
        use_cases: ChannelUseCases,
        *,
        allowed_origins: Iterable[str],
        queue_limit: int = SEND_QUEUE_LIMIT,
        watching: GetWatching | None = None,
        watchers_per_match: int = MAX_WATCHERS_PER_MATCH,
        watchers_per_client: int = MAX_WATCHERS_PER_CLIENT,
        metrics: Metrics = NO_METRICS,
    ) -> None:
        """Keep the use cases; no socket is open yet."""
        self._use_cases = use_cases
        self._watching = watching
        self._per_match = watchers_per_match
        self._per_client = watchers_per_client
        self._watchers: dict[Connection, str] = {}
        self._allowed_origins = frozenset(allowed_origins)
        self._ports = ConnectionPorts(
            hub=self,
            sessions=use_cases.match_sessions,
            catch_up=use_cases.catch_up,
            queue_limit=queue_limit,
            metrics=metrics,
        )
        self._rooms: dict[MatchId, _Room] = {}
        self._connections: set[Connection] = set()
        self.closed = False
        """Whether the channels have closed, because the server is stopping."""

    async def serve(self, websocket: WebSocket, match_id: str) -> None:
        """Admit a socket to a match's channel, and serve it until it ends.

        :param websocket: The socket, before its handshake completes.
        :param match_id: The match the path names, as written.
        """
        origin = websocket.headers.get("origin")
        if not admits_origin(origin, self._allowed_origins):
            # A warning, so that a deployment that forgot its origin sees why.
            _LOGGER.warning(
                "a socket from origin %r was refused: it is not on BG_ALLOWED_ORIGINS",
                origin,
                extra=event(
                    "socket.refused",
                    kind="player",
                    code=CloseCode.FORBIDDEN,
                    reason="origin",
                    origin=(origin or "")[:MAX_LOGGED_ORIGIN],
                ),
            )
            await websocket.close(CloseCode.FORBIDDEN)
            return
        await websocket.accept()
        admitted = await self._admit(websocket, match_id)
        if self.closed:
            admitted = CloseCode.SERVICE_RESTART
        if isinstance(admitted, CloseCode):
            _refused(admitted, reason="admission")
            await websocket.close(admitted, admitted.reason)
            return
        principal, participation = admitted
        client = client_key(None if websocket.client is None else websocket.client.host)
        if participation.is_watcher and self._too_many_watchers(participation, client):
            _refused(CloseCode.LIMIT_REACHED, reason="watchers")
            await websocket.close(CloseCode.LIMIT_REACHED, TOO_MANY_WATCHERS)
            return
        connection = Connection(
            websocket,
            principal=principal,
            participation=participation,
            ports=self._ports,
        )
        self._connections.add(connection)
        if participation.is_watcher:
            self._watchers[connection] = client
        try:
            with bind(match_id=participation.match_id):
                await connection.serve()
        finally:
            self._connections.discard(connection)
            self._watchers.pop(connection, None)

    def join(self, connection: Connection) -> PresenceMessage:
        """Deliver the match's events, decisions and presence to ``connection`` too.

        Joining again changes nothing. When the connection brings its seat online, the
        match's other connections hear of it.

        :param connection: A connection that has said ``hello``.
        :return: The presence of the match's seats now.
        """
        room = self._rooms.get(connection.match_id)
        if room is None:
            room = self._rooms[connection.match_id] = _Room(connection.participation)
        if connection in room.connections:
            return room.presence()
        before = room.presence()
        room.connections.append(connection)
        now = room.presence()
        if now != before:
            _tell(room, now, but=connection)
        return now

    def leave(self, connection: Connection) -> None:
        """Stop delivering to ``connection``, which may never have joined.

        When its seat goes offline, the match's other connections hear of it; a match
        whose last connection leaves is forgotten.

        :param connection: A connection that ends.
        """
        room = self._rooms.get(connection.match_id)
        if room is None or connection not in room.connections:
            return
        before = room.presence()
        room.connections.remove(connection)
        if not room.connections:
            del self._rooms[connection.match_id]
            return
        now = room.presence()
        if now != before:
            _tell(room, now, but=None)

    async def on_events(
        self, match_id: MatchId, events: tuple[RecordedEvent, ...]
    ) -> None:
        """Deliver a command's committed events to every connection of the match.

        :param match_id: The match.
        :param events: The events, in order.
        """
        room = self._rooms.get(match_id)
        if room is not None:
            for connection in tuple(room.connections):
                connection.deliver_events(events)

    async def on_decision(self, decision: PendingDecision) -> None:
        """Deliver a pending decision to the connections of its holder only.

        :param decision: The decision a client seat now owes its match.
        """
        room = self._rooms.get(decision.match_id)
        if room is not None:
            for connection in tuple(room.connections):
                if connection.user_id == decision.user_id:
                    connection.deliver_decision(decision)

    def close(self) -> None:
        """Close every socket with 1012, and refuse new ones: the server is stopping.

        Closing again does nothing more.
        """
        self.closed = True
        for connection in tuple(self._connections):
            connection.abort(CloseCode.SERVICE_RESTART)

    async def _participation(
        self, principal: Principal, match_id: MatchId
    ) -> Participation:
        """Return the principal's place in the match: a participant's, else a watcher's.

        :raises NotAParticipantError: If it holds no seat, and the match is no
            exhibition between two bots (or the channels admit no watcher).
        """
        try:
            return await self._use_cases.get_participation.execute(principal, match_id)
        except NotAParticipantError:
            if self._watching is None:
                raise
            return await self._watching.execute(principal, match_id)

    def _too_many_watchers(self, place: Participation, client: str) -> bool:
        """Tell whether the match, or the client, has all the watchers it may."""
        on_match = sum(
            1 for watcher in self._watchers if watcher.match_id == place.match_id
        )
        of_client = sum(1 for address in self._watchers.values() if address == client)
        return on_match >= self._per_match or of_client >= self._per_client

    async def _admit(
        self, websocket: WebSocket, match_id: str
    ) -> tuple[Principal, Participation] | CloseCode:
        """Return who the socket serves and its place, or why it is refused."""
        try:
            principal = await authenticate(
                self._use_cases.resolve_principal,
                websocket.cookies.get(SESSION_COOKIE_NAME),
            )
            if not _is_identifier(match_id):
                return CloseCode.NOT_FOUND
            participation = await self._participation(principal, MatchId(match_id))
        except Exception as error:  # every refusal closes the socket with its code
            return _close_code(error)
        return principal, participation


def match_channel_router(channels: MatchChannels) -> APIRouter:
    """Build the router of the matches' live channels.

    FastAPI leaves WebSocket routes out of the OpenAPI document: the channel's messages
    are the protocol's unions, which the contract exports on their own (ADR-006).

    :param channels: The channels that serve the sockets.
    """
    router = APIRouter()

    @router.websocket(MATCH_CHANNEL_PATH, name="match_channel")
    async def match_channel(websocket: WebSocket, match_id: str) -> None:
        """Serve a participant's live channel to its match."""
        await channels.serve(websocket, match_id)

    return router


def _tell(room: _Room, presence: PresenceMessage, *, but: Connection | None) -> None:
    """Deliver a new presence to the room's connections, ``but`` the one named."""
    for connection in tuple(room.connections):
        if connection is not but:
            connection.deliver_presence(presence)


def _is_identifier(text: str) -> bool:
    """Tell whether ``text`` may be a match's id: the protocol's identifier."""
    return (
        len(text) <= MAX_IDENTIFIER_LENGTH
        and re.fullmatch(IDENTIFIER_PATTERN, text) is not None
    )


def _close_code(error: Exception) -> CloseCode:
    """Return the close code of a refused handshake; log a failure."""
    code = _CLOSE_CODES.get(refusal_for(error).error.code)
    if code is None:
        _LOGGER.error(
            "a socket could not be admitted",
            exc_info=error,
            extra=event("socket.failed", kind="player", reason="admission"),
        )
        return CloseCode.INTERNAL_ERROR
    return code


def _refused(code: CloseCode, *, reason: str) -> None:
    """Log a socket that was refused after its handshake, with the code it closes by."""
    _LOGGER.info(
        "a socket was refused with %d (%s)",
        code,
        reason,
        extra=event("socket.refused", kind="player", code=code, reason=reason),
    )
