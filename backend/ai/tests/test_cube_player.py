"""``CubePlayer``: a bot's cube decisions, delegated to a strategy (spec BG-58, Q006).

The player reads the match the request describes, asks an evaluator for the position's
chances, and puts the question to a ``CubeStrategy``. The evaluator here is a fake that
gives the same chances for any position, or chances worked out from the position, so
no network is needed.
"""

import pickle
import random
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Final

from ai_test_matches import (
    FIVE_POINTS,
    MONEY,
    SeededDice,
    board,
    game_on,
    hand_built,
    play_match,
)
from hypothesis import given, settings
from hypothesis import strategies as st

from backgammon_ai.cube import (
    STANDARD_STRATEGY,
    Chances,
    CubeSituation,
    StandardStrategy,
)
from backgammon_ai.decisions import Action, DecisionRequest, pending_decision
from backgammon_ai.evaluators import HeuristicEvaluator
from backgammon_ai.policies.cube_baseline import (
    baseline_cube_action,
    baseline_double_response,
)
from backgammon_ai.search import CubePlayer, Position, SearchPolicy, situation_of
from backgammon_engine import (
    CrawfordStatus,
    Cube,
    MatchSettings,
    MatchState,
    Phase,
    Score,
    Side,
)

RACE: Final = board({6: 5, 5: 4, 4: 3, 3: 2, 2: 1}, {9: 2, 6: 4, 5: 4, 4: 3, 3: 2})
"""A race that White leads by 70 pips to 80."""


@dataclass(frozen=True)
class SameChances:
    """An evaluator that gives every position the same chances."""

    values: Chances

    def probabilities(self, positions: Sequence[Position]) -> list[Chances]:
        """Return the chances, once for each position."""
        return [self.values for _ in positions]


class NeverAsked:
    """An evaluator that fails the test if it is asked anything."""

    def probabilities(self, positions: Sequence[Position]) -> list[Chances]:
        """Fail: the player should not have asked."""
        msg = f"asked for the chances of {len(positions)} positions"
        raise AssertionError(msg)


def request_for(state: MatchState) -> DecisionRequest:
    """Return the request ``state`` awaits, which the test knows exists."""
    request = pending_decision(state)
    assert request is not None
    return request


def to_roll(
    *,
    settings: MatchSettings = MONEY,
    cube: Cube | None = None,
    score: Score = Score(),  # noqa: B008 - an immutable value
    crawford: CrawfordStatus = CrawfordStatus.NONE,
    phase: Phase = Phase.TURN_START,
) -> DecisionRequest:
    """Return White's request to roll (or to answer Black's double) in the race."""
    turn = Side.WHITE
    state = hand_built(phase, game_on(RACE, turn=turn, cube=cube), settings=settings)
    return request_for(replace(state, score=score, crawford=crawford))


def player(win: float, *, gammons: float = 0.0) -> CubePlayer:
    """Return a player over chances of ``win`` for the side on roll."""
    values = Chances(win, gammons * win, 0.0, gammons * (1.0 - win), 0.0)
    return CubePlayer(STANDARD_STRATEGY, SameChances(values))


# ------------------------------------------------------------------- the situation


def test_the_situation_of_a_money_request_is_the_cube_and_the_rules() -> None:
    request = to_roll(cube=Cube(value=2, owner=Side.WHITE))

    assert situation_of(request) == CubeSituation(
        cube=2, centred=False, max_cube=64, length=None, crawford_rule=False
    )


def test_the_situation_of_a_match_request_is_seen_by_the_side_that_decides() -> None:
    state = hand_built(Phase.TURN_START, game_on(RACE), settings=FIVE_POINTS)
    request = request_for(
        replace(
            state,
            score=Score(white=1, black=4),
            crawford=CrawfordStatus.POST_CRAWFORD,
        )
    )
    doubled = request_for(replace(request.state, phase=Phase.CUBE_OFFERED))

    assert request.side is Side.WHITE
    assert (situation_of(request).my_score, situation_of(request).their_score) == (1, 4)
    assert situation_of(request).crawford is CrawfordStatus.POST_CRAWFORD
    assert situation_of(request).crawford_rule
    # Black answers White's double: Black's score is its own.
    assert doubled.side is Side.BLACK
    assert (situation_of(doubled).my_score, situation_of(doubled).their_score) == (4, 1)


def test_the_jacoby_rule_and_the_maximum_come_from_the_matchs_settings() -> None:
    settings_ = MatchSettings(length=None, crawford=False, jacoby=True, max_cube=8)
    situation = situation_of(to_roll(settings=settings_))

    assert situation.jacoby
    assert situation.max_cube == 8


# --------------------------------------------------------------------------- doubles


def test_the_player_doubles_when_the_strategy_does() -> None:
    assert player(0.75).cube_action(to_roll()) is Action.DOUBLE
    assert player(0.55).cube_action(to_roll()) is Action.ROLL


def test_the_player_gives_the_roller_s_chances_to_the_strategy() -> None:
    seen: list[tuple[CubeSituation, Chances]] = []

    class Recorder(StandardStrategy):
        def should_double(self, situation: CubeSituation, chances: Chances) -> bool:
            seen.append((situation, chances))
            return False

    chances = Chances(0.6, 0.2, 0.0, 0.1, 0.0)
    CubePlayer(Recorder(), SameChances(chances)).cube_action(to_roll())

    assert seen == [(situation_of(to_roll()), chances)]


