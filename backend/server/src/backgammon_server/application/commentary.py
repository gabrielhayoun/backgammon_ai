"""Commentary: what a bot says about its play, stored beside its event.

A seat may say one line with a decision (BG-66): Claude's **comment** on its play, a
network bot's **analysis** of the position its play leaves, or the seat's **notice**
that Claude is resting. The line is plain text and never part of the rules (ADR-004):
the engine's log holds the match's events, and the line is a side record joined to the
first event its command recorded, by ``(match_id, seq)``.

- :class:`Remark` is a line with its author and side, before it has a place in the log:
  a repository's ``append`` numbers it;
- :class:`Commentary` is the stored line, with the ``seq`` of its event, as readers get
  it with the event (:class:`~backgammon_server.application.matches.RecordedEvent`);
- :func:`clean_commentary` makes any text a seat produced safe to keep, and
  :func:`remark_of` makes a seat's :class:`~backgammon_ai.decisions.Comment` a remark;
- :func:`analysis_line` writes a network bot's chances in the fixed template.

Text is untrusted model output: it is bounded to :data:`MAX_COMMENTARY_LENGTH`
characters, without control or format characters, and every value here refuses a text
that cleaning would change. Nothing parses it, and clients render it as text.
"""

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from backgammon_ai.decisions import Comment, CommentKind
from backgammon_engine import Side
from backgammon_server.application.chances import SideChances
from backgammon_server.application.ids import UserId

__all__ = [
    "COMMENTARY_KINDS",
    "MAX_COMMENTARY_LENGTH",
    "RECENT_COMMENTARY",
    "Commentary",
    "Remark",
    "analysis_line",
    "clean_commentary",
    "is_plain",
    "number_remarks",
    "remark_of",
]

MAX_COMMENTARY_LENGTH: Final = 200
"""The longest line, in characters: the bound of BG-34's comment and of the wire."""

RECENT_COMMENTARY: Final = 20
"""How many of the latest lines a snapshot catch-up carries."""

COMMENTARY_KINDS: Final[tuple[CommentKind, ...]] = ("comment", "analysis", "notice")
"""Every kind of line."""

_ELLIPSIS: Final = "…"
_DROPPED: Final = frozenset({"Cc", "Cf", "Cs", "Co", "Cn"})
"""The Unicode categories whose characters a line never holds: controls, formats (the
zero-width and bidirectional-override characters), surrogates, private use and
unassigned code points. Whitespace of any kind becomes a plain space first."""


def clean_commentary(text: str) -> str:
    r"""Return ``text`` as one plain line, at most :data:`MAX_COMMENTARY_LENGTH` long.

    Every kind of whitespace, line breaks included, becomes a space and runs of them
    one; control, format, surrogate, private-use and unassigned characters are dropped;
    a longer line is cut, and ends with an ellipsis.

    :param text: Whatever a seat produced.
    :return: The cleaned line; empty when nothing is left.

    >>> clean_commentary("  Making my\n five-point.\u200b ")
    'Making my five-point.'
    >>> len(clean_commentary("a" * 500))
    200
    """
    spaced = "".join(
        " " if char.isspace() else char
        for char in text
        if char.isspace() or unicodedata.category(char) not in _DROPPED
    )
    line = " ".join(spaced.split())
    if len(line) <= MAX_COMMENTARY_LENGTH:
        return line
    return line[: MAX_COMMENTARY_LENGTH - 1].rstrip() + _ELLIPSIS


def is_plain(text: str) -> bool:
    """Tell whether ``text`` may be stored as it is: cleaning would not change it.

    :param text: The text.
    :return: ``True`` for one to :data:`MAX_COMMENTARY_LENGTH` plain characters.
    """
    return bool(text) and clean_commentary(text) == text


def _require_plain(text: str) -> None:
    """Raise unless ``text`` is plain.

    :raises ValueError: If it is empty, longer than the bound, or holds a character a
        line never holds; the message never quotes the text.
    """
    if not is_plain(text):
        msg = (
            f"commentary is a plain line of 1 to {MAX_COMMENTARY_LENGTH} characters, "
            "without control characters, line breaks or runs of spaces: clean it first"
        )
        raise ValueError(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class Remark:
    """A line a seat said with a command, before it has a place in the log.

    :param author: The bot that said it.
    :param side: The side the bot played.
    :param kind: What the line is.
    :param text: The line, plain.
    :raises ValueError: If the text is not plain.
    """

    author: UserId
    side: Side
    kind: CommentKind
    text: str

    def __post_init__(self) -> None:
        """Refuse a text that cleaning would change."""
        _require_plain(self.text)

    def at(self, seq: int) -> "Commentary":
        """Return the line as stored beside the event ``seq``.

        :param seq: The event it belongs to.
        """
        return Commentary(
            seq=seq,
            author=self.author,
            side=self.side,
            kind=self.kind,
            text=self.text,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Commentary:
    """A line stored beside the event it belongs to.

    :param seq: The event: the first one its command recorded.
    :param author: The bot that said it.
    :param side: The side the bot played; the same bot may play both (BG-67).
    :param kind: What the line is.
    :param text: The line, plain.
    :raises ValueError: If ``seq`` is below 1, or the text is not plain.
    """

    seq: int
    author: UserId
    side: Side
    kind: CommentKind
    text: str

    def __post_init__(self) -> None:
        """Refuse a place before the start of the log, and a text that is not plain."""
        if self.seq < 1:
            msg = f"a match's log numbers its events from 1, not {self.seq}"
            raise ValueError(msg)
        _require_plain(self.text)


def remark_of(author: UserId, side: Side, comment: Comment | None) -> Remark | None:
    """Return what a seat said as a remark, cleaned; ``None`` if nothing is left.

    :param author: The bot that decided.
    :param side: The side it played.
    :param comment: What the decision carries, if anything.
    """
    if comment is None:
        return None
    text = clean_commentary(comment.text)
    if not text:
        return None
    return Remark(author=author, side=side, kind=comment.kind, text=text)


def number_remarks(remarks: Sequence[Remark], seq: int) -> tuple[Commentary, ...]:
    """Return the remarks of a command as commentary of its first event.

    Every store numbers the remarks it is given the same way, and in the order it reads
    them back: by author, then kind.

    :param remarks: What the seat said; at most one of each author and kind, since a
        store keeps one line per event, author and kind.
    :param seq: The ``seq`` of the first event the command recorded.
    :raises ValueError: If two remarks have the same author and kind.
    """
    keys = {(remark.author, remark.kind) for remark in remarks}
    if len(keys) != len(remarks):
        msg = (
            "a command carries one remark of each kind per author, "
            f"not {len(remarks)} for {len(keys)}"
        )
        raise ValueError(msg)
    ordered = sorted(remarks, key=lambda remark: (remark.author, remark.kind))
    return tuple(remark.at(seq) for remark in ordered)


def analysis_line(name: str, chances: SideChances) -> str:
    """Write a network bot's own chances in the fixed template.

    :param name: The bot's name.
    :param chances: The bot's side's chances in the position its play leaves.
    :return: For example ``TD 2-ply: wins 61%, gammon 18%``; the gammon figure counts
        backgammons too.

    >>> line = analysis_line(
    ...     "TD 2-ply", SideChances(win=0.612, gammon=0.18, backgammon=0.01, equity=0.3)
    ... )
    >>> line
    'TD 2-ply: wins 61%, gammon 18%'
    """
    return (
        f"{name}: wins {round(chances.win * 100)}%, "
        f"gammon {round(chances.gammon * 100)}%"
    )
