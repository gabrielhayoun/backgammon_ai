"""The views as the text a model reads (BG-61)."""

import pytest
from mcp_builders import decision, detail, page, state, summary

from backgammon_mcp.describe import legal_plays_of, match_list_of, state_of
from backgammon_mcp.render import (
    action_text,
    matches_text,
    plays_text,
    started_text,
    state_text,
    wait_text,
)
from backgammon_mcp.views import ActionResult, MatchStarted, TurnWait

OPENING = """\
Match m-01a2a7ed: you play white against Random. Match to 3 points (Crawford rule).
Score: you 0, opponent 0. Game 1.
Position, on your numbering (you move from point 24 down to point 1; your home board \
is points 1 to 6; the bar is 25 and off is 0):
  point 24: you x2
  point 19: opponent x5
  point 17: opponent x3
  point 13: you x5
  point 12: opponent x5
  point 8: you x3
  point 6: you x5
  point 1: opponent x2
Bar: you 0, opponent 0. Borne off: you 0, opponent 0. Pips: you 167, opponent 167.
Cube: 1, in the middle: either player may double.
Dice: not rolled yet. On turn: you. Position id: 4HPwATDgc/ABMA.
It is your turn to start. Choose one: roll_dice, offer_double, offer_resignation \
(roll_dice rolls; offer_double turns the cube before you roll)."""


def test_the_opening_position_reads_as_the_players_see_it() -> None:
    assert state_text(state_of(detail("turn"))) == OPENING


def test_a_match_just_started_says_so_then_shows_the_match() -> None:
    started = MatchStarted(match_id="m-01a2a7ed", state=state_of(detail("turn")))

    text = started_text(started)

    assert text == f"Started a new match.\n{OPENING}"


def test_a_match_the_opponent_opens_says_to_wait() -> None:
    started = MatchStarted(match_id="m-01a2a7ed", state=state_of(detail(None)))

    assert started_text(started).endswith(
        "You owe nothing now: the opponent is to move. Call wait_for_turn."
    )


def test_a_play_to_make_points_to_the_tool_that_lists_the_plays() -> None:
    text = state_text(state_of(detail("play")))

    assert "Dice: 6 and 1." in text
    assert "You owe a play: 3 legal plays." in text
    assert "list_legal_plays" in text
    assert "offer_resignation" in text


def test_a_double_to_answer_says_what_the_cube_would_become() -> None:
    position = state("cube_offered", cube=2)

    text = state_text(state_of(detail("double", view=position)))

    assert "from 2 to 4" in text
    assert "respond_to_double" in text


def test_a_resignation_to_answer_names_its_level() -> None:
    position = state("resign_offered", resignation="backgammon")

    text = state_text(state_of(detail("resignation", view=position)))

    assert "resign a backgammon game" in text
    assert "respond_to_resignation" in text


def test_the_next_game_to_start_points_to_its_tool_and_to_the_wait() -> None:
    text = state_text(
        state_of(detail("next_game", view=state("game_over", game=False)))
    )

    assert "ready_for_next_game" in text
    assert "wait_for_turn" in text
    assert "Position" not in text


def test_nothing_owed_says_to_wait() -> None:
    text = state_text(state_of(detail(None)))

    assert "You owe nothing now: the opponent is to move. Call wait_for_turn." in text


@pytest.mark.parametrize(
    ("won", "words"), [(True, "you won, 3 to 1"), (False, "you lost, 1 to 3")]
)
def test_a_finished_match_says_the_result_and_that_nothing_is_left(
    won: bool, words: str
) -> None:
    text = state_text(state_of(detail("over", won=won)))

    assert f"The match is over: {words}. Nothing more to do." in text
    assert "On turn" not in text  # nobody is to move, and there are no dice to play
    assert "Position id: 4HPwATDgc/ABMA." in text


