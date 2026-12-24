"""A bot that mixes its transports and drops its socket loses nothing (spec BG-50, I007;
Y414).

A Hypothesis state machine plays an outside bot's money session against the Random bot
through the Bot API, as an SDK may: it learns each decision from the long-poll, and
answers over REST or over its socket, which it opens, closes, and drops right after
sending a command, before the answer. It sends applied commands again on either
transport, and commands for turns that have passed. Whatever the order:

- a decision a poll lists is current: the match waits on it;
- a command is applied at most once: its events are one run of the log;
- every command sent again after it was applied is acknowledged as a duplicate, and a
  dropped command sent again is acknowledged, as applied then or now;
- a command for a turn that has passed is refused as stale, and changes nothing.

A money session never ends by itself, so every example can play on. The dice and the
Random bot are seeded, so every example replays exactly; each opens sockets, so the
machine runs a fortieth of the profile's examples.
"""

import json
from typing import Final
from uuid import UUID

from fastapi.testclient import TestClient
from httpx2 import Response
from hypothesis import HealthCheck, event, settings
from hypothesis import strategies as st
from hypothesis.stateful import (
    RuleBasedStateMachine,
    initialize,
    invariant,
    precondition,
    rule,
    run_state_machine_as_test,
)
from server_bot_api import (
    BotApiRig,
    BotPeer,
    IssuedBot,
    a_random_bot,
    an_answer,
    answers,
    bearer,
    bot_hello,
    envelope,
    issued,
)
from server_builders import RANDOM
from server_sockets import in_app, roll
from starlette.testclient import WebSocketTestSession

from backgammon_protocol import (
    BotAckMessage,
    BotDecision,
    BotDecisions,
    BotErrorMessage,
    CommandMessage,
    ErrorResponse,
    MatchSnapshot,
)
from backgammon_server.api.paths import BOT_CHANNEL_PATH, BOT_PREFIX
from backgammon_server.application import MatchId, UserId
from backgammon_server.infrastructure.dice import SeededDiceSource

