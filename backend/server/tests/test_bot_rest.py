"""The Bot API's REST routes, through Starlette's ``TestClient`` (spec BG-50, I001 to
I004).

Each test opens one client in a ``with`` block over a ``BotApiRig``: the operator's use
cases register a bot and issue its token in the app's event loop, and the test calls
the API as a bot would, with its Bearer token. Every body is read with the protocol.
"""

import asyncio
import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Final

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from server_bot_api import (
    TO_THREE,
    BotApiRig,
    IssuedBot,
    a_random_bot,
    add_users,
    an_answer,
    bearer,
    bot_match,
    issued,
)
from server_builders import ALICE, RANDOM, a_user, run_async
from server_fakes import ScriptedDice
from server_sessions import GatedAgent, eventually
from server_sockets import command_id, in_app, roll
from starlette.types import Message

from backgammon_ai.decisions import Action, Decision
from backgammon_engine import PlayId
from backgammon_protocol import (
    BotAckMessage,
    BotDecision,
    BotDecisions,
    ErrorResponse,
    MatchSnapshot,
    OfferDoubleMessage,
    UserView,
)
from backgammon_server.api.errors import BEARER_CHALLENGE
from backgammon_server.api.paths import BOT_PREFIX
from backgammon_server.api.sessions import SESSION_COOKIE_NAME
from backgammon_server.application import MatchId, UserKind

BLACK_OPENS: Final = (1, 3)
"""An opening roll that Black, the Random bot, wins."""

ROUTES: Final = [
    ("GET", f"{BOT_PREFIX}/me"),
    ("GET", f"{BOT_PREFIX}/decisions"),
    ("POST", f"{BOT_PREFIX}/matches"),
    ("GET", f"{BOT_PREFIX}/matches/m-1"),
    ("POST", f"{BOT_PREFIX}/matches/m-1/commands"),
]
"""Every REST route of the Bot API, with a path that names a match."""


def refusal(response: Response, status: int, code: str) -> ErrorResponse:
    """Check a refusal's status and code, and return its body."""
    assert response.status_code == status, response.text
    body = ErrorResponse.model_validate_json(response.content)
    assert body.code == code
    return body


def decisions_of(response: Response) -> tuple[BotDecision, ...]:
    """Read a poll's answer."""
    assert response.status_code == 200, response.text
    return BotDecisions.model_validate_json(response.content).decisions


def start(client: TestClient, bot: IssuedBot) -> MatchSnapshot:
    """Start a 3-point match against the Random bot, as the bot."""
    response = client.post(
        f"{BOT_PREFIX}/matches",
        json={"opponent": RANDOM.id, "format": TO_THREE},
        headers=bearer(bot.token),
    )
    assert response.status_code == 201, response.text
    return MatchSnapshot.model_validate_json(response.content)


def first_decision(client: TestClient, bot: IssuedBot) -> BotDecision:
    """Poll until the bot owes a decision, and return the first."""
    response = client.get(
        f"{BOT_PREFIX}/decisions", params={"wait": 10}, headers=bearer(bot.token)
    )
    return decisions_of(response)[0]


def send(client: TestClient, bot: IssuedBot, match_id: str, body: object) -> Response:
    """Send a command body for a match, as the bot."""
    return client.post(
        f"{BOT_PREFIX}/matches/{match_id}/commands",
        content=json.dumps(body),
        headers={**bearer(bot.token), "content-type": "application/json"},
    )


@pytest.fixture
def rig() -> BotApiRig:
    return BotApiRig(dice=ScriptedDice((3, 1)))


@pytest.fixture
def client(rig: BotApiRig) -> Iterator[TestClient]:
    with rig.client() as opened:
        yield opened


# --------------------------------------------------------------------- the token


def test_a_bot_reads_the_bot_behind_its_token(
    rig: BotApiRig, client: TestClient
) -> None:
    bot = issued(client, rig)

    response = client.get(f"{BOT_PREFIX}/me", headers=bearer(bot.token))

    assert response.status_code == 200
    assert UserView.model_validate_json(response.content) == UserView(
        id=bot.user_id, display_name="Sparring Partner", kind="bot"
    )


