"""Properties of the match channel (spec BG-24, U012, U013 and I016; Y414).

1. **A catch-up replays exactly what was missed, or gives the match.** For any match
   played through the use case, any last ``seq`` and any limit, ``CatchUp`` returns the
   events after that ``seq``, each with the match after it, when they fit the limit,
   and the snapshot of the match as it stands otherwise.
2. **A connection's stream is gap-free whatever reaches it.** After any catch-up, live
   batches drawn from the log (repeated, overlapping, with gaps) and decisions of any
   turn make a feed send every event once, in order, each with its state, and only
   decisions that are current when they are sent.
3. **A player whose connection drops between commands loses nothing.** A state machine
   plays a hot-seat match over sockets that it opens, drops (also right after sending
   a command, before its answer) and opens again, sending its unanswered command again
   with the same id, resending applied commands and acting on turns already taken:
   every resend of an applied command is a duplicate, a late command is stale, the
   events of each connection come in order without gaps, and whenever the client is
   caught up its view is the stored match.

Dice and ids are seeded or counted, so every example replays exactly; the socket
examples are dearer than the others, so they run a fortieth of the profile's examples.
"""

import asyncio
import functools
import json
from collections.abc import Callable
from typing import Final
from uuid import UUID

from fastapi.testclient import TestClient
from hypothesis import HealthCheck, event, given, settings
from hypothesis import strategies as st
from hypothesis.stateful import (
    RuleBasedStateMachine,
    initialize,
    invariant,
    precondition,
    rule,
    run_state_machine_as_test,
)
from server_builders import ALICE, DECIDER, MONEY_JACOBY, THREE_POINTS, principal
from server_harness import Harness
from server_sockets import (
    BROWSER,
    ClientView,
    Peer,
    SocketRig,
    answers,
    command_id,
    first_choice,
    hello,
    in_app,
    is_presence,
    roll,
    sign_in,
)
from starlette.testclient import WebSocketTestSession

from backgammon_engine import MatchState, Phase, Side
from backgammon_protocol import (
    AckMessage,
    DecisionRequiredMessage,
    ErrorMessage,
    EventMessage,
    HelloMessage,
    ServerMessage,
    SnapshotMessage,
    event_message,
    match_view,
    parse_client_message,
)
from backgammon_server.api.commands import CommandMessage
from backgammon_server.api.feed import MatchFeed
from backgammon_server.api.paths import match_channel_path
from backgammon_server.api.sessions import SESSION_COOKIE_NAME
from backgammon_server.application import (
    CatchUp,
    MatchId,
    MatchSnapshot,
    MissedEvents,
    PendingDecision,
    RecordedEvent,
    TurnId,
)
from backgammon_server.infrastructure.dice import SeededDiceSource

