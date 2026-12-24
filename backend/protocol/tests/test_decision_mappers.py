"""Decisions from engine states (spec BG-19, U016, L001, M008, Q008).

The actions a side may take come from the engine's decider, so the cube's rules
(Crawford, ownership, the maximum) are never restated: these tests reach each case
with real commands and check the actions the decision lists.
"""

from dataclasses import replace
from datetime import UTC, datetime
from typing import Final

import pytest
from match_builders import (
    BLACK,
    FIVE_POINTS,
    WHITE,
    black_to_roll,
    create,
    opened,
    run,
)

from backgammon_engine import (
    TRANSITIONS,
    CrawfordStatus,
    CreateMatch,
    Dice,
    Forfeit,
    MatchState,
    OfferDouble,
    OfferResignation,
    RejectResignation,
    Score,
    Side,
    TakeDouble,
    WinLevel,
    play_graph,
    starting_board,
)
from backgammon_protocol.bot import BotDecision
from backgammon_protocol.errors import NoDecisionError
from backgammon_protocol.mappers import (
    ACTIONS,
    bot_decision,
    decision_message,
    match_view,
    play_graph_view,
)
from backgammon_protocol.messages import DecisionRequiredMessage

DEADLINE: Final = datetime(2026, 12, 24, 12, 0, 30, tzinfo=UTC)
WHITES_OPENING_3_1: Final = play_graph_view(
    play_graph(starting_board(), WHITE, Dice(3, 1))
)


def test_the_side_on_turn_may_roll_double_or_resign() -> None:
    assert decision_message(
        black_to_roll(), BLACK, turn_id=4
    ) == DecisionRequiredMessage(
        type="decision_required",
        turn_id=4,
        side="black",
        kind="turn",
        actions=("roll", "offer_double", "offer_resign"),
        graph=None,
        deadline=None,
    )


def test_after_rolling_the_side_chooses_a_play_in_the_rolls_graph() -> None:
    decision = decision_message(opened(), WHITE, turn_id=3, deadline=DEADLINE)

    assert decision == DecisionRequiredMessage(
        type="decision_required",
        turn_id=3,
        side="white",
        kind="play",
        actions=("submit_play", "offer_resign"),
        graph=WHITES_OPENING_3_1,
        deadline=DEADLINE,
    )


@pytest.mark.parametrize(
    ("state", "side", "kind", "actions"),
    [
        (
            run(black_to_roll(), OfferDouble(side=BLACK)),
            WHITE,
            "double",
            ("respond_double",),
        ),
        (
            run(black_to_roll(), OfferResignation(side=BLACK, level=WinLevel.SINGLE)),
            WHITE,
            "resignation",
            ("respond_resign",),
        ),
        (create(), WHITE, "next_game", ("ready",)),
        (create(), BLACK, "next_game", ("ready",)),
    ],
    ids=["take-or-drop", "accept-or-reject", "next-game-white", "next-game-black"],
)
def test_an_answer_or_the_next_game_is_the_only_action(
    state: MatchState, side: Side, kind: str, actions: tuple[str, ...]
) -> None:
    decision = decision_message(state, side, turn_id=9)

    assert (decision.kind, decision.actions, decision.graph) == (kind, actions, None)


@pytest.mark.parametrize(
    "state",
    [
        replace(
            black_to_roll(), crawford=CrawfordStatus.CRAWFORD, score=Score(white=4)
        ),
        run(black_to_roll(), OfferDouble(side=BLACK), TakeDouble(side=WHITE)),
        replace(black_to_roll(), settings=replace(FIVE_POINTS, max_cube=1)),
    ],
    ids=["the-crawford-game", "the-opponent-owns-the-cube", "the-cube-at-its-maximum"],
)
def test_when_the_cube_cannot_be_turned_the_turn_offers_no_double(
    state: MatchState,
) -> None:
    assert decision_message(state, BLACK, turn_id=7).actions == ("roll", "offer_resign")


def test_a_rejected_resignation_gives_the_play_back_with_the_same_graph() -> None:
    offered = run(opened(), OfferResignation(side=WHITE, level=WinLevel.GAMMON))
    rejected = run(offered, RejectResignation(side=BLACK))

    decision = decision_message(rejected, WHITE, turn_id=5)

    assert (decision.kind, decision.graph) == ("play", WHITES_OPENING_3_1)


@pytest.mark.parametrize(
    ("state", "side"),
    [
        (black_to_roll(), WHITE),
        (opened(), BLACK),
        (run(black_to_roll(), OfferDouble(side=BLACK)), BLACK),
    ],
    ids=["not-its-turn", "not-its-roll", "its-own-double"],
)
def test_a_side_with_nothing_to_decide_has_no_decision(
    state: MatchState, side: Side
) -> None:
    with pytest.raises(NoDecisionError, match="nothing to decide"):
        decision_message(state, side, turn_id=1)


@pytest.mark.parametrize("side", [WHITE, BLACK])
def test_a_finished_match_has_no_decision(side: Side) -> None:
    with pytest.raises(NoDecisionError, match="over"):
        decision_message(run(create(), Forfeit(side=WHITE)), side, turn_id=1)


def test_every_command_a_seat_sends_has_a_command_type() -> None:
    sent_by_seats = {row.command for row in TRANSITIONS} - {CreateMatch, Forfeit}

    assert set(ACTIONS) == sent_by_seats


# --------------------------------------------------------------------- the Bot API's


def test_a_bot_s_play_decision_lists_the_plays_of_the_roll_s_graph_by_id() -> None:
    decision = bot_decision("m-1", opened(), WHITE, turn_id=3, deadline=DEADLINE)

    assert decision == BotDecision(
        type="decision",
        match_id="m-1",
        turn_id=3,
        side="white",
        kind="play",
        actions=("submit_play", "offer_resign"),
        state=match_view(opened()),
        plays=WHITES_OPENING_3_1.plays,
        deadline=DEADLINE,
    )
    assert [play.id for play in WHITES_OPENING_3_1.plays] == list(
        range(len(WHITES_OPENING_3_1.plays))
    )


def test_a_bot_s_turn_has_the_browser_s_actions_and_no_plays() -> None:
    decision = bot_decision("m-1", black_to_roll(), BLACK, turn_id=4)
    browser = decision_message(black_to_roll(), BLACK, turn_id=4)

    assert (decision.kind, decision.actions, decision.plays) == (
        browser.kind,
        browser.actions,
        None,
    )
    assert decision.state == match_view(black_to_roll())


@pytest.mark.parametrize("side", [WHITE, BLACK])
def test_a_finished_match_has_no_decision_for_a_bot_either(side: Side) -> None:
    with pytest.raises(NoDecisionError, match="over"):
        bot_decision("m-1", run(create(), Forfeit(side=WHITE)), side, turn_id=1)


def test_a_bot_side_with_nothing_to_decide_has_no_decision() -> None:
    with pytest.raises(NoDecisionError, match="nothing to decide"):
        bot_decision("m-1", opened(), BLACK, turn_id=1)