@pytest.mark.parametrize(("method", "path"), ROUTES)
@pytest.mark.parametrize(
    "authorization",
    [None, "Basic c3BhcnJpbmc6cGFydG5lcg==", "Bearer", "Bearer not-a-token"],
    ids=["none", "another-scheme", "no-token", "malformed"],
)
def test_every_route_refuses_a_request_without_a_valid_token(
    client: TestClient, method: str, path: str, authorization: str | None
) -> None:
    headers = {} if authorization is None else {"authorization": authorization}

    response = client.request(method, path, headers=headers, json={})

    refusal(response, 401, "NOT_AUTHENTICATED")
    assert response.headers["www-authenticate"] == BEARER_CHALLENGE


def test_an_unknown_token_of_the_right_shape_is_refused_without_being_repeated(
    rig: BotApiRig, client: TestClient
) -> None:
    stranger = rig.tokens.new_token().secret

    response = client.get(f"{BOT_PREFIX}/me", headers=bearer(stranger))

    body = refusal(response, 401, "NOT_AUTHENTICATED")
    assert stranger not in response.text
    assert stranger[:12] not in body.message


def test_a_revoked_token_is_refused_from_the_very_next_request(
    rig: BotApiRig, client: TestClient
) -> None:
    bot = issued(client, rig)
    assert client.get(f"{BOT_PREFIX}/me", headers=bearer(bot.token)).status_code == 200

    in_app(client, rig.revoke, bot.token)
    response = client.get(f"{BOT_PREFIX}/me", headers=bearer(bot.token))

    assert "revoked" in refusal(response, 401, "NOT_AUTHENTICATED").message
    assert bot.token not in response.text


def test_a_token_in_the_query_string_is_never_read(
    rig: BotApiRig, client: TestClient
) -> None:
    bot = issued(client, rig)

    response = client.get(
        f"{BOT_PREFIX}/me",
        params={"token": bot.token, "access_token": bot.token},
    )

    refusal(response, 401, "NOT_AUTHENTICATED")


def test_a_bot_route_ignores_a_valid_session_cookie(
    rig: BotApiRig, client: TestClient
) -> None:
    session = in_app(client, rig.sign_in, ALICE)

    response = client.get(
        f"{BOT_PREFIX}/me", headers={"cookie": f"{SESSION_COOKIE_NAME}={session}"}
    )

    refusal(response, 401, "NOT_AUTHENTICATED")


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", "/api/v1/me"), ("GET", "/api/v1/me/matches"), ("POST", "/api/v1/matches")],
)
def test_a_cookie_route_ignores_a_valid_bot_token(
    rig: BotApiRig, client: TestClient, method: str, path: str
) -> None:
    bot = issued(client, rig)

    response = client.request(
        method,
        path,
        headers=bearer(bot.token),
        json={"opponent": "random", "format": TO_THREE},
    )

    body = refusal(response, 401, "NOT_AUTHENTICATED")
    assert "session cookie" in body.message
    assert "www-authenticate" not in response.headers


# --------------------------------------------------------------------- matches


def test_a_bot_starts_a_match_against_the_random_bot_and_reads_it(
    rig: BotApiRig, client: TestClient
) -> None:
    bot = issued(client, rig)

    response = client.post(
        f"{BOT_PREFIX}/matches",
        json={"opponent": RANDOM.id, "format": TO_THREE},
        headers=bearer(bot.token),
    )
    started = MatchSnapshot.model_validate_json(response.content)
    loaded = client.get(response.headers["location"], headers=bearer(bot.token))

    assert response.status_code == 201
    assert response.headers["location"] == f"{BOT_PREFIX}/matches/{started.match_id}"
    assert (started.seq, started.state.phase) == (1, "game_over")
    assert started.seats.white == UserView(
        id=bot.user_id, display_name="Sparring Partner", kind="bot"
    )
    assert started.seats.black.id == RANDOM.id
    assert loaded.status_code == 200
    assert (
        MatchSnapshot.model_validate_json(loaded.content).match_id == started.match_id
    )


