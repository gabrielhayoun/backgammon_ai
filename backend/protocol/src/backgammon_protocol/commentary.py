"""What a bot says about its play, as the wire carries it (spec BG-66, F005).

A bot may say one line with a decision: Claude's **comment** on its play, a network
bot's **analysis** of the position its play leaves, or the seat's **notice** that
Claude is resting. The server stores each line beside the event it belongs to and sends
it with that event: an ``event`` message and a replay frame carry the
:class:`CommentaryView` lines of their event, and a ``snapshot`` message the most
recent ones, so a client that jumps forward still sees what was just said.

The text is untrusted model output, plain text of 1 to :data:`MAX_COMMENTARY_LENGTH`
characters: the models refuse control characters, line and paragraph separators and the
zero-width and bidirectional formats, so no client need trust the server to have cleaned
it. The JSON Schema states the length and the controls of the C0 and C1 blocks (a
pattern), which every generated client checks; the models also check the Unicode
categories, which a regular expression of the generated TypeScript cannot hold without
raw line terminators. A client renders the text as text, never as markup.
"""

import unicodedata
from collections.abc import Sequence
from typing import Annotated, Final, Literal

from pydantic import AfterValidator, Field

from backgammon_protocol.base import WireModel
from backgammon_protocol.vocabulary import Identifier, Side

__all__ = [
    "MAX_COMMENTARY_LENGTH",
    "MAX_EVENT_COMMENTARY",
    "MAX_SNAPSHOT_COMMENTARY",
    "BotCommentary",
    "CommentaryKind",
    "CommentaryText",
    "CommentaryView",
    "check_commentary_seqs",
]

MAX_COMMENTARY_LENGTH: Final = 200
"""The longest line, in characters."""

MAX_EVENT_COMMENTARY: Final = 3
"""The most lines one event carries: one command comes from one seat, and a seat says at
most one line of each kind."""

MAX_SNAPSHOT_COMMENTARY: Final = 20
"""The most lines a ``snapshot`` message carries: the latest ones."""

type CommentaryKind = Literal["comment", "analysis", "notice"]
"""What a line is: the model's ``comment`` on its play, a network's ``analysis`` of the
position its play leaves, or the seat's ``notice`` that it fell back to another bot."""

type BotCommentary = Literal["none", "comment", "analysis"]
"""How a catalogue bot talks about its plays (spec BG-69, Q005): ``comment`` for a bot
that says in a line why it played (Claude), ``analysis`` for one that says its own
numbers after each play (the network bots), ``none`` for one that says nothing. It
tells a client which kind of line to expect, so that a panel can say plainly that a bot
does not comment without knowing any bot by its id. A ``notice`` is not part of it: any
metered bot may fall back, and the line says so itself."""

_NO_CONTROLS: Final = r"^[^\x00-\x1f\x7f-\x9f]+$"
"""Every character but those of the C0 and C1 control blocks, line breaks included."""

_REFUSED: Final = frozenset({"Cc", "Cf", "Zl", "Zp"})
"""The Unicode categories a line never holds: controls, formats (zero-width and
bidirectional-override characters), and the line and paragraph separators."""


def _plain(text: str) -> str:
    """Return ``text`` if it holds no control, format or line-separator character.

    :raises ValueError: If it does; the message never quotes the text.
    """
    if any(unicodedata.category(char) in _REFUSED for char in text):
        msg = (
            "commentary is plain text: it holds a control, a line break or an "
            "invisible formatting character"
        )
        raise ValueError(msg)
    return text


type CommentaryText = Annotated[
    str,
    Field(min_length=1, max_length=MAX_COMMENTARY_LENGTH, pattern=_NO_CONTROLS),
    AfterValidator(_plain),
]
"""A line of plain text: 1 to 200 characters, without controls or line breaks."""


class CommentaryView(WireModel):
    """A line a bot said with an event of the match."""

    seq: int = Field(ge=1)
    """The event it belongs to: the first one its command recorded."""

    author: Identifier
    """The bot that said it: its user id."""

    side: Side
    """The side the bot played; the same bot may play both in an exhibition."""

    kind: CommentaryKind
    """What the line is."""

    text: CommentaryText
    """The line: plain text, to be rendered as text."""


def check_commentary_seqs(
    commentary: Sequence[CommentaryView], *, seq: int, exact: bool
) -> None:
    """Check that lines belong where they are sent.

    :param commentary: The lines of a message.
    :param seq: The ``seq`` of the message: of its event, or of its snapshot.
    :param exact: ``True`` when every line belongs to that very event; ``False`` when
        each may belong to an earlier one, as a snapshot's tail does.
    :raises ValueError: If a line belongs to another event, or to a later one.
    """
    for line in commentary:
        if exact and line.seq != seq:
            msg = f"the commentary of event {seq} names event {line.seq}"
            raise ValueError(msg)
        if line.seq > seq:
            msg = f"commentary of event {line.seq} comes after the match's event {seq}"
            raise ValueError(msg)
