"""The entry point: it checks the token, serves, and says what is wrong on stderr."""

import io
import runpy
import socket

import pytest
from mcp_builders import MATCH, detail
from mcp_fakes import FakeGateway
from mcp_platform import BASE_URL, TOKEN, FakePlatform

from backgammon_bot import BotClient, ConnectionLostError
from backgammon_mcp.cli import main, run
from backgammon_mcp.player import Player
from backgammon_mcp.settings import Settings

ENV = {"BG_BOT_TOKEN": TOKEN, "BG_SERVER_URL": BASE_URL}


class Served:
    """A stand-in for serving over stdio: it records the Player it is given."""

    def __init__(self) -> None:
        self.players: list[Player] = []
        self.state_seen: object = None

    async def __call__(self, player: Player) -> None:
        self.players.append(player)
        self.state_seen = await player.get_match_state(MATCH)


def start(
    platform: FakePlatform, environ: dict[str, str] | None = None
) -> tuple[int, str, Served]:
    """Run the entry point against the fake platform; return the status and stderr."""
    served = Served()
    stderr = io.StringIO()

    def client(settings: Settings) -> BotClient:
        return platform.client(settings.token)

    code = run(
        ENV if environ is None else environ, stderr, served, client_factory=client
    )
    return code, stderr.getvalue(), served


def platform_of(gateway: FakeGateway | None = None) -> FakePlatform:
    gateway = gateway or FakeGateway()
    gateway.put(detail("turn"))
    return FakePlatform(gateway)


def test_it_checks_the_token_then_serves_the_tools_over_the_client(
    capsys: pytest.CaptureFixture[str],
) -> None:
    platform = platform_of()

    code, stderr, served = start(platform)

    assert (code, stderr) == (0, "")
    assert len(served.players) == 1
    assert served.state_seen is not None  # the Player reads through the same client
    assert platform.requests[0].url.path == "/api/v1/bot/me"
    assert capsys.readouterr() == ("", "")  # stdout is for MCP frames alone


def test_a_missing_token_is_said_on_stderr_and_nothing_is_served() -> None:
    platform = platform_of()

    code, stderr, served = start(platform, {})

    assert code == 1
    assert stderr.startswith("backgammon-mcp: BG_BOT_TOKEN is not set")
    assert "backgammon-bots issue" in stderr
    assert served.players == []
    assert platform.requests == []


@pytest.mark.parametrize("token", ["bgb_a_token_the_platform_does_not_know", "bgb_x y"])
def test_a_token_the_platform_refuses_or_no_header_can_carry_is_said_on_stderr(
    token: str,
) -> None:
    platform = platform_of()

    code, stderr, served = start(platform, {**ENV, "BG_BOT_TOKEN": token})

    assert code == 1
    assert stderr.startswith("backgammon-mcp: ")
    assert "operator" in stderr or "copy it again" in stderr
    assert token not in stderr
    assert served.players == []


def test_a_platform_that_does_not_answer_is_said_with_the_address_to_check() -> None:
    gateway = FakeGateway()
    gateway.fail("me", ConnectionLostError("the server did not answer"))

    code, stderr, served = start(platform_of(gateway))

    assert code == 1
    assert "did not answer" in stderr
    assert "BG_SERVER_URL" in stderr
    assert served.players == []


def test_a_platform_that_is_not_there_is_said_with_the_real_client() -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    stderr = io.StringIO()

    code = run(
        {"BG_BOT_TOKEN": TOKEN, "BG_SERVER_URL": f"http://127.0.0.1:{port}"},
        stderr,
        Served(),
    )

    assert code == 1
    assert "did not answer" in stderr.getvalue()
    assert "BG_SERVER_URL" in stderr.getvalue()
    assert TOKEN not in stderr.getvalue()


def test_an_address_that_is_not_http_is_said_on_stderr() -> None:
    def client(settings: Settings) -> BotClient:
        return BotClient(settings.server_url, settings.token)

    stderr = io.StringIO()

    code = run(
        {**ENV, "BG_SERVER_URL": "localhost:8000"},
        stderr,
        Served(),
        client_factory=client,
    )

    assert code == 1
    assert "http://" in stderr.getvalue()
    assert TOKEN not in stderr.getvalue()


def test_the_command_exits_with_the_status_and_speaks_on_stderr(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("BG_BOT_TOKEN", raising=False)

    with pytest.raises(SystemExit) as stopped:
        main()

    captured = capsys.readouterr()
    assert stopped.value.code == 1
    assert captured.out == ""
    assert "BG_BOT_TOKEN is not set" in captured.err


def test_the_module_runs_as_the_command(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("BG_BOT_TOKEN", raising=False)

    with pytest.raises(SystemExit) as stopped:
        runpy.run_module("backgammon_mcp", run_name="__main__")

    assert stopped.value.code == 1
    assert "BG_BOT_TOKEN is not set" in capsys.readouterr().err
