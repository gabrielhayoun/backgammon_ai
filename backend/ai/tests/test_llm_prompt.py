"""What one call sends: the system prompt, the decision message, the answer's schema."""

import pytest
from ai_test_matches import (
    BLACK,
    FIVE_POINTS,
    JACOBY,
    MONEY,
    ONE_POINT,
    WHITE,
    awaiting_play,
    board,
    cube_offered,
    game_on,
    hand_built,
    resign_offered,
    run,
    turn_start,
)

from backgammon_ai.decisions import DecisionRequest, pending_decision
from backgammon_ai.errors import InvalidRequestError
from backgammon_ai.llm.prompt import SYSTEM_PROMPT, decision_message, reply_schema
from backgammon_engine import (
    CrawfordStatus,
    Cube,
    Dice,
    MatchSettings,
    MatchState,
    Phase,
    Roll,
    Score,
    starting_board,
)

ARENA = MatchSettings(length=None, crawford=False, jacoby=False, max_cube=1)
"""The arena's money game, whose cube cannot be turned."""

OPENING = """\
Game: money game, without the Jacoby rule.
Cube: 1, in the middle. It cannot be turned in this game.
Your checkers: 24:2 13:5 8:3 6:5. Bar: 0. Borne off: 0. Pip count: 167.
Your opponent's checkers: 19:5 17:3 12:5 1:2. Bar: 0. Borne off: 0. Pip count: 167.
Dice: 6-1.
Legal plays:
0: 24/18 24/23
1: 24/18 8/7
2: 24/18 6/5
3: 24/23 13/7
4: 24/23 8/2
5: 13/7 8/7
6: 13/7 7/6
7: 13/7 6/5
8: 8/2 8/7
9: 8/2 6/5"""
"""White's opening 6-1 in an arena game: the message, word for word."""

REASONING_REQUESTS = (
    "step by step",
    "explain your reasoning",
    "show your reasoning",
    "think out loud",
    "chain of thought",
    "your reasoning in",
)
"""Phrases that would ask Claude to write its reasoning into the answer."""


def request_for(state: MatchState) -> DecisionRequest:
    """Return the request ``state`` awaits."""
    request = pending_decision(state)
    assert request is not None
    return request


def crawford_game(cube: Cube | None = None) -> MatchState:
    """Return White to play 5-2 in a 5-point match, 2 to 4, on a hand-built board.

    White has a checker on the bar and three borne off; Black two borne off.
    """
    position = board(
        {25: 1, 6: 4, 5: 3, 4: 2, 3: 2, 0: 3}, {24: 2, 13: 4, 8: 3, 6: 4, 0: 2}
    )
    return MatchState(
        settings=FIVE_POINTS,
        phase=Phase.AWAITING_PLAY,
        score=Score(white=2, black=4),
        game=game_on(position, cube=cube, dice=Dice(2, 5)),
        game_number=3,
        crawford=CrawfordStatus.CRAWFORD,
    )


def test_the_system_prompt_asks_for_the_json_object_and_a_one_line_comment() -> None:
    assert "play_id" in SYSTEM_PROMPT
    assert "comment" in SYSTEM_PROMPT
    assert "one-line comment" in SYSTEM_PROMPT
    assert "at most twenty words" in SYSTEM_PROMPT


def test_the_system_prompt_never_asks_for_reasoning() -> None:
    lowered = SYSTEM_PROMPT.lower()

    assert not [phrase for phrase in REASONING_REQUESTS if phrase in lowered]
    assert "never explains how you chose" in SYSTEM_PROMPT


def test_the_system_prompt_explains_every_line_of_the_message() -> None:
    for label in ("Game", "Cube", "Your checkers", "Your opponent's checkers", "Dice"):
        assert f'"{label}' in SYSTEM_PROMPT, label
    assert "Legal plays" in SYSTEM_PROMPT


def test_the_system_prompt_explains_the_notation() -> None:
    for example in ("13/7", "bar/22", "6/off", "13/7*", "2/off(6)"):
        assert example in SYSTEM_PROMPT, example


def test_the_system_prompt_asks_only_for_plays() -> None:
    assert "You are only asked for plays" in SYSTEM_PROMPT


def test_the_system_prompt_is_frozen_text_long_enough_to_be_cached() -> None:
    # Claude Opus 5.5 caches prefixes of at least 512 tokens; English runs at about
    # four characters a token, so 2,400 characters leave a margin.
    assert len(SYSTEM_PROMPT) >= 2_400
    assert "{" not in SYSTEM_PROMPT
    assert "}" not in SYSTEM_PROMPT


def test_the_opening_is_written_word_for_word() -> None:
    request = request_for(awaiting_play(ARENA))

    assert decision_message(request) == OPENING


