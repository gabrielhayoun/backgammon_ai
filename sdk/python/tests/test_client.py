"""The REST client, against an in-memory fake of the Bot API (BG-51, U003)."""

import json
from typing import NoReturn

import httpx2
import pytest
from sdk_builders import (
    MATCH,
    ack,
    decision,
    match_detail,
    match_page,
    match_summary,
    snapshot,
)
from sdk_rest import BASE_URL, TOKEN, FakeRest, answered, refused

from backgammon_bot.client import BotClient
from backgammon_bot.errors import (
    CommandRefusedError,
    ConnectionLostError,
    InvalidServerUrlError,
    ProtocolViolationError,
    TokenRejectedError,
    TooManyCallsError,
)
from backgammon_bot.ids import uuid7
from backgammon_bot.long_poll import LongPollTransport
from backgammon_bot.socket_transport import SocketTransport
from backgammon_protocol import (
    BotDecisions,
    BotMatchRequest,
    MatchToPoints,
    RollMessage,
    UserView,
)

pytestmark = pytest.mark.anyio

ME = "/api/v1/bot/me"
DECISIONS = "/api/v1/bot/decisions"
MATCHES = "/api/v1/bot/matches"
COMMANDS = f"/api/v1/bot/matches/{MATCH}/commands"
SPARRING = UserView(id="bot-sparring", display_name="Sparring Partner", kind="bot")


def client_for(rest: FakeRest, base_url: str = BASE_URL) -> BotClient:
    return BotClient(base_url, TOKEN, http=rest.client())


def lost(request: httpx2.Request) -> NoReturn:
    raise httpx2.ConnectError("connection refused", request=request)


def timed_out(request: httpx2.Request) -> NoReturn:
    raise httpx2.ReadTimeout("too slow", request=request)


async def test_me_asks_who_the_token_stands_for() -> None:
    rest = FakeRest()
    rest.on("GET", ME, answered(SPARRING))

    bot = await client_for(rest).me()

    assert bot == SPARRING
    assert [r.url.path for r in rest.requests] == [ME]


async def test_every_request_carries_the_bearer_token_and_no_cookie() -> None:
    rest = FakeRest()
    rest.on("GET", ME, answered(SPARRING))
    rest.on("GET", DECISIONS, answered(BotDecisions(decisions=())))
    client = client_for(rest)

    await client.me()
    await client.poll(0)

    for request in rest.requests:
        assert request.headers["authorization"] == f"Bearer {TOKEN}"
        assert "cookie" not in request.headers
        assert TOKEN not in str(request.url)


async def test_a_poll_asks_for_its_wait_and_waits_longer_than_that() -> None:
    rest = FakeRest()
    rest.on("GET", DECISIONS, answered(BotDecisions(decisions=())))

    await client_for(rest).poll(30)

    (request,) = rest.requests
    assert request.url.params["wait"] == "30"
    timeout = request.extensions["timeout"]
    assert timeout["read"] > 30
    assert timeout["connect"] <= 10


async def test_a_poll_returns_the_decisions_it_listed() -> None:
    owed = decision("play", turn_id=3)
    rest = FakeRest()
    rest.on("GET", DECISIONS, answered(BotDecisions(decisions=(owed,))))

    assert await client_for(rest).poll(1) == (owed,)


async def test_a_poll_that_ran_out_lists_none() -> None:
    rest = FakeRest()
    rest.on("GET", DECISIONS, answered(BotDecisions(decisions=())))

    assert await client_for(rest).poll(1) == ()


async def test_a_command_is_posted_as_json_and_answered_with_its_ack() -> None:
    command = RollMessage(type="roll", cmd_id=uuid7(), turn_id=5)
    rest = FakeRest()
    rest.on("POST", COMMANDS, answered(ack(MATCH, command.cmd_id, duplicate=True)))

    answer = await client_for(rest).send(MATCH, command)

    assert answer.duplicate is True
    assert answer.cmd_id == command.cmd_id
    (request,) = rest.requests
    assert request.headers["content-type"] == "application/json"
    assert json.loads(request.content) == {
        "type": "roll",
        "cmd_id": str(command.cmd_id),
        "turn_id": 5,
    }


async def test_a_match_is_started_with_its_request() -> None:
    wanted = BotMatchRequest(
        opponent="bot-random", format=MatchToPoints(type="match", length=3)
    )
    rest = FakeRest()
    rest.on("POST", MATCHES, answered(snapshot(), status=201))

    started = await client_for(rest).start_match(wanted)

    assert started.match_id == MATCH
    (request,) = rest.requests
    assert json.loads(request.content) == {
        "opponent": "bot-random",
        "format": {"type": "match", "length": 3},
    }


