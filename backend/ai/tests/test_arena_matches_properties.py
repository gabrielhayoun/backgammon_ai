"""Properties of matches: scores, the Crawford game and the cube, on generated matches.

Hypothesis draws the length, the cube's maximum, the seed and how eager the bots are
to double and take. Matches between random bots are quick, so the properties run a
twentieth of the active profile's examples.
"""

from typing import Final

from ai_test_arena import EagerPolicy
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from backgammon_ai.arena.matches import (
    MatchRecord,
    MatchSeries,
    play_matches,
    unit_bot_source,
)
from backgammon_ai.arena.seats import PolicySeat, Seat
from backgammon_engine import MatchSettings

PROFILE_EXAMPLES: Final = settings().max_examples
"""Examples per property in the active profile (see ``backend/conftest.py``)."""

MATCHES: Final = settings(
    max_examples=max(10, PROFILE_EXAMPLES // 20),
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
"""A twentieth of the profile's examples: whole matches to at most 5 points."""


def play(
    length: int, max_cube: int, seed: int, double: float, take: float
) -> tuple[MatchSettings, list[MatchRecord]]:
    """Play two matches (a duplicate pair) between bots that turn the cube by chance."""
    rules = MatchSettings(length=length, crawford=True, jacoby=False, max_cube=max_cube)
    series = MatchSeries(matches=2, seed=seed, duplicate=True, settings=rules)

    def make(unit: int) -> tuple[Seat, Seat]:
        """Seat two random bots, each seeded by its unit and position."""
        first, second = (
            PolicySeat(
                EagerPolicy(
                    unit_bot_source(seed, unit, position), double=double, take=take
                )
            )
            for position in (1, 2)
        )
        return first, second

    return rules, list(play_matches(make, series))


@given(
    length=st.integers(min_value=1, max_value=5),
    max_cube=st.sampled_from([1, 2, 8, 64]),
    seed=st.integers(min_value=0, max_value=10_000),
    double=st.sampled_from([0.0, 0.3, 1.0]),
    take=st.sampled_from([0.0, 0.7, 1.0]),
)
@MATCHES
def test_every_match_scores_what_its_games_scored(
    length: int, max_cube: int, seed: int, double: float, take: float
) -> None:
    _, records = play(length, max_cube, seed, double, take)

    for record in records:
        assert record.first_score == sum(
            game.points for game in record.games if game.first_won
        )
        assert record.second_score == sum(
            game.points for game in record.games if not game.first_won
        )
        assert record.first_won is (record.games[-1].winner is record.first)
        assert record.winner is record.games[-1].winner


@given(
    length=st.integers(min_value=1, max_value=5),
    max_cube=st.sampled_from([1, 2, 8, 64]),
    seed=st.integers(min_value=0, max_value=10_000),
    double=st.sampled_from([0.0, 0.3, 1.0]),
    take=st.sampled_from([0.0, 0.7, 1.0]),
)
@MATCHES
def test_the_winner_reaches_the_length_with_its_last_game_and_the_loser_does_not(
    length: int, max_cube: int, seed: int, double: float, take: float
) -> None:
    _, records = play(length, max_cube, seed, double, take)

    for record in records:
        won, lost = (
            (record.first_score, record.second_score)
            if record.first_won
            else (record.second_score, record.first_score)
        )
        last = record.games[-1]
        assert won >= length > lost
        assert won - last.points < length


@given(
    length=st.integers(min_value=1, max_value=5),
    max_cube=st.sampled_from([1, 2, 8, 64]),
    seed=st.integers(min_value=0, max_value=10_000),
    double=st.sampled_from([0.0, 0.3, 1.0]),
    take=st.sampled_from([0.0, 0.7, 1.0]),
)
@MATCHES
def test_games_score_a_level_at_a_cube_the_rules_allow(
    length: int, max_cube: int, seed: int, double: float, take: float
) -> None:
    _, records = play(length, max_cube, seed, double, take)

    for record in records:
        for game in record.games:
            cube, remainder = divmod(game.points, game.level.multiplier)
            assert remainder == 0
            assert 1 <= cube <= max_cube
            assert cube & (cube - 1) == 0, "the cube is a power of two"
        assert [game.index for game in record.games] == list(range(len(record.games)))


@given(
    length=st.integers(min_value=2, max_value=5),
    seed=st.integers(min_value=0, max_value=10_000),
)
@MATCHES
def test_the_crawford_game_is_played_without_the_cube(length: int, seed: int) -> None:
    _, records = play(length, 64, seed, 1.0, 1.0)

    for record in records:
        scores = {record.first: 0, record.first.opponent: 0}
        crawford = None
        for game in record.games:
            if crawford is None and max(scores.values()) == length - 1:
                crawford = game
            scores[game.winner] += game.points
        if crawford is not None:
            assert crawford.points == crawford.level.multiplier
