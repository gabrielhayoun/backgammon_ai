"""Structured logs, end to end (spec BG-73): the request line, the ids and the canaries.

Each test drives the real app (the REST API, a match's socket, the Bot API) over the
in-memory harness with the real log handler writing to a string, and reads what an
operator would read. The canary scan plants a value for each secret the server holds and
shows that none of them is in a line, in either format.
"""

import asyncio
import io
import json
import logging
import random
import sys
from collections.abc import Mapping
from datetime import timedelta
from typing import Final, override

import pytest
from fastapi.testclient import TestClient
from server_api import PLAIN_BASE_URL, api_for, client_for, store_session
from server_arena import ALICE as ARENA_ALICE
from server_arena import HEURISTIC as ARENA_HEURISTIC
from server_arena import RANDOM as ARENA_RANDOM
from server_arena import ArenaRig, between, guest
from server_bot_api import (
    BotApiRig,
    bearer,
    bot_hello,
    connect_bot,
    envelope,
    issued,
)
from server_bot_api import answers as bot_answers
from server_builders import ALICE, MONEY_JACOBY, ONE_POINT, RANDOM, run_async
from server_fakes import ScriptedDice
from server_harness import Harness
from server_sessions import InstantAgent, eventually
from server_sockets import (
    BROWSER,
    ClientView,
    Peer,
    SocketRig,
    an_answer,
    answers,
    connect,
    hello,
    in_app,
    play_on,
    ready,
    roll,
)
from starlette.websockets import WebSocketDisconnect

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import Decision, DecisionRequest
from backgammon_ai.fallbacks import report_fallback
from backgammon_ai.policies import RandomPolicy
from backgammon_ai.policy import policy_decision
from backgammon_engine import DieFace
from backgammon_protocol import AckMessage, BotDecision, ErrorMessage
from backgammon_server.api.origins import MAX_LOGGED_ORIGIN
from backgammon_server.api.paths import BOT_PREFIX, match_channel_path
from backgammon_server.api.request_log import QUIET_ROUTES, REQUEST_ID_HEADER
from backgammon_server.api.sessions import SESSION_COOKIE_NAME
from backgammon_server.application import FixedSeating, MatchId
from backgammon_server.application.bot_tokens import NewToken
from backgammon_server.application.identity import Session, SessionGrant
from backgammon_server.application.ids import SessionId, TokenHash
from backgammon_server.infrastructure.dice import SeededDiceSource
from backgammon_server.infrastructure.logs import HANDLER_NAME, configure_logging
from backgammon_server.infrastructure.settings import Settings
from backgammon_server.main import claude_client_from, create_app

WHITE_OPENS: Final[tuple[DieFace, DieFace]] = (3, 1)
"""An opening roll that White wins, with 3-1."""

REQUEST_ID: Final = "0b1c7d2e-1111-4222-8333-444455556666"
"""A well-formed ``X-Request-ID``: a UUID."""

TO_FIVE: Final = {
    "opponent": "random",
    "format": {"type": "match", "length": 5},
    "difficulty": None,
}


class Capture:
    """The process's log, written to a string by the real handler.

    :param fmt: ``json`` or ``text``.
    :param level: The level of ``BG_LOG_LEVEL``.
    :param environ: The environment whose secrets the handler masks.
    """

    def __init__(
        self,
        fmt: str = "json",
        level: str = "INFO",
        environ: Mapping[str, str] | None = None,
    ) -> None:
        self.out = io.StringIO()
        variables = {
            "BG_ENV": "development",
            "BG_LOG_FORMAT": fmt,
            "BG_LOG_LEVEL": level,
            **(environ or {}),
        }
        self.settings = Settings.from_environ(variables)
        configure_logging(self.settings, environ=variables, stream=self.out)

    @property
    def text(self) -> str:
        """Everything written so far."""
        return self.out.getvalue()

    def lines(self) -> list[dict[str, object]]:
        """Every line, parsed; only for the JSON format."""
        return [json.loads(line) for line in self.text.splitlines()]

    def closed_sockets(self) -> bool:
        """Whether a socket has closed: its line is written when the server is done."""
        return bool(self.events("socket.closed"))

    def events(self, name: str) -> list[dict[str, object]]:
        """The lines that say the event ``name``."""
        return [line for line in self.lines() if line["event"] == name]


@pytest.fixture
def captured() -> Capture:
    """The log of a JSON-format process at INFO."""
    return Capture()


