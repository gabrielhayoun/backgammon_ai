"""The M3 gate: a replay matches the snapshot (spec BG-44, I003 and I004; Y414).

A match is played through the real use cases, and its events are replayed:

1. on both stores, in memory and PostgreSQL: the last frame is the stored snapshot, to
   the wire view; every frame is the fold of the log up to its ``seq``; the replay's
   pages join into one; and the history line shows the final score and winner;
2. by a Hypothesis property on generated matches, in memory: random plays, doubles,
   resignations and refusals leave a log whose replay is the stored snapshot.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import timedelta
from typing import Final

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from server_builders import (
    ALICE,
    DECIDER,
    NOW,
    ONE_POINT,
    RANDOM,
    THREE_POINTS,
    principal,
    run_async,
)
from server_fakes import CountingIds, FakeCatalogue, ManualClock
from server_harness import Harness
from server_replays import play_match
from server_stores import BACKENDS, StoreBackend

from backgammon_engine import (
    IllegalCommandError,
    MatchState,
    Phase,
    PlayId,
    Side,
    UnknownPlayError,
    WinLevel,
    legal_plays,
)
from backgammon_protocol import match_view
from backgammon_server.application.actions import (
    AnswerDouble,
    AnswerResignation,
    ChoosePlay,
    Double,
    Resign,
    RollDice,
    StartNextGame,
    TurnAction,
    TurnCommand,
)
from backgammon_server.application.errors import ApplicationError
from backgammon_server.application.get_match_replay import GetMatchReplay
from backgammon_server.application.handle_turn_command import HandleTurnCommand
from backgammon_server.application.identity import Principal
from backgammon_server.application.ids import CmdId, MatchId, TurnId
from backgammon_server.application.list_my_matches import ListMyMatches
from backgammon_server.application.matches import RecordedEvent
from backgammon_server.application.ports import UnitOfWorkFactory
from backgammon_server.application.start_match import (
    AgainstBot,
    HotSeat,
    NewMatch,
    StartMatch,
)
from backgammon_server.infrastructure.dice import SeededDiceSource
from backgammon_server.infrastructure.events import LocalEventBus

EXAMPLES: Final = max(25, settings().max_examples // 20)
"""A twentieth of the active profile's examples, at least 25."""

PAGE: Final = 60
"""The size of the replay pages the gate reads: a match takes several."""

ALICE_PLAYS: Final = principal(ALICE)
BOT_PLAYS: Final = principal(RANDOM)


@dataclass(frozen=True, slots=True)
class Server:
    """The use cases over one store, with seeded dice and a manual clock."""

    unit_of_work: UnitOfWorkFactory
    start_match: StartMatch
    handle: HandleTurnCommand
    replay: GetMatchReplay
    history: ListMyMatches
    clock: ManualClock


async def serve(unit_of_work: UnitOfWorkFactory, seed: int) -> Server:
    """Seed Alice and the Random bot into the store, and wire the use cases over it."""
    clock = ManualClock(NOW)
    events = LocalEventBus()
    async with unit_of_work() as uow:
        await uow.users.add(ALICE)
        await uow.users.add(RANDOM)
        await uow.commit()
    return Server(
        unit_of_work=unit_of_work,
        start_match=StartMatch(
            unit_of_work=unit_of_work,
            publisher=events,
            clock=clock,
            ids=CountingIds(),
            catalogue=FakeCatalogue(RANDOM.id),
        ),
        handle=HandleTurnCommand(
            unit_of_work=unit_of_work,
            publisher=events,
            dice=SeededDiceSource(seed),
            clock=clock,
        ),
        replay=GetMatchReplay(unit_of_work=unit_of_work),
        history=ListMyMatches(unit_of_work=unit_of_work),
        clock=clock,
    )


async def every_frame(
    unit_of_work: UnitOfWorkFactory, match: MatchId, reader: Principal
) -> tuple[list[RecordedEvent], list[MatchState]]:
    """Read a whole replay page by page: its events, and the match after each."""
    replay = GetMatchReplay(unit_of_work=unit_of_work)
    events: list[RecordedEvent] = []
    states: list[MatchState] = []
    after = 0
    while True:
        page = await replay.execute(reader, match, after=after, limit=PAGE)
        events += [frame.recorded for frame in page.frames]
        states += [frame.state for frame in page.frames]
        if page.next_after is None:
            return events, states
        after = page.next_after


async def check_the_replay_is_the_stored_match(
    unit_of_work: UnitOfWorkFactory, match: MatchId, reader: Principal
) -> tuple[MatchState, int]:
    """Check every claim of the gate on ``match``; return its stored state, version."""
    events, states = await every_frame(unit_of_work, match, reader)
    async with unit_of_work() as uow:
        stored = await uow.matches.get(match)
        log = await uow.matches.events(match)
    assert stored is not None

    assert events == list(log)
    assert [event.seq for event in events] == list(range(1, len(log) + 1))
    before: MatchState | None = None
    for recorded, state in zip(log, states, strict=True):
        before = DECIDER.fold((recorded.event,), before)
        assert state == before
    assert states[-1] == stored.state
    assert events[-1].seq == stored.version
    assert match_view(states[-1]) == match_view(stored.state)
    return stored.state, stored.version


@asynccontextmanager
async def stores(store: StoreBackend, seed: int) -> AsyncIterator[Server]:
    """Open a fresh store, and serve over it."""
    async with store.open() as unit_of_work:
        yield await serve(unit_of_work, seed)


@pytest.fixture(params=BACKENDS, ids=lambda backend: backend.name)
def store(request: pytest.FixtureRequest) -> StoreBackend:
    backend: StoreBackend = request.param
    return backend


# --------------------------------------------------------------------------- the gate


