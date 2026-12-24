r"""Reading Claude's answer: the play it chooses, and its one-line comment.

Structured outputs make Claude answer with the JSON object of
:func:`~backgammon_ai.llm.prompt.reply_schema`, yet the code never trusts it:
:func:`read_choice` checks the object again, and the agent checks the play's number
against the request's plays. The comment is kept on one line and cut to
:data:`MAX_COMMENT_LENGTH` characters, since a person reads it next to the move.

>>> read_choice('{"play_id": 2, "comment": "Making my\\n five-point."}')
Choice(play_id=2, comment='Making my five-point.')
"""

import json
from dataclasses import dataclass
from typing import Final

from backgammon_ai.llm.errors import InvalidReplyError

__all__ = ["MAX_COMMENT_LENGTH", "Choice", "read_choice"]

MAX_COMMENT_LENGTH: Final = 200
"""The longest comment kept, in characters; a longer one is cut, ending with an
ellipsis."""

_FIELDS: Final = frozenset({"play_id", "comment"})
"""The fields of an answer: exactly these."""

_ELLIPSIS: Final = "…"


@dataclass(frozen=True, slots=True, kw_only=True)
class Choice:
    """Claude's answer: the number of a play, and a comment for its opponent.

    :param play_id: The number Claude gave; whether it names one of the plays is
        checked against the request.
    :param comment: The comment, on one line, at most :data:`MAX_COMMENT_LENGTH`
        characters; it may be empty.
    """

    play_id: int
    comment: str


def read_choice(text: str) -> Choice:
    """Read the text of Claude's answer as a :class:`Choice`.

    :param text: The answer's text: the JSON object of the reply schema.
    :return: The play's number, as given, and the comment, with every run of
        whitespace made one space and cut to :data:`MAX_COMMENT_LENGTH` characters.
    :raises InvalidReplyError: If the text is not JSON, not an object, does not hold
        exactly ``play_id`` and ``comment``, or if ``play_id`` is not a whole number
        or ``comment`` not text. The message never quotes the text.
    """
    try:
        answer: object = json.loads(text)
    except json.JSONDecodeError as error:
        msg = f"the answer is not JSON: {error.msg}"
        raise InvalidReplyError(msg) from error
    if not isinstance(answer, dict):
        msg = f"the answer is not a JSON object but a {type(answer).__name__}"
        raise InvalidReplyError(msg)
    if set(answer) != _FIELDS:
        msg = f"the answer holds {len(answer)} fields, not exactly play_id and comment"
        raise InvalidReplyError(msg)
    play_id = answer["play_id"]
    if not isinstance(play_id, int) or isinstance(play_id, bool):
        msg = f"play_id is a whole number, not a {type(play_id).__name__}"
        raise InvalidReplyError(msg)
    comment = answer["comment"]
    if not isinstance(comment, str):
        msg = f"the comment is text, not a {type(comment).__name__}"
        raise InvalidReplyError(msg)
    return Choice(play_id=play_id, comment=_one_line(comment))


def _one_line(comment: str) -> str:
    """Put ``comment`` on one line, and cut it to :data:`MAX_COMMENT_LENGTH`."""
    line = " ".join(comment.split())
    if len(line) > MAX_COMMENT_LENGTH:
        line = line[: MAX_COMMENT_LENGTH - len(_ELLIPSIS)] + _ELLIPSIS
    return line