def sign_in_alice(client: TestClient, rig: SocketRig) -> None:
    """Give Alice a session whose id is ``session-`` and her user id."""
    in_app(client, store_session, rig.harness, ALICE)


def hot_seat(client: TestClient, rig: SocketRig, *, money: bool = False) -> str:
    """Sign Alice in, and start a hot-seat match of hers."""
    sign_in_alice(client, rig)
    if money:
        return in_app(client, rig.harness.hot_seat, MONEY_JACOBY)
    return in_app(client, rig.harness.hot_seat)


# --------------------------------------------------------------------- the request line


def test_a_request_is_logged_once_with_its_route_status_duration_and_error_code(
    captured: Capture,
) -> None:
    client = client_for(api_for(Harness()))

    response = client.get(
        "/api/v1/me?token=query-secret", headers={REQUEST_ID_HEADER: REQUEST_ID}
    )

    assert response.status_code == 401
    (line,) = captured.events("http.request")
    assert line["level"] == "INFO"
    assert (line["method"], line["route"], line["status"]) == ("GET", "/api/v1/me", 401)
    assert line["error_code"] == "NOT_AUTHENTICATED"
    assert isinstance(line["duration_ms"], float)
    assert line["request_id"] == REQUEST_ID
    assert len(captured.lines()) == 1, "nothing else is written for the request"
    assert "query-secret" not in captured.text


def test_the_request_id_is_echoed_and_a_malformed_one_is_replaced(
    captured: Capture,
) -> None:
    client = client_for(api_for(Harness()))

    kept = client.get("/api/v1/bots", headers={REQUEST_ID_HEADER: REQUEST_ID})
    replaced = client.get("/api/v1/bots", headers={REQUEST_ID_HEADER: "bad id; drop"})
    made = client.get("/api/v1/bots")

    assert kept.headers[REQUEST_ID_HEADER] == REQUEST_ID
    for response in (replaced, made):
        assert response.headers[REQUEST_ID_HEADER] != "bad id; drop"
        assert len(response.headers[REQUEST_ID_HEADER]) == 16
    assert replaced.headers[REQUEST_ID_HEADER] != made.headers[REQUEST_ID_HEADER]
    assert [line["request_id"] for line in captured.events("http.request")] == [
        REQUEST_ID,
        replaced.headers[REQUEST_ID_HEADER],
        made.headers[REQUEST_ID_HEADER],
    ]
    assert "drop" not in captured.text


def test_an_unmatched_path_logs_no_path_and_a_route_logs_its_template(
    captured: Capture,
) -> None:
    client = client_for(api_for(Harness()))

    client.get("/api/v1/nowhere/secret-looking-path")
    client.get("/api/v1/matches/some-match-id")

    unmatched, templated = captured.events("http.request")
    assert unmatched["route"] == "unmatched"
    assert unmatched["status"] == 404
    assert templated["route"] == "/api/v1/matches/{match_id}"
    assert "secret-looking-path" not in captured.text
    assert "some-match-id" not in captured.text


def test_a_probe_is_a_debug_line_so_that_a_quiet_server_stays_quiet() -> None:
    assert "/api/v1/health" in QUIET_ROUTES
    quiet = Capture(level="INFO")
    client = client_for(api_for(Harness()))

    client.get("/api/v1/health")

    assert quiet.text == ""
    loud = Capture(level="DEBUG")
    client.get("/api/v1/health")
    (line,) = [x for x in loud.events("http.request") if x["route"] == "/api/v1/health"]
    assert line["level"] == "DEBUG"


def test_an_unhandled_failure_is_logged_once_and_its_request_line_says_500(
    captured: Capture,
) -> None:
    app = api_for(Harness())

    @app.get("/boom")
    async def boom() -> None:
        msg = "the store is on fire"
        raise RuntimeError(msg)

    response = client_for(app, raise_server_exceptions=True).get(
        "/boom", headers={REQUEST_ID_HEADER: REQUEST_ID}
    )

    assert response.status_code == 500
    (failed,) = captured.events("http.failed")
    (request,) = captured.events("http.request")
    assert failed["level"] == "ERROR"
    assert failed["exc_type"] == "RuntimeError"
    assert "the store is on fire" in str(failed["exception"])
    assert request["level"] == "WARNING"
    assert request["status"] == 500
    assert request["error_code"] == "INTERNAL_ERROR"
    assert failed["request_id"] == REQUEST_ID
    assert request["request_id"] == REQUEST_ID
    assert captured.text.count("Traceback") == 1, "the error is logged once"


