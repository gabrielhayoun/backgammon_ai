"""The match strategy: take points from a match equity table, and the cube at the score.

The hand-worked numbers are the table's own: a take point is the chance at which the
taker's match-winning chances after taking equal those of dropping, so with a dead cube
(``cube_life=0``) and no gammons it is ``(drop - lose) / (win - lose)``, each read from
the table (spec BG-58, "The model"). The cases are those the ticket names: the Crawford
game, post-Crawford free drops, the dead cube at match point, and a cube that would give
the opponent the match.
"""

from typing import Final

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from backgammon_ai.cube import (
    KAZAROSS_XG2,
    Chances,
    CubeSituation,
    MatchStrategy,
)
from backgammon_ai.errors import InvalidConfigurationError, InvalidRequestError
from backgammon_engine import CrawfordStatus

TABLE: Final = KAZAROSS_XG2
DEAD: Final = MatchStrategy(cube_life=0.0)
DEFAULT: Final = MatchStrategy()
POST: Final = CrawfordStatus.POST_CRAWFORD


def situation(  # noqa: PLR0913 - a builder of keyword arguments
    *,
    length: int = 5,
    mine: int = 0,
    theirs: int = 0,
    cube: int = 1,
    centred: bool = True,
    status: CrawfordStatus = CrawfordStatus.NONE,
    rule: bool = True,
    max_cube: int = 64,
) -> CubeSituation:
    """Return the cube situation of a match to ``length`` with the given scores."""
    return CubeSituation(
        cube=cube,
        centred=centred,
        max_cube=max_cube,
        length=length,
        my_score=mine,
        their_score=theirs,
        crawford=status,
        crawford_rule=rule,
    )


def chances(
    win: float, *, won: float = 0.0, lost: float = 0.0, won_back: float = 0.0
) -> Chances:
    """Return chances of ``win``; ``won`` and ``lost`` are the shares of the wins and of
    the losses that are gammons, and ``won_back`` the share of the gammons won that are
    backgammons."""
    win_gammon = won * win
    return Chances(win, win_gammon, won_back * win_gammon, lost * (1.0 - win), 0.0)


# ----------------------------------------------------------------------- settings


def test_it_plays_the_kazaross_table_at_janowskis_cube_life_by_default() -> None:
    strategy = MatchStrategy()

    assert strategy.table is KAZAROSS_XG2
    assert strategy.cube_life == 0.68


def test_a_cube_life_outside_zero_and_one_is_refused() -> None:
    with pytest.raises(InvalidConfigurationError, match="cube-life"):
        MatchStrategy(cube_life=1.5)


def test_it_plays_matches_only() -> None:
    with pytest.raises(InvalidRequestError, match="match"):
        DEFAULT.should_take(CubeSituation(), chances(0.5))
    with pytest.raises(InvalidRequestError, match="match"):
        DEFAULT.should_double(CubeSituation(), chances(0.5))


# ------------------------------------------------------------------- take points


def test_the_dead_cube_take_point_at_five_away_each_is_read_from_the_table() -> None:
    # The taker loses a point by dropping and plays for two when it takes.
    drop, lose, win = TABLE.equity(5, 4), TABLE.equity(5, 3), TABLE.equity(3, 5)
    point = (drop - lose) / (win - lose)

    assert point == pytest.approx(0.24, abs=0.001)
    assert DEAD.should_take(situation(), chances(point + 0.001))
    assert not DEAD.should_take(situation(), chances(point - 0.001))


def test_a_live_cube_lowers_the_take_point_below_the_dead_cubes() -> None:
    drop, lose, win = TABLE.equity(5, 4), TABLE.equity(5, 3), TABLE.equity(3, 5)
    point = (drop - lose) / (win - lose)

    # The live take point at five away each is about 19.8%.
    assert not DEAD.should_take(situation(), chances(point - 0.03))
    assert DEFAULT.should_take(situation(), chances(point - 0.03))
    assert not DEFAULT.should_take(situation(), chances(point - 0.06))