async def test_a_match_is_read_as_it_stands() -> None:
    rest = FakeRest()
    rest.on(
        "GET",
        f"{MATCHES}/{MATCH}",
        answered(snapshot(phase="match_over", winner="white")),
    )

    read = await client_for(rest).match(MATCH)

    assert read.state.phase == "match_over"


async def test_the_bots_matches_are_listed_a_page_at_a_time() -> None:
    page = match_page(match_summary("m-2"), match_summary("m-1", over=True))
    rest = FakeRest()
    rest.on("GET", MATCHES, answered(page))

    listed = await client_for(rest).list_matches()

    assert listed == page
    (request,) = rest.requests
    assert dict(request.url.params) == {"limit": "20"}


async def test_a_listing_asks_for_its_size_and_its_cursor() -> None:
    rest = FakeRest()
    rest.on("GET", MATCHES, answered(match_page(match_summary(), next_cursor="abc")))

    listed = await client_for(rest).list_matches(limit=5, cursor="MjAyNi0xMi0yNQ")

    assert listed.next_cursor == "abc"
    (request,) = rest.requests
    assert dict(request.url.params) == {"limit": "5", "cursor": "MjAyNi0xMi0yNQ"}
    assert TOKEN not in str(request.url)


async def test_a_match_is_read_in_detail_with_the_decision_it_owes() -> None:
    rest = FakeRest()
    rest.on("GET", f"{MATCHES}/{MATCH}/detail", answered(match_detail("play")))

    read = await client_for(rest).match_detail(MATCH)

    assert read.owes_decision is True
    assert read.decision is not None
    assert read.decision.kind == "play"


async def test_a_finished_match_in_detail_owes_nothing() -> None:
    rest = FakeRest()
    rest.on("GET", f"{MATCHES}/{MATCH}/detail", answered(match_detail(None)))

    read = await client_for(rest).match_detail(MATCH)

    assert read.status == "finished"
    assert read.decision is None
    assert read.result == "won"


async def test_a_stranger_s_match_in_detail_is_not_found() -> None:
    rest = FakeRest()
    rest.on(
        "GET",
        f"{MATCHES}/m-other/detail",
        refused(404, "NOT_FOUND", "no such match"),
    )

    with pytest.raises(CommandRefusedError) as raised:
        await client_for(rest).match_detail("m-other")

    assert raised.value.code == "NOT_FOUND"


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (409, "STALE_TURN", CommandRefusedError),
        (409, "WRONG_PHASE", CommandRefusedError),
        (409, "LIMIT_REACHED", CommandRefusedError),
        (422, "UNKNOWN_PLAY", CommandRefusedError),
        (403, "FORBIDDEN", CommandRefusedError),
        (404, "NOT_FOUND", CommandRefusedError),
    ],
)
async def test_a_refusal_carries_the_servers_code(
    status: int, code: str, error: type[Exception]
) -> None:
    rest = FakeRest()
    rest.on("POST", COMMANDS, refused(status, code, "the decision passed"))

    with pytest.raises(error) as raised:
        await client_for(rest).send(
            MATCH, RollMessage(type="roll", cmd_id=uuid7(), turn_id=1)
        )

    assert isinstance(raised.value, CommandRefusedError)
    assert raised.value.code == code
    assert "the decision passed" in str(raised.value)


async def test_a_refused_token_is_a_token_error_and_never_repeated() -> None:
    rest = FakeRest()
    rest.on(
        "GET",
        ME,
        refused(401, "NOT_AUTHENTICATED", headers={"www-authenticate": "Bearer"}),
    )

    with pytest.raises(TokenRejectedError) as raised:
        await client_for(rest).me()

    assert TOKEN not in str(raised.value)
    assert "operator" in str(raised.value)


@pytest.mark.parametrize(
    ("headers", "waits"),
    [({"retry-after": "7"}, 7.0), ({}, None), ({"retry-after": "soon"}, None)],
)
async def test_a_limit_says_how_long_to_wait(
    headers: dict[str, str], waits: float | None
) -> None:
    rest = FakeRest()
    rest.on(
        "GET", DECISIONS, refused(429, "LIMIT_REACHED", "slow down", headers=headers)
    )

    with pytest.raises(TooManyCallsError) as raised:
        await client_for(rest).poll(1)

    assert raised.value.retry_after == waits
    assert "slow down" in str(raised.value)


