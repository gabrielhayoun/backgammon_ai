"""The arena's session loop: a money game, or a whole match, between two seats."""

import random
from collections.abc import Callable

import pytest
from ai_test_arena import EagerPolicy, RecordingSeat, SpyObserver, scripted_roll
from ai_test_matches import DECIDER, new_match

from backgammon_ai.arena.errors import EndlessGameError
from backgammon_ai.arena.games import ARENA_SETTINGS, dice_roller, play_session
from backgammon_ai.arena.seats import PolicySeat
from backgammon_ai.decisions import DecisionKind, forced_decision
from backgammon_engine import (
    CrawfordStatus,
    CubeDropped,
    CubeOffered,
    CubeTaken,
    Dice,
    Event,
    GameStarted,
    GameWon,
    MatchSettings,
    MatchWon,
    OpeningRolled,
    Phase,
    Side,
    WinLevel,
)

THREE_POINTS = MatchSettings(length=3, crawford=True, jacoby=False, max_cube=1)
"""A 3-point match without the cube."""

THREE_WITH_CUBE = MatchSettings(length=3, crawford=True, jacoby=False, max_cube=8)
"""A 3-point match whose cube goes up to 8."""

MONEY_WITH_CUBE = MatchSettings(length=None, crawford=False, jacoby=False, max_cube=8)
"""A money session whose cube goes up to 8."""


def dice_of(seed: int) -> Callable[[int], Callable[[], Dice]]:
    """Return ``rolls`` for a session: each game's dice from its own seeded source."""

    def rolls(game: int) -> Callable[[], Dice]:
        """Return the dice of game ``game``."""
        return dice_roller(random.Random(f"{seed}/{game}"))  # noqa: S311

    return rolls


def eager(seed: int, *, double: float = 0.5, take: float = 0.75) -> PolicySeat:
    """Return a seat for a bot that turns the cube by chance, seeded with ``seed``."""
    source = random.Random(seed)  # noqa: S311 - reproducible play
    return PolicySeat(EagerPolicy(source, double=double, take=take))


def segments(events: list[Event]) -> list[list[Event]]:
    """Split a match's events where each game starts."""
    pieces: list[list[Event]] = []
    for event in events:
        if isinstance(event, GameStarted):
            pieces.append([])
        if pieces:
            pieces[-1].append(event)
    return pieces


def test_a_money_session_plays_one_game() -> None:
    won = play_session(eager(1), eager(2), settings=ARENA_SETTINGS, rolls=dice_of(3))

    assert len(won) == 1
    assert won[0].points == won[0].level.multiplier


def test_a_match_is_played_until_a_side_reaches_its_length() -> None:
    won = play_session(eager(1), eager(2), settings=THREE_POINTS, rolls=dice_of(3))

    scores = {Side.WHITE: 0, Side.BLACK: 0}
    for game in won[:-1]:
        scores[game.winner] += game.points
        assert max(scores.values()) < 3
    scores[won[-1].winner] += won[-1].points
    assert scores[won[-1].winner] >= 3
    assert scores[won[-1].winner.opponent] < 3


def test_the_same_seats_and_dice_play_the_same_match() -> None:
    plays = [
        play_session(eager(1), eager(2), settings=THREE_WITH_CUBE, rolls=dice_of(4))
        for _ in range(2)
    ]

    assert plays[0] == plays[1]


def test_a_dropped_double_scores_the_cube_before_the_double() -> None:
    spy = SpyObserver()

    play_session(
        eager(1, double=1.0, take=0.0),
        eager(2, double=1.0, take=0.0),
        settings=THREE_WITH_CUBE,
        rolls=dice_of(5),
        observer=spy,
    )

    first = segments(spy.events)[0]
    dropped = next(i for i, e in enumerate(first) if isinstance(e, CubeDropped))
    won = first[dropped + 1]
    assert isinstance(won, GameWon)
    assert (won.level, won.points) == (WinLevel.SINGLE, 1)


def test_a_taken_double_doubles_the_stakes_of_the_game() -> None:
    spy = SpyObserver()

    won = play_session(
        eager(1, double=1.0, take=1.0),
        eager(2, double=1.0, take=1.0),
        settings=MONEY_WITH_CUBE,
        rolls=dice_of(6),
        observer=spy,
    )

    assert any(isinstance(event, CubeTaken) for event in spy.events)
    game = spy.states[-1].game
    assert game is not None
    assert game.cube.value > 1
    assert won[0].points == game.cube.value * won[0].level.multiplier