def test_a_request_that_allows_no_double_is_a_roll_without_asking_the_evaluator() -> (
    None
):
    crawford = to_roll(
        settings=FIVE_POINTS,
        score=Score(white=0, black=4),
        crawford=CrawfordStatus.CRAWFORD,
    )
    not_ours = to_roll(cube=Cube(value=2, owner=Side.BLACK))

    for request in (crawford, not_ours):
        assert Action.DOUBLE not in request.options
        quiet = CubePlayer(STANDARD_STRATEGY, NeverAsked())
        assert quiet.cube_action(request) is Action.ROLL


# --------------------------------------------------------------------------- takes


def test_the_player_takes_with_the_doubled_sides_own_chances() -> None:
    doubled = to_roll(phase=Phase.CUBE_OFFERED)

    # The chances are the doubler's, White's: Black takes unless White is above ~79%.
    assert doubled.side is Side.BLACK
    assert player(0.75).respond_double(doubled) is Action.TAKE
    assert player(0.82).respond_double(doubled) is Action.DROP


def test_a_match_double_is_answered_by_the_table() -> None:
    state = hand_built(Phase.CUBE_OFFERED, game_on(RACE), settings=FIVE_POINTS)
    # Black, 1 away after the Crawford game, takes only with half the match's chances
    # when White is two away: White, the doubler, has 0.49 here.
    request = request_for(
        replace(
            state,
            score=Score(white=3, black=4),
            crawford=CrawfordStatus.POST_CRAWFORD,
        )
    )

    assert player(0.49).respond_double(request) is Action.TAKE
    assert player(0.51).respond_double(request) is Action.DROP


# ------------------------------------------------------------------ the search bot


def test_a_search_policy_without_a_player_keeps_the_baseline_rule() -> None:
    bot = SearchPolicy(HeuristicEvaluator(), plies=0)
    roll = to_roll()
    doubled = to_roll(phase=Phase.CUBE_OFFERED)

    assert bot.cube is None
    assert bot.cube_action(roll) is baseline_cube_action(roll)
    assert bot.respond_double(doubled) is baseline_double_response(doubled)


def test_a_search_policy_with_a_player_delegates_its_cube_decisions() -> None:
    bot = SearchPolicy(HeuristicEvaluator(), plies=0, cube=player(0.75))
    roll = to_roll()
    doubled = to_roll(phase=Phase.CUBE_OFFERED)

    assert bot.cube_action(roll) is Action.DOUBLE
    assert bot.respond_double(doubled) is Action.TAKE
    # At 82% the doubler is past the cash point, so the other side drops.
    assert (
        SearchPolicy(HeuristicEvaluator(), 0, cube=player(0.82)).respond_double(doubled)
        is Action.DROP
    )


def test_a_pickled_player_decides_as_the_original() -> None:
    original = player(0.75, gammons=0.2)
    copy = pickle.loads(pickle.dumps(original))  # noqa: S301 - bytes this test made

    for request in (to_roll(), to_roll(phase=Phase.CUBE_OFFERED)):
        assert copy.cube_action(to_roll()) is original.cube_action(to_roll())
        assert copy.respond_double(request) is original.respond_double(request)


# ------------------------------------------------------------ generated matches


@dataclass(frozen=True)
class HashedChances:
    """An evaluator whose chances come from the position and a salt."""

    salt: int

    def probabilities(self, positions: Sequence[Position]) -> list[Chances]:
        """Return chances worked out from each position."""
        return [self._one(position) for position in positions]

    def _one(self, position: Position) -> Chances:
        rng = random.Random(f"{self.salt}/{position}")  # noqa: S311 - not a secret
        win = rng.random()
        win_gammon = win * rng.random()
        lose_gammon = (1.0 - win) * rng.random()
        return Chances(
            win,
            win_gammon,
            win_gammon * rng.random(),
            lose_gammon,
            lose_gammon * rng.random(),
        )


@settings(max_examples=25, deadline=None)
@given(
    length=st.integers(1, 7),
    crawford=st.booleans(),
    max_cube=st.sampled_from([1, 2, 4, 8, 64]),
    salt=st.integers(0, 1000),
    seed=st.integers(0, 1000),
)
def test_the_strategy_never_offers_a_double_the_engine_would_refuse(
    length: int, crawford: bool, max_cube: int, salt: int, seed: int
) -> None:
    rules = MatchSettings(
        length=length,
        crawford=crawford and length > 1,
        jacoby=False,
        max_cube=max_cube,
    )
    cube_player = CubePlayer(STANDARD_STRATEGY, HashedChances(salt))
    bot = SearchPolicy(HeuristicEvaluator(), plies=0, cube=cube_player)

    # policy_decision checks every answer against the request's options, and the decider
    # checks every command again: a double the rules forbid would raise.
    final = play_match(bot, bot, dice=SeededDice(seed), settings=rules)

    assert final.phase is Phase.MATCH_OVER
    assert final.winner is not None


def test_a_match_between_cube_players_has_doubles_takes_and_drops() -> None:
    answers: dict[str, set[bool]] = {"double": set(), "take": set()}

    class Counting(StandardStrategy):
        def should_double(self, situation: CubeSituation, chances: Chances) -> bool:
            answer = super().should_double(situation, chances)
            answers["double"].add(answer)
            return answer

        def should_take(self, situation: CubeSituation, chances: Chances) -> bool:
            answer = super().should_take(situation, chances)
            answers["take"].add(answer)
            return answer

    rules = MatchSettings(length=7, crawford=True, jacoby=False)
    bot = SearchPolicy(
        HeuristicEvaluator(), plies=0, cube=CubePlayer(Counting(), HashedChances(5))
    )

    final = play_match(bot, bot, dice=SeededDice(3), settings=rules)

    assert final.phase is Phase.MATCH_OVER
    assert answers == {"double": {True, False}, "take": {True, False}}