# ------------------------------------------------------------- one command's ids


def test_one_command_shares_its_ids_from_the_socket_frame_to_the_event_append(
    captured: Capture,
) -> None:
    rig = SocketRig(dice=ScriptedDice(WHITE_OPENS))
    with rig.client() as client:
        match = hot_seat(client, rig)
        with connect(client, match) as alice:
            alice.send(hello())
            alice.receive_many(3)
            start = ready(turn_id=1)
            alice.send(start)
            alice.read_until(answers(start.cmd_id))
        in_app(client, eventually, captured.closed_sockets)

    (connected,) = captured.events("socket.connected")
    (closed,) = captured.events("socket.closed")
    (applied,) = captured.events("command.applied")
    assert connected["kind"] == "player"
    assert connected["user_id"] == ALICE.id
    assert applied["command_id"] == str(start.cmd_id)
    assert applied["match_id"] == connected["match_id"] == closed["match_id"] == match
    connection = connected["connection_id"]
    assert connection
    assert connection == applied["connection_id"] == closed["connection_id"]
    assert (applied["user_id"], applied["action"]) == (ALICE.id, "StartNextGame")
    assert closed["code"] in {1000, 1001, 1005, 1006}
    # The test client cancels the server's task as it leaves, as a restart would.
    assert closed["reason"] in {"client_left", "cancelled"}


def test_a_repeated_and_a_refused_command_are_logged_with_the_ids_and_the_code(
    captured: Capture,
) -> None:
    rig = SocketRig(dice=ScriptedDice(WHITE_OPENS))
    with rig.client() as client:
        match = hot_seat(client, rig)
        with connect(client, match) as alice:
            alice.send(hello())
            alice.receive_many(3)
            start = ready(turn_id=1)
            alice.send(start)
            alice.read_until(answers(start.cmd_id))
            alice.send(start)
            again = alice.read_until(answers(start.cmd_id))[-1]
            late = roll(turn_id=1)
            alice.send(late)
            refused = alice.read_until(answers(late.cmd_id))[-1]

    assert again == AckMessage(type="ack", cmd_id=start.cmd_id, duplicate=True)
    assert isinstance(refused, ErrorMessage)
    assert refused.code == "STALE_TURN"
    (repeated,) = captured.events("command.repeated")
    (denied,) = captured.events("command.refused")
    (connected,) = captured.events("socket.connected")
    assert repeated["command_id"] == str(start.cmd_id)
    assert denied["command_id"] == str(late.cmd_id)
    assert denied["error_code"] == "STALE_TURN"
    assert denied["level"] == "INFO"
    for line in (repeated, denied):
        assert line["connection_id"] == connected["connection_id"]
        assert line["match_id"] == match


def play_until(peer: Peer, view: ClientView, *, events: int) -> None:
    """Answer each decision once until the client has seen ``events`` events."""
    answered: set[int] = set()
    while view.seq < events:
        view.apply(peer.receive())
        decision = view.owes()
        if decision is not None and decision.turn_id not in answered:
            peer.send(an_answer(decision))
            answered.add(decision.turn_id)


def test_a_bots_decisions_and_commands_carry_the_match_but_not_the_senders_ids(
    captured: Capture,
) -> None:
    bot = InstantAgent(RandomPolicy(random.Random(5)))  # noqa: S311 - seeded play
    rig = SocketRig(dice=SeededDiceSource(5), agents={RANDOM.id: bot})
    with rig.client() as client:
        sign_in_alice(client, rig)
        match = in_app(client, rig.harness.against_bot)
        with connect(client, match) as alice:
            alice.send(hello())
            play_until(alice, ClientView(), events=40)

    decided = captured.events("bot.decided")
    assert decided, "the bot decided at least once"
    for line in decided:
        assert line["bot_id"] == RANDOM.id
        assert line["match_id"] == match
        assert line["fallback"] is False
        assert "reason" not in line
        assert isinstance(line["duration_ms"], float)
        assert line["duration_ms"] >= 0
        assert "connection_id" not in line
        assert "command_id" not in line
    applied = captured.events("command.applied")
    bots = [line for line in applied if line["user_id"] == RANDOM.id]
    people = [line for line in applied if line["user_id"] == ALICE.id]
    assert bots
    assert people
    assert all("connection_id" not in line and line["command_id"] for line in bots)
    assert all(line["connection_id"] for line in people)
    assert len({line["command_id"] for line in applied}) == len(applied)