EXAMPLES: Final = max(25, settings().max_examples // 20)
"""A twentieth of the active profile's examples, at least 25, as BG-22's properties."""

SOCKET_EXAMPLES: Final = max(10, settings().max_examples // 40)
"""A fortieth of the active profile's examples, at least 10: each opens sockets."""

ALICE_PLAYS: Final = principal(ALICE)

seeds = st.integers(min_value=0, max_value=2**32 - 1)


async def a_played_match(seed: int, commands: int) -> tuple[Harness, MatchId]:
    """A hot-seat money session after ``commands`` of Alice's first choices."""
    harness = Harness(dice=SeededDiceSource(seed))
    match = await harness.hot_seat(MONEY_JACOBY)
    await play(harness, match, commands)
    return harness, match


async def play(harness: Harness, match: MatchId, commands: int) -> None:
    """Send ``commands`` more of Alice's first choices through the use case."""
    for _ in range(commands):
        state, _ = await harness.current(match)
        await harness.act(ALICE_PLAYS, match, first_choice(state))


def states_of(log: tuple[RecordedEvent, ...]) -> list[MatchState]:
    """The match after each event of ``log``, folded with the engine's decider."""
    states: list[MatchState] = []
    state: MatchState | None = None
    for recorded in log:
        state = DECIDER.evolve(state, recorded.event)
        states.append(state)
    return states


# --------------------------------------------------------------------- the catch-up


async def caught_up(seed: int, commands: int, data: st.DataObject) -> None:
    harness, match = await a_played_match(seed, commands)
    log = await harness.log(match)
    states = states_of(log)
    version = len(log)
    after = data.draw(st.integers(min_value=0, max_value=version + 3), label="after")
    most = data.draw(st.integers(min_value=0, max_value=version + 3), label="most")

    found = await CatchUp(unit_of_work=harness.unit_of_work).execute(
        ALICE_PLAYS, match, after=after, most=most
    )

    replays = after <= version and version - after <= most
    event("replay" if replays else "snapshot")
    if replays:
        assert isinstance(found, MissedEvents)
        assert [(item.recorded, item.state) for item in found.events] == [
            (recorded, state)
            for recorded, state in zip(log, states, strict=True)
            if recorded.seq > after
        ]
    else:
        assert isinstance(found, MatchSnapshot)
    assert (found.state, found.version) == (states[-1], version)


@settings(max_examples=EXAMPLES, deadline=None)
@given(
    seed=seeds,
    commands=st.integers(min_value=0, max_value=30),
    data=st.data(),
)
def test_a_catch_up_replays_exactly_what_was_missed_or_gives_the_match(
    seed: int, commands: int, data: st.DataObject
) -> None:
    asyncio.run(caught_up(seed, commands, data))


# --------------------------------------------------------------------- the feed


def acting_side(state: MatchState) -> Side:
    """The side that decides next in a hot-seat match played by first choices."""
    game = state.game
    return Side.WHITE if game is None or state.phase is Phase.GAME_OVER else game.turn


def turns_of(log: tuple[RecordedEvent, ...]) -> list[int]:
    """The turn ids a match's decisions can carry: the version after each command."""
    last: dict[str | None, int] = {}
    for recorded in log:
        last[recorded.cmd_id] = recorded.seq
    return sorted(last.values())


async def streamed(seed: int, data: st.DataObject) -> None:
    harness, match = await a_played_match(
        seed, data.draw(st.integers(min_value=0, max_value=15), label="before")
    )
    feed = MatchFeed(
        catch_up=CatchUp(unit_of_work=harness.unit_of_work),
        principal=ALICE_PLAYS,
        match_id=match,
    )
    _, at_catch_up = await harness.current(match)
    after = data.draw(
        st.integers(min_value=0, max_value=at_catch_up + 2), label="after"
    )
    sent = await feed.catch_up(after)
    await play(harness, match, data.draw(st.integers(min_value=0, max_value=15)))
    log = await harness.log(match)
    states = states_of(log)
    version = len(log)
    turns = turns_of(log)

    for _ in range(data.draw(st.integers(min_value=0, max_value=8), label="steps")):
        if data.draw(st.booleans(), label="a batch"):
            start = data.draw(st.integers(min_value=0, max_value=version - 1))
            end = data.draw(st.integers(min_value=start + 1, max_value=version))
            sent += await feed.events(log[start:end])
        else:
            turn = data.draw(st.sampled_from(turns), label="turn")
            before = feed.seq
            decision = PendingDecision(
                match_id=match,
                user_id=ALICE.id,
                side=acting_side(states[turn - 1]),
                turn_id=TurnId(turn),
                state=states[turn - 1],
            )
            news = await feed.decision(decision)
            assert before is not None
            if turn < before:
                assert news == []
            sent += news

    first = sent[0] if sent else None
    if isinstance(first, SnapshotMessage):
        event("snapshot")
        expected_seq = first.snapshot.seq
    else:
        expected_seq = after
    for message in sent:
        if isinstance(message, EventMessage):
            expected_seq += 1
            recorded = log[expected_seq - 1]
            assert message == event_message(
                recorded.seq, recorded.event, states[expected_seq - 1]
            )
        elif isinstance(message, DecisionRequiredMessage):
            assert message.turn_id == expected_seq
    assert feed.seq == expected_seq


@settings(max_examples=EXAMPLES, deadline=None)
@given(seed=seeds, data=st.data())
def test_a_feed_sends_every_event_once_in_order_and_only_current_decisions(
    seed: int, data: st.DataObject
) -> None:
    asyncio.run(streamed(seed, data))


# --------------------------------------------------------------------- reconnects


def a_command(data: st.DataObject, decision: DecisionRequiredMessage) -> CommandMessage:
    """Draw a command the rules accept for ``decision``: one of its actions, with
    drawn arguments, written as a client writes it."""
    action = data.draw(st.sampled_from(decision.actions), label="action")
    fields: dict[str, object] = {
        "type": action,
        "cmd_id": str(command_id()),
        "turn_id": decision.turn_id,
    }
    match action:
        case "offer_resign":
            levels = st.sampled_from(["single", "gammon", "backgammon"])
            fields["level"] = data.draw(levels, label="level")
        case "submit_play":
            assert decision.graph is not None
            plays = st.sampled_from([play.id for play in decision.graph.plays])
            fields["play_id"] = data.draw(plays, label="play")
        case "respond_double":
            fields["response"] = data.draw(st.sampled_from(["take", "drop"]))
        case "respond_resign":
            fields["accept"] = data.draw(st.booleans(), label="accept")
        case _:
            pass
    command = parse_client_message(json.dumps(fields))
    assert not isinstance(command, HelloMessage)
    return command


class ReconnectingPlayer(RuleBasedStateMachine):
    """A hot-seat player whose connection drops between commands, and comes back."""

    def __init__(self) -> None:
        super().__init__()
        self.rig: SocketRig | None = None
        self.client: TestClient | None = None
        self.match = MatchId("")
        self.view = ClientView()
        self.session: WebSocketTestSession | None = None
        self.peer: Peer | None = None
        self.sent: dict[UUID, CommandMessage] = {}
        self.unanswered: UUID | None = None
        self.applied: set[UUID] = set()

    # ----------------------------------------------------------------- life

    @initialize(seed=seeds)
    def start(self, seed: int) -> None:
        self.rig = SocketRig(dice=SeededDiceSource(seed))
        self.client = self.rig.client()
        self.client.__enter__()
        sign_in(self.client, self.rig, ALICE)
        self.match = in_app(
            self.client, functools.partial(self.rig.harness.hot_seat, THREE_POINTS)
        )
        self.open()

    def teardown(self) -> None:
        if self.peer is not None:
            self.close()
        if self.client is not None:
            self.client.__exit__(None, None, None)

    # ----------------------------------------------------------------- rules

    @precondition(lambda self: self.peer is None)
    @rule()
    def reconnect(self) -> None:
        self.open()

    @precondition(lambda self: self.peer is not None)
    @rule()
    def disconnect(self) -> None:
        self.close()

    @precondition(lambda self: self.peer is not None and self.view.owes() is not None)
    @rule(data=st.data())
    def act(self, data: st.DataObject) -> None:
        command = self.send(data)
        self.settle(command.cmd_id)

    @precondition(lambda self: self.peer is not None and self.view.owes() is not None)
    @rule(data=st.data())
    def drop_right_after_sending(self, data: st.DataObject) -> None:
        self.send(data)
        self.close()

    @precondition(lambda self: self.peer is not None and bool(self.applied))
    @rule(data=st.data())
    def send_an_applied_command_again(self, data: st.DataObject) -> None:
        cmd_id = data.draw(st.sampled_from(sorted(self.applied)), label="again")
        self.connected().send(self.sent[cmd_id])

        answer = self.connected().receive()

        assert answer == AckMessage(type="ack", cmd_id=cmd_id, duplicate=True)

    @precondition(lambda self: self.peer is not None)
    @rule(data=st.data())
    def act_on_a_turn_already_taken(self, data: st.DataObject) -> None:
        turn = data.draw(st.integers(min_value=0, max_value=self.view.seq - 1))
        late = roll(turn)
        self.connected().send(late)

        answer = self.connected().receive()

        assert isinstance(answer, ErrorMessage)
        assert (answer.cmd_id, answer.code) == (late.cmd_id, "STALE_TURN")

    @invariant()
    def a_caught_up_client_shows_the_match_as_stored(self) -> None:
        if self.peer is None or self.client is None or self.rig is None:
            return
        state, version = in_app(self.client, self.rig.harness.current, self.match)
        assert (self.view.seq, self.view.state) == (version, match_view(state))
        log = in_app(self.client, self.rig.harness.log, self.match)
        recorded = [event.cmd_id for event in log]
        for cmd_id in self.applied:
            assert str(cmd_id) in recorded

    # ----------------------------------------------------------------- helpers

    def connected(self) -> Peer:
        assert self.peer is not None
        return self.peer

    def open(self) -> None:
        """Connect, catch up, send the unanswered command again, and owe a decision."""
        assert self.client is not None
        context = self.client.websocket_connect(
            match_channel_path(self.match),
            headers={
                "cookie": f"{SESSION_COOKIE_NAME}=session-{ALICE.id}",
                "origin": BROWSER,
            },
        )
        self.session = context.__enter__()
        self.peer = Peer(self.session)
        # A decision belongs to its connection: the new one sends what is owed again.
        self.view.decision = None
        self.peer.send(hello(self.view.seq))
        self.read(is_presence)
        if self.unanswered is not None:
            command = self.sent[self.unanswered]
            self.peer.send(command)
            self.settle(command.cmd_id)
        self.read_until_owed()
        event("reconnected" if self.sent else "connected")

    def close(self) -> None:
        assert self.session is not None
        self.session.__exit__(None, None, None)
        self.session = None
        self.peer = None

    def send(self, data: st.DataObject) -> CommandMessage:
        decision = self.view.owes()
        assert decision is not None
        command = a_command(data, decision)
        self.sent[command.cmd_id] = command
        self.unanswered = command.cmd_id
        self.connected().send(command)
        return command

    def settle(self, cmd_id: UUID) -> None:
        """Read until the command's answer, then until the client owes a decision."""
        self.read(answers(cmd_id))
        (answer,) = self.view.answers.pop(cmd_id)
        assert isinstance(answer, AckMessage), answer
        if answer.duplicate:
            event("a dropped command had been applied")
            assert self.unanswered == cmd_id
        self.applied.add(cmd_id)
        self.unanswered = None
        self.read_until_owed()

    def read_until_owed(self) -> None:
        while not self.view.over and self.view.owes() is None:
            self.view.apply(self.connected().receive())

    def read(self, last: Callable[[ServerMessage], bool]) -> None:
        while True:
            message = self.connected().receive()
            self.view.apply(message)
            if last(message):
                return


def test_a_player_whose_connection_drops_between_commands_loses_nothing() -> None:
    run_state_machine_as_test(
        ReconnectingPlayer,
        settings=settings(
            max_examples=SOCKET_EXAMPLES,
            stateful_step_count=20,
            deadline=None,
            suppress_health_check=[HealthCheck.too_slow],
        ),
    )
