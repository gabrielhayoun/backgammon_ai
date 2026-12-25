"""The arena's games: one money game between two seats, and series of them."""

import random

import pytest
from ai_test_arena import EagerPolicy, RecordingSeat, SpyObserver, scripted_roll
from ai_test_matches import DECIDER, new_match
from ai_test_policies import ScriptedPolicy

from backgammon_ai.arena.errors import EndlessGameError
from backgammon_ai.arena.games import (
    ARENA_SETTINGS,
    GameRecord,
    Series,
    bot_source,
    dice_roller,
    dice_source,
    play_game,
    play_series,
)
from backgammon_ai.arena.seats import PolicySeat
from backgammon_ai.decisions import Action, DecisionKind, forced_decision
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.policies import RandomPolicy
from backgammon_engine import (
    CubeOffered,
    Dice,
    DiceRolled,
    Event,
    MatchSettings,
    OpeningRolled,
    Phase,
    Side,
    WinLevel,
)


def random_seat(seed: int) -> PolicySeat:
    """Return a seat for a random bot whose source is seeded with ``seed``."""
    return PolicySeat(RandomPolicy(random.Random(seed)))  # noqa: S311 - reproducible


def seeded_dice(seed: int) -> random.Random:
    """Return a dice source seeded with ``seed``."""
    return random.Random(seed)  # noqa: S311 - reproducible dice, not a secret


def test_a_game_between_two_bots_ends_with_its_win_and_its_points() -> None:
    won = play_game(random_seat(1), random_seat(2), roll=dice_roller(seeded_dice(3)))

    assert won.points == won.level.multiplier


def test_the_same_seats_and_dice_play_the_same_game() -> None:
    games = []
    for _ in range(2):
        spy = SpyObserver()
        play_game(
            random_seat(1),
            random_seat(2),
            roll=dice_roller(seeded_dice(3)),
            observer=spy,
        )
        games.append(spy.events)

    assert games[0] == games[1]


def test_a_tied_opening_roll_is_rolled_again() -> None:
    spy = SpyObserver()
    roll = scripted_roll([Dice(4, 4), Dice(6, 1)], then=dice_roller(seeded_dice(0)))

    play_game(random_seat(1), random_seat(2), roll=roll, observer=spy)

    openings = [event for event in spy.events if isinstance(event, OpeningRolled)]
    assert openings == [
        OpeningRolled(dice=Dice(4, 4), opener=None),
        OpeningRolled(dice=Dice(6, 1), opener=Side.WHITE),
    ]


def test_only_real_choices_reach_the_seats() -> None:
    white, black = RecordingSeat(random_seat(1)), RecordingSeat(random_seat(2))

    play_game(white, black, roll=dice_roller(seeded_dice(4)))

    asked = white.requests + black.requests
    assert asked
    assert all(forced_decision(request) is None for request in asked)
    assert {request.kind for request in asked} == {DecisionKind.PLAY}
    assert {request.side for request in white.requests} == {Side.WHITE}
    assert {request.side for request in black.requests} == {Side.BLACK}


def test_nobody_can_turn_the_cube() -> None:
    doubler = PolicySeat(ScriptedPolicy(cube=Action.DOUBLE))
    spy = SpyObserver()

    play_game(doubler, doubler, roll=dice_roller(seeded_dice(5)), observer=spy)

    assert not any(isinstance(event, CubeOffered) for event in spy.events)


def test_the_arena_plays_single_money_games_where_gammons_count() -> None:
    assert ARENA_SETTINGS.length is None
    assert not ARENA_SETTINGS.jacoby
    assert ARENA_SETTINGS.max_cube == 1


def test_the_observer_sees_every_event_and_the_state_it_leads_to() -> None:
    spy = SpyObserver()

    won = play_game(
        random_seat(1), random_seat(2), roll=dice_roller(seeded_dice(6)), observer=spy
    )

    assert spy.events[-1] == won
    assert spy.states[-1].phase is Phase.GAME_OVER
    assert DECIDER.fold(spy.events, new_match(ARENA_SETTINGS)) == spy.states[-1]
    assert spy.started == []


def test_a_game_that_does_not_end_within_its_bound_is_stopped() -> None:
    with pytest.raises(EndlessGameError, match="within 3 steps"):
        play_game(
            random_seat(1),
            random_seat(2),
            roll=dice_roller(seeded_dice(7)),
            most_steps=3,
        )


def test_wins_at_every_level_score_their_multiplier() -> None:
    levels = {}
    for seed in range(40):
        won = play_game(
            random_seat(1), random_seat(2), roll=dice_roller(seeded_dice(seed))
        )
        levels[won.level] = won.points

    assert levels == {level: level.multiplier for level in levels}
    assert len(levels) == len(WinLevel)


def series_records(
    series: Series, observer: SpyObserver | None = None
) -> list[GameRecord]:
    """Play ``series`` between two random bots, the same two for every call."""
    return list(play_series(random_seat(1), random_seat(2), series, observer=observer))


def rolls_of(events: list[Event]) -> list[tuple[Side | None, Dice]]:
    """Return a game's rolls in order: the openings (no side), then each side's."""
    rolls: list[tuple[Side | None, Dice]] = []
    for event in events:
        if isinstance(event, OpeningRolled):
            rolls.append((None, event.dice))
        elif isinstance(event, DiceRolled):
            rolls.append((event.side, event.dice))
    return rolls