class FallingBackAgent(Agent):
    """A seat whose policy cannot decide: its fallback plays, and says so."""

    @override
    async def decide(self, request: DecisionRequest) -> Decision:
        report_fallback("deadline")
        return policy_decision(RandomPolicy(random.Random(2)), request)  # noqa: S311


def test_a_decision_that_the_fallback_made_says_so_and_why(captured: Capture) -> None:
    rig = SocketRig(dice=SeededDiceSource(5), agents={RANDOM.id: FallingBackAgent()})
    with rig.client() as client:
        sign_in_alice(client, rig)
        match = in_app(client, rig.harness.against_bot)
        with connect(client, match) as alice:
            alice.send(hello())
            play_until(alice, ClientView(), events=12)

    decided = captured.events("bot.decided")
    assert decided
    assert all(
        line["fallback"] is True and line["reason"] == "deadline" for line in decided
    )


# --------------------------------------------------------------------- refused sockets


def test_a_refused_socket_says_why_with_the_close_code(captured: Capture) -> None:
    rig = SocketRig(dice=ScriptedDice(WHITE_OPENS))
    with rig.client() as client:
        match = hot_seat(client, rig)
        evil = "https://evil.example/" + "x" * 300
        with (
            pytest.raises(WebSocketDisconnect),
            connect(client, match, origin=evil),
        ):
            pass
        with connect(client, match, user=None) as nobody:
            nobody.closed()
        with connect(client, "no-such-match") as lost:
            lost.closed()

    origin, unauthenticated, unknown = captured.events("socket.refused")
    assert (origin["level"], origin["code"], origin["reason"]) == (
        "WARNING",
        4403,
        "origin",
    )
    assert len(str(origin["origin"])) == MAX_LOGGED_ORIGIN
    assert (unauthenticated["code"], unauthenticated["reason"]) == (4401, "admission")
    assert (unknown["code"], unknown["kind"]) == (4404, "player")
    assert not captured.events("socket.connected")


def test_a_bot_socket_is_logged_by_kind_and_its_refusals_by_code(
    captured: Capture,
) -> None:
    rig = BotApiRig(dice=ScriptedDice(WHITE_OPENS))
    with rig.client() as client:
        bot = issued(client, rig)
        with connect_bot(client, "bgb_not-a-real-token") as stranger:
            stranger.closed()
        match = client.post(
            f"{BOT_PREFIX}/matches",
            json={"opponent": RANDOM.id, "format": {"type": "match", "length": 3}},
            headers=bearer(bot.token),
        ).json()["match_id"]
        with connect_bot(client, bot.token) as peer:
            peer.send(bot_hello())
            decision = peer.read_until(lambda m: isinstance(m, BotDecision))[-1]
            assert isinstance(decision, BotDecision)
            late = roll(decision.turn_id - 1)
            peer.send(envelope(match, late))
            peer.read_until(bot_answers(late.cmd_id))
        in_app(client, eventually, captured.closed_sockets)

    (refused,) = captured.events("socket.refused")
    (connected,) = captured.events("socket.connected")
    (denied,) = captured.events("command.refused")
    assert (refused["kind"], refused["code"]) == ("bot", 4401)
    assert (connected["kind"], connected["user_id"]) == ("bot", bot.user_id)
    assert denied["error_code"] == "STALE_TURN"
    assert denied["connection_id"] == connected["connection_id"]
    assert denied["match_id"] == match
    assert denied["command_id"] == str(late.cmd_id)


# --------------------------------------------------------------------- the arena


@run_async
async def test_an_exhibition_start_is_logged_with_its_guest_and_its_bots(
    captured: Capture,
) -> None:
    bots = FixedSeating(
        {
            ARENA_RANDOM.id: InstantAgent(RandomPolicy(random.Random(1))),  # noqa: S311
            ARENA_HEURISTIC.id: InstantAgent(RandomPolicy(random.Random(2))),  # noqa: S311
        }
    )
    rig = await ArenaRig(agents=bots).seed()

    shown = await rig.start.execute(
        guest(ARENA_ALICE),
        between(ARENA_RANDOM.id, ARENA_HEURISTIC.id, settings=ONE_POINT),
    )
    await rig.sessions.close()

    (line,) = captured.events("arena.started")
    assert line["match_id"] == shown.entry.match_id
    assert line["user_id"] == ARENA_ALICE.id
    assert (line["white"], line["black"]) == (ARENA_RANDOM.id, ARENA_HEURISTIC.id)
    assert line["paid"] is False