def test_gammons_the_taker_would_lose_raise_its_take_point() -> None:
    assert DEAD.should_take(situation(), chances(0.26))
    assert not DEAD.should_take(situation(), chances(0.26, lost=0.5))


def test_a_cube_that_would_give_the_opponent_the_match_is_taken_whatever_the_odds() -> (
    None
):
    for taker in (
        situation(length=3, theirs=2),
        situation(length=5, theirs=3, cube=2),
        situation(length=5, mine=2, theirs=4, status=POST),
    ):
        assert DEFAULT.should_take(taker, chances(0.0))
        assert DEAD.should_take(taker, chances(0.0))


def test_the_dead_cube_at_match_point_is_always_taken_and_never_doubled() -> None:
    double_match_point = situation(length=5, mine=4, theirs=4, status=POST)
    one_point = situation(length=1, rule=False)

    for here in (double_match_point, one_point):
        assert DEFAULT.should_take(here, chances(0.0))
        assert not DEFAULT.should_double(here, chances(0.99))
        assert not DEAD.should_double(here, chances(0.99))


def test_a_long_match_is_played_with_both_scores_moved_down_to_the_table() -> None:
    long = situation(length=21, mine=1, theirs=0)

    assert DEFAULT.should_take(long, chances(0.3))
    assert not DEFAULT.should_take(long, chances(0.1))
    assert DEFAULT.should_double(long, chances(0.72))


# ----------------------------------------------------------------- Crawford games


@pytest.mark.parametrize("probability", [0.5, 0.8, 0.99])
def test_nobody_doubles_in_the_crawford_game(probability: float) -> None:
    crawford = situation(length=5, mine=0, theirs=4, status=CrawfordStatus.CRAWFORD)

    assert not DEFAULT.should_double(crawford, chances(probability))
    assert not DEAD.should_double(crawford, chances(probability))


def test_the_leader_never_doubles_after_the_crawford_game() -> None:
    leader = situation(length=5, mine=4, theirs=0, status=POST)

    assert not DEFAULT.should_double(leader, chances(0.9))


def test_the_trailer_doubles_after_the_crawford_game_when_it_has_the_better_of_it() -> (
    None
):
    trailer = situation(length=5, mine=0, theirs=4, status=POST)

    assert DEFAULT.should_double(trailer, chances(0.6))
    assert DEFAULT.should_double(trailer, chances(0.7, won=0.3))


def test_a_leader_one_away_takes_at_a_half_when_the_trailer_is_two_away() -> None:
    # Dropping gives the double match point, 50%; taking wins the match or loses it.
    leader = situation(length=5, mine=4, theirs=3, status=POST)

    for strategy in (DEFAULT, DEAD):
        assert strategy.should_take(leader, chances(0.51))
        assert not strategy.should_take(leader, chances(0.49))
        assert not strategy.should_take(leader, chances(0.49, lost=0.5))


def test_a_leader_one_away_drops_freely_below_the_point_the_table_gives() -> None:
    # The trailer, four away, doubles; a drop leaves it three away, and a take loses the
    # match to a win and leaves two away after a single loss.
    leader = situation(length=5, mine=4, theirs=1, status=POST)
    drop = TABLE.equity(1, 3, post_crawford=True)
    lose = TABLE.equity(1, 2, post_crawford=True)
    point = (drop - lose) / (1.0 - lose)

    assert point == pytest.approx(0.339, abs=0.001)
    assert DEFAULT.should_take(leader, chances(point + 0.01))
    assert not DEFAULT.should_take(leader, chances(point - 0.01))


def test_without_the_crawford_rule_a_game_a_side_is_one_away_in_is_post_crawford() -> (
    None
):
    leader = situation(
        length=5, mine=4, theirs=3, status=CrawfordStatus.NONE, rule=False
    )

    assert DEFAULT.should_take(leader, chances(0.51))
    assert not DEFAULT.should_take(leader, chances(0.49))


# --------------------------------------------------------------------- the double


