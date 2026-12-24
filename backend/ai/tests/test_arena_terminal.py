"""The terminal mode: the board as text, the console, a person's seat, the narrator."""

import io

import pytest
from ai_test_matches import (
    awaiting_play,
    cube_offered,
    new_match,
    resign_offered,
    run,
    single_play,
    turn_start,
)
from builders import move, position
from hypothesis import given
from strategies import boards

from backgammon_ai.arena.errors import PlayerQuitError
from backgammon_ai.arena.terminal import Console, Narrator, TerminalSeat, board_text
from backgammon_ai.decisions import Action, Decision, DecisionRequest, pending_decision
from backgammon_engine import (
    Board,
    CrawfordStatus,
    Dice,
    DiceRolled,
    Event,
    GameStarted,
    GameWon,
    MatchSettings,
    MatchState,
    OpeningRolled,
    Play,
    PlayId,
    PlayMade,
    Score,
    Side,
    StartGame,
    TurnPassed,
    WinLevel,
    flip,
    starting_board,
)

WHITE, BLACK = Side.WHITE, Side.BLACK

CUBELESS = MatchSettings(length=None, crawford=False, jacoby=False, max_cube=1)
"""A money session without the cube, like the arena's."""

START_FROM_WHITE = """\
 13 14 15 16 17 18      19 20 21 22 23 24
+------------------+---+------------------+
| X           O    |   | O              X |
| X           O    |   | O              X |
| X           O    |   | O                |
| X                |   | O                |
| X                |   | O                |
|                  |BAR|                  |
| O                |   | X                |
| O                |   | X                |
| O           X    |   | X                |
| O           X    |   | X              O |
| O           X    |   | X              O |
+------------------+---+------------------+
 12 11 10  9  8  7       6  5  4  3  2  1
X: 0 on the bar, 0 off, 167 pips. O: 0 on the bar, 0 off, 167 pips."""
"""The starting board from White's side: White is X, Black is O."""

LATE_FROM_WHITE = """\
 13 14 15 16 17 18      19 20 21 22 23 24
+------------------+---+------------------+
|                  |   | O                |
|                  |   | O                |
|                  |   | O                |
|                  |   | O                |
|                  |   | 6                |
|                  |BAR|                  |
|                  |   |11                |
|                  |   | X                |
|                  |   | X                |
|                  |   | X                |
|                  |   | X                |
+------------------+---+------------------+
 12 11 10  9  8  7       6  5  4  3  2  1
X: 1 on the bar, 3 off, 91 pips. O: 2 on the bar, 7 off, 86 pips."""
"""Eleven White checkers on its 6-point, six Black ones on White's 19-point, and
checkers on both bars and in both trays."""


def swap_colours(text: str) -> str:
    """Return ``text`` with every X written as O, and every O as X."""
    return text.translate(str.maketrans("XO", "OX"))


def test_the_starting_board_is_drawn_from_whites_side() -> None:
    assert board_text(starting_board(), WHITE) == START_FROM_WHITE


def test_tall_stacks_show_their_count_and_the_bars_and_trays_are_counted() -> None:
    late = position({6: 11, 25: 1}, {19: 6}, their_bar=2)

    assert board_text(late, WHITE) == LATE_FROM_WHITE


def test_from_blacks_side_the_start_shows_its_colours_swapped() -> None:
    assert board_text(starting_board(), BLACK) == swap_colours(START_FROM_WHITE)


@given(boards())
def test_a_board_seen_by_black_is_its_flip_seen_by_white_with_colours_swapped(
    board: Board,
) -> None:
    assert board_text(board, BLACK) == swap_colours(board_text(flip(board), WHITE))


class TerminalInput(io.StringIO):
    """Scripted input that says it is an interactive terminal."""

    def isatty(self) -> bool:
        """Claim to be a terminal, which echoes what the person types itself."""
        return True


def request_for(state: MatchState) -> DecisionRequest:
    """Return the request ``state`` awaits, which the test knows exists."""
    request = pending_decision(state)
    assert request is not None
    return request