def test_a_bot_plays_any_bot_of_the_catalogue() -> None:
    heuristic = a_user("bot-heuristic", kind=UserKind.BOT)
    rig = BotApiRig(agents={RANDOM.id: a_random_bot(), heuristic.id: a_random_bot(2)})
    asyncio.run(add_users(rig.harness, heuristic))
    with rig.client() as client:
        bot = issued(client, rig)

        response = client.post(
            f"{BOT_PREFIX}/matches",
            json={"opponent": heuristic.id, "format": TO_THREE},
            headers=bearer(bot.token),
        )

    assert response.status_code == 201
    assert MatchSnapshot.model_validate_json(response.content).seats.black.id == (
        heuristic.id
    )


def test_a_bot_that_cannot_play_is_refused_with_its_own_code() -> None:
    rig = BotApiRig(unavailable={RANDOM.id})
    with rig.client() as client:
        bot = issued(client, rig)

        response = client.post(
            f"{BOT_PREFIX}/matches",
            json={"opponent": RANDOM.id, "format": TO_THREE},
            headers=bearer(bot.token),
        )

    assert "is not available" in refusal(response, 409, "BOT_UNAVAILABLE").message


@pytest.mark.parametrize(
    "body",
    [
        {"opponent": "bot-nobody", "format": TO_THREE},
        {"opponent": ALICE.id, "format": TO_THREE},
    ],
    ids=["nobody", "a-person"],
)
def test_a_bot_plays_only_a_built_in_bot(
    rig: BotApiRig, client: TestClient, body: dict[str, object]
) -> None:
    bot = issued(client, rig)

    response = client.post(
        f"{BOT_PREFIX}/matches", json=body, headers=bearer(bot.token)
    )

    assert "no built-in bot" in refusal(response, 422, "NOT_FOUND").message


def test_another_outside_bot_is_no_opponent(rig: BotApiRig, client: TestClient) -> None:
    bot, other = issued(client, rig), issued(client, rig, "Other")

    response = client.post(
        f"{BOT_PREFIX}/matches",
        json={"opponent": other.user_id, "format": TO_THREE},
        headers=bearer(bot.token),
    )

    refusal(response, 422, "NOT_FOUND")


@pytest.mark.parametrize(
    "body",
    [
        {"opponent": RANDOM.id},
        {"opponent": RANDOM.id, "format": {"type": "match", "length": "3"}},
        {"opponent": "random", "format": TO_THREE, "side": "black"},
    ],
    ids=["no-format", "a-length-in-text", "an-unknown-field"],
)
def test_a_request_that_is_no_bot_match_request_is_refused(
    rig: BotApiRig, client: TestClient, body: dict[str, object]
) -> None:
    bot = issued(client, rig)

    response = client.post(
        f"{BOT_PREFIX}/matches", json=body, headers=bearer(bot.token)
    )

    refusal(response, 422, "INVALID_MESSAGE")


def test_a_bot_plays_at_most_its_limit_of_matches_at_once() -> None:
    rig = BotApiRig(most_in_progress=1)
    with rig.client() as client:
        bot = issued(client, rig)
        start(client, bot)

        response = client.post(
            f"{BOT_PREFIX}/matches",
            json={"opponent": RANDOM.id, "format": TO_THREE},
            headers=bearer(bot.token),
        )

    assert "already plays 1 matches" in refusal(response, 409, "LIMIT_REACHED").message


def test_a_bot_reads_only_its_own_matches(rig: BotApiRig, client: TestClient) -> None:
    bot, other = issued(client, rig), issued(client, rig, "Other")
    match = start(client, bot)

    theirs = client.get(
        f"{BOT_PREFIX}/matches/{match.match_id}", headers=bearer(other.token)
    )
    nowhere = client.get(f"{BOT_PREFIX}/matches/m-404", headers=bearer(bot.token))
    malformed = client.get(f"{BOT_PREFIX}/matches/m%201", headers=bearer(bot.token))

    refusal(theirs, 403, "FORBIDDEN")
    refusal(nowhere, 404, "NOT_FOUND")
    refusal(malformed, 422, "INVALID_MESSAGE")


