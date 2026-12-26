"""One connection's view of its match's log: a gap-free stream, current decisions.

Spec BG-24, U009: the feed over the real ``CatchUp`` and the in-memory database.
"""

import pytest
from server_builders import ALICE, MONEY_JACOBY, principal, run_async
from server_harness import Harness
from server_sockets import first_choice, play_on

from backgammon_ai.decisions import Comment
from backgammon_engine import MatchState, Side
from backgammon_protocol import (
    DecisionRequiredMessage,
    EventMessage,
    ServerMessage,
    SnapshotMessage,
    decision_message,
    event_message,
)
from backgammon_server.api.feed import REPLAY_LIMIT, MatchFeed
from backgammon_server.api.views import commentary_views
from backgammon_server.application import (
    RECENT_COMMENTARY,
    CatchUp,
    MatchId,
    PendingDecision,
    TurnId,
    fold_events,
)
from backgammon_server.infrastructure.dice import SeededDiceSource


async def a_match(events: int) -> tuple[Harness, MatchId, MatchFeed]:
    """A hot-seat money session of ``events`` events or more, and a feed of Alice's."""
    harness = Harness(dice=SeededDiceSource(7))
    match = await harness.hot_seat(MONEY_JACOBY)
    await play_on(harness, match, until=events)
    feed = MatchFeed(
        catch_up=CatchUp(unit_of_work=harness.unit_of_work),
        principal=principal(ALICE),
        match_id=match,
    )
    return harness, match, feed


async def play(harness: Harness, match: MatchId, commands: int) -> None:
    """Send ``commands`` more of Alice's commands through the use case."""
    for _ in range(commands):
        state, _ = await harness.current(match)
        await harness.act(principal(ALICE), match, first_choice(state))


async def expected_events(
    harness: Harness, match: MatchId, after: int
) -> list[EventMessage]:
    """The ``event`` messages of the match's log after ``after``, with their states."""
    log = fold_events(None, await harness.log(match))
    return [
        event_message(item.recorded.seq, item.recorded.event, item.state)
        for item in log
        if item.recorded.seq > after
    ]


def seqs(messages: list[ServerMessage]) -> list[int]:
    return [message.seq for message in messages if isinstance(message, EventMessage)]


async def decision_now(harness: Harness, match: MatchId) -> PendingDecision:
    """Alice's decision now, as the match session would announce it."""
    state, version = await harness.current(match)
    return PendingDecision(
        match_id=match,
        user_id=ALICE.id,
        side=turn_of(state),
        turn_id=TurnId(version),
        state=state,
    )


def turn_of(state: MatchState) -> Side:
    game = state.game
    assert game is not None
    return game.turn


@run_async
async def test_a_catch_up_replays_what_was_missed_with_the_match_after_each() -> None:
    harness, match, feed = await a_match(12)
    _, version = await harness.current(match)

    messages = await feed.catch_up(4)

    assert messages == await expected_events(harness, match, 4)
    assert feed.seq == version


@run_async
async def test_a_client_that_missed_more_than_the_limit_gets_the_snapshot() -> None:
    harness, match, feed = await a_match(REPLAY_LIMIT + 2)
    _, version = await harness.current(match)

    messages = await feed.catch_up(0)

    assert len(messages) == 1
    snapshot = messages[0]
    assert isinstance(snapshot, SnapshotMessage)
    assert (snapshot.snapshot.match_id, snapshot.snapshot.seq) == (match, version)
    assert feed.seq == version


@run_async
async def test_live_events_after_the_catch_up_are_sent_once_and_in_order() -> None:
    harness, match, feed = await a_match(6)
    _, before = await harness.current(match)
    await feed.catch_up(before)
    await play(harness, match, 3)
    new = (await harness.log(match))[before:]

    first = await feed.events(new[:2])
    again = await feed.events(new[:2])
    rest = await feed.events(new)

    assert first + again + rest == await expected_events(harness, match, before)
    assert again == []


@run_async
async def test_a_gap_in_the_live_events_is_filled_by_a_catch_up_first() -> None:
    harness, match, feed = await a_match(6)
    _, before = await harness.current(match)
    await feed.catch_up(before)
    await play(harness, match, 4)
    _, after = await harness.current(match)
    last = (await harness.log(match))[-1:]

    messages = await feed.events(last)

    assert messages == await expected_events(harness, match, before)
    assert seqs(messages) == list(range(before + 1, after + 1))
    assert feed.seq == after


