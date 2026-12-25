"""Whole exhibitions between bots, paced and not, in the arena's own pool (spec BG-67).

I001: an exhibition plays by itself to its end and is an ordinary stored match whose log
and replay anyone reads; its seats are built by the arena's seating, paced, and never by
the guests'; TD 0-ply plays Random in a real pool with the pace off; and an exhibition
unfinished at a restart is resumed by the startup sweeper.
"""

import random
from collections.abc import Iterator
from typing import Final

import pytest
from server_arena import (
    ALICE,
    BOB,
    HEURISTIC,
    RANDOM,
    ArenaRig,
    Sleeper,
    between,
    guest,
)
from server_builders import ONE_POINT, a_user, run_async
from server_fakes import FakeCatalogue
from server_sessions import GatedAgent, InstantAgent, assert_no_tasks_left

from backgammon_ai.agent import Agent
from backgammon_ai.policies import HeuristicPolicy, RandomPolicy
from backgammon_ai.pool import PolicyPool
from backgammon_ai.td import warm_champion
from backgammon_engine import MatchWon, Phase
from backgammon_server.application import (
    BotSeating,
    FixedSeating,
    GetMatchReplay,
    SeatOptions,
    UserId,
    UserKind,
)
from backgammon_server.infrastructure.arena import ArenaSeating, PacedSeating
from backgammon_server.infrastructure.catalogue import (
    BotTuning,
    CatalogueSeating,
    ladder_entries,
)

TD: Final = a_user("bot-td-0ply", kind=UserKind.BOT)
"""The ladder's TD 0-ply bot."""


class Tripwire:
    """A seating for the guests' matches that fails if an exhibition ever reaches it."""

    def __init__(self, *bots: UserId) -> None:
        self.bots = bots

    def bot_ids(self) -> tuple[UserId, ...]:
        """Return the bots the seating plays."""
        return self.bots

    def agent(self, bot_id: UserId, options: SeatOptions) -> Agent | None:
        """Fail: no exhibition's seat is built here."""
        msg = f"{bot_id} was seated by the guests' seating in match {options.match_id}"
        raise AssertionError(msg)


def a_random_agent(seed: int) -> InstantAgent:
    """Return an agent that plays the Random bot's policy, seeded."""
    return InstantAgent(RandomPolicy(random.Random(seed)))  # noqa: S311 - game play


@pytest.fixture(scope="module")
def pool() -> Iterator[PolicyPool]:
    """Return the arena's pool: one worker that loads the champion as it starts."""
    with PolicyPool(workers=1, initializer=warm_champion) as arena:
        yield arena


# ------------------------------------------------------------------ paced, in process


@run_async
async def test_an_exhibition_plays_itself_to_the_end_each_decision_paced() -> None:
    sleeper = Sleeper()
    bots = {RANDOM.id: a_random_agent(1), HEURISTIC.id: a_random_agent(2)}
    seating = ArenaSeating(
        guests=Tripwire(RANDOM.id, HEURISTIC.id),
        arena=PacedSeating(FixedSeating(bots), pace=1.5, sleep=sleeper),
    )
    rig = await ArenaRig(agents=seating).seed()

    shown = await rig.start.execute(
        guest(ALICE), between(RANDOM.id, HEURISTIC.id, settings=ONE_POINT)
    )
    match = shown.entry.match_id
    state = await rig.until_over(match)

    assert state.phase is Phase.MATCH_OVER
    decisions = sum(len(agent.requests) for agent in bots.values())
    assert decisions > 10
    assert sleeper.waits == [1.5] * decisions  # every decision, and only those
    log = await rig.harness.log(match)
    assert isinstance(log[-1].event, MatchWon)
    assert [recorded.seq for recorded in log] == list(range(1, len(log) + 1))
    await rig.sessions.close()
    assert_no_tasks_left()


@run_async
async def test_a_finished_exhibition_is_an_ordinary_match_anyone_replays() -> None:
    bots = {RANDOM.id: a_random_agent(3), HEURISTIC.id: a_random_agent(4)}
    rig = await ArenaRig(agents=bots).seed()
    shown = await rig.start.execute(
        guest(ALICE), between(RANDOM.id, HEURISTIC.id, settings=ONE_POINT)
    )
    match = shown.entry.match_id
    state = await rig.until_over(match)

    replay = await GetMatchReplay(unit_of_work=rig.harness.unit_of_work).execute(
        guest(BOB), match, limit=500
    )
    (listed,) = await rig.list.execute()

    assert replay.state == state
    assert replay.frames[0].recorded.seq == 1
    assert listed.finished
    assert listed.entry.winner == state.winner
    assert listed.entry.score == state.score
    await rig.sessions.close()


@run_async
async def test_two_exhibitions_play_at_once_without_a_clash() -> None:
    bots = {RANDOM.id: a_random_agent(5), HEURISTIC.id: a_random_agent(6)}
    rig = await ArenaRig(agents=bots).seed()
    first = await rig.start.execute(
        guest(ALICE), between(RANDOM.id, HEURISTIC.id, settings=ONE_POINT)
    )
    second = await rig.start.execute(
        guest(BOB), between(HEURISTIC.id, RANDOM.id, settings=ONE_POINT)
    )

    for shown in (first, second):
        assert (await rig.until_over(shown.entry.match_id)).phase is Phase.MATCH_OVER
    await rig.sessions.close()


# --------------------------------------------------------------------- a restart


@run_async
async def test_an_exhibition_unfinished_at_a_restart_is_resumed_by_the_sweeper() -> (
    None
):
    waiting = {RANDOM.id: GatedAgent(), HEURISTIC.id: GatedAgent()}
    rig = await ArenaRig(agents=waiting).seed()
    shown = await rig.start.execute(
        guest(ALICE), between(RANDOM.id, HEURISTIC.id, settings=ONE_POINT)
    )
    match = shown.entry.match_id
    await rig.sessions.close()

    restarted = rig.new_sessions(
        {RANDOM.id: a_random_agent(7), HEURISTIC.id: InstantAgent(HeuristicPolicy())}
    )
    resumed = await restarted.sweep()

    assert resumed == (match,)
    assert (await rig.until_over(match)).phase is Phase.MATCH_OVER
    await restarted.close()


# --------------------------------------------------------------------- the real pool


@run_async
async def test_td_zero_ply_plays_random_in_the_arena_pool_not_the_guests(
    pool: PolicyPool,
) -> None:
    arena = PacedSeating(
        CatalogueSeating(
            ladder_entries(), pool=pool, tuning=BotTuning(deadline=30, budget=1)
        ),
        pace=0,
    )
    seating: BotSeating = ArenaSeating(guests=Tripwire(RANDOM.id, TD.id), arena=arena)
    catalogue = FakeCatalogue(RANDOM.id, TD.id)
    rig = await ArenaRig(agents=seating, catalogue=catalogue).seed(TD)

    shown = await rig.start.execute(
        guest(ALICE), between(TD.id, RANDOM.id, settings=ONE_POINT)
    )
    state = await rig.until_over(shown.entry.match_id)

    assert state.phase is Phase.MATCH_OVER
    assert state.winner is not None
    await rig.sessions.close()
