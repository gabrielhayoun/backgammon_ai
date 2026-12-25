"""The runner's rules, over in-memory fakes of the transport and the API (U005)."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest
from sdk_builders import MATCH, decision
from sdk_fakes import FakeApi, FakeTransport, GatedSleeper, ScriptedBot, Sleeper, until

from backgammon_bot.backoff import Backoff
from backgammon_bot.errors import (
    CommandRefusedError,
    ConnectionLostError,
    InvalidChoiceError,
    ProtocolViolationError,
    TokenRejectedError,
    TooManyCallsError,
    UnsupportedVersionError,
)
from backgammon_bot.runner import BotRunner, SeenTurns
from backgammon_protocol import (
    BotAckMessage,
    CommandMessage,
    OfferDoubleMessage,
    PlayView,
    ReadyMessage,
    RespondDoubleMessage,
    RespondResignMessage,
    RollMessage,
    SubmitPlayMessage,
)

pytestmark = pytest.mark.anyio

BACKOFF = Backoff(initial=0.5, factor=2.0, maximum=4.0, jitter=0.0)


def make(  # noqa: PLR0913 (what a test may vary, all keyword-only)
    *,
    transport: FakeTransport | None = None,
    bot: ScriptedBot | None = None,
    api: FakeApi | None = None,
    sleeper: Sleeper | None = None,
    idle_check: float = 1.0,
    grace: float = 5.0,
) -> tuple[BotRunner, FakeTransport, ScriptedBot, FakeApi, Sleeper]:
    """Return a runner over fakes, with a sleeper that does not wait."""
    transport = transport or FakeTransport()
    bot = bot or ScriptedBot()
    api = api or FakeApi()
    sleeper = sleeper or Sleeper()
    runner = BotRunner(
        bot,
        api,
        transport,
        backoff=BACKOFF,
        sleep=sleeper,
        jitter=lambda: 0.0,
        idle_check=idle_check,
        grace=grace,
    )
    return runner, transport, bot, api, sleeper


@asynccontextmanager
async def running(runner: BotRunner) -> AsyncIterator[None]:
    """Run the runner in a task; stop it, and see that it ended well, on leaving."""
    task = asyncio.create_task(runner.run())
    try:
        yield
    finally:
        runner.stop()
        await task


# --------------------------------------------------------------------- the first call


async def test_the_runner_checks_the_token_before_it_connects() -> None:
    runner, transport, _, api, _ = make()
    api.me_error = TokenRejectedError()

    with pytest.raises(TokenRejectedError):
        await runner.run()

    assert transport.connects == 0


async def test_stopping_ends_the_run_and_closes_the_transport() -> None:
    runner, transport, _, _, _ = make()

    async with running(runner):
        await until(lambda: transport.receives >= 1)

    assert transport.connects == 1
    assert transport.closes >= 1


# ---------------------------------------------------------------- each kind of decision


async def test_a_play_decision_is_answered_with_the_id_of_the_bots_play() -> None:
    owed = decision("play", turn_id=3)
    runner, transport, bot, _, _ = make(bot=ScriptedBot(choose=lambda d: d.plays[2]))  # type: ignore[index]

    async with running(runner):
        transport.feed(owed)
        await until(lambda: len(transport.sent) >= 1)

    ((match_id, command),) = transport.sent
    assert match_id == MATCH
    assert isinstance(command, SubmitPlayMessage)
    assert command.play_id == 2
    assert command.turn_id == 3
    assert command.cmd_id.version == 7
    assert bot.asked == [("choose_play", owed)]


async def test_a_turn_is_a_roll_when_the_bot_does_not_double() -> None:
    runner, transport, bot, _, _ = make()

    async with running(runner):
        transport.feed(decision("turn", turn_id=1))
        await until(lambda: len(transport.sent) >= 1)

    assert isinstance(transport.commands()[0], RollMessage)
    assert [name for name, _ in bot.asked] == ["offer_double"]


async def test_a_turn_is_a_double_when_the_bot_doubles() -> None:
    runner, transport, _, _, _ = make(bot=ScriptedBot(double=True))

    async with running(runner):
        transport.feed(decision("turn", turn_id=1))
        await until(lambda: len(transport.sent) >= 1)

    assert isinstance(transport.commands()[0], OfferDoubleMessage)


async def test_the_bot_is_not_asked_about_a_cube_it_may_not_turn() -> None:
    no_cube = decision("turn", actions=["roll", "offer_resign"])
    runner, transport, bot, _, _ = make(bot=ScriptedBot(double=True))

    async with running(runner):
        transport.feed(no_cube)
        await until(lambda: len(transport.sent) >= 1)

    assert isinstance(transport.commands()[0], RollMessage)
    assert bot.asked == []


@pytest.mark.parametrize("take", ["take", "drop"])
async def test_a_double_is_answered_as_the_bot_says(take: str) -> None:
    runner, transport, _, _, _ = make(bot=ScriptedBot(take=take))  # type: ignore[arg-type]

    async with running(runner):
        transport.feed(decision("double", turn_id=4))
        await until(lambda: len(transport.sent) >= 1)

    command = transport.commands()[0]
    assert isinstance(command, RespondDoubleMessage)
    assert command.response == take
    assert command.turn_id == 4


@pytest.mark.parametrize("accept", [True, False])
async def test_a_resignation_is_answered_as_the_bot_says(accept: bool) -> None:
    runner, transport, _, _, _ = make(bot=ScriptedBot(accept=accept))

    async with running(runner):
        transport.feed(decision("resignation", turn_id=5))
        await until(lambda: len(transport.sent) >= 1)

    command = transport.commands()[0]
    assert isinstance(command, RespondResignMessage)
    assert command.accept is accept


async def test_the_next_game_is_told_to_the_bot_and_the_runner_says_ready() -> None:
    runner, transport, bot, _, _ = make()

    async with running(runner):
        transport.feed(decision("next_game", turn_id=9))
        await until(lambda: len(transport.sent) >= 1)

    assert isinstance(transport.commands()[0], ReadyMessage)
    assert [name for name, _ in bot.asked] == ["next_game"]


async def test_every_command_has_its_own_command_id() -> None:
    runner, transport, _, _, _ = make()

    async with running(runner):
        transport.feed(
            decision("turn", turn_id=1), decision("turn", match_id="m-2", turn_id=1)
        )
        await until(lambda: len(transport.sent) >= 2)

    assert len(set(transport.ids())) == 2


# ------------------------------------------------------------------ a bot that is wrong


async def test_a_play_that_is_not_among_the_legal_ones_is_never_sent() -> None:
    invented = PlayView.model_validate_json(
        '{"id": 7, "moves": [{"from": 24, "to": 18, "die": 6, "hit": false}]}'
    )
    runner, transport, _, _, _ = make(bot=ScriptedBot(choose=lambda _d: invented))

    task = asyncio.create_task(runner.run())
    transport.feed(decision("play"))
    with pytest.raises(InvalidChoiceError, match="not legal here"):
        await task

    assert transport.sent == []


async def test_an_answer_that_is_no_choice_is_refused_before_it_is_sent() -> None:
    runner, transport, _, _, _ = make(bot=ScriptedBot(take="maybe"))  # type: ignore[arg-type]

    task = asyncio.create_task(runner.run())
    transport.feed(decision("double"))
    with pytest.raises(InvalidChoiceError, match="double"):
        await task

    assert transport.sent == []


async def test_an_error_in_the_bot_ends_the_run_loudly() -> None:
    def broken(_decision: object) -> PlayView:
        msg = "the evaluation blew up"
        raise RuntimeError(msg)

    runner, transport, _, _, _ = make(bot=ScriptedBot(choose=broken))

    task = asyncio.create_task(runner.run())
    transport.feed(decision("play"))
    with pytest.raises(RuntimeError, match="blew up"):
        await task

    assert transport.closes >= 1


# --------------------------------------------------------------------- never twice


async def test_a_decision_listed_again_is_answered_once() -> None:
    owed = decision("turn", turn_id=1)
    runner, transport, _, _, _ = make()

    async with running(runner):
        transport.feed(owed)
        transport.feed(owed)
        transport.feed(decision("turn", turn_id=1))
        transport.feed(decision("turn", turn_id=3))
        await until(lambda: len(transport.sent) >= 2)
        await until(lambda: transport.receives >= 5)

    assert [c.turn_id for c in transport.commands()] == [1, 3]


async def test_a_decision_older_than_one_already_seen_is_ignored() -> None:
    runner, transport, _, _, _ = make()

    async with running(runner):
        transport.feed(decision("turn", turn_id=5))
        transport.feed(decision("turn", turn_id=2))
        await until(lambda: transport.receives >= 2)
        await until(lambda: len(transport.sent) >= 1)

    assert [c.turn_id for c in transport.commands()] == [5]


async def test_matches_are_told_apart() -> None:
    runner, transport, _, _, _ = make()

    async with running(runner):
        transport.feed(
            decision("turn", match_id="m-1", turn_id=1),
            decision("turn", match_id="m-2", turn_id=1),
        )
        await until(lambda: len(transport.sent) >= 2)

    assert sorted(match for match, _ in transport.sent) == ["m-1", "m-2"]


def test_the_table_of_seen_turns_forgets_the_oldest_match_when_full() -> None:
    seen = SeenTurns(capacity=2)

    assert seen.is_new("a", 1)
    assert seen.is_new("b", 1)
    assert seen.is_new("c", 1)  # a is forgotten
    assert seen.is_new("a", 1)  # so it is new again
    assert not seen.is_new("c", 1)


def test_the_table_of_seen_turns_forgets_a_match_that_is_over() -> None:
    seen = SeenTurns()
    assert seen.is_new("a", 4)

    seen.forget("a")
    seen.forget("never seen")

    assert seen.is_new("a", 1)


# --------------------------------------------------------------------- resending


async def test_a_command_lost_on_the_way_is_sent_again_with_the_same_id() -> None:
    runner, transport, _, _, sleeper = make()
    transport.send_faults.extend(
        [ConnectionLostError("lost"), ConnectionLostError("lost")]
    )

    async with running(runner):
        transport.feed(decision("turn", turn_id=1))
        await until(lambda: len(transport.sent) >= 3)

    assert len(set(transport.ids())) == 1
    assert sleeper.waits[:2] == [0.5, 1.0]


async def test_a_command_the_server_refused_as_too_many_waits_what_it_said() -> None:
    runner, transport, _, _, sleeper = make()
    transport.send_faults.append(TooManyCallsError("slow", retry_after=3))

    async with running(runner):
        transport.feed(decision("turn", turn_id=1))
        await until(lambda: len(transport.sent) >= 2)

    assert len(set(transport.ids())) == 1
    assert sleeper.waits[0] == 3


async def test_a_limit_that_says_no_time_waits_the_backoff() -> None:
    runner, transport, _, _, sleeper = make()
    transport.send_faults.append(TooManyCallsError("slow"))

    async with running(runner):
        transport.feed(decision("turn", turn_id=1))
        await until(lambda: len(transport.sent) >= 2)

    assert sleeper.waits[0] == 0.5


async def test_a_stale_answer_is_dropped_and_the_next_decision_is_answered() -> None:
    runner, transport, _, _, sleeper = make()
    transport.send_faults.append(CommandRefusedError("STALE_TURN", "it passed"))

    async with running(runner):
        transport.feed(decision("turn", turn_id=1))
        await until(lambda: len(transport.sent) >= 1)
        transport.feed(decision("play", turn_id=3))
        await until(lambda: len(transport.sent) >= 2)

    assert [c.turn_id for c in transport.commands()] == [1, 3]
    assert sleeper.waits == []


@pytest.mark.parametrize(
    "code", ["WRONG_PHASE", "UNKNOWN_PLAY", "FORBIDDEN", "NOT_FOUND"]
)
async def test_any_other_refusal_ends_the_run(code: str) -> None:
    runner, transport, _, _, _ = make()
    transport.send_faults.append(CommandRefusedError(code, "no"))  # type: ignore[arg-type]

    task = asyncio.create_task(runner.run())
    transport.feed(decision("turn", turn_id=1))
    with pytest.raises(CommandRefusedError) as raised:
        await task

    assert raised.value.code == code
    assert len(transport.sent) == 1
    assert transport.closes >= 1


async def test_a_token_that_dies_in_the_middle_of_a_command_ends_the_run() -> None:
    runner, transport, _, _, _ = make()
    transport.send_faults.append(TokenRejectedError())

    task = asyncio.create_task(runner.run())
    transport.feed(decision("turn", turn_id=1))
    with pytest.raises(TokenRejectedError):
        await task


# --------------------------------------------------------------------- reconnecting


async def test_a_lost_connection_is_reopened_after_the_backoff() -> None:
    runner, transport, _, _, sleeper = make()

    async with running(runner):
        await until(lambda: transport.receives >= 1)
        transport.fail_receive(ConnectionLostError("1012"))
        await until(lambda: transport.connects >= 2)
        transport.feed(decision("turn", turn_id=1))
        await until(lambda: len(transport.sent) >= 1)

    assert sleeper.waits[0] == 0.5
    assert transport.closes >= 1


async def test_the_wait_grows_while_the_server_stays_away_and_starts_over_after() -> (
    None
):
    runner, transport, _, _, sleeper = make()
    transport.connect_faults.extend([ConnectionLostError("down")] * 3)

    async with running(runner):
        await until(lambda: transport.connects >= 4)
        await until(lambda: transport.receives >= 1)
        transport.feed(decision("turn", turn_id=1))
        await until(lambda: transport.receives >= 2)
        transport.fail_receive(ConnectionLostError("again"))
        await until(lambda: transport.connects >= 5)

    assert sleeper.waits[:4] == [0.5, 1.0, 2.0, 0.5]


async def test_a_refused_handshake_waits_what_the_server_said() -> None:
    runner, transport, _, _, sleeper = make()
    transport.connect_faults.append(TooManyCallsError("slow", retry_after=6))

    async with running(runner):
        await until(lambda: transport.receives >= 1)

    assert sleeper.waits[0] == 6
    assert transport.connects == 2


async def test_a_refused_handshake_that_names_no_time_waits_the_backoff() -> None:
    runner, transport, _, _, sleeper = make()
    transport.connect_faults.append(TooManyCallsError("slow"))

    async with running(runner):
        await until(lambda: transport.receives >= 1)

    assert sleeper.waits[0] == 0.5


@pytest.mark.parametrize(
    "fatal",
    [
        TokenRejectedError(),
        UnsupportedVersionError("upgrade"),
        ProtocolViolationError("garbled"),
    ],
)
async def test_what_no_reconnect_can_mend_ends_the_run(fatal: Exception) -> None:
    runner, transport, _, _, _ = make()

    task = asyncio.create_task(runner.run())
    await until(lambda: transport.receives >= 1)
    transport.fail_receive(fatal)
    with pytest.raises(type(fatal)):
        await task

    assert transport.connects == 1


async def test_a_command_sent_while_the_link_is_down_goes_out_when_it_is_back() -> None:
    runner, transport, _, _, _ = make()
    transport.send_faults.extend([ConnectionLostError("not open")] * 2)

    async with running(runner):
        transport.feed(decision("play", turn_id=1))
        await until(lambda: len(transport.sent) >= 3)
        transport.fail_receive(ConnectionLostError("1013"))
        await until(lambda: transport.connects >= 2)
        transport.feed(decision("play", turn_id=1))
        transport.feed(decision("turn", turn_id=3))
        await until(lambda: len(transport.sent) >= 4)

    # the decision listed again after the reconnect was not answered a second time
    assert [c.turn_id for c in transport.commands()] == [1, 1, 1, 3]
    assert len(set(transport.ids()[:3])) == 1


# --------------------------------------------------------------------- a long-poll


async def test_a_poll_is_not_repeated_until_its_answers_have_landed() -> None:
    bot = ScriptedBot()
    bot.gate = asyncio.Event()
    runner, transport, _, _, _ = make(transport=FakeTransport(pushes=False), bot=bot)

    async with running(runner):
        transport.feed(decision("play", turn_id=1))
        await until(lambda: len(bot.asked) == 1)
        for _ in range(20):
            await asyncio.sleep(0)
        assert transport.receives == 1  # the poll waits for the slow bot
        bot.gate.set()
        await until(lambda: len(transport.sent) >= 1)
        transport.feed(decision("turn", turn_id=3))
        await until(lambda: len(transport.sent) >= 2)

    assert transport.receives >= 2


async def test_a_poll_that_lists_only_what_was_answered_pauses_before_the_next() -> (
    None
):
    runner, transport, _, _, sleeper = make(
        transport=FakeTransport(pushes=False), idle_check=0.25
    )

    async with running(runner):
        transport.feed(decision("turn", turn_id=1))
        await until(lambda: len(transport.sent) >= 1)
        transport.feed(decision("turn", turn_id=1))
        await until(lambda: 0.25 in sleeper.waits)

    assert len(transport.sent) == 1


async def test_an_empty_poll_does_not_pause() -> None:
    runner, transport, _, _, sleeper = make(transport=FakeTransport(pushes=False))

    async with running(runner):
        transport.feed()
        transport.feed()
        await until(lambda: transport.receives >= 3)

    assert sleeper.waits == []


# --------------------------------------------------------------------- stopping


async def test_stopping_gives_the_answers_in_flight_their_grace() -> None:
    bot = ScriptedBot()
    bot.gate = asyncio.Event()
    runner, transport, _, _, _ = make(bot=bot, grace=5.0)

    task = asyncio.create_task(runner.run())
    transport.feed(decision("play", turn_id=1))
    await until(lambda: len(bot.asked) == 1)
    runner.stop()
    for _ in range(10):
        await asyncio.sleep(0)  # the runner winds down, waiting for the answer
    bot.gate.set()
    await task

    assert len(transport.sent) == 1


async def test_an_answer_that_outlasts_the_grace_is_cancelled() -> None:
    bot = ScriptedBot()
    bot.gate = asyncio.Event()  # never set: a bot that does not answer
    runner, transport, _, _, _ = make(bot=bot, grace=0.05)

    task = asyncio.create_task(runner.run())
    transport.feed(decision("play", turn_id=1))
    await until(lambda: len(bot.asked) == 1)
    runner.stop()
    await task

    assert transport.sent == []
    assert transport.closes >= 1


async def test_cancelling_the_run_closes_everything() -> None:
    before = asyncio.all_tasks()
    runner, transport, _, _, _ = make()
    task = asyncio.create_task(runner.run())
    await until(lambda: transport.receives >= 1)

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert transport.closes >= 1
    assert asyncio.all_tasks() - before == set()


async def test_a_run_leaves_no_task_behind() -> None:
    before = asyncio.all_tasks()
    runner, transport, _, _, _ = make()

    async with running(runner):
        transport.feed(decision("turn", turn_id=1))
        await until(lambda: len(transport.sent) >= 1)

    await asyncio.sleep(0)
    assert asyncio.all_tasks() - before == set()


async def test_a_runner_may_run_again_after_it_stopped() -> None:
    runner, transport, _, _, _ = make()

    async with running(runner):
        await until(lambda: transport.receives >= 1)
    async with running(runner):
        transport.feed(decision("turn", turn_id=1))
        await until(lambda: len(transport.sent) >= 1)

    assert transport.connects == 2


# --------------------------------------------------------------------- what is logged


async def test_the_log_names_matches_and_never_a_secret(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="backgammon_bot")
    runner, transport, _, _, _ = make()
    transport.send_faults.append(ConnectionLostError("lost"))

    async with running(runner):
        transport.feed(decision("turn", turn_id=1), decision("turn", turn_id=1))
        await until(lambda: len(transport.sent) >= 2)
        transport.fail_receive(ConnectionLostError("closed"))
        await until(lambda: transport.connects >= 2)

    text = caplog.text
    assert "lost" in text
    assert MATCH in text
    assert "bgb_" not in text


# ----------------------------------------------------------------- the moment to resend


async def test_a_command_is_sent_again_the_moment_the_link_is_back() -> None:
    gated = GatedSleeper()
    transport, api = FakeTransport(), FakeApi()
    runner = BotRunner(
        ScriptedBot(), api, transport, backoff=BACKOFF, sleep=gated, jitter=lambda: 0.0
    )
    transport.send_faults.append(ConnectionLostError("lost"))

    async with running(runner):
        await until(lambda: transport.receives >= 1)
        transport.feed(decision("turn", turn_id=1))
        await until(lambda: len(gated.calls) >= 1)  # the answer waits its backoff out
        transport.fail_receive(ConnectionLostError("closed"))
        await until(lambda: len(gated.calls) >= 2)  # and the pump waits for its own
        assert len(transport.sent) == 1

        gated.release(1)  # only the pump's wait ends: it reconnects

        await until(lambda: len(transport.sent) >= 2)
    assert transport.ids()[0] == transport.ids()[1]


async def test_a_command_that_failed_on_a_replaced_link_is_sent_again_at_once() -> None:
    class SlowToFail(FakeTransport):
        """A transport whose first send fails only when the test says so."""

        def __init__(self) -> None:
            super().__init__()
            self.fail_now = asyncio.Event()

        async def send(self, match_id: str, command: CommandMessage) -> BotAckMessage:
            if not self.sent:
                self.sent.append((match_id, command))
                await self.fail_now.wait()
                raise ConnectionLostError("the old link died")
            return await super().send(match_id, command)

    transport = SlowToFail()
    runner, _, _, _, sleeper = make(transport=transport)

    async with running(runner):
        transport.feed(decision("turn", turn_id=1))
        await until(lambda: len(transport.sent) >= 1)
        transport.fail_receive(ConnectionLostError("closed"))  # the pump reconnects
        await until(lambda: transport.connects >= 2)
        transport.fail_now.set()  # now the call on the old link fails
        await until(lambda: len(transport.sent) >= 2)

    assert sleeper.waits == [0.5]  # the pump's; the resend waited for nothing
    assert transport.ids()[0] == transport.ids()[1]
