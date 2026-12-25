"""The Bot API's REST client (BG-51, F006): a bot's calls, with a Bearer token.

:class:`BotClient` speaks the routes of the Bot API (the reference is the page
``06-bot-api.md`` of the protocol chapter): it checks the token (``GET
/api/v1/bot/me``), starts, lists and reads matches, long-polls for decisions and posts
commands. Every reply is read by the protocol's own strict models, so a reply that this
SDK does not understand is a :class:`~backgammon_bot.errors.ProtocolViolationError`, not
a half-read value. The client raises the SDK's errors and nothing of ``httpx2``:

====================  ==========================================================
Server's reply        Error
====================  ==========================================================
401                   :class:`~backgammon_bot.errors.TokenRejectedError`
429                   :class:`~backgammon_bot.errors.TooManyCallsError`, with the
                      ``Retry-After`` the server sent
5xx, no answer        :class:`~backgammon_bot.errors.ConnectionLostError`
any other refusal     :class:`~backgammon_bot.errors.CommandRefusedError`, with the
                      server's code
====================  ==========================================================

The client also makes the two transports (:meth:`BotClient.long_poll`,
:meth:`BotClient.socket`) that :class:`~backgammon_bot.runner.BotRunner` plays through.
The token is sent in the ``Authorization`` header of each request and kept in a private
slot: it is in no URL, no message and no ``repr`` (N002).
"""

from collections.abc import Mapping
from typing import Final, Self
from urllib.parse import quote, urlsplit

import httpx2
from pydantic import ValidationError

from backgammon_bot.bearer import bearer_header
from backgammon_bot.errors import (
    CommandRefusedError,
    ConnectionLostError,
    InvalidServerUrlError,
    ProtocolViolationError,
    TokenRejectedError,
    TooManyCallsError,
)
from backgammon_bot.long_poll import MAX_POLL_WAIT, LongPollTransport
from backgammon_bot.socket_transport import SocketTransport
from backgammon_protocol import (
    BotAckMessage,
    BotDecision,
    BotDecisions,
    BotMatchDetail,
    BotMatches,
    BotMatchRequest,
    CommandMessage,
    ErrorResponse,
    MatchSnapshot,
    UserView,
    WireModel,
)

__all__ = ["BotClient"]

_API: Final = "/api/v1/bot"
_SOCKET_PATH: Final = "/ws/bot"
_SOCKET_SCHEMES: Final = {"http": "ws", "https": "wss"}
_CONNECT_TIMEOUT: Final = 10.0
_POLL_SLACK: Final = 15.0
"""Seconds a poll's read may take beyond its wait before the client gives up on it."""

_PAGE: Final = 20
"""How many matches a page of the list holds unless the caller says."""

_JSON: Final = {"content-type": "application/json"}