def test_a_match_gives_the_score_the_points_needed_and_the_crawford_game() -> None:
    lines = decision_message(request_for(crawford_game())).splitlines()

    assert lines[:5] == [
        "Game: match to 5 points; the score is 2 to 4, so you need 3 and your "
        "opponent 1. This is the Crawford game: nobody may double.",
        "Cube: 1, in the middle.",
        "Your checkers: 6:4 5:3 4:2 3:2. Bar: 1. Borne off: 3. Pip count: 78.",
        "Your opponent's checkers: 19:4 17:3 12:4 1:2. Bar: 0. Borne off: 2. "
        "Pip count: 148.",
        "Dice: 5-2.",
    ]
    assert lines[5] == "Legal plays:"


def test_the_side_to_play_reads_both_sides_in_its_own_numbering() -> None:
    # Black to play 3-2, after White's opening 6-1 played 24/18 24/23.
    state = run([Roll(side=BLACK, dice=Dice(3, 2))], turn_start(MONEY))

    lines = decision_message(request_for(state)).splitlines()

    assert lines[2] == (
        "Your checkers: 24:2 13:5 8:3 6:5. Bar: 0. Borne off: 0. Pip count: 167."
    )
    assert lines[3] == (
        "Your opponent's checkers: 19:5 17:3 12:5 7:1 2:1. Bar: 0. Borne off: 0. "
        "Pip count: 160."
    )
    assert lines[4] == "Dice: 3-2."


@pytest.mark.parametrize(
    ("state", "line"),
    [
        (awaiting_play(MONEY), "Game: money game, without the Jacoby rule."),
        (awaiting_play(JACOBY), "Game: money game, with the Jacoby rule."),
        (
            awaiting_play(FIVE_POINTS),
            "Game: match to 5 points; the score is 0 to 0, so you need 5 and your "
            "opponent 5.",
        ),
        (
            awaiting_play(ONE_POINT),
            "Game: match to 1 point; the score is 0 to 0, so you need 1 and your "
            "opponent 1.",
        ),
        (
            MatchState(
                settings=FIVE_POINTS,
                phase=Phase.AWAITING_PLAY,
                score=Score(white=4, black=3),
                game=game_on(board({6: 15}, {6: 15}), dice=Dice(6, 1)),
                game_number=5,
                crawford=CrawfordStatus.POST_CRAWFORD,
            ),
            "Game: match to 5 points; the score is 4 to 3, so you need 1 and your "
            "opponent 2. The Crawford game has been played.",
        ),
    ],
    ids=["money", "jacoby", "match", "one-point-match", "post-crawford"],
)
def test_the_game_line(state: MatchState, line: str) -> None:
    assert decision_message(request_for(state)).splitlines()[0] == line


@pytest.mark.parametrize(
    ("cube", "max_cube", "line"),
    [
        (Cube(), 64, "Cube: 1, in the middle."),
        (Cube(value=2, owner=WHITE), 64, "Cube: 2, yours."),
        (Cube(value=4, owner=BLACK), 64, "Cube: 4, your opponent's."),
        (
            Cube(value=2, owner=WHITE),
            2,
            "Cube: 2, yours. It cannot be turned in this game.",
        ),
    ],
    ids=["middle", "yours", "theirs", "at-its-limit"],
)
def test_the_cube_line(cube: Cube, max_cube: int, line: str) -> None:
    settings = MatchSettings(
        length=None, crawford=False, jacoby=False, max_cube=max_cube
    )
    game = game_on(starting_board(), cube=cube, dice=Dice(6, 1))
    state = hand_built(Phase.AWAITING_PLAY, game, settings=settings)

    assert decision_message(request_for(state)).splitlines()[1] == line


def test_a_side_with_no_checker_on_a_point_says_none() -> None:
    # Black has borne off fourteen checkers and has its last one on the bar.
    position = board({6: 5, 5: 5, 4: 5}, {0: 14, 25: 1})
    state = hand_built(Phase.AWAITING_PLAY, game_on(position, dice=Dice(2, 1)))

    lines = decision_message(request_for(state)).splitlines()

    assert lines[3] == (
        "Your opponent's checkers: none. Bar: 1. Borne off: 14. Pip count: 25."
    )


@pytest.mark.parametrize(
    "state",
    [turn_start(), cube_offered(), resign_offered()],
    ids=["roll", "respond-double", "respond-resign"],
)
def test_only_a_play_is_written_for_claude(state: MatchState) -> None:
    with pytest.raises(InvalidRequestError, match="only a play"):
        decision_message(request_for(state))


def test_the_answers_schema_is_a_play_id_and_a_comment_and_nothing_else() -> None:
    assert reply_schema() == {
        "type": "object",
        "properties": {
            "play_id": {
                "type": "integer",
                "description": "The number of the play you choose, from the list.",
            },
            "comment": {
                "type": "string",
                "description": "Your one-line comment for your opponent.",
            },
        },
        "required": ["play_id", "comment"],
        "additionalProperties": False,
    }


def test_each_call_gets_its_own_schema() -> None:
    first = reply_schema()
    first["required"] = []

    assert reply_schema()["required"] == ["play_id", "comment"]
