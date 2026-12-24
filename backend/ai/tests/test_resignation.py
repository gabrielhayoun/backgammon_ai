"""How policy bots answer resignation offers (ADR-012)."""

from dataclasses import replace

import pytest
from ai_test_matches import (
    BLACK,
    FIVE_POINTS,
    JACOBY,
    MONEY,
    WHITE,
    board,
    game_on,
    hand_built,
    turn_start,
)

from backgammon_ai.decisions import Action, Decision, pending_decision
from backgammon_ai.errors import InvalidRequestError
from backgammon_ai.resignation import answer_resignation, best_reachable_level
from backgammon_engine import (
    Board,
    CrawfordStatus,
    Cube,
    Dice,
    MatchSettings,
    MatchState,
    Phase,
    Score,
    WinLevel,
    flip,
    win_level,
)

# Boards seen from White, the side that would win; Black has offered to resign.
BORNE_OFF = board({0: 10, 2: 5}, {0: 1, 5: 14})
"""Black has borne off a checker: White can only win a single game."""

ON_THE_BAR = board({0: 5, 1: 10}, {25: 1, 6: 14})
"""A Black checker is on the bar: a backgammon is still possible."""

IN_CONTACT = board({0: 14, 20: 1}, {13: 15})
"""White's last checker still has Black's checkers ahead of it: a hit could follow."""

WINNER_ON_THE_BAR = board({0: 14, 25: 1}, {6: 15})
"""White has a checker on the bar, which enters among Black's checkers."""

RACE = board({0: 10, 1: 5}, {6: 15})
"""The sides have passed each other, and Black has borne nothing off: a gammon."""


@pytest.mark.parametrize(
    ("position", "level"),
    [
        pytest.param(BORNE_OFF, WinLevel.SINGLE, id="a-checker-borne-off"),
        pytest.param(ON_THE_BAR, WinLevel.BACKGAMMON, id="a-checker-on-the-bar"),
        pytest.param(IN_CONTACT, WinLevel.BACKGAMMON, id="in-contact"),
        pytest.param(WINNER_ON_THE_BAR, WinLevel.BACKGAMMON, id="winner-on-the-bar"),
        pytest.param(RACE, WinLevel.GAMMON, id="race"),
    ],
)
def test_the_board_bounds_what_the_winner_can_still_win(
    position: Board, level: WinLevel
) -> None:
    assert best_reachable_level(position, WHITE) is level
    assert best_reachable_level(flip(position), BLACK) is level


@pytest.mark.parametrize("point", range(19, 25))
def test_a_checker_in_the_winners_home_board_keeps_a_backgammon_possible(
    point: int,
) -> None:
    position = board({0: 15}, {point: 1, 6: 14})

    assert best_reachable_level(position, WHITE) is WinLevel.BACKGAMMON


@pytest.mark.parametrize(
    "black",
    [
        pytest.param({0: 1, 6: 14}, id="single"),
        pytest.param({6: 15}, id="gammon"),
        pytest.param({19: 1, 6: 14}, id="backgammon-home-board"),
        pytest.param({25: 1, 6: 14}, id="backgammon-bar"),
    ],
)
def test_once_the_game_is_won_the_best_level_is_the_level_won(
    black: dict[int, int],
) -> None:
    finished = board({0: 15}, black)

    assert best_reachable_level(finished, WHITE) is win_level(finished, WHITE)


def offer(
    position: Board,
    level: WinLevel,
    *,
    cube: Cube | None = None,
    settings: MatchSettings = FIVE_POINTS,
    dice: Dice | None = None,
) -> MatchState:
    """Return Black's offer to resign at ``level`` on ``position``; White answers."""
    game = game_on(position, turn=BLACK, cube=cube, dice=dice)
    return hand_built(Phase.RESIGN_OFFERED, game, settings=settings, resignation=level)


def answer(state: MatchState) -> Action:
    """Return White's answer to the resignation ``state`` holds."""
    request = pending_decision(state)
    assert request is not None
    assert request.side is WHITE
    decision = answer_resignation(request)
    assert decision.play_id is None
    return decision.action


