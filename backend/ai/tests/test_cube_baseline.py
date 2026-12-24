"""The baseline cube rule that the M2 policy bots share (spec BG-32, Q003).

Race positions are built so that neither side wastes a pip, and their Keith counts
are their pip counts: White's 70, 72, 73 or 75 against Black's 80. White's count plus
a seventh then exceeds Black's by 0, 2.3, 3.4 or 5.7 pips.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

import pytest
from ai_test_matches import FIVE_POINTS, JACOBY, MONEY, board, game_on

from backgammon_ai.decisions import Action, DecisionRequest, pending_decision
from backgammon_ai.policies.cube_baseline import (
    baseline_cube_action,
    baseline_double_response,
)
from backgammon_ai.policies.race import keith_count
from backgammon_engine import (
    Board,
    CrawfordStatus,
    Cube,
    MatchSettings,
    MatchState,
    Phase,
    Score,
    Side,
    starting_board,
)

WHITE = Side.WHITE

R70: Mapping[int, int] = {6: 5, 5: 4, 4: 3, 3: 2, 2: 1}
R72: Mapping[int, int] = {6: 5, 5: 4, 4: 4, 3: 2}
R73: Mapping[int, int] = {6: 5, 5: 5, 4: 3, 3: 2}
R75: Mapping[int, int] = {7: 1, 6: 5, 5: 4, 4: 3, 3: 2}
O80: Mapping[int, int] = {9: 2, 6: 4, 5: 4, 4: 3, 3: 2}


@dataclass(frozen=True, slots=True, kw_only=True)
class Match:
    """How the hand-built match is played, and where it stands."""

    settings: MatchSettings = MONEY
    score: Score = field(default_factory=Score)
    cube: Cube = field(default_factory=Cube)
    crawford: CrawfordStatus = CrawfordStatus.NONE


A_MONEY_GAME = Match()


def race(white: Mapping[int, int], black: Mapping[int, int] = O80) -> Board:
    """Return a race: White's and Black's checkers, each in its own numbering."""
    position = board(white, black)
    assert keith_count(position.white) == sum(p * n for p, n in white.items())
    assert keith_count(position.black) == sum(p * n for p, n in black.items())
    return position


def request(phase: Phase, position: Board, match: Match) -> DecisionRequest:
    """Return the request of a hand-built match with White on turn.

    In ``TURN_START`` White decides whether to double; in ``CUBE_OFFERED`` White has
    doubled and Black answers.
    """
    state = MatchState(
        settings=match.settings,
        phase=phase,
        game=game_on(position, turn=WHITE, cube=match.cube),
        game_number=2,
        score=match.score,
        crawford=match.crawford,
    )
    found = pending_decision(state)
    assert found is not None
    return found


def roll(position: Board, match: Match = A_MONEY_GAME) -> DecisionRequest:
    """Return White's request to roll, in which White may double."""
    found = request(Phase.TURN_START, position, match)
    assert Action.DOUBLE in found.options
    return found


def doubled(position: Board, match: Match = A_MONEY_GAME) -> DecisionRequest:
    """Return Black's request to answer White's double."""
    return request(Phase.CUBE_OFFERED, position, match)


@pytest.mark.parametrize(
    ("white", "expected"),
    [
        pytest.param(R70, Action.DOUBLE, id="0 pips over: double"),
        pytest.param(R72, Action.DOUBLE, id="2.3 pips over: double"),
        pytest.param(R73, Action.DOUBLE, id="3.4 pips over: double"),
        pytest.param(R75, Action.ROLL, id="5.7 pips over: too early"),
    ],
)
def test_a_centred_cube_is_turned_within_4_pips_of_the_keith_count(
    white: Mapping[int, int], expected: Action
) -> None:
    assert baseline_cube_action(roll(race(white))) is expected