def test_the_cube_never_passes_the_maximum_and_reaches_it() -> None:
    spy = SpyObserver()

    play_session(
        eager(1, double=1.0, take=1.0),
        eager(2, double=1.0, take=1.0),
        settings=MONEY_WITH_CUBE,
        rolls=dice_of(7),
        observer=spy,
    )

    values = [state.game.cube.value for state in spy.states if state.game is not None]
    assert max(values) == MONEY_WITH_CUBE.max_cube


def crawford_match() -> list[tuple[CrawfordStatus, bool]]:
    """Play a 3-point match that has a Crawford game and a post-Crawford game.

    :return: Each game's Crawford status, and whether a double was offered in it.
    """
    spy = SpyObserver()
    play_session(
        eager(5, double=0.5, take=0.5),
        eager(105, double=0.5, take=0.5),
        settings=THREE_WITH_CUBE,
        rolls=dice_of(5),
        observer=spy,
    )
    games = segments(spy.events)
    return [
        (game[0].crawford, any(isinstance(event, CubeOffered) for event in game))
        for game in games
        if isinstance(game[0], GameStarted)
    ]


def test_the_crawford_game_has_no_cube_and_the_cube_comes_back_after_it() -> None:
    games = crawford_match()

    assert [status for status, _ in games] == [
        CrawfordStatus.NONE,
        CrawfordStatus.CRAWFORD,
        CrawfordStatus.POST_CRAWFORD,
    ]
    assert [offered for _, offered in games] == [True, False, True]


def test_forced_decisions_never_reach_a_seat() -> None:
    white = RecordingSeat(eager(1, double=1.0))
    black = RecordingSeat(eager(2, double=1.0))

    play_session(white, black, settings=THREE_WITH_CUBE, rolls=dice_of(8))

    asked = white.requests + black.requests
    assert all(forced_decision(request) is None for request in asked)
    assert {request.kind for request in asked} == {
        DecisionKind.ROLL,
        DecisionKind.PLAY,
        DecisionKind.RESPOND_DOUBLE,
    }


def test_the_cube_is_never_offered_without_it() -> None:
    spy = SpyObserver()

    play_session(
        eager(1, double=1.0),
        eager(2, double=1.0),
        settings=THREE_POINTS,
        rolls=dice_of(9),
        observer=spy,
    )

    assert not any(isinstance(event, CubeOffered) for event in spy.events)


def test_a_tied_opening_of_a_later_game_is_rolled_again_from_that_games_dice() -> None:
    spy = SpyObserver()

    def rolls(game: int) -> Callable[[], Dice]:
        """Tie the opening of game 1 (the second game) once."""
        tie = [Dice(4, 4), Dice(6, 1)] if game == 1 else []
        return scripted_roll(tie, then=dice_of(10)(game))

    play_session(eager(1), eager(2), settings=THREE_POINTS, rolls=rolls, observer=spy)

    openings = [event for event in spy.events if isinstance(event, OpeningRolled)]
    scripted = [
        OpeningRolled(dice=Dice(4, 4), opener=None),
        OpeningRolled(dice=Dice(6, 1), opener=Side.WHITE),
    ]
    assert any(openings[i : i + 2] == scripted for i in range(len(openings)))


def test_the_observer_sees_every_event_and_the_match_ends_with_its_winner() -> None:
    spy = SpyObserver()

    won = play_session(
        eager(1), eager(2), settings=THREE_POINTS, rolls=dice_of(12), observer=spy
    )

    assert spy.events[-1] == MatchWon(winner=won[-1].winner)
    final = DECIDER.fold(spy.events, new_match(THREE_POINTS))
    assert final.phase is Phase.MATCH_OVER
    assert final.winner is won[-1].winner


def test_the_bound_stops_a_game_that_does_not_end() -> None:
    with pytest.raises(EndlessGameError, match="within 3 steps"):
        play_session(
            eager(1),
            eager(2),
            settings=THREE_POINTS,
            rolls=dice_of(13),
            most_steps=3,
        )


def test_the_bound_counts_the_steps_of_each_game_not_of_the_match() -> None:
    spy = SpyObserver()
    won = play_session(
        eager(1), eager(2), settings=THREE_POINTS, rolls=dice_of(14), observer=spy
    )
    assert len(won) >= 2

    again = play_session(
        eager(1),
        eager(2),
        settings=THREE_POINTS,
        rolls=dice_of(14),
        most_steps=len(spy.states) - 1,
    )

    assert again == won
