"""Properties: requests allow exactly what the rules allow, and random play is legal.

Random walks through matches tie the decision vocabulary to the engine's decider.
Hypothesis draws the match, the dice and every step: one of the actions the request
allows (doubles, takes and drops included), and now and then an offer to resign.
At every step, each allowed decision is checked against the decider itself.

Walks are costly, so they run a fortieth of the active profile's examples (50 in
CI), as the engine's state machine runs a twentieth of them.
"""

import random
from collections.abc import Callable
from typing import Final

from ai_test_matches import (
    DECIDER,
    FIVE_POINTS,
    JACOBY,
    MONEY,
    ONE_POINT,
    SeededDice,
    new_match,
    play_match,
    run,
)
from hypothesis import HealthCheck, event, given, settings
from hypothesis import strategies as st

from backgammon_ai.decisions import (
    Action,
    Decision,
    DecisionKind,
    DecisionRequest,
    forced_decision,
    pending_decision,
    to_command,
)
from backgammon_ai.policies import RandomPolicy
from backgammon_ai.policy import policy_decision
from backgammon_engine import (
    DIE_FACES,
    Command,
    Dice,
    EngineError,
    MatchSettings,
    MatchState,
    OfferDouble,
    OfferResignation,
    Phase,
    PlayId,
    StartGame,
    SubmitPlay,
    WinLevel,
)

ROLLS: Final = tuple(
    sorted(
        (Dice(first, second) for first in DIE_FACES for second in DIE_FACES),
        key=lambda dice: dice.is_double,
    )
)
"""The 36 ordered rolls, doubles last. Drawing whole rolls keeps doubles at one in
six, and a walk that Hypothesis simplifies draws a roll that starts a game rather
than an opening tie."""

MATCHES: Final = (
    ONE_POINT,
    FIVE_POINTS,
    MONEY,
    JACOBY,
    MatchSettings(length=3, crawford=True, jacoby=False, max_cube=2),
    MatchSettings(length=None, crawford=False, jacoby=False, max_cube=1),
)
"""Matches and money sessions, with the cube capped at 2 or turned off in two."""

STEPS: Final = 200
"""The commands a walk runs at most: about one random 1-point match."""

RESIGNS: Final = (False,) * 19 + (True,)
"""One step in twenty, a side on turn offers to resign instead of acting."""

PROFILE_EXAMPLES: Final = settings().max_examples
"""Examples per property in the active profile (see ``backend/conftest.py``)."""

WALKS: Final = settings(
    max_examples=max(10, PROFILE_EXAMPLES // 40),
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
"""A fortieth of the profile's examples: walks of up to 200 commands each."""

MATCH_GAMES: Final = settings(
    max_examples=max(5, PROFILE_EXAMPLES // 40),
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
"""A fortieth of the profile's examples: whole 1-point matches."""


def accepted(state: MatchState, command: Command) -> bool:
    """Tell whether the decider accepts ``command`` in ``state``, changing nothing."""
    try:
        DECIDER.decide(state, command)
    except EngineError:
        return False
    return True


def check_request(
    request: DecisionRequest, policy: RandomPolicy, roll: Callable[[], Dice]
) -> None:
    """Check one request against the decider, and the random policy against it."""
    state, side = request.state, request.side
    for action in request.options:
        play_ids = [0, len(request.plays) - 1] if action is Action.PLAY else [None]
        for play_id in play_ids:
            decision = Decision(
                action=action, play_id=None if play_id is None else PlayId(play_id)
            )
            command = to_command(request, decision, roll=roll)
            assert accepted(state, command), (request.kind, decision)
    if request.kind is DecisionKind.ROLL:
        may_double = accepted(state, OfferDouble(side=side))
        assert (Action.DOUBLE in request.options) is may_double
    if request.kind is DecisionKind.PLAY:
        beyond = PlayId(len(request.plays))
        assert not request.allows(Decision(action=Action.PLAY, play_id=beyond))
        assert not accepted(state, SubmitPlay(side=side, play_id=beyond))
    forced = forced_decision(request)
    assert forced is None or request.allows(forced)
    assert request.allows(policy_decision(policy, request))


def next_command(
    data: st.DataObject, request: DecisionRequest, roll: Callable[[], Dice]
) -> Command:
    """Draw the walk's next command: an allowed decision, or sometimes a resignation."""
    own_turn = request.kind in {DecisionKind.ROLL, DecisionKind.PLAY}
    if own_turn and data.draw(st.sampled_from(RESIGNS)):
        level = data.draw(st.sampled_from(WinLevel))
        return OfferResignation(side=request.side, level=level)
    action = data.draw(st.sampled_from([a for a in Action if a in request.options]))
    play_id = None
    if action is Action.PLAY:
        play_id = PlayId(data.draw(st.integers(0, len(request.plays) - 1)))
    return to_command(request, Decision(action=action, play_id=play_id), roll=roll)


@WALKS
@given(data=st.data())
def test_requests_allow_exactly_what_the_decider_accepts(data: st.DataObject) -> None:
    def roll() -> Dice:
        return data.draw(st.sampled_from(ROLLS))

    policy = RandomPolicy(random.Random(data.draw(st.integers(0, 2**32))))  # noqa: S311
    state = new_match(data.draw(st.sampled_from(MATCHES)))
    for _ in range(STEPS):
        request = pending_decision(state)
        if request is None:
            if state.phase is Phase.MATCH_OVER:
                event("the match ended")
                return
            state = run([StartGame(opening=roll())], state)
            continue
        event(f"a {request.kind.value} request")
        check_request(request, policy, roll)
        state = run([next_command(data, request, roll)], state)


@MATCH_GAMES
@given(
    dice=st.integers(0, 2**32),
    white=st.integers(0, 2**32),
    black=st.integers(0, 2**32),
)
def test_two_random_policies_always_finish_their_match(
    dice: int, white: int, black: int
) -> None:
    final = play_match(
        RandomPolicy(random.Random(white)),  # noqa: S311 - reproducible play
        RandomPolicy(random.Random(black)),  # noqa: S311 - reproducible play
        dice=SeededDice(dice),
    )

    assert final.phase is Phase.MATCH_OVER
    assert final.winner is not None
    assert final.score.of(final.winner) >= 1