def seated(typed: str) -> tuple[TerminalSeat, io.StringIO]:
    """Return a person's seat that reads ``typed``, and what it writes."""
    output = io.StringIO()
    return TerminalSeat(Console(io.StringIO(typed), output)), output


OPENING = request_for(awaiting_play())
"""White's play after its opening 6-1: ten plays, the sixth one 13/7 8/7."""


def test_the_console_echoes_scripted_answers_as_a_terminal_would() -> None:
    output = io.StringIO()
    console = Console(io.StringIO("  13/7 8/7 \n"), output)

    answer = console.ask("Your play: ")
    console.say("Done.")
    console.say()

    assert answer == "13/7 8/7"
    assert output.getvalue() == "Your play: 13/7 8/7\nDone.\n\n"


def test_the_console_leaves_the_echo_to_an_interactive_terminal() -> None:
    output = io.StringIO()

    answer = Console(TerminalInput("6\n"), output).ask("Your play: ")

    assert answer == "6"
    assert output.getvalue() == "Your play: "


def test_the_console_returns_nothing_at_the_end_of_its_input() -> None:
    output = io.StringIO()

    assert Console(io.StringIO(""), output).ask("Your play: ") is None
    assert output.getvalue() == "Your play: \n"


@pytest.mark.parametrize(
    "state",
    [turn_start(CUBELESS), single_play()],
    ids=["roll-without-the-cube", "single-legal-play"],
)
def test_forced_decisions_are_taken_without_asking(state: MatchState) -> None:
    seat, output = seated("")

    decision = seat.decide(request_for(state))

    assert request_for(state).allows(decision)
    assert output.getvalue() == ""


def test_the_person_sees_the_board_the_dice_and_the_numbered_plays() -> None:
    seat, output = seated("6\n")

    decision = seat.decide(OPENING)

    shown = output.getvalue()
    assert decision == Decision(action=Action.PLAY, play_id=PlayId(5))
    assert board_text(OPENING.game.board, WHITE) in shown
    assert "White to play 6-1:\n   1. 24/18 24/23\n" in shown
    assert "\n   6. 13/7 8/7\n" in shown
    assert "\n  10. 8/2 6/5\nYour play: 6\n" in shown


def test_the_dice_are_shown_high_die_first() -> None:
    black_opens = request_for(run([StartGame(opening=Dice(1, 6))], new_match()))
    seat, output = seated("1\n")

    seat.decide(black_opens)

    assert "\nBlack to play 6-1:\n" in output.getvalue()


def test_a_play_can_be_typed_in_notation() -> None:
    seat, _ = seated("8/7 13/7\n")

    assert seat.decide(OPENING).play_id == 5


def test_the_board_is_drawn_from_the_side_that_plays() -> None:
    black_to_play = request_for(turn_start())
    seat, output = seated("double\n")

    seat.decide(black_to_play)

    assert board_text(black_to_play.game.board, BLACK) in output.getvalue()


@pytest.mark.parametrize(
    ("typed", "message"),
    [
        ("", "Type the number of a play, or its moves such as 13/7 8/7; q quits."),
        ("0", "Choose a number from 1 to 10."),
        ("11", "Choose a number from 1 to 10."),
        ("13-7", "13-7 is not a move: each point is bar, off or a number"),
        ("13/7 13/7", "No legal play moves 13/7 13/7."),
        ("\u00b2", "\u00b2 is not a move"),
    ],
    ids=[
        "nothing",
        "zero",
        "past-the-last",
        "not-notation",
        "no-such-play",
        "superscript-digit",
    ],
)
def test_a_wrong_answer_is_explained_and_asked_again(typed: str, message: str) -> None:
    seat, output = seated(f"{typed}\n6\n")

    decision = seat.decide(OPENING)

    assert decision.play_id == 5
    assert message in output.getvalue()
    assert output.getvalue().count("Your play: ") == 2