@pytest.mark.parametrize(
    ("status", "words"),
    [
        ("crawford", "This is the Crawford game: nobody may double."),
        ("post_crawford", "The Crawford game is over."),
    ],
)
def test_the_crawford_state_is_said_when_it_matters(status: str, words: str) -> None:
    text = state_text(
        state_of(detail("turn", view=state("turn_start", crawford=status)))
    )

    assert words in text
    assert "Crawford" not in state_text(state_of(detail("turn"))).split("Score")[1]


@pytest.mark.parametrize(
    ("owner", "words"),
    [
        ("me", "yours: only you may double"),
        ("them", "the opponent's: only the opponent may double"),
    ],
)
def test_the_cubes_owner_is_said(owner: str, words: str) -> None:
    position = state("turn_start", cube=2, cube_owner=owner)

    assert f"Cube: 2, {words}." in state_text(state_of(detail("turn", view=position)))


def test_a_money_session_is_named() -> None:
    position = state("turn_start", length=None)

    text = state_text(state_of(detail("turn", view=position)))

    assert "Money session (Jacoby rule)." in text


def test_the_legal_plays_are_listed_with_the_notation_explained() -> None:
    text = plays_text(legal_plays_of(decision("play", turn_id=5)))

    assert text.splitlines()[0].startswith("Legal plays for 6-1 (turn 5), 3 in all.")
    assert "  0: 24/18 18/17" in text
    assert "  1: 13/7 8/7" in text
    assert "no other play is accepted" in text
    assert "bar is the bar" in text


def test_legal_plays_without_a_roll_still_list() -> None:
    plays = legal_plays_of(decision("play", view=state("awaiting_play", game=False)))

    assert plays_text(plays).startswith("Legal plays (turn 1)")


def test_waiting_that_found_a_play_carries_the_position_and_the_plays() -> None:
    owed = detail("play")
    wait = TurnWait(
        outcome="your_turn",
        state=state_of(owed),
        legal_plays=legal_plays_of(decision("play")),
    )

    text = wait_text(wait)

    assert text.startswith("It is your turn.\nMatch m-01a2a7ed")
    assert "  1: 13/7 8/7" in text


def test_waiting_that_found_nothing_says_to_wait_again() -> None:
    wait = TurnWait(
        outcome="keep_waiting", state=state_of(detail(None)), legal_plays=None
    )

    assert wait_text(wait).startswith("Nothing yet: the opponent is still to move.")


def test_waiting_that_found_the_end_says_so() -> None:
    wait = TurnWait(
        outcome="match_over", state=state_of(detail("over")), legal_plays=None
    )

    assert wait_text(wait).startswith("The match is over.\n")


def test_a_list_of_matches_says_who_it_is_against_and_whose_turn_it_is() -> None:
    listing = match_list_of(
        page(
            summary("m-3", owes=True),
            summary("m-2"),
            summary("m-1", over=True, won=False),
            next_cursor="cursor-1",
        )
    )

    lines = matches_text(listing).splitlines()

    assert lines[0] == "Your matches, newest first:"
    assert lines[1] == (
        "  m-3: against Random, match to 3 points, you 1 to 0, in progress, your turn"
    )
    assert lines[2].endswith("in progress")
    assert lines[3].endswith("finished, you lost")
    assert lines[4] == "More: call list_matches with cursor='cursor-1'."


def test_the_last_page_of_matches_offers_no_more() -> None:
    text = matches_text(match_list_of(page(summary("m-1"), next_cursor=None)))

    assert "More" not in text


def test_a_list_with_no_match_says_so() -> None:
    assert matches_text(match_list_of(page())) == "You have no matches yet."


def test_an_action_says_what_was_done_and_what_comes_next() -> None:
    result = ActionResult(
        match_id="m-1",
        action="roll_dice",
        duplicate=False,
        summary="You rolled.",
        next_step="Call list_legal_plays.",
    )

    assert action_text(result) == "You rolled. Call list_legal_plays."