# --------------------------------------------------------------------- set-up


def test_only_the_process_environment_sets_the_logs_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BG_ENV", "development")
    monkeypatch.setenv("BG_LOG_LEVEL", "debug")
    root = logging.getLogger()

    def names() -> list[str]:
        return [handler.get_name() for handler in root.handlers]

    create_app({"BG_ENV": "development"})
    assert HANDLER_NAME not in names()

    create_app()
    assert names().count(HANDLER_NAME) == 1
    assert root.level == logging.DEBUG


def test_a_missing_llm_extra_is_a_config_line_that_names_the_variable_only(
    monkeypatch: pytest.MonkeyPatch, captured: Capture
) -> None:
    monkeypatch.setitem(sys.modules, "backgammon_ai.llm.environment", None)

    claude_client_from({"BG_ANTHROPIC_API_KEY": CANARIES["anthropic"]})

    (line,) = captured.events("server.config")
    assert line["level"] == "WARNING"
    assert line["variable"] == "BG_ANTHROPIC_API_KEY"
    assert CANARIES["anthropic"] not in captured.text


# --------------------------------------------------------------------- volume


def test_catching_up_and_replaying_a_long_match_write_no_line_per_event(
    captured: Capture,
) -> None:
    rig = SocketRig(dice=SeededDiceSource(7))
    with rig.client() as client:
        match = hot_seat(client, rig, money=True)
        client.cookies.set(SESSION_COOKIE_NAME, f"session-{ALICE.id}")
        version = in_app(client, play_all, rig, match)
        before = len(captured.lines())
        with connect(client, match) as alice:
            alice.send(hello())
            alice.receive_many(5)
        in_app(client, eventually, captured.closed_sockets)
        replay = client.get(f"/api/v1/matches/{match}/replay")
        wrote = captured.lines()[before:]

    assert version >= LONG_MATCH
    assert replay.status_code == 200
    events = [str(line["event"]) for line in wrote]
    assert sorted(events) == [
        "http.request",
        "socket.closed",
        "socket.connected",
    ], f"{version} events, {len(wrote)} lines"


LONG_MATCH: Final = 120
"""How many events the match of the volume test holds."""


async def play_all(rig: SocketRig, match: str) -> int:
    """Play Alice's money match through the use case until it holds a long log."""
    return await play_on(rig.harness, MatchId(match), until=LONG_MATCH)


# --------------------------------------------------------------------- start-up


def test_the_start_up_says_where_the_data_lives_and_what_the_sweeper_did(
    captured: Capture,
) -> None:
    with TestClient(create_app({"BG_ENV": "development"}), base_url=PLAIN_BASE_URL):
        pass

    (storage,) = captured.events("server.storage")
    (swept,) = captured.events("sweep.completed")
    (ready_line,) = captured.events("server.ready")
    assert storage["storage"] == "memory"
    assert storage["level"] == "WARNING"
    assert (swept["scanned"], swept["resumed"]) == (0, 0)
    assert ready_line["resumed"] == 0
    total = ready_line["total"]
    assert isinstance(total, int)
    assert total >= 1


# --------------------------------------------------------------------- redaction


CANARIES: Final = {
    "session": "CANARY-session-cookie-7d2f9c41",
    "anthropic": "canary-anthropic-key-5b1e8a77",
    "openai": "canary-openai-key-93c0d2f1",
    "database": "canary-db-password-4421ab",
    "wrong_bearer": "bgb_CANARY-wrong-bearer-token-0000",
}
"""A planted value for each secret the server holds or is sent."""

DATABASE_URL: Final = f"postgresql://app:{CANARIES['database']}@127.0.0.1:1/backgammon"
"""A URL that nothing answers (port 1), with the canary password."""


def canary_session(rig_harness: Harness, client: TestClient) -> None:
    """Store a session whose id is the canary, and give the client its cookie."""

    async def store() -> None:
        now = rig_harness.clock.now()
        session = Session(
            token_hash=rig_harness.hasher.fingerprint(SessionId(CANARIES["session"])),
            user_id=ALICE.id,
            created_at=now,
            expires_at=now + timedelta(days=1),
        )
        async with rig_harness.database.unit_of_work() as uow:
            await uow.sessions.add(session)
            await uow.commit()

    asyncio.run(store())
    client.cookies.set(SESSION_COOKIE_NAME, CANARIES["session"])