async def test_a_limit_with_an_unreadable_body_is_still_a_limit() -> None:
    rest = FakeRest()
    rest.on("GET", DECISIONS, answered(None, status=429, headers={"retry-after": "2"}))

    with pytest.raises(TooManyCallsError) as raised:
        await client_for(rest).poll(1)

    assert raised.value.retry_after == 2.0


@pytest.mark.parametrize("status", [500, 502, 503])
async def test_a_server_that_fails_or_stops_is_a_lost_connection(status: int) -> None:
    rest = FakeRest()
    rest.on("POST", COMMANDS, refused(status, "INTERNAL_ERROR", "stopping"))

    with pytest.raises(ConnectionLostError, match=str(status)):
        await client_for(rest).send(
            MATCH, RollMessage(type="roll", cmd_id=uuid7(), turn_id=1)
        )


@pytest.mark.parametrize("failure", [lost, timed_out])
async def test_a_failed_transport_is_a_lost_connection(failure) -> None:  # type: ignore[no-untyped-def]
    rest = FakeRest()
    rest.on("GET", ME, failure)

    with pytest.raises(ConnectionLostError, match="GET /api/v1/bot/me"):
        await client_for(rest).me()


async def test_a_body_the_models_refuse_is_a_protocol_violation() -> None:
    rest = FakeRest()
    rest.on(
        "GET",
        ME,
        httpx2.Response(
            200, json={"id": "x", "display_name": "x", "kind": "bot", "new": 1}
        ),
    )

    with pytest.raises(ProtocolViolationError, match="new"):
        await client_for(rest).me()


async def test_a_refusal_the_models_refuse_is_a_protocol_violation() -> None:
    rest = FakeRest()
    rest.on("POST", COMMANDS, httpx2.Response(409, text="<html>conflict</html>"))

    with pytest.raises(ProtocolViolationError, match="409"):
        await client_for(rest).send(
            MATCH, RollMessage(type="roll", cmd_id=uuid7(), turn_id=1)
        )


async def test_a_path_prefix_in_the_base_url_is_kept() -> None:
    rest = FakeRest()
    rest.on("GET", "/bots/api/v1/bot/me", answered(SPARRING))

    await client_for(rest, "https://example.test/bots/").me()

    assert rest.requests[0].url.host == "example.test"


@pytest.mark.parametrize(
    ("base_url", "socket_url"),
    [
        ("http://localhost:8000", "ws://localhost:8000/ws/bot"),
        ("http://localhost:8000/", "ws://localhost:8000/ws/bot"),
        ("https://bots.example", "wss://bots.example/ws/bot"),
        ("https://example.test/prefix/", "wss://example.test/prefix/ws/bot"),
    ],
)
def test_the_sockets_address_follows_the_base_url(
    base_url: str, socket_url: str
) -> None:
    assert BotClient(base_url, TOKEN).socket_url == socket_url


@pytest.mark.parametrize(
    "base_url",
    ["", "localhost:8000", "ftp://localhost", "http://", "ws://localhost/ws"],
)
def test_a_base_url_that_is_not_http_is_refused(base_url: str) -> None:
    with pytest.raises(InvalidServerUrlError, match="http"):
        BotClient(base_url, TOKEN)


@pytest.mark.parametrize("token", ["", "bgb_has a space", "bgb_line\nbreak", "bgb_é"])
def test_a_token_no_header_can_carry_is_refused(token: str) -> None:
    with pytest.raises(TokenRejectedError) as raised:
        BotClient(BASE_URL, token)

    if token:
        assert token not in str(raised.value)


def test_the_token_is_in_no_repr() -> None:
    client = BotClient(BASE_URL, TOKEN)

    assert TOKEN not in repr(client)
    assert BASE_URL in repr(client)
    assert TOKEN not in repr(client.socket())
    assert TOKEN not in repr(client.long_poll())


async def test_a_client_made_with_an_http_client_leaves_it_open() -> None:
    rest = FakeRest()
    http = rest.client()

    async with BotClient(BASE_URL, TOKEN, http=http):
        pass

    assert not http.is_closed
    await http.aclose()


async def test_a_client_closes_the_http_client_it_made() -> None:
    client = BotClient(BASE_URL, TOKEN)

    async with client:
        pass

    assert client._http.is_closed  # there is no other way to see it


def test_the_client_makes_both_transports() -> None:
    client = BotClient(BASE_URL, TOKEN)

    assert isinstance(client.long_poll(wait=12), LongPollTransport)
    assert isinstance(client.socket(), SocketTransport)
