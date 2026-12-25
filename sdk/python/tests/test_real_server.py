"""The example bot plays real matches on a real server, over each transport (S006).

Nothing of the Bot API is faked here. The server is the composition root's app, with the
Random bot in its process pool, over an in-memory database, served by uvicorn on a local
port inside this test's event loop; the SDK reaches it over real sockets. The token is
issued by the operator's use cases, as ``backgammon-bots issue`` does (spec BG-51,
Q010).

Matches are to 1 point, which the Random bots finish in a few hundred decisions; what
matters is that a whole match is played, not who wins it.
"""

import asyncio
import re
from collections.abc import Callable
from pathlib import Path
from typing import Final
from uuid import UUID

import anyio
import pytest
from random_bot import RandomBot, main, play
from sdk_server import LossyProxy, RecordingTransport, serving

from backgammon_bot import (
    BotClient,
    BotDecision,
    BotMatchRequest,
    BotRunner,
    MatchToPoints,
    PlayView,
    TokenRejectedError,
    Transport,
)

pytestmark = pytest.mark.anyio

DEADLINE: Final = 90.0
"""Seconds a whole scenario may take; a hang fails the test instead of the run."""

ONE_POINT: Final = BotMatchRequest(
    opponent="bot-random", format=MatchToPoints(type="match", length=1)
)
TRANSPORTS: Final = ["socket", "poll"]


@pytest.fixture(autouse=True)
def _no_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep a developer's proxy settings out of calls to this machine."""
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")


def transport_of(client: BotClient, name: str) -> Transport:
    """Return the client's socket or long-poll transport by name."""
    return client.socket() if name == "socket" else client.long_poll()


class TriggerBot(RandomBot):
    """The example bot, with a hook that fires on its ``nth`` decision of a kind.

    :param hook: What to do; it may be a coroutine function.
    :param on: ``play`` to fire on a play decision, ``roll`` on a turn.
    :param nth: Which of that kind's decisions fires it, counting from 1.
    """

    def __init__(
        self, hook: Callable[[], object], *, on: str = "play", nth: int = 3
    ) -> None:
        super().__init__()
        self._hook = hook
        self._on = on
        self._nth = nth
        self._seen = {"play": 0, "roll": 0}

    async def _count(self, kind: str) -> None:
        self._seen[kind] += 1
        if kind == self._on and self._seen[kind] == self._nth:
            outcome = self._hook()
            if asyncio.iscoroutine(outcome):
                await outcome

    async def choose_play(self, decision: BotDecision) -> PlayView:
        await self._count("play")
        return await super().choose_play(decision)

    async def offer_double(self, decision: BotDecision) -> bool:
        await self._count("roll")
        return await super().offer_double(decision)


# --------------------------------------------------------------------- whole matches


@pytest.mark.parametrize("transport", TRANSPORTS)
async def test_the_example_bot_finishes_a_match_against_the_random_bot(
    transport: str,
) -> None:
    with anyio.fail_after(DEADLINE):
        async with serving() as server:
            bot = await server.issue()

            results = await play(
                url=server.url,
                token=bot.token,
                transport=transport,
                opponent="bot-random",
                length=1,
                matches=1,
            )

            (result,) = results
            async with BotClient(server.url, bot.token) as client:
                final = await client.match(result.match_id)
                me = await client.me()
            assert me.id == bot.bot_id
            assert final.state.phase == "match_over"
            assert final.state.winner == result.winner
            assert result.winner in {"white", "black"}
            assert result.side == "white"  # a bot that starts a match plays White
            assert final.state.score.white == result.white_points
            applied = await server.commands_applied(result.match_id)
            assert applied


@pytest.mark.parametrize("transport", TRANSPORTS)
async def test_every_command_the_bot_sent_is_in_the_log_once(transport: str) -> None:
    with anyio.fail_after(DEADLINE):
        async with serving(seed=11) as server:
            bot = await server.issue()
            async with BotClient(server.url, bot.token) as client:
                link = RecordingTransport(transport_of(client, transport))
                runner = BotRunner(RandomBot(), client, link, idle_check=0.25)

                (result,) = await runner.play_matches(ONE_POINT)

            applied = await server.commands_applied(result.match_id)
            assert set(link.attempts) <= set(applied)
            assert set(link.attempts.values()) == {1}  # nothing needed a resend
            assert all(not ack.duplicate for ack in link.acks)


async def test_two_matches_are_played_at_once_over_one_socket() -> None:
    with anyio.fail_after(DEADLINE):
        async with serving(seed=3) as server:
            bot = await server.issue()
            async with BotClient(server.url, bot.token) as client:
                runner = BotRunner(
                    RandomBot(), client, client.socket(), idle_check=0.25
                )

                results = await runner.play_matches(ONE_POINT, count=2, concurrency=2)

            assert len({result.match_id for result in results}) == 2
            assert all(result.winner in {"white", "black"} for result in results)


