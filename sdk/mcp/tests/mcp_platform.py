"""An in-memory fake of the Bot API's HTTP routes, over a :class:`FakeGateway` (Z303).

The tests import this module as ``mcp_platform``. The fake answers the requests of the
SDK's real :class:`~backgammon_bot.client.BotClient` through ``httpx2.MockTransport``:
it checks the Bearer token, reads the commands the client posts, and writes the replies
and the refusals as the server does (the protocol's models, an ``ErrorResponse`` and a
status), so a test that plays through it exercises the whole path from a tool to the
wire and back, token header included, with nothing on a network. The matches, the
decisions and the failures are the gateway's: a test scripts those.
"""

import json
from typing import Final

import httpx2
from mcp_fakes import FakeGateway
from pydantic import TypeAdapter

from backgammon_bot import (
    BotClient,
    CommandRefusedError,
    ConnectionLostError,
    TokenRejectedError,
    TooManyCallsError,
)
from backgammon_protocol import (
    BotDecisions,
    BotMatchRequest,
    CommandMessage,
    WireModel,
)

TOKEN: Final = "bgb_PLANTEDsecretPLANTEDsecretPLANTEDsecret000"  # noqa: S105
"""A token in the shape of the operator's, planted so that tests can search for it."""

BASE_URL: Final = "http://bots.test:8000"
_API: Final = "/api/v1/bot"
_STATUS: Final = {
    "STALE_TURN": 409,
    "WRONG_PHASE": 409,
    "WRONG_SIDE": 409,
    "CUBE_UNAVAILABLE": 409,
    "UNKNOWN_PLAY": 422,
    "INVALID_MESSAGE": 422,
    "FORBIDDEN": 403,
    "NOT_FOUND": 404,
    "LIMIT_REACHED": 409,
}
_COMMANDS: Final = TypeAdapter[CommandMessage](CommandMessage)


class FakePlatform:
    """The Bot API's routes, as far as the tools use them, over a gateway.

    :param gateway: The world: its matches, its decisions and its faults.
    :param token: The only token the fake accepts.
    """

    def __init__(self, gateway: FakeGateway, token: str = TOKEN) -> None:
        self.gateway = gateway
        self.token = token
        self.requests: list[httpx2.Request] = []
        """Every request the client made."""
        self.garbage = False
        """Whether the next reply is a body that no model of the protocol reads."""

    def client(self, token: str | None = None) -> BotClient:
        """Return the SDK's real client, wired to this fake.

        :param token: The token the client presents; the fake's own by default.
        """
        http = httpx2.AsyncClient(transport=httpx2.MockTransport(self._handle))
        return BotClient(BASE_URL, token or self.token, http=http)

    async def _handle(self, request: httpx2.Request) -> httpx2.Response:
        """Answer one request."""
        self.requests.append(request)
        if request.headers.get("authorization") != f"Bearer {self.token}":
            return _refusal(401, "NOT_AUTHENTICATED", "no valid token")
        try:
            return await self._route(request)
        except CommandRefusedError as refused:
            return _refusal(_STATUS[refused.code], refused.code, refused.message)
        except TooManyCallsError as limited:
            headers = {"retry-after": str(int(limited.retry_after or 1))}
            return _refusal(429, "LIMIT_REACHED", "slow down", headers)
        except TokenRejectedError:
            return _refusal(401, "NOT_AUTHENTICATED", "revoked")
        except ConnectionLostError:
            raise httpx2.ConnectError("connection refused", request=request) from None

    async def _route(self, request: httpx2.Request) -> httpx2.Response:
        """Run a request on the gateway, and write its reply."""
        path = request.url.path.removeprefix(_API).strip("/").split("/")
        if self.garbage:
            self.garbage = False
            return httpx2.Response(200, text="<html>a proxy's page</html>")
        model: WireModel | None = None
        match request.method, path:
            case "GET", ["me"]:
                model = await self.gateway.me()
            case "GET", ["decisions"]:
                wait = int(request.url.params["wait"])
                model = BotDecisions(decisions=await self.gateway.poll(wait))
            case "POST", ["matches"]:
                to_start = BotMatchRequest.model_validate_json(request.content)
                started = await self.gateway.start_match(to_start)
                return _reply(started, 201)
            case "GET", ["matches"]:
                params = request.url.params
                limit, cursor = int(params["limit"]), params.get("cursor")
                model = await self.gateway.list_matches(limit=limit, cursor=cursor)
            case "GET", ["matches", match_id, "detail"]:
                model = await self.gateway.match_detail(match_id)
            case "POST", ["matches", match_id, "commands"]:
                command = _COMMANDS.validate_json(request.content)
                model = await self.gateway.send(match_id, command)
        return _reply(model) if model else _refusal(404, "NOT_FOUND", "no such route")


def _reply(model: WireModel, status: int = 200) -> httpx2.Response:
    """Write a model as the server does."""
    return httpx2.Response(
        status,
        content=model.model_dump_json().encode(),
        headers={"content-type": "application/json"},
    )


def _refusal(
    status: int, code: str, message: str, headers: dict[str, str] | None = None
) -> httpx2.Response:
    """Write a refusal as the server does: an ``ErrorResponse`` and a status."""
    return httpx2.Response(
        status,
        content=json.dumps({"code": code, "message": message}).encode(),
        headers={"content-type": "application/json", **(headers or {})},
    )