@pytest.mark.parametrize(
    ("white", "expected"),
    [
        pytest.param(R72, Action.DOUBLE, id="2.3 pips over: redouble"),
        pytest.param(R73, Action.ROLL, id="3.4 pips over: too early to redouble"),
    ],
)
def test_an_owned_cube_is_turned_again_within_3_pips(
    white: Mapping[int, int], expected: Action
) -> None:
    owned = Match(cube=Cube(value=2, owner=WHITE))

    assert baseline_cube_action(roll(race(white), owned)) is expected


def test_nobody_doubles_in_contact() -> None:
    assert baseline_cube_action(roll(starting_board())) is Action.ROLL


def test_a_request_that_does_not_allow_a_double_is_answered_with_a_roll() -> None:
    no_cube = MatchSettings(length=None, crawford=False, jacoby=False, max_cube=1)
    only_roll = request(Phase.TURN_START, race(R70), Match(settings=no_cube))
    assert Action.DOUBLE not in only_roll.options

    assert baseline_cube_action(only_roll) is Action.ROLL


@pytest.mark.parametrize(
    ("white", "expected"),
    [
        pytest.param(R70, Action.DROP, id="0 pips over: drop"),
        pytest.param(R72, Action.TAKE, id="2.3 pips over: take"),
        pytest.param(R73, Action.TAKE, id="3.4 pips over: take"),
    ],
)
def test_a_double_is_taken_when_the_doubler_is_at_least_2_pips_over(
    white: Mapping[int, int], expected: Action
) -> None:
    assert baseline_double_response(doubled(race(white))) is expected


def test_a_double_is_always_taken_in_contact() -> None:
    assert baseline_double_response(doubled(starting_board())) is Action.TAKE


@pytest.mark.parametrize("settings", [MONEY, JACOBY], ids=["money", "Jacoby"])
def test_money_sessions_follow_the_keith_count_alone(settings: MatchSettings) -> None:
    money = Match(settings=settings)

    assert baseline_cube_action(roll(race(R70), money)) is Action.DOUBLE
    assert baseline_double_response(doubled(race(R70), money)) is Action.DROP


def test_a_match_with_no_side_close_to_winning_follows_the_keith_count() -> None:
    match = Match(settings=FIVE_POINTS, score=Score(white=1, black=2))

    assert baseline_cube_action(roll(race(R72), match)) is Action.DOUBLE
    assert baseline_cube_action(roll(race(R75), match)) is Action.ROLL
    assert baseline_double_response(doubled(race(R70), match)) is Action.DROP


def test_a_side_whose_win_already_gives_the_match_never_doubles() -> None:
    leader = Match(
        settings=FIVE_POINTS,
        score=Score(white=4, black=2),
        crawford=CrawfordStatus.POST_CRAWFORD,
    )

    assert baseline_cube_action(roll(race(R70), leader)) is Action.ROLL


def test_a_side_whose_opponent_wins_the_match_with_any_win_doubles_at_once() -> None:
    trailer = Match(
        settings=FIVE_POINTS,
        score=Score(white=1, black=4),
        crawford=CrawfordStatus.POST_CRAWFORD,
    )

    assert baseline_cube_action(roll(starting_board(), trailer)) is Action.DOUBLE
    assert baseline_cube_action(roll(race(R75), trailer)) is Action.DOUBLE


@pytest.mark.parametrize(
    "match",
    [
        pytest.param(
            Match(
                settings=FIVE_POINTS,
                score=Score(white=4, black=0),
                crawford=CrawfordStatus.POST_CRAWFORD,
            ),
            id="the doubler needs 1",
        ),
        pytest.param(
            Match(
                settings=FIVE_POINTS,
                score=Score(white=3, black=0),
                cube=Cube(value=2, owner=WHITE),
            ),
            id="the doubler needs 2 and owns a 2",
        ),
    ],
)
def test_a_double_whose_drop_would_lose_the_match_is_taken(match: Match) -> None:
    assert baseline_double_response(doubled(race(R70), match)) is Action.TAKE


def test_a_drop_that_leaves_the_doubler_short_of_the_match_follows_the_count() -> None:
    match = Match(settings=FIVE_POINTS, score=Score(white=3, black=0))

    assert baseline_double_response(doubled(race(R70), match)) is Action.DROP