SOCKET_EXAMPLES: Final = max(10, settings().max_examples // 40)
"""A fortieth of the active profile's examples, at least 10: each opens sockets."""

UNLIMITED: Final = 1_000_000
"""A rate no example reaches: the rig's clock never moves."""

seeds = st.integers(min_value=0, max_value=2**32 - 1)


class MixingBot(RuleBasedStateMachine):
    """A bot that polls, answers over either transport, and drops its socket."""

    def __init__(self) -> None:
        super().__init__()
        self.rig: BotApiRig | None = None
        self.client: TestClient | None = None
        self.bot = IssuedBot(user_id=UserId(""), token="")
        self.match = MatchId("")
        self.owed: BotDecision | None = None
        self.applied: dict[UUID, CommandMessage] = {}
        self.dropped: CommandMessage | None = None
        self.session: WebSocketTestSession | None = None
        self.peer: BotPeer | None = None

    # ----------------------------------------------------------------- life

    @initialize(seed=seeds)
    def start(self, seed: int) -> None:
        self.rig = BotApiRig(
            dice=SeededDiceSource(seed),
            agents={RANDOM.id: a_random_bot(seed)},
            calls_per_minute=UNLIMITED,
        )
        self.client = self.rig.client()
        self.client.__enter__()
        self.bot = issued(self.client, self.rig)
        response = self.client.post(
            f"{BOT_PREFIX}/matches",
            json={"opponent": RANDOM.id, "format": {"type": "money", "jacoby": True}},
            headers=bearer(self.bot.token),
        )
        assert response.status_code == 201, response.text
        self.match = MatchId(
            MatchSnapshot.model_validate_json(response.content).match_id
        )

    def teardown(self) -> None:
        if self.peer is not None:
            self.close_socket()
        if self.client is not None:
            self.client.__exit__(None, None, None)

    # ----------------------------------------------------------------- rules

    @precondition(lambda self: self.dropped is None)
    @rule()
    def poll(self) -> None:
        response = self.http().get(
            f"{BOT_PREFIX}/decisions", params={"wait": 10}, headers=self.token()
        )
        assert response.status_code == 200, response.text
        (decision,) = BotDecisions.model_validate_json(response.content).decisions
        assert decision.match_id == self.match
        assert decision.turn_id == self.version(), "a listed decision is not current"
        self.owed = decision

    @precondition(lambda self: self.dropped is None)
    @rule()
    def act_over_rest(self) -> None:
        command = self.next_command()
        answer = self.over_rest(command)
        assert answer == self.ack(command, duplicate=False)
        self.applied[command.cmd_id] = command

    @precondition(
        lambda self: (
            self.peer is not None and self.owed is not None and self.dropped is None
        )
    )
    @rule()
    def act_over_the_socket(self) -> None:
        command = self.next_command()
        answer = self.over_the_socket(command)
        assert answer == self.ack(command, duplicate=False)
        self.applied[command.cmd_id] = command

    @precondition(
        lambda self: (
            self.peer is not None and self.owed is not None and self.dropped is None
        )
    )
    @rule()
    def drop_right_after_sending(self) -> None:
        command = self.next_command()
        self.connected().send(envelope(self.match, command))
        self.close_socket()
        self.dropped = command

    @precondition(lambda self: self.dropped is not None)
    @rule(on_the_socket=st.booleans())
    def send_the_dropped_command_again(self, on_the_socket: bool) -> None:
        command = self.dropped
        assert command is not None
        if on_the_socket and self.peer is not None:
            answer = self.over_the_socket(command)
        else:
            answer = self.over_rest(command)
        assert isinstance(answer, BotAckMessage), answer
        event(
            "the dropped command had been applied" if answer.duplicate else "it had not"
        )
        self.applied[command.cmd_id] = command
        self.dropped = None

    @precondition(lambda self: bool(self.applied) and self.dropped is None)
    @rule(data=st.data(), on_the_socket=st.booleans())
    def send_an_applied_command_again(
        self,
        data: st.DataObject,
        on_the_socket: bool,
    ) -> None:
        cmd_id = data.draw(st.sampled_from(sorted(self.applied)), label="again")
        command = self.applied[cmd_id]
        if on_the_socket and self.peer is not None:
            answer = self.over_the_socket(command)
        else:
            answer = self.over_rest(command)
        assert answer == self.ack(command, duplicate=True)

    @precondition(lambda self: self.dropped is None)
    @rule(data=st.data(), on_the_socket=st.booleans())
    def act_on_a_turn_that_has_passed(
        self,
        data: st.DataObject,
        on_the_socket: bool,
    ) -> None:
        before = self.version()
        late = roll(data.draw(st.integers(min_value=0, max_value=before - 1)))
        if on_the_socket and self.peer is not None:
            answer = self.over_the_socket(late)
            assert isinstance(answer, BotErrorMessage), answer
            assert answer.code == "STALE_TURN"
        else:
            response = self.post(late)
            assert response.status_code == 409, response.text
            assert ErrorResponse.model_validate_json(response.content).code == (
                "STALE_TURN"
            )

    @precondition(lambda self: self.peer is None)
    @rule()
    def open_socket(self) -> None:
        context = self.http().websocket_connect(BOT_CHANNEL_PATH, headers=self.token())
        self.session = context.__enter__()
        self.peer = BotPeer(self.session)
        self.peer.send(bot_hello())
        event("opened a socket")

    @precondition(lambda self: self.peer is not None)
    @rule()
    def close_socket(self) -> None:
        assert self.session is not None
        self.session.__exit__(None, None, None)
        self.session = None
        self.peer = None

    # ----------------------------------------------------------------- invariants

    @invariant()
    def every_applied_command_is_one_run_of_the_log(self) -> None:
        if self.client is None or self.rig is None:
            return
        log = in_app(self.client, self.rig.harness.log, self.match)
        runs: dict[str | None, list[int]] = {}
        for recorded in log:
            runs.setdefault(recorded.cmd_id, []).append(recorded.seq)
        for cmd_id in self.applied:
            seqs = runs.get(str(cmd_id))
            assert seqs, f"command {cmd_id} was acknowledged but not recorded"
            assert seqs == list(range(seqs[0], seqs[-1] + 1)), "applied twice"

    # ----------------------------------------------------------------- helpers

    def http(self) -> TestClient:
        assert self.client is not None
        return self.client

    def connected(self) -> BotPeer:
        """Return the bot's socket, opened first when it has none."""
        if self.peer is None:
            self.open_socket()
        assert self.peer is not None
        return self.peer

    def token(self) -> dict[str, str]:
        return bearer(self.bot.token)

    def version(self) -> int:
        assert self.rig is not None
        return in_app(self.http(), self.rig.harness.current, self.match)[1]

    def next_command(self) -> CommandMessage:
        """Answer the decision the bot owes, polling first when it knows none."""
        if self.owed is None:
            self.poll()
        decision = self.owed
        assert decision is not None
        self.owed = None
        return an_answer(decision)

    def ack(self, command: CommandMessage, *, duplicate: bool) -> BotAckMessage:
        return BotAckMessage(
            type="ack", match_id=self.match, cmd_id=command.cmd_id, duplicate=duplicate
        )

    def post(self, command: CommandMessage) -> Response:
        return self.http().post(
            f"{BOT_PREFIX}/matches/{self.match}/commands",
            content=json.dumps(json.loads(command.model_dump_json())),
            headers={**self.token(), "content-type": "application/json"},
        )

    def over_rest(self, command: CommandMessage) -> BotAckMessage:
        response = self.post(command)
        assert response.status_code == 200, response.text
        return BotAckMessage.model_validate_json(response.content)

    def over_the_socket(
        self, command: CommandMessage
    ) -> BotAckMessage | BotErrorMessage:
        peer = self.connected()
        peer.send(envelope(self.match, command))
        answer = peer.read_until(answers(command.cmd_id))[-1]
        assert isinstance(answer, BotAckMessage | BotErrorMessage)
        return answer


def test_a_bot_that_mixes_transports_and_drops_its_socket_loses_nothing() -> None:
    run_state_machine_as_test(
        MixingBot,
        settings=settings(
            max_examples=SOCKET_EXAMPLES,
            stateful_step_count=20,
            deadline=None,
            suppress_health_check=[HealthCheck.too_slow],
        ),
    )