# --------------------------------------------------------------------- polls


def test_a_poll_of_a_bot_without_a_match_answers_nothing(
    rig: BotApiRig, client: TestClient
) -> None:
    bot = issued(client, rig)

    response = client.get(f"{BOT_PREFIX}/decisions", headers=bearer(bot.token))

    assert decisions_of(response) == ()


def test_a_poll_answers_the_decision_with_the_numbered_plays(
    rig: BotApiRig, client: TestClient
) -> None:
    bot = issued(client, rig)
    match = start(client, bot)

    decision = first_decision(client, bot)

    assert (decision.match_id, decision.side, decision.kind) == (
        match.match_id,
        "white",
        "play",
    )
    assert decision.plays is not None
    assert [play.id for play in decision.plays] == list(range(len(decision.plays)))
    assert decision.state.game is not None
    assert decision.state.game.dice == (3, 1)


@pytest.mark.parametrize("wait", ["-1", "31", "1.5", "soon"])
def test_a_poll_waits_a_whole_number_of_seconds_up_to_thirty(
    rig: BotApiRig, client: TestClient, wait: str
) -> None:
    bot = issued(client, rig)

    response = client.get(
        f"{BOT_PREFIX}/decisions", params={"wait": wait}, headers=bearer(bot.token)
    )

    refusal(response, 422, "INVALID_MESSAGE")


def test_a_poll_wakes_when_the_bot_s_turn_comes() -> None:
    gated = GatedAgent()
    rig = BotApiRig(dice=ScriptedDice(BLACK_OPENS), agents={RANDOM.id: gated})
    with rig.client() as client:
        bot = issued(client, rig)
        match = start(client, bot)
        caller = in_app(client, rig.verify_bot_token.execute, bot.token)

        async def answer_once_polled() -> None:
            await eventually(lambda: gated.waiting is not None)
            await eventually(lambda: caller.token_id in rig.bots.feed.waiting)
            gated.answer(an_answer_for_random(gated))

        portal = client.portal
        assert portal is not None
        portal.start_task_soon(answer_once_polled)
        (decision,) = decisions_of(
            client.get(
                f"{BOT_PREFIX}/decisions",
                params={"wait": 10},
                headers=bearer(bot.token),
            )
        )

    assert (decision.match_id, decision.kind) == (match.match_id, "turn")


def test_a_poll_that_waits_in_vain_answers_nothing_after_its_wait() -> None:
    gated = GatedAgent()
    rig = BotApiRig(dice=ScriptedDice(BLACK_OPENS), agents={RANDOM.id: gated})
    with rig.client() as client:
        bot = issued(client, rig)
        start(client, bot)

        response = client.get(
            f"{BOT_PREFIX}/decisions", params={"wait": 1}, headers=bearer(bot.token)
        )

    assert decisions_of(response) == ()


def test_a_second_waiting_poll_of_a_token_is_refused_with_retry_after() -> None:
    gated = GatedAgent()
    rig = BotApiRig(dice=ScriptedDice(BLACK_OPENS), agents={RANDOM.id: gated})
    with rig.client() as client, ThreadPoolExecutor(max_workers=1) as pool:
        bot = issued(client, rig)
        start(client, bot)
        caller = in_app(client, rig.verify_bot_token.execute, bot.token)
        first = pool.submit(
            client.get,
            f"{BOT_PREFIX}/decisions",
            params={"wait": 2},
            headers=bearer(bot.token),
        )
        in_app(client, eventually, lambda: caller.token_id in rig.bots.feed.waiting)

        second = client.get(
            f"{BOT_PREFIX}/decisions", params={"wait": 2}, headers=bearer(bot.token)
        )
        at_once = client.get(f"{BOT_PREFIX}/decisions", headers=bearer(bot.token))

        assert decisions_of(first.result()) == ()
    refusal(second, 429, "LIMIT_REACHED")
    assert 1 <= int(second.headers["retry-after"]) <= 2
    assert decisions_of(at_once) == ()