def test_the_cube_is_doubled_in_the_window_of_a_match_as_in_money_play() -> None:
    even = situation(length=7)

    assert not DEFAULT.should_double(even, chances(0.5))
    assert DEFAULT.should_double(even, chances(0.72))
    assert not DEFAULT.should_double(even, chances(0.95, won=0.5))


def test_a_side_that_needs_no_more_than_the_cube_never_doubles() -> None:
    assert not DEFAULT.should_double(situation(length=5, mine=3, cube=2), chances(0.8))
    # Two away with a cube of one, the side may double, and does from about 67%.
    assert DEFAULT.should_double(situation(length=5, mine=3), chances(0.70))
    assert not DEFAULT.should_double(situation(length=5, mine=3), chances(0.62))


def test_a_double_that_would_pass_the_maximum_is_never_offered() -> None:
    assert not DEFAULT.should_double(
        situation(length=15, cube=4, centred=False, max_cube=4), chances(0.8)
    )
    assert DEFAULT.should_double(
        situation(length=15, cube=2, centred=False, max_cube=4), chances(0.75)
    )


def test_the_roller_doubles_sooner_with_the_cube_in_the_middle_than_with_its_own() -> (
    None
):
    assert DEFAULT.should_double(situation(length=9), chances(0.70))
    assert not DEFAULT.should_double(situation(length=9, centred=False), chances(0.70))


# ----------------------------------------------------------------------- invariants


@st.composite
def situations(draw: st.DrawFn) -> CubeSituation:
    """Return the situation of any game of a match, under any of its rules."""
    length = draw(st.integers(1, 12))
    mine = draw(st.integers(0, length - 1))
    theirs = draw(st.integers(0, length - 1))
    rule = draw(st.booleans())
    status = CrawfordStatus.NONE
    if rule and min(length - mine, length - theirs) == 1 and length > 1:
        status = draw(st.sampled_from([CrawfordStatus.CRAWFORD, POST]))
    max_cube = draw(st.sampled_from([1, 2, 4, 8, 64]))
    cube = draw(st.sampled_from([value for value in (1, 2, 4, 8) if value <= max_cube]))
    return CubeSituation(
        cube=cube,
        centred=draw(st.booleans()),
        max_cube=max_cube,
        length=length,
        my_score=mine,
        their_score=theirs,
        crawford=status,
        crawford_rule=rule,
    )


SHARES: Final = st.floats(0.0, 0.5)


@given(
    situations(),
    st.floats(0.0, 1.0),
    st.floats(0.0, 1.0),
    SHARES,
    SHARES,
    st.floats(0.0, 1.0),
)
def test_a_side_that_takes_at_some_chance_takes_at_every_higher_one(  # noqa: PLR0913, PLR0917
    here: CubeSituation,
    low: float,
    high: float,
    won: float,
    lost: float,
    cube_life: float,
) -> None:
    low, high = min(low, high), max(low, high)
    assume(high - low > 1e-6)
    strategy = MatchStrategy(cube_life=cube_life)

    if strategy.should_take(here, chances(low, won=won, lost=lost)):
        assert strategy.should_take(here, chances(high, won=won, lost=lost))


@given(situations(), st.floats(0.0, 1.0), SHARES, SHARES, st.floats(0.0, 1.0))
def test_a_double_the_rules_forbid_is_never_offered(
    here: CubeSituation, probability: float, won: float, lost: float, cube_life: float
) -> None:
    forbidden = (
        here.crawford is CrawfordStatus.CRAWFORD
        or 2 * here.cube > here.max_cube
        or here.my_away <= here.cube
    )
    strategy = MatchStrategy(cube_life=cube_life)

    offered = strategy.should_double(here, chances(probability, won=won, lost=lost))

    assert not (forbidden and offered)


@given(situations(), st.floats(0.0, 1.0), SHARES, SHARES)
def test_a_cube_that_gives_the_doubler_the_match_is_always_taken(
    here: CubeSituation, probability: float, won: float, lost: float
) -> None:
    assume(here.their_away <= here.cube)

    assert DEFAULT.should_take(here, chances(probability, won=won, lost=lost))
