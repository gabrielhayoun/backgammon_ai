"""Reading Claude's answer: the JSON object, checked again in code."""

import json

import pytest

from backgammon_ai.llm.errors import InvalidReplyError
from backgammon_ai.llm.reply import MAX_COMMENT_LENGTH, Choice, read_choice


def answer(**fields: object) -> str:
    """Write an answer as Claude's structured output would."""
    return json.dumps(fields)


def test_a_valid_answer_is_read_as_a_choice() -> None:
    choice = read_choice(answer(play_id=3, comment="Making my five-point."))

    assert choice == Choice(play_id=3, comment="Making my five-point.")


def test_the_comment_is_kept_on_one_line() -> None:
    text = answer(play_id=0, comment="  Hitting\nand  running.\t ")

    assert read_choice(text).comment == "Hitting and running."


def test_an_empty_comment_is_kept() -> None:
    assert read_choice(answer(play_id=1, comment="")).comment == ""


def test_a_comment_at_the_limit_is_kept_whole() -> None:
    comment = "x" * MAX_COMMENT_LENGTH

    assert read_choice(answer(play_id=1, comment=comment)).comment == comment


def test_a_longer_comment_is_cut_with_an_ellipsis() -> None:
    comment = "y" * (MAX_COMMENT_LENGTH + 1)

    kept = read_choice(answer(play_id=1, comment=comment)).comment

    assert len(kept) == MAX_COMMENT_LENGTH == 200
    assert kept == "y" * (MAX_COMMENT_LENGTH - 1) + "…"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "not JSON"),
        ("play 3", "not JSON"),
        ('{"play_id": 3, "comment": "cut', "not JSON"),
        ('[3, "a"]', "not a JSON object"),
        (answer(play_id=3), "play_id and comment"),
        (answer(comment="Hi."), "play_id and comment"),
        (answer(play_id=3, comment="Hi.", why="no"), "play_id and comment"),
        (answer(play_id=True, comment="Hi."), "whole number"),
        (answer(play_id=3.0, comment="Hi."), "whole number"),
        (answer(play_id="3", comment="Hi."), "whole number"),
        (answer(play_id=None, comment="Hi."), "whole number"),
        (answer(play_id=3, comment=7), "comment is text"),
        (answer(play_id=3, comment=None), "comment is text"),
    ],
    ids=[
        "empty",
        "prose",
        "cut-off",
        "list",
        "no-comment",
        "no-play-id",
        "extra-field",
        "boolean-id",
        "float-id",
        "string-id",
        "null-id",
        "number-comment",
        "null-comment",
    ],
)
def test_anything_else_is_refused_without_quoting_it(text: str, message: str) -> None:
    with pytest.raises(InvalidReplyError, match=message) as refused:
        read_choice(text)

    assert "Hi." not in str(refused.value)