async def test_matches_are_played_one_after_the_other_over_the_long_poll() -> None:
    with anyio.fail_after(DEADLINE):
        async with serving(seed=5) as server:
            bot = await server.issue()
            async with BotClient(server.url, bot.token) as client:
                runner = BotRunner(
                    RandomBot(), client, client.long_poll(), idle_check=0.25
                )

                results = await runner.play_matches(ONE_POINT, count=2)

            assert len({result.match_id for result in results}) == 2


async def test_the_command_line_plays_a_match_with_a_token_from_the_environment(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with anyio.fail_after(DEADLINE):
        async with serving(seed=9) as server:
            bot = await server.issue()
            environ = {"BG_BOT_TOKEN": bot.token, "BG_SERVER_URL": server.url}

            status = await asyncio.to_thread(main, ["--length", "1"], environ)

    captured = capsys.readouterr()
    assert status == 0
    assert captured.out.startswith("match ")
    assert bot.token not in captured.out + captured.err


# --------------------------------------------------------------------- a lost answer


@pytest.mark.parametrize("transport", TRANSPORTS)
@pytest.mark.parametrize("on", ["roll", "play"])
async def test_a_connection_cut_in_the_middle_of_a_turn_resumes_and_applies_once(
    transport: str, on: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG", logger="backgammon_bot")
    with anyio.fail_after(DEADLINE):
        async with serving(seed=13) as server, LossyProxy(server.port) as proxy:
            bot = await server.issue()
            async with BotClient(proxy.url, bot.token) as client:
                link = RecordingTransport(transport_of(client, transport))
                cutter = TriggerBot(proxy.lose_next_answer, on=on, nth=3)
                runner = BotRunner(cutter, client, link, idle_check=0.25)

                (result,) = await runner.play_matches(ONE_POINT)

            assert proxy.cuts == 1
            # The command whose answer was lost is sent again; a command the runner
            # tried while it was reconnecting may be sent again too, so there can be
            # more than one.
            resent = [cmd for cmd, tries in link.attempts.items() if tries > 1]
            assert resent
            applied = await server.commands_applied(result.match_id)
            duplicates = []
            for cmd in resent:
                answers = [ack for ack in link.acks if ack.cmd_id == UUID(cmd)]
                # One answer each: a duplicate when the server had applied it before
                # the cut, a new command when it never got there.
                assert len(answers) == 1
                duplicates += [cmd for ack in answers if ack.duplicate]
                assert applied[cmd] >= 1
            # The lost answer comes back as a duplicate. When the cut also took the
            # answer of a command sent just before it, that one is a duplicate too.
            assert duplicates
            if on == "roll":
                # The roll was sent first; a roll is one event, so it was applied once.
                assert applied[duplicates[0]] == 1
            assert set(link.attempts) <= set(applied)
            assert result.winner in {"white", "black"}
    assert bot.token not in caplog.text


# --------------------------------------------------------------------- a revoked token


@pytest.mark.parametrize("transport", TRANSPORTS)
async def test_a_revoked_token_is_refused_before_anything_starts(
    transport: str,
) -> None:
    with anyio.fail_after(DEADLINE):
        async with serving() as server:
            bot = await server.issue()
            await server.revoke(bot.token)
            async with BotClient(server.url, bot.token) as client:
                with pytest.raises(TokenRejectedError):
                    await client.me()
                runner = BotRunner(RandomBot(), client, transport_of(client, transport))

                with pytest.raises(TokenRejectedError):
                    await runner.play_matches(ONE_POINT)


@pytest.mark.parametrize("transport", TRANSPORTS)
async def test_a_token_revoked_in_the_middle_of_a_match_stops_the_runner(
    transport: str,
) -> None:
    with anyio.fail_after(DEADLINE):
        async with serving(seed=17) as server:
            bot = await server.issue()

            async def revoke() -> None:
                await server.revoke(bot.token)

            async with BotClient(server.url, bot.token) as client:
                runner = BotRunner(
                    TriggerBot(revoke, on="play", nth=3),
                    client,
                    transport_of(client, transport),
                    idle_check=0.25,
                )

                with pytest.raises(TokenRejectedError):
                    await runner.play_matches(ONE_POINT)


# --------------------------------------------------------------------- the README


async def test_the_bot_in_the_readme_plays_a_match(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    readme = Path(__file__).parents[1] / "README.md"
    listing = re.search(r"```python\n(.*?)```", readme.read_text(), re.DOTALL)
    assert listing is not None

    with anyio.fail_after(DEADLINE):
        async with serving(seed=21) as server:
            bot = await server.issue()
            monkeypatch.setenv("BG_BOT_TOKEN", bot.token)
            code = (
                listing.group(1)
                .replace("http://localhost:8000", server.url)
                .replace("length=3", "length=1")
                .replace("count=3", "count=1")
            )

            await asyncio.to_thread(
                exec,  # the README's own listing, which must keep working
                compile(code, "README.md", "exec"),
                {"__name__": "__main__"},
            )

    assert "MatchResult(" in capsys.readouterr().out