@run_async
async def test_a_poll_whose_client_leaves_ends_at_once_and_leaves_nothing() -> None:
    gated = GatedAgent()
    rig = BotApiRig(dice=ScriptedDice(BLACK_OPENS), agents={RANDOM.id: gated})
    bot = await rig.issue()
    caller = await rig.verify_bot_token.execute(bot.token)
    await rig.start_bot_match.execute(caller.principal, bot_match())
    await eventually(lambda: gated.waiting is not None)
    left = asyncio.Event()
    sent: list[Message] = []

    async def receive() -> Message:
        if not sent and not left.is_set():
            sent.append({"type": "http.request"})
            return {"type": "http.request", "body": b"", "more_body": False}
        await left.wait()
        return {"type": "http.disconnect"}

    async def respond(message: Message) -> None:
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": f"{BOT_PREFIX}/decisions",
        "raw_path": f"{BOT_PREFIX}/decisions".encode(),
        "query_string": b"wait=30",
        "root_path": "",
        "headers": [(b"authorization", f"Bearer {bot.token}".encode())],
        "client": ("127.0.0.1", 50000),
        "server": ("testserver", 80),
    }
    request = asyncio.create_task(rig.app(scope, receive, respond))
    await eventually(lambda: caller.token_id in rig.bots.feed.waiting)

    left.set()
    await asyncio.wait_for(request, timeout=5)

    assert rig.bots.feed.waiting == frozenset()
    assert rig.bots.feed.followed(caller.principal.user_id) == 0
    await rig.match_sessions.close()
    assert asyncio.all_tasks() == {asyncio.current_task()}


# --------------------------------------------------------------------- commands


def test_a_command_is_acknowledged_and_a_resend_is_a_duplicate(
    rig: BotApiRig, client: TestClient
) -> None:
    bot = issued(client, rig)
    match = start(client, bot)
    command = an_answer(first_decision(client, bot))
    body = json.loads(command.model_dump_json())

    first = send(client, bot, match.match_id, body)
    again = send(client, bot, match.match_id, body)

    assert first.status_code == 200
    assert BotAckMessage.model_validate_json(first.content) == BotAckMessage(
        type="ack", match_id=match.match_id, cmd_id=command.cmd_id, duplicate=False
    )
    assert BotAckMessage.model_validate_json(again.content).duplicate
    log = in_app(client, rig.harness.log, MatchId(match.match_id))
    assert sum(1 for event in log if event.cmd_id == str(command.cmd_id)) == 1


def test_a_command_for_a_decision_that_has_passed_is_a_stale_turn(
    rig: BotApiRig, client: TestClient
) -> None:
    bot = issued(client, rig)
    match = start(client, bot)
    decision = first_decision(client, bot)
    late = roll(decision.turn_id - 1)

    response = send(client, bot, match.match_id, json.loads(late.model_dump_json()))

    refusal(response, 409, "STALE_TURN")


@pytest.mark.parametrize(
    ("field", "status", "code"),
    [("play", 422, "UNKNOWN_PLAY"), ("double", 409, "WRONG_PHASE")],
)
def test_a_command_the_rules_refuse_gets_the_engine_s_code(
    rig: BotApiRig, client: TestClient, field: str, status: int, code: str
) -> None:
    bot = issued(client, rig)
    match = start(client, bot)
    decision = first_decision(client, bot)
    if field == "play":
        body: dict[str, object] = {
            "type": "submit_play",
            "cmd_id": str(command_id()),
            "turn_id": decision.turn_id,
            "play_id": 999,
        }
    else:
        body = json.loads(
            OfferDoubleMessage(
                type="offer_double", cmd_id=command_id(), turn_id=decision.turn_id
            ).model_dump_json()
        )

    response = send(client, bot, match.match_id, body)

    refusal(response, status, code)
    assert in_app(client, rig.harness.current, MatchId(match.match_id))[1] == (
        decision.turn_id
    )


