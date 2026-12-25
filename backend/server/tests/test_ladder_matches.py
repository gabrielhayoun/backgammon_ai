"""Every rung of the ladder plays whole matches, and decides in time in the pool.

Spec BG-63, I002 and I003:

- each bot of the catalogue plays a whole seeded match against the Random bot, in
  process, through the match decider, with a short budget, and every decision it makes
  is one the request allows (``policy_decision`` checks it);
- each bot's seat decides a fixed set of positions through a real one-worker pool whose
  worker loads the champion as it starts, with the server's deadline and budget, and the
  agent never falls back to the heuristic bot.
"""

import asyncio
import logging
import random
from collections.abc import Iterator
from typing import Final

import pytest
from ai_test_matches import (
    MONEY,
    ONE_POINT,
    SeededDice,
    board,
    cube_offered,
    game_on,
    hand_built,
    new_match,
    play_match,
    run,
    turn_start,
)

from backgammon_ai.decisions import DecisionRequest, pending_decision
from backgammon_ai.policies import RandomPolicy
from backgammon_ai.policy_agent import PolicyAgent
from backgammon_ai.pool import PolicyPool
from backgammon_ai.td import warm_champion
from backgammon_engine import Board, Dice, MatchState, Phase, Side, StartGame
from backgammon_server.application import UserId
from backgammon_server.infrastructure.catalogue import (
    BotTuning,
    BuiltInCatalogue,
    ladder_entries,
)

LADDER: Final = [entry.id for entry in ladder_entries()]
LOGGER: Final = "backgammon_ai.policy_agent"
SHORT: Final = BotTuning(deadline=5.0, budget=0.05)
"""A budget so short that the 2-ply seat answers with a shallower search: the matches
test legality and completion, not strength."""


def agents_for(pool: PolicyPool, tuning: BotTuning) -> dict[UserId, PolicyAgent]:
    """The ladder's agents, each of which is a policy agent."""
    agents = BuiltInCatalogue(ladder_entries()).agents(pool, tuning)
    found = {}
    for bot_id, agent in agents.items():
        assert isinstance(agent, PolicyAgent)
        found[bot_id] = agent
    return found


# ------------------------------------------------------------------ whole matches


@pytest.mark.parametrize("seat", range(2), ids=["white", "black"])
@pytest.mark.parametrize("bot_id", LADDER)
def test_every_rung_plays_a_whole_match_against_random_and_always_plays_legally(
    bot_id: UserId, seat: int
) -> None:
    with PolicyPool(workers=1) as pool:
        bot = agents_for(pool, SHORT)[bot_id].policy
    random_bot = RandomPolicy(random.Random(7 + seat))  # noqa: S311 - game play
    dice = SeededDice(2026 + seat)

    white, black = (bot, random_bot) if seat == 0 else (random_bot, bot)
    final = play_match(white, black, dice=dice, settings=ONE_POINT)

    assert final.phase is Phase.MATCH_OVER
    assert final.winner in {Side.WHITE, Side.BLACK}
    assert dice.rolls > 0


# ------------------------------------------------------------------ in the pool


def opening(roll: Dice) -> DecisionRequest:
    """White's request to play the opening roll ``roll``."""
    return request_for(run([StartGame(opening=roll)], new_match()))


def middle_game(position: Board, roll: Dice) -> DecisionRequest:
    """White's request to play ``roll`` in a money game on ``position``."""
    state = hand_built(
        Phase.AWAITING_PLAY, game_on(position, dice=roll), settings=MONEY
    )
    return request_for(state)


def request_for(state: MatchState) -> DecisionRequest:
    """Return the request ``state`` awaits, which the test knows exists."""
    request = pending_decision(state)
    assert request is not None
    return request


HEAVY: Final = board(
    {4: 2, 5: 2, 6: 2, 7: 3, 8: 2, 11: 1, 13: 2, 22: 1},
    {2: 2, 6: 4, 8: 3, 13: 5, 22: 1},
)
"""A middle game where 5-2 gives White 40 plays."""

TYPICAL: Final = board(
    {24: 1, 18: 1, 13: 4, 9: 1, 8: 2, 6: 4, 5: 2}, {24: 2, 13: 4, 9: 2, 8: 2, 6: 5}
)
"""A middle game with blots on both sides: 6-4 gives White 17 plays."""

POSITIONS: Final = [
    opening(Dice(6, 1)),
    opening(Dice(4, 3)),
    opening(Dice(5, 3)),
    middle_game(TYPICAL, Dice(6, 4)),
    middle_game(HEAVY, Dice(5, 2)),
    request_for(turn_start()),
    request_for(cube_offered()),
]
"""A fixed set: three openings, two middle games, the choice to double and the answer to
a double."""


@pytest.fixture(scope="module")
def pool() -> Iterator[PolicyPool]:
    """Return a one-worker pool as the server builds it, its worker started.

    A worker's start-up counts against a decision's deadline, and on a busy machine it
    alone could outlast the deadline the tests measure, so the fixture makes one untimed
    decision first, which also loads the champion in the worker through its initializer.
    """
    with PolicyPool(workers=1, initializer=warm_champion) as one:
        warm_up = RandomPolicy(random.Random(0))  # noqa: S311 - game play
        asyncio.run(one.decide(warm_up, POSITIONS[0], deadline=60.0))
        yield one


@pytest.mark.parametrize("bot_id", LADDER)
def test_every_rung_decides_a_fixed_set_of_positions_in_the_pool_without_the_fallback(
    pool: PolicyPool, caplog: pytest.LogCaptureFixture, bot_id: UserId
) -> None:
    agent = agents_for(pool, BotTuning())[bot_id]

    async def decide_all() -> list[bool]:
        return [request.allows(await agent.decide(request)) for request in POSITIONS]

    with caplog.at_level(logging.WARNING, logger=LOGGER):
        allowed = asyncio.run(decide_all())

    assert allowed == [True] * len(POSITIONS)
    assert not [record for record in caplog.records if record.name == LOGGER]