@pytest.mark.parametrize("typed", ["q\n", "quit\n", "QUIT\n", ""])
def test_quitting_or_the_end_of_the_input_stops_the_session(typed: str) -> None:
    seat, _ = seated(typed)

    with pytest.raises(PlayerQuitError):
        seat.decide(OPENING)


@pytest.mark.parametrize(
    ("state", "typed", "action"),
    [
        (turn_start(), "double", Action.DOUBLE),
        (turn_start(), "roll", Action.ROLL),
        (cube_offered(), "Drop", Action.DROP),
        (resign_offered(), "accept", Action.ACCEPT),
    ],
    ids=["double", "roll", "drop", "accept"],
)
def test_any_other_choice_is_answered_by_its_name(
    state: MatchState, typed: str, action: Action
) -> None:
    seat, _ = seated(f"{typed}\n")

    assert seat.decide(request_for(state)) == Decision(action=action)


def test_an_unknown_answer_is_refused_with_the_choices() -> None:
    seat, output = seated("fold\ntake\n")

    decision = seat.decide(request_for(cube_offered()))

    assert decision == Decision(action=Action.TAKE)
    assert "White to take or drop." in output.getvalue()
    assert "Answer take or drop." in output.getvalue()


def narrated(events: list[Event], names: tuple[str, str] = ("human", "random")) -> str:
    """Return what a narrator says of ``events``."""
    output = io.StringIO()
    narrator = Narrator(Console(io.StringIO(""), output), names, games=2)
    narrator.events_recorded(events, awaiting_play())
    return output.getvalue()


@pytest.mark.parametrize(
    ("event", "line"),
    [
        (
            OpeningRolled(dice=Dice(3, 3), opener=None),
            "Opening roll: White 3, Black 3. A tie: roll again.",
        ),
        (
            OpeningRolled(dice=Dice(6, 1), opener=WHITE),
            "Opening roll: White 6, Black 1. White plays first.",
        ),
        (DiceRolled(side=BLACK, dice=Dice(2, 5)), "Black rolls 5-2."),
        (
            PlayMade(side=BLACK, play=Play((move(13, 8, 5), move(13, 11, 2)))),
            "Black plays 13/8 13/11.",
        ),
        (TurnPassed(side=WHITE), "White cannot move."),
        (
            GameWon(winner=WHITE, level=WinLevel.SINGLE, points=1),
            "White wins a single game: 1 point.",
        ),
        (
            GameWon(winner=BLACK, level=WinLevel.GAMMON, points=2),
            "Black wins a gammon: 2 points.",
        ),
        (
            GameWon(winner=WHITE, level=WinLevel.BACKGAMMON, points=3),
            "White wins a backgammon: 3 points.",
        ),
    ],
    ids=["tie", "opening", "roll", "play", "pass", "single", "gammon", "backgammon"],
)
def test_the_narrator_tells_each_step_by_colour(event: Event, line: str) -> None:
    assert narrated([event]) == f"{line}\n"


def test_the_narrator_keeps_quiet_about_bookkeeping() -> None:
    started = GameStarted(number=1, score=Score(), crawford=CrawfordStatus.NONE)

    assert narrated([started]) == ""


def test_the_narrator_says_who_plays_which_colour_in_each_game() -> None:
    output = io.StringIO()
    narrator = Narrator(Console(io.StringIO(""), output), ("human", "random"), games=2)

    narrator.game_started(0, WHITE)
    narrator.game_started(1, BLACK)

    assert output.getvalue() == (
        "\nGame 1 of 2. White (X): human. Black (O): random.\n"
        "\nGame 2 of 2. White (X): random. Black (O): human.\n"
    )


def test_two_players_with_one_name_are_told_apart() -> None:
    output = io.StringIO()
    narrator = Narrator(Console(io.StringIO(""), output), ("human", "human"), games=1)

    narrator.game_started(0, WHITE)

    assert "White (X): human (1). Black (O): human (2)." in output.getvalue()