def test_a_bot_acts_only_in_its_own_matches(rig: BotApiRig, client: TestClient) -> None:
    bot, other = issued(client, rig), issued(client, rig, "Other")
    match = start(client, bot)
    decision = first_decision(client, bot)
    body = json.loads(an_answer(decision).model_dump_json())

    theirs = send(client, other, match.match_id, body)
    nowhere = send(client, bot, "m-404", body)

    refusal(theirs, 403, "FORBIDDEN")
    refusal(nowhere, 404, "NOT_FOUND")


@pytest.mark.parametrize(
    "body",
    [
        {"type": "hello", "protocol_version": 2, "last_seq": 0},
        {"type": "roll", "cmd_id": "not-a-uuid", "turn_id": 4},
        {
            "type": "roll",
            "cmd_id": "01a2a7ec-2200-4000-8000-000000000001",
            "turn_id": 4,
        },
        {"type": "roll", "turn_id": 4},
        {"type": "teleport", "cmd_id": "01a2a7ec-2200-7000-8000-000000000001"},
        [],
    ],
    ids=["hello", "no-uuid", "a-uuid-v4", "no-cmd-id", "unknown-type", "not-an-object"],
)
def test_a_body_that_is_no_command_is_refused(
    rig: BotApiRig, client: TestClient, body: object
) -> None:
    bot = issued(client, rig)
    match = start(client, bot)

    response = send(client, bot, match.match_id, body)

    refusal(response, 422, "INVALID_MESSAGE")


def test_a_body_that_is_no_json_is_refused(rig: BotApiRig, client: TestClient) -> None:
    bot = issued(client, rig)
    match = start(client, bot)

    response = client.post(
        f"{BOT_PREFIX}/matches/{match.match_id}/commands",
        content=b"{not json",
        headers={**bearer(bot.token), "content-type": "application/json"},
    )

    refusal(response, 422, "INVALID_MESSAGE")


def test_a_command_while_the_server_stops_is_503_and_can_be_sent_again(
    rig: BotApiRig, client: TestClient
) -> None:
    bot = issued(client, rig)
    match = start(client, bot)
    body = json.loads(an_answer(first_decision(client, bot)).model_dump_json())
    in_app(client, rig.match_sessions.close)

    response = send(client, bot, match.match_id, body)

    assert "shutting down" in refusal(response, 503, "INTERNAL_ERROR").message


# --------------------------------------------------------------------- the rate


def test_a_token_past_its_rate_waits_as_retry_after_says() -> None:
    rig = BotApiRig(calls_per_minute=2)
    with rig.client() as client:
        bot = issued(client, rig)
        first = client.get(f"{BOT_PREFIX}/me", headers=bearer(bot.token))
        second = client.get(f"{BOT_PREFIX}/decisions", headers=bearer(bot.token))

        third = client.get(f"{BOT_PREFIX}/me", headers=bearer(bot.token))
        rig.harness.clock.advance(timedelta(seconds=61))
        later = client.get(f"{BOT_PREFIX}/me", headers=bearer(bot.token))

    assert (first.status_code, second.status_code) == (200, 200)
    body = refusal(third, 429, "LIMIT_REACHED")
    assert third.headers["retry-after"] == "60"
    assert "call again in 60 s" in body.message
    assert later.status_code == 200


def test_each_token_has_a_rate_of_its_own() -> None:
    rig = BotApiRig(calls_per_minute=1)
    with rig.client() as client:
        bot, other = issued(client, rig), issued(client, rig, "Other")
        client.get(f"{BOT_PREFIX}/me", headers=bearer(bot.token))

        refused = client.get(f"{BOT_PREFIX}/me", headers=bearer(bot.token))
        theirs = client.get(f"{BOT_PREFIX}/me", headers=bearer(other.token))

    refusal(refused, 429, "LIMIT_REACHED")
    assert theirs.status_code == 200


# --------------------------------------------------------------------- helpers


def an_answer_for_random(gated: GatedAgent) -> Decision:
    """The Random bot's first legal play, for its gated agent."""
    assert gated.waiting is not None
    return Decision(action=Action.PLAY, play_id=PlayId(0))