class BotClient:
    """The Bot API's routes, called with a bot's token.

    :param base_url: Where the server is, such as ``http://localhost:8000``; a path
        prefix, if the server is mounted under one, is kept.
    :param token: The bot token the operator issued.
    :param http: An ``httpx2`` client to send through, which the caller then owns and
        closes; by default the client makes and closes its own.
    :raises InvalidServerUrlError: If ``base_url`` is not an ``http://`` or ``https://``
        URL with a host.
    :raises TokenRejectedError: If the token is empty or cannot be an ``Authorization``
        header's value.
    """

    __slots__ = ("_headers", "_http", "_owns_http", "_root", "_token")

    def __init__(
        self, base_url: str, token: str, *, http: httpx2.AsyncClient | None = None
    ) -> None:
        """Check the address and the token; make the HTTP client unless given one."""
        self._root = _root_of(base_url)
        self._headers = bearer_header(token)
        self._token = token
        self._owns_http = http is None
        self._http = (
            httpx2.AsyncClient(timeout=httpx2.Timeout(_CONNECT_TIMEOUT))
            if http is None
            else http
        )

    def __repr__(self) -> str:
        """Name the server, never the token."""
        return f"{type(self).__name__}(base_url={self._root!r})"

    async def __aenter__(self) -> Self:
        """Return the client, to be used in an ``async with`` block."""
        return self

    async def __aexit__(self, *_exc: object) -> None:
        """Close what the client made."""
        await self.aclose()

    async def aclose(self) -> None:
        """Close the HTTP client, if the client made it; an injected one stays open."""
        if self._owns_http:
            await self._http.aclose()

    # --------------------------------------------------------------------- transports

    @property
    def socket_url(self) -> str:
        """Where the bot socket is: the server's address with ``ws://`` or ``wss://``."""
        scheme, _, rest = self._root.partition("://")
        return f"{_SOCKET_SCHEMES[scheme]}://{rest}{_SOCKET_PATH}"

    def long_poll(self, wait: int = MAX_POLL_WAIT) -> LongPollTransport:
        """Return the long-poll transport over this client.

        :param wait: Seconds each poll waits for a decision, from 1 to 30.
        """
        return LongPollTransport(self, wait=wait)

    def socket(self) -> SocketTransport:
        """Return the bot socket's transport, which connects when the runner asks."""
        return SocketTransport(self.socket_url, self._token)

    # --------------------------------------------------------------------- the routes

    async def me(self) -> UserView:
        """Return the bot behind the token, which also checks the token.

        :raises TokenRejectedError: If the server does not accept it.
        """
        response = await self._call("GET", "/me")
        return _read(UserView, response, "/me")

    async def start_match(self, request: BotMatchRequest) -> MatchSnapshot:
        """Start a match against a built-in bot, and return it.

        :param request: The opponent, by its user id (``bot-random``), and the format.
        :raises CommandRefusedError: If the opponent is not a built-in bot
            (``NOT_FOUND``) or the bot already plays as many matches as it may
            (``LIMIT_REACHED``).
        """
        response = await self._call(
            "POST", "/matches", content=request.model_dump_json(), headers=_JSON
        )
        return _read(MatchSnapshot, response, "/matches")

    async def match(self, match_id: str) -> MatchSnapshot:
        """Return one of the bot's matches as it stands; its phase says when it is over.

        :raises CommandRefusedError: If the bot holds no seat in it, or there is none.
        """
        response = await self._call("GET", f"/matches/{quote(match_id, safe='')}")
        return _read(MatchSnapshot, response, "/matches/{id}")

    async def list_matches(
        self, *, limit: int = _PAGE, cursor: str | None = None
    ) -> BotMatches:
        """List the bot's own matches, newest first, a page at a time (BG-60).

        These are the matches where the bot holds a seat, in progress and finished, the
        ones it started and the ones the operator set up for it: a bot has no lobby to
        find a match in, and one that lost its context resumes from this list.

        :param limit: The most matches the page holds, from 1 to 100.
        :param cursor: The ``next_cursor`` of the previous page, to get the next, older
            one; none for the first page.
        :raises CommandRefusedError: If the server refuses the size or the cursor
            (``INVALID_MESSAGE``).
        """
        params: dict[str, int | str] = {"limit": limit}
        if cursor is not None:
            params["cursor"] = cursor
        response = await self._call("GET", "/matches", params=params)
        return _read(BotMatches, response, "/matches")

    async def match_detail(self, match_id: str) -> BotMatchDetail:
        """Read one of the bot's matches in detail: what it owes, and how it stands.

        The detail carries the match's line, its view and the decision the bot owes now,
        with the numbered legal plays for a play; once the match is over there is no
        decision, and ``status`` and ``result`` say how it ended. Another bot's match, a
        guest's and one that does not exist are all ``NOT_FOUND``.

        :raises CommandRefusedError: ``NOT_FOUND`` if the bot holds no seat in it.
        """
        response = await self._call(
            "GET", f"/matches/{quote(match_id, safe='')}/detail"
        )
        return _read(BotMatchDetail, response, "/matches/{id}/detail")

    async def poll(self, wait: int = MAX_POLL_WAIT) -> tuple[BotDecision, ...]:
        """List the decisions the bot owes, waiting up to ``wait`` seconds for one.

        :param wait: Seconds to wait when it owes none, from 0 to 30. The server lets
            one poll of a token wait at a time: another is refused as a limit.
        :return: Every decision the bot's seats owe, oldest match first; none when the
            wait ran out.
        """
        response = await self._call(
            "GET",
            "/decisions",
            params={"wait": wait},
            timeouts=httpx2.Timeout(
                _CONNECT_TIMEOUT, read=wait + _POLL_SLACK, pool=_CONNECT_TIMEOUT
            ),
        )
        return _read(BotDecisions, response, "/decisions").decisions

    async def send(self, match_id: str, command: CommandMessage) -> BotAckMessage:
        """Send a command over REST and return its ``ack``.

        Sending the same command again, with the same ``cmd_id``, changes nothing and is
        answered with an ``ack`` marked as a duplicate.

        :raises CommandRefusedError: If the server refuses it; its ``code`` says why
            (``STALE_TURN``: the decision passed).
        :raises ConnectionLostError: If no answer came, or the server is stopping: send
            it again.
        """
        response = await self._call(
            "POST",
            f"/matches/{quote(match_id, safe='')}/commands",
            content=command.model_dump_json(),
            headers=_JSON,
        )
        return _read(BotAckMessage, response, "/matches/{id}/commands")

    # --------------------------------------------------------------------- plumbing

    async def _call(  # noqa: PLR0913 (one request's parts, all keyword-only)
        self,
        method: str,
        route: str,
        *,
        content: str | None = None,
        params: Mapping[str, int | str] | None = None,
        headers: Mapping[str, str] | None = None,
        timeouts: httpx2.Timeout | None = None,
    ) -> httpx2.Response:
        """Make one request with the token, and raise the SDK's error for a failure."""
        path = f"{_API}{route}"
        try:
            response = await self._http.request(
                method,
                f"{self._root}{path}",
                content=content,
                params=params,
                headers={**self._headers, **(headers or {})},
                timeout=httpx2.USE_CLIENT_DEFAULT if timeouts is None else timeouts,
            )
        except httpx2.TransportError as error:
            msg = f"the server did not answer {method} {path} ({type(error).__name__})"
            raise ConnectionLostError(msg) from error
        if response.is_success:
            return response
        raise _error_for(response, f"{method} {path}")