@pytest.mark.parametrize("fmt", ["json", "text"])
def test_no_canary_secret_is_in_any_line_of_a_scenario_in_either_format(
    fmt: str,
) -> None:
    environ = {
        "BG_ANTHROPIC_API_KEY": CANARIES["anthropic"],
        "BG_OPENAI_API_KEY": CANARIES["openai"],
        "BG_DATABASE_URL": DATABASE_URL,
    }
    log = Capture(fmt, "DEBUG", environ)

    # REST with a session cookie, a wrong cookie, a refused origin, and a failure whose
    # message quotes the API key and the database URL, as a careless driver might.
    harness = Harness()
    app = api_for(harness)

    @app.get("/leak")
    async def leak() -> None:
        msg = f"cannot call with {environ['BG_ANTHROPIC_API_KEY']} on {DATABASE_URL}"
        raise RuntimeError(msg)

    client = client_for(app)
    canary_session(harness, client)
    assert client.get("/api/v1/me").status_code == 200
    assert (
        client.post(
            "/api/v1/matches", json=TO_FIVE, headers={"origin": "https://evil.example"}
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/leak", headers={"authorization": "Bearer " + CANARIES["session"]}
        ).status_code
        == 500
    )
    stranger = client_for(api_for(Harness()))
    stranger.cookies.set(SESSION_COOKIE_NAME, CANARIES["session"] + "-wrong")
    assert stranger.get("/api/v1/me").status_code == 401

    # A match's socket with the canary cookie.
    rig = SocketRig(dice=ScriptedDice(WHITE_OPENS))
    with rig.client() as socket_client:
        match = hot_seat(socket_client, rig)
        canary_session(rig.harness, socket_client)
        headers = {
            "cookie": f"{SESSION_COOKIE_NAME}={CANARIES['session']}",
            "origin": BROWSER,
        }
        with socket_client.websocket_connect(
            match_channel_path(match), headers=headers
        ) as socket:
            peer = Peer(socket)
            peer.send(hello())
            peer.receive_many(3)

    # The Bot API, with a valid token, a wrong one and a socket.
    bots = BotApiRig(dice=ScriptedDice(WHITE_OPENS))
    with bots.client() as bot_client:
        bot = issued(bot_client, bots)
        log_more = [bot.token]
        assert (
            bot_client.get(
                f"{BOT_PREFIX}/decisions", headers=bearer(bot.token)
            ).status_code
            == 200
        )
        wrong = bot_client.get(
            f"{BOT_PREFIX}/decisions", headers=bearer(CANARIES["wrong_bearer"])
        )
        assert wrong.status_code == 401
        with connect_bot(bot_client, bot.token) as bot_peer:
            bot_peer.send(bot_hello())

    # An unreachable database with a password in its URL, asked by the health check.
    database_app = create_app(
        {"BG_ENV": "development", "BG_DATABASE_URL": DATABASE_URL}
    )
    health = TestClient(database_app, base_url=PLAIN_BASE_URL).get("/api/v1/health")
    assert health.status_code == 503

    text = log.text
    assert "health.database" in text
    assert "http.request" in text
    assert "socket.connected" in text
    for name, secret in {**CANARIES, "issued_token": log_more[0]}.items():
        assert secret not in text, f"the {name} canary is in the log"
    assert "[redacted]" in text, "the leak of the API key and the URL was masked"
    assert "evil.example" in text, "the refused origin is logged: it is no secret"


def test_the_reprs_of_the_values_that_hold_secrets_hide_them() -> None:
    grant = SessionGrant(
        secret=SessionId(CANARIES["session"]), max_age=timedelta(days=1)
    )
    token = NewToken(
        secret=CANARIES["wrong_bearer"],
        prefix=CANARIES["wrong_bearer"][:8],
        token_hash=TokenHash("f" * 64),
    )
    settings = Settings.from_environ(
        {"BG_ENV": "development", "BG_DATABASE_URL": DATABASE_URL}
    )

    for value in (grant, token, settings):
        for shown in (repr(value), str(value)):
            for secret in (
                CANARIES["session"],
                CANARIES["wrong_bearer"],
                CANARIES["database"],
            ):
                assert secret not in shown