@run_async
async def test_a_current_decision_is_sent_with_what_its_side_may_do() -> None:
    harness, match, feed = await a_match(6)
    decision = await decision_now(harness, match)
    await feed.catch_up(decision.turn_id)

    messages = await feed.decision(decision)

    assert messages == [
        decision_message(decision.state, decision.side, turn_id=decision.turn_id)
    ]
    assert isinstance(messages[0], DecisionRequiredMessage)


@run_async
async def test_a_decision_the_stream_has_overtaken_is_dropped() -> None:
    harness, match, feed = await a_match(6)
    stale = await decision_now(harness, match)
    await play(harness, match, 1)
    _, version = await harness.current(match)
    await feed.catch_up(version)

    assert await feed.decision(stale) == []
    assert feed.seq == version


@run_async
async def test_nothing_but_a_catch_up_may_come_first() -> None:
    harness, match, feed = await a_match(6)
    log = await harness.log(match)

    with pytest.raises(RuntimeError, match="catches up before any event"):
        await feed.events(log[-1:])
    with pytest.raises(RuntimeError, match="catches up before any event"):
        await feed.decision(await decision_now(harness, match))
    assert feed.seq is None


@run_async
async def test_a_decision_ahead_of_the_stream_comes_after_the_events_it_follows() -> (
    None
):
    harness, match, feed = await a_match(6)
    _, before = await harness.current(match)
    await feed.catch_up(before)
    await play(harness, match, 2)
    decision = await decision_now(harness, match)

    messages = await feed.decision(decision)

    assert messages[:-1] == await expected_events(harness, match, before)
    assert messages[-1] == decision_message(
        decision.state, decision.side, turn_id=decision.turn_id
    )


# ------------------------------------------------------------------- commentary

SAID = Comment(kind="comment", text="Making my five-point.")


async def a_commented_match(events: int) -> tuple[Harness, MatchId, MatchFeed]:
    """A match whose every command said a line, and a feed of Alice's."""
    harness = Harness(dice=SeededDiceSource(7))
    match = await harness.hot_seat(MONEY_JACOBY)
    await play_on(harness, match, until=events, comment=SAID)
    feed = MatchFeed(
        catch_up=CatchUp(unit_of_work=harness.unit_of_work),
        principal=principal(ALICE),
        match_id=match,
    )
    return harness, match, feed


@run_async
async def test_a_catch_up_sends_each_event_with_the_commentary_stored_beside_it() -> (
    None
):
    harness, match, feed = await a_commented_match(12)
    log = await harness.log(match)

    messages = await feed.catch_up(1)

    assert [m.commentary for m in messages if isinstance(m, EventMessage)] == [
        commentary_views(event.commentary) for event in log[1:]
    ]
    said = [m for m in messages if isinstance(m, EventMessage) and m.commentary]
    assert said
    assert all(line.text == SAID.text for m in said for line in m.commentary)
    assert all(line.seq == m.seq for m in said for line in m.commentary)


@run_async
async def test_live_events_carry_their_commentary_once_and_never_again() -> None:
    harness, match, feed = await a_commented_match(6)
    _, before = await harness.current(match)
    await feed.catch_up(before)
    await play_on(harness, match, until=before + 3, comment=SAID)
    new = (await harness.log(match))[before:]

    live = await feed.events(new)
    again = await feed.events(new)

    assert [m.commentary for m in live if isinstance(m, EventMessage)] == [
        commentary_views(event.commentary) for event in new
    ]
    assert any(m.commentary for m in live if isinstance(m, EventMessage))
    assert again == []


@run_async
async def test_a_snapshot_carries_the_most_recent_commentary() -> None:
    harness, match, feed = await a_commented_match(REPLAY_LIMIT + 2)
    log = await harness.log(match)
    lines = [line for event in log for line in event.commentary]

    (snapshot,) = await feed.catch_up(0)

    assert isinstance(snapshot, SnapshotMessage)
    assert snapshot.commentary == commentary_views(lines[-RECENT_COMMENTARY:])
    assert len(snapshot.commentary) == RECENT_COMMENTARY
    assert all(line.seq <= snapshot.snapshot.seq for line in snapshot.commentary)


@run_async
async def test_a_match_that_said_nothing_sends_empty_commentary_everywhere() -> None:
    _, _, feed = await a_match(REPLAY_LIMIT + 2)

    (snapshot,) = await feed.catch_up(0)
    events = await feed.catch_up(REPLAY_LIMIT - 3)

    assert isinstance(snapshot, SnapshotMessage)
    assert snapshot.commentary == ()
    assert all(
        message.commentary == ()
        for message in events
        if isinstance(message, EventMessage)
    )