def _root_of(base_url: str) -> str:
    """Return the server's address without a trailing slash, or refuse it."""
    parts = urlsplit(base_url)
    if parts.scheme not in _SOCKET_SCHEMES or not parts.hostname:
        msg = (
            f"the server's address must be an http:// or https:// URL, not {base_url!r}"
        )
        raise InvalidServerUrlError(msg)
    return f"{parts.scheme}://{parts.netloc}{parts.path.rstrip('/')}"


def _read[M: WireModel](model: type[M], response: httpx2.Response, route: str) -> M:
    """Read a reply with the protocol's strict model, or say what is wrong with it."""
    try:
        return model.model_validate_json(response.content)
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(str(step) for step in problem['loc'])}: {problem['msg']}"
            for problem in error.errors(include_url=False, include_input=False)[:3]
        )
        msg = (
            f"the server's answer to {route} is not what this SDK reads ({problems}): "
            "is the SDK older than the server?"
        )
        raise ProtocolViolationError(msg) from error


def _error_for(response: httpx2.Response, call: str) -> Exception:
    """Return the SDK's error for a reply that is not a success."""
    status = response.status_code
    if status == httpx2.codes.UNAUTHORIZED:
        return TokenRejectedError()
    if status >= httpx2.codes.INTERNAL_SERVER_ERROR:
        return ConnectionLostError(f"the server answered {call} with {status}")
    refusal = _refusal_in(response)
    if status == httpx2.codes.TOO_MANY_REQUESTS:
        words = f"{call} was refused as too many calls"
        if refusal is not None:
            words = f"{words}: {refusal.message}"
        return TooManyCallsError(words, retry_after=_wait_in(response))
    if refusal is None:
        return ProtocolViolationError(
            f"the server answered {call} with {status} and a body this SDK cannot read"
        )
    return CommandRefusedError(refusal.code, refusal.message)


def _refusal_in(response: httpx2.Response) -> ErrorResponse | None:
    """Read the ``ErrorResponse`` a refusal carries; ``None`` if the body is not one."""
    try:
        return ErrorResponse.model_validate_json(response.content)
    except ValidationError:
        return None


def _wait_in(response: httpx2.Response) -> float | None:
    """Read ``Retry-After`` as whole seconds; ``None`` if absent or not a number."""
    value = response.headers.get("retry-after", "")
    return float(value) if value.isdecimal() else None