def test_the_seats_swap_colours_from_one_game_to_the_next() -> None:
    first, second = RecordingSeat(random_seat(1)), RecordingSeat(random_seat(2))
    spy = SpyObserver()

    records = list(play_series(first, second, Series(games=2, seed=1), observer=spy))

    assert [record.first for record in records] == [Side.WHITE, Side.BLACK]
    assert spy.started == [(0, Side.WHITE), (1, Side.BLACK)]
    sides = [request.side for request in first.requests]
    assert sides == sorted(sides, key=lambda side: side is Side.BLACK)
    assert set(sides) == {Side.WHITE, Side.BLACK}
    others = [request.side for request in second.requests]
    assert others == sorted(others, key=lambda side: side is Side.WHITE)


def test_the_same_seed_gives_the_same_games() -> None:
    series = Series(games=6, seed=17)

    assert series_records(series) == series_records(series)


def test_another_seed_gives_other_games() -> None:
    assert series_records(Series(games=6, seed=1)) != series_records(
        Series(games=6, seed=2)
    )


def test_a_game_does_not_depend_on_how_many_games_follow_it() -> None:
    shorter = series_records(Series(games=4, seed=5))
    longer = series_records(Series(games=6, seed=5))

    assert longer[:4] == shorter


def test_independent_games_draw_their_own_dice() -> None:
    spy = SpyObserver()

    series_records(Series(games=2, seed=3), spy)

    assert rolls_of(spy.games[0])[:4] != rolls_of(spy.games[1])[:4]


def test_a_duplicate_pair_draws_the_same_dice_with_the_sides_swapped() -> None:
    spy = SpyObserver()

    records = series_records(Series(games=4, seed=3, duplicate=True), spy)

    assert [record.first for record in records] == [Side.WHITE, Side.BLACK] * 2
    for game in (0, 2):
        one, other = rolls_of(spy.games[game]), rolls_of(spy.games[game + 1])
        common = min(len(one), len(other))
        assert one[:common] == other[:common]
    assert rolls_of(spy.games[0])[:4] != rolls_of(spy.games[2])[:4]


def test_a_record_reads_the_game_from_the_first_seats_side() -> None:
    won = GameRecord(
        index=0, first=Side.BLACK, winner=Side.BLACK, level=WinLevel.GAMMON, points=2
    )
    lost = GameRecord(
        index=1, first=Side.WHITE, winner=Side.BLACK, level=WinLevel.SINGLE, points=1
    )

    assert (won.first_won, won.first_points) == (True, 2)
    assert (lost.first_won, lost.first_points) == (False, -1)


@pytest.mark.parametrize(
    ("series", "units"),
    [
        (Series(games=1, seed=0), 1),
        (Series(games=10, seed=0), 10),
        (Series(games=10, seed=0, duplicate=True), 5),
    ],
)
def test_a_series_counts_its_independent_units(series: Series, units: int) -> None:
    assert series.units == units


def test_a_series_plays_at_least_one_game() -> None:
    with pytest.raises(InvalidConfigurationError, match="at least one game"):
        Series(games=0, seed=1)


def test_duplicate_dice_need_whole_pairs() -> None:
    with pytest.raises(InvalidConfigurationError, match="pairs"):
        Series(games=3, seed=1, duplicate=True)


def test_each_source_is_reproducible_and_distinct() -> None:
    assert dice_source(1, 0).random() == dice_source(1, 0).random()
    assert bot_source(1, 1).random() == bot_source(1, 1).random()
    draws = {
        dice_source(1, 0).random(),
        dice_source(1, 1).random(),
        dice_source(2, 0).random(),
        bot_source(1, 1).random(),
        bot_source(1, 2).random(),
    }
    assert len(draws) == 5


def test_a_series_refuses_the_settings_of_a_match() -> None:
    match = MatchSettings(length=5, crawford=True, jacoby=False)

    with pytest.raises(InvalidConfigurationError, match="MatchSeries"):
        Series(games=2, seed=1, settings=match)


def test_a_series_with_the_cube_plays_money_games_that_the_cube_scores() -> None:
    cube = MatchSettings(length=None, crawford=False, jacoby=False, max_cube=8)
    eager = PolicySeat(EagerPolicy(random.Random(1), double=1.0))  # noqa: S311
    other = PolicySeat(EagerPolicy(random.Random(2), double=1.0))  # noqa: S311

    records = list(play_series(eager, other, Series(games=6, seed=2, settings=cube)))

    assert {record.points % record.level.multiplier for record in records} == {0}
    assert max(record.points for record in records) > 3


def test_play_game_takes_the_rules_of_a_money_game() -> None:
    cube = MatchSettings(length=None, crawford=False, jacoby=True, max_cube=4)
    spy = SpyObserver()

    play_game(
        PolicySeat(EagerPolicy(random.Random(1), double=1.0)),  # noqa: S311
        PolicySeat(EagerPolicy(random.Random(2), double=1.0)),  # noqa: S311
        roll=dice_roller(seeded_dice(3)),
        observer=spy,
        settings=cube,
    )

    assert any(isinstance(event, CubeOffered) for event in spy.events)