ACCEPT = Action.ACCEPT
REJECT = Action.REJECT


@pytest.mark.parametrize(
    ("position", "level", "expected"),
    [
        (BORNE_OFF, WinLevel.SINGLE, ACCEPT),
        (BORNE_OFF, WinLevel.GAMMON, ACCEPT),
        (BORNE_OFF, WinLevel.BACKGAMMON, ACCEPT),
        (RACE, WinLevel.SINGLE, REJECT),
        (RACE, WinLevel.GAMMON, ACCEPT),
        (RACE, WinLevel.BACKGAMMON, ACCEPT),
        (IN_CONTACT, WinLevel.SINGLE, REJECT),
        (IN_CONTACT, WinLevel.GAMMON, REJECT),
        (IN_CONTACT, WinLevel.BACKGAMMON, ACCEPT),
    ],
)
def test_an_offer_is_accepted_when_it_is_worth_the_most_the_board_allows(
    position: Board, level: WinLevel, expected: Action
) -> None:
    assert answer(offer(position, level)) is expected


@pytest.mark.parametrize(
    "cube", [Cube(value=2, owner=WHITE), Cube(value=2, owner=BLACK)]
)
def test_the_cube_multiplies_both_sides_of_the_comparison(cube: Cube) -> None:
    assert answer(offer(RACE, WinLevel.SINGLE, cube=cube)) is REJECT
    assert answer(offer(RACE, WinLevel.GAMMON, cube=cube)) is ACCEPT


def test_points_beyond_those_the_match_needs_do_not_count() -> None:
    cube = Cube(value=4, owner=WHITE)

    # A single game at 4 is not the 5 points White needs; a gammon at 8 is enough.
    assert answer(offer(RACE, WinLevel.SINGLE, cube=cube)) is REJECT
    assert answer(offer(RACE, WinLevel.GAMMON, cube=cube)) is ACCEPT
    assert answer(offer(IN_CONTACT, WinLevel.GAMMON, cube=cube)) is ACCEPT


def test_an_offer_that_wins_the_match_is_accepted() -> None:
    crawford = replace(
        offer(IN_CONTACT, WinLevel.SINGLE),
        score=Score(white=4),
        crawford=CrawfordStatus.CRAWFORD,
    )

    assert answer(crawford) is ACCEPT


def test_in_a_money_game_every_point_counts() -> None:
    assert answer(offer(IN_CONTACT, WinLevel.GAMMON, settings=MONEY)) is REJECT
    assert answer(offer(IN_CONTACT, WinLevel.BACKGAMMON, settings=MONEY)) is ACCEPT


def test_under_the_jacoby_rule_a_centred_cube_makes_every_level_a_single_game() -> None:
    assert answer(offer(IN_CONTACT, WinLevel.SINGLE, settings=JACOBY)) is ACCEPT


def test_under_the_jacoby_rule_a_turned_cube_counts_gammons_again() -> None:
    cube = Cube(value=2, owner=WHITE)

    assert (
        answer(offer(IN_CONTACT, WinLevel.SINGLE, settings=JACOBY, cube=cube)) is REJECT
    )


def test_an_offer_made_after_rolling_is_judged_the_same_way() -> None:
    rolled = Dice(3, 2)

    assert answer(offer(RACE, WinLevel.SINGLE, dice=rolled)) is REJECT
    assert answer(offer(RACE, WinLevel.GAMMON, dice=rolled)) is ACCEPT


def test_the_rule_answers_only_a_resignation_offer() -> None:
    request = pending_decision(turn_start())
    assert request is not None

    with pytest.raises(InvalidRequestError, match="no resignation is offered"):
        answer_resignation(request)


def test_the_answer_is_a_plain_decision() -> None:
    request = pending_decision(offer(BORNE_OFF, WinLevel.SINGLE))
    assert request is not None

    assert answer_resignation(request) == Decision(action=Action.ACCEPT)
