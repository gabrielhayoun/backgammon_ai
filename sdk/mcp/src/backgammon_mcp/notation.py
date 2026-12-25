"""A play in the notation players use, and the way back from what a model writes.

The server numbers every play (ADR-003: the leaves of the legal-move graph), and a model
picks a number. A model also reasons about moves, though, and may rather write the play
it means: ``13/7 8/7``. This module writes each legal play in that notation, from the
mover's side as the protocol does (``bar`` for the bar, ``off`` for a checker borne off,
``*`` after a move that hits), and finds, among the legal plays, those that a written
play names. It never decides what is legal: a text that names no legal play is refused,
and the server stays the authority.

>>> from backgammon_protocol import PlayView
>>> one = PlayView.model_validate_json(
...     '{"id": 1, "moves": [{"from": 13, "to": 7, "die": 6, "hit": false}]}'
... )
>>> write_play(one)
'13/7'
>>> find_plays("13/7", (one,)) == (one,)
True
"""

import re
from collections import Counter
from collections.abc import Sequence
from itertools import pairwise
from typing import Final

from backgammon_protocol import PlayView

__all__ = ["NO_MOVE", "find_plays", "write_play"]

NO_MOVE: Final = "no move"
"""How a roll that allows no move is written."""

_BAR: Final = 25
_OFF: Final = 0
_NO_MOVE_WORDS: Final = frozenset({"", "no move", "no moves", "none", "pass"})
_REPEAT: Final = re.compile(r"(?P<body>[^()]+)(?:\((?P<count>[1-4])\))?")
_NAMES: Final = {_BAR: "bar", _OFF: "off"}


def write_play(play: PlayView) -> str:
    """Write a play: its moves in order, ``from/to``, with ``*`` after a hit.

    :param play: One of the legal plays.
    :return: Such as ``24/18 18/17`` or ``bar/20* 3/off``; ``no move`` for a roll that
        allows none.
    """
    if not play.moves:
        return NO_MOVE
    return " ".join(
        f"{_point(step.from_point)}/{_point(step.to_point)}{'*' if step.hit else ''}"
        for step in play.moves
    )


def find_plays(text: str, plays: Sequence[PlayView]) -> tuple[PlayView, ...]:
    """Find the legal plays that ``text`` names.

    The order of the moves, the spacing, the stars and the case do not matter, a chain
    such as ``24/18/17`` is two moves, and ``8/5(2)`` is a move made twice. Only the
    checkers' starting and ending points count, not the dice that move them: two plays
    that differ in the dice alone both match, and make the same position.

    :param text: What the model wrote.
    :param plays: The decision's legal plays.
    :return: The plays that match, in the order given; none when the text is no legal
        play, or no notation at all.
    """
    wanted = _moves_named(text)
    if wanted is None:
        return ()
    return tuple(
        play
        for play in plays
        if Counter((step.from_point, step.to_point) for step in play.moves) == wanted
    )


def _point(slot: int) -> str:
    """Name a slot: a point's number, ``bar`` or ``off``."""
    return _NAMES.get(slot, str(slot))


def _moves_named(text: str) -> Counter[tuple[int, int]] | None:
    """Read the moves of a written play; ``None`` if it is not notation."""
    words = text.lower().replace(",", " ").split()
    if " ".join(words) in _NO_MOVE_WORDS:
        return Counter()
    moves: Counter[tuple[int, int]] = Counter()
    for word in words:
        counted = _REPEAT.fullmatch(word)
        if counted is None:
            return None
        named = [_slot(hop) for hop in counted["body"].split("/")]
        hops = [hop for hop in named if hop is not None]
        if len(hops) != len(named) or len(hops) < 2:  # noqa: PLR2004 (two ends)
            return None
        for start, end in pairwise(hops):
            moves[(start, end)] += int(counted["count"] or 1)
    return moves


def _slot(hop: str) -> int | None:
    """Read one end of a move: a point, ``bar`` or ``off``, perhaps starred."""
    name = hop.rstrip("*")
    if name == "bar":
        return _BAR
    if name == "off":
        return _OFF
    if name.isdecimal() and 1 <= int(name) < _BAR:
        return int(name)
    return None