@run_async
async def test_a_match_against_the_bot_replays_as_the_stored_snapshot(
    store: StoreBackend,
) -> None:
    async with stores(store, seed=2026) as server:
        match = (
            await server.start_match.execute(
                ALICE_PLAYS,
                NewMatch(settings=THREE_POINTS, opponent=AgainstBot(bot_id=RANDOM.id)),
            )
        ).match_id
        server.clock.advance(timedelta(minutes=30))
        final = await play_match(
            server.handle,
            server.unit_of_work,
            match,
            {Side.WHITE: ALICE_PLAYS, Side.BLACK: BOT_PLAYS},
            double_first=True,
        )

        stored, version = await check_the_replay_is_the_stored_match(
            server.unit_of_work, match, ALICE_PLAYS
        )
        await check_the_replay_is_the_stored_match(
            server.unit_of_work, match, BOT_PLAYS
        )
        (line,) = (await server.history.execute(ALICE_PLAYS)).matches

    assert stored == final
    assert version > 50
    assert line.entry.score == final.score
    assert line.entry.winner is final.winner
    assert line.finished
    assert line.finished_at == NOW + timedelta(minutes=30)


@run_async
async def test_a_hot_seat_match_replays_as_the_stored_snapshot(
    store: StoreBackend,
) -> None:
    async with stores(store, seed=11) as server:
        match = (
            await server.start_match.execute(
                ALICE_PLAYS, NewMatch(settings=ONE_POINT, opponent=HotSeat())
            )
        ).match_id
        final = await play_match(
            server.handle,
            server.unit_of_work,
            match,
            dict.fromkeys(Side, ALICE_PLAYS),
        )

        stored, _ = await check_the_replay_is_the_stored_match(
            server.unit_of_work, match, ALICE_PLAYS
        )
        (line,) = (await server.history.execute(ALICE_PLAYS)).matches

    assert stored == final
    assert (line.entry.score, line.entry.winner) == (final.score, final.winner)
    assert line.result is None


@run_async
async def test_a_match_in_progress_replays_as_the_stored_snapshot(
    store: StoreBackend,
) -> None:
    async with stores(store, seed=5) as server:
        match = (
            await server.start_match.execute(
                ALICE_PLAYS, NewMatch(settings=THREE_POINTS, opponent=HotSeat())
            )
        ).match_id
        version = 1
        actions: tuple[TurnAction, ...] = (
            StartNextGame(),
            ChoosePlay(play_id=PlayId(0)),
            RollDice(),
        )
        for number, action in enumerate(actions, start=1):
            outcome = await server.handle.execute(
                ALICE_PLAYS,
                TurnCommand(
                    match_id=match,
                    cmd_id=CmdId(f"c-{number}"),
                    turn_id=TurnId(version),
                    action=action,
                ),
            )
            version = outcome.version

        stored, stored_version = await check_the_replay_is_the_stored_match(
            server.unit_of_work, match, ALICE_PLAYS
        )
        (line,) = (await server.history.execute(ALICE_PLAYS)).matches

    assert stored.phase is Phase.AWAITING_PLAY
    assert stored_version == version
    assert not line.finished
    assert line.finished_at is None


# ----------------------------------------------------------------------- the property


def action_for(data: st.DataObject, state: MatchState) -> TurnAction:
    """Draw what a person at the hot-seat table sends for the decision ``state`` awaits.

    Mostly sensible: a roll, a legal play, an answer. Sometimes a double, which the cube
    may refuse, and sometimes a resignation, which ends a game.
    """
    game = state.game
    match state.phase:
        case Phase.AWAITING_PLAY if game is not None and game.dice is not None:
            plays = len(legal_plays(game.board, game.turn, game.dice))
            return ChoosePlay(play_id=PlayId(data.draw(st.integers(0, plays - 1))))
        case Phase.CUBE_OFFERED:
            return AnswerDouble(take=data.draw(st.booleans()))
        case Phase.RESIGN_OFFERED:
            return AnswerResignation(accept=data.draw(st.booleans()))
        case Phase.TURN_START:
            return data.draw(
                st.one_of(
                    st.just(RollDice()),
                    st.just(RollDice()),
                    st.just(Double()),
                    st.sampled_from(WinLevel).map(lambda level: Resign(level=level)),
                )
            )
        case _:
            return StartNextGame()


async def generated_match(data: st.DataObject, seed: int, steps: int) -> None:
    """Play ``steps`` drawn commands of a hot-seat match, then check its replay."""
    harness = Harness(dice=SeededDiceSource(seed))
    match = await harness.hot_seat()
    state, version = await harness.current(match)
    for number in range(steps):
        if state.phase is Phase.MATCH_OVER:
            break
        action = action_for(data, state)
        try:
            outcome = await harness.handle_turn_command.execute(
                ALICE_PLAYS,
                TurnCommand(
                    match_id=match,
                    cmd_id=CmdId(f"c-{number}"),
                    turn_id=TurnId(version),
                    action=action,
                ),
            )
        except (ApplicationError, IllegalCommandError, UnknownPlayError):
            continue
        state, version = outcome.state, outcome.version

    stored, stored_version = await check_the_replay_is_the_stored_match(
        harness.database.unit_of_work, match, ALICE_PLAYS
    )
    assert (stored, stored_version) == (state, version)


@settings(max_examples=EXAMPLES, deadline=None)
@given(
    data=st.data(),
    seed=st.integers(min_value=0, max_value=2**32 - 1),
    steps=st.integers(min_value=0, max_value=120),
)
def test_the_replay_of_any_generated_match_is_its_stored_snapshot(
    data: st.DataObject, seed: int, steps: int
) -> None:
    asyncio.run(generated_match(data, seed, steps))
