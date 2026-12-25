"""The runner starts matches against a built-in bot and tells when they are over (U005).

These tests use the real ``asyncio.sleep`` with a short ``idle_check``, because what
they check is time: a match is read only when it has been quiet.
"""

import asyncio

import pytest
from sdk_builders import decision
from sdk_fakes import FakeApi, FakeTransport, ScriptedBot, until

from backgammon_bot.backoff import Backoff
from backgammon_bot.errors import (
    CommandRefusedError,
    ConnectionLostError,
    TokenRejectedError,
)
from backgammon_bot.runner import BotRunner, MatchResult
from backgammon_protocol import BotMatchRequest, MatchToPoints

pytestmark = pytest.mark.anyio

REQUEST = BotMatchRequest(
    opponent="bot-random", format=MatchToPoints(type="match", length=3)
)
QUIET = 0.03
"""The ``idle_check`` of these tests, in seconds."""

BACKOFF = Backoff(initial=0.001, factor=2.0, maximum=0.004, jitter=0.0)


def make() -> tuple[BotRunner, FakeTransport, FakeApi]:
    """Return a runner that waits for real, briefly, over fakes."""
    transport, api = FakeTransport(), FakeApi()
    runner = BotRunner(
        ScriptedBot(), api, transport, idle_check=QUIET, backoff=BACKOFF, grace=0.0
    )
    return runner, transport, api


async def test_a_match_is_started_played_and_reported() -> None:
    before = asyncio.all_tasks()
    runner, transport, api = make()

    task = asyncio.create_task(runner.play_matches(REQUEST))
    await until(lambda: len(api.started) >= 1)
    transport.feed(decision("turn", match_id="m-1", turn_id=1))
    await until(lambda: len(transport.sent) >= 1)
    api.end("m-1", winner="white", white=3, black=1)
    results = await task

    assert results == (
        MatchResult(
            match_id="m-1", side="white", winner="white", white_points=3, black_points=1
        ),
    )
    assert results[0].won is True
    assert api.started == [REQUEST]
    assert transport.closes >= 1
    assert asyncio.all_tasks() - before == set()


async def test_a_bot_that_plays_black_and_loses_is_told_so() -> None:
    runner, _, api = make()
    api.side = "black"

    task = asyncio.create_task(runner.play_matches(REQUEST))
    await until(lambda: len(api.started) >= 1)
    api.end("m-1", winner="white", white=3, black=2)
    (result,) = await task

    assert result.side == "black"
    assert result.winner == "white"
    assert result.won is False
    assert (result.white_points, result.black_points) == (3, 2)


async def test_a_match_that_is_still_going_is_not_read_while_news_keeps_coming() -> (
    None
):
    runner, transport, api = make()

    task = asyncio.create_task(runner.play_matches(REQUEST))
    await until(lambda: len(api.started) >= 1)
    for turn in range(1, 12):
        transport.feed(decision("turn", match_id="m-1", turn_id=turn))
        await asyncio.sleep(QUIET / 5)
    assert api.reads == []

    await until(lambda: len(api.reads) >= 2)  # quiet at last: read, and read again
    api.end("m-1")
    await task


async def test_decisions_of_matches_the_runner_did_not_start_are_answered_too() -> None:
    runner, transport, api = make()

    task = asyncio.create_task(runner.play_matches(REQUEST))
    await until(lambda: len(api.started) >= 1)
    transport.feed(decision("turn", match_id="m-elsewhere", turn_id=1))
    await until(lambda: len(transport.sent) >= 1)
    api.end("m-1")
    await task

    assert transport.sent[0][0] == "m-elsewhere"


async def test_matches_are_played_one_after_the_other_by_default() -> None:
    runner, _, api = make()

    task = asyncio.create_task(runner.play_matches(REQUEST, count=3))
    await until(lambda: len(api.started) >= 1)
    await asyncio.sleep(QUIET * 3)
    assert len(api.started) == 1  # the second waits for the first

    api.end("m-1", winner="white")
    await until(lambda: len(api.started) >= 2)
    api.end("m-2", winner="black")
    await until(lambda: len(api.started) >= 3)
    api.end("m-3", winner="white")
    results = await task

    assert [r.match_id for r in results] == ["m-1", "m-2", "m-3"]
    assert [r.winner for r in results] == ["white", "black", "white"]


async def test_matches_run_at_once_up_to_the_concurrency_asked_for() -> None:
    runner, _, api = make()

    task = asyncio.create_task(runner.play_matches(REQUEST, count=3, concurrency=2))
    await until(lambda: len(api.started) >= 2)
    await asyncio.sleep(QUIET * 3)
    assert len(api.started) == 2

    api.end("m-2")
    await until(lambda: len(api.started) >= 3)
    api.end("m-1")
    api.end("m-3")
    results = await task

    assert results[0].match_id == "m-2"
    assert sorted(r.match_id for r in results) == ["m-1", "m-2", "m-3"]


async def test_stopping_returns_the_matches_that_ended() -> None:
    runner, _, api = make()

    task = asyncio.create_task(runner.play_matches(REQUEST, count=2))
    await until(lambda: len(api.started) >= 1)
    api.end("m-1")
    await until(lambda: len(api.started) >= 2)
    runner.stop()
    results = await task

    assert [r.match_id for r in results] == ["m-1"]


async def test_a_match_the_server_refuses_to_start_ends_the_run() -> None:
    runner, transport, api = make()
    api.start_faults.append(CommandRefusedError("NOT_FOUND", "no such opponent"))

    with pytest.raises(CommandRefusedError, match="no such opponent"):
        await runner.play_matches(REQUEST)

    assert transport.closes >= 1


async def test_a_start_that_met_a_lost_connection_is_tried_again() -> None:
    runner, _, api = make()
    api.start_faults.append(ConnectionLostError("down"))

    task = asyncio.create_task(runner.play_matches(REQUEST))
    await until(lambda: len(api.started) >= 2)
    api.end("m-1")
    (result,) = await task

    assert result.match_id == "m-1"
    assert len(api.started) == 2


async def test_a_read_that_met_a_lost_connection_is_tried_again() -> None:
    runner, _, api = make()
    api.read_faults.append(ConnectionLostError("down"))

    task = asyncio.create_task(runner.play_matches(REQUEST))
    await until(lambda: len(api.reads) >= 1)
    api.end("m-1")
    (result,) = await task

    assert result.match_id == "m-1"


async def test_a_token_refused_while_reading_a_match_ends_the_run() -> None:
    runner, _, api = make()
    api.read_faults.append(TokenRejectedError())

    with pytest.raises(TokenRejectedError):
        await runner.play_matches(REQUEST)


async def test_a_bad_token_fails_before_any_match_starts() -> None:
    runner, _, api = make()
    api.me_error = TokenRejectedError()

    with pytest.raises(TokenRejectedError):
        await runner.play_matches(REQUEST)

    assert api.started == []


@pytest.mark.parametrize(("count", "concurrency"), [(0, 1), (1, 0), (-1, 1)])
async def test_a_runner_plays_at_least_one_match_at_a_time(
    count: int, concurrency: int
) -> None:
    runner, _, api = make()

    with pytest.raises(ValueError, match="at least one"):
        await runner.play_matches(REQUEST, count=count, concurrency=concurrency)

    assert api.started == []
