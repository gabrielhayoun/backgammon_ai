"""Backgammon notation: plays written as text, and the legal play a text names.

A play is written one checker move per die, in the order of
:func:`~backgammon_engine.movegen.fast.legal_plays`, as the engine's tests and golden
positions write them:

- a move is its start and its end, in the mover's own numbering: ``13/7``;
- ``bar`` starts a move from the bar, and ``off`` ends a bear-off: ``bar/22``,
  ``6/off``;
- ``*`` marks a move that hits a blot: ``13/7*``;
- a bear-off that uses a die higher than its distance shows the die: ``2/off(6)``.

:func:`find_play` reads text back, but only by matching it against the legal plays
it is given: it applies no move to a board, so no rule is written twice (ADR-003).
"""

import re
from collections import Counter
from collections.abc import Iterable, Sequence
from itertools import pairwise
from typing import Final

from backgammon_ai.errors import NotationError
from backgammon_engine import BAR, OFF, CheckerMove, Play, PlayId

__all__ = ["find_play", "play_notation"]

type _Move = tuple[int, int]
"""A move as text writes it: its start and its end, 25 for the bar and 0 for off."""

_POINT: Final = re.compile(r"(bar|off|\d+)(?:\*|\(\d+\))*")
"""A point of a move: ``bar``, ``off`` or a number, perhaps marked with hits and a
die, which matching ignores."""

_HIGHEST_POINT: Final = 24
"""The points are numbered 1 to 24, in the mover's own numbering."""

_SEPARATORS: Final = re.compile(r"[\s,]+")
"""What separates the moves of a play: spaces or commas."""


def play_notation(play: Play) -> str:
    """Write ``play`` in backgammon notation, one move per die.

    :param play: The play, such as one of the legal plays of a roll.
    :return: Its moves, separated by spaces; an empty string for the empty play.

    >>> from backgammon_engine import Dice, Side, legal_plays, starting_board
    >>> plays = legal_plays(starting_board(), Side.WHITE, Dice(6, 1))
    >>> [play_notation(play) for play in plays][:4]
    ['24/18 24/23', '24/18 8/7', '24/18 6/5', '24/23 13/7']
    """
    return " ".join(_move_notation(move) for move in play.moves)


def _move_notation(move: CheckerMove) -> str:
    """Write one checker move: ``13/7``, ``bar/22*``, ``2/off(6)``."""
    start = "bar" if move.from_point == BAR else str(move.from_point)
    end = "off" if move.to_point == OFF else str(move.to_point)
    hit = "*" if move.hit else ""
    die = f"({move.die})" if move.from_point - move.to_point != move.die else ""
    return f"{start}/{end}{hit}{die}"


def find_play(text: str, plays: Sequence[Play]) -> PlayId:
    """Return the id of the one play among ``plays`` that ``text`` writes.

    The text is read leniently:

    - the moves may come in any order, separated by spaces or commas, in any case;
    - hit marks and dice in parentheses are optional, and ignored;
    - one checker's moves may be chained, ``24/18/13``, or joined, ``24/13``.

    The text is matched by its net movement (for each point, the checkers that arrive
    minus those that leave) against each play's. A joined move can match two plays
    that go by different points, one of them hitting on the way; the text's exact
    moves then decide, and when they cannot, the error names the candidates.

    :param text: What a person typed.
    :param plays: The legal plays, in the order of their ids.
    :return: The id of the play the text names: its index in ``plays``.
    :raises NotationError: If the text is not written in notation, if no play has
        its moves, or if several have them.

    >>> from backgammon_engine import Dice, Side, legal_plays, starting_board
    >>> plays = legal_plays(starting_board(), Side.WHITE, Dice(6, 1))
    >>> play_notation(plays[find_play("8/7, 13/7", plays)])
    '13/7 8/7'
    """
    moves = _read(text)
    flow = _flow(moves)
    matches = [index for index, play in enumerate(plays) if _flow(_moves(play)) == flow]
    shown = " ".join(text.split())
    if not matches:
        msg = f"no legal play moves {shown}"
        raise NotationError(msg)
    if len(matches) > 1:
        typed = sorted(moves)
        exact = [index for index in matches if sorted(_moves(plays[index])) == typed]
        if len(exact) == 1:
            return PlayId(exact[0])
        candidates = [play_notation(plays[index]) for index in matches]
        msg = (
            f"{shown} could be {_listed(candidates)}: write the points in between, "
            "or type the play's number"
        )
        raise NotationError(msg)
    return PlayId(matches[0])


def _read(text: str) -> list[_Move]:
    """Return the moves ``text`` writes, a chain ``a/b/c`` giving ``a/b`` and ``b/c``.

    :raises NotationError: If a part of the text is not a move.
    """
    tokens = [token for token in _SEPARATORS.split(text.lower()) if token]
    if not tokens:
        msg = "an empty text names no play: write its moves, as in 13/7 8/7"
        raise NotationError(msg)
    moves: list[_Move] = []
    for token in tokens:
        points = [_point(part, token) for part in token.split("/")]
        if len(points) == 1:
            msg = (
                f"{token} is not a move: join its start and end with a slash, as in "
                "13/7"
            )
            raise NotationError(msg)
        for start, end in pairwise(points):
            _check_move(start, end, token)
            moves.append((start, end))
    return moves


def _point(part: str, token: str) -> int:
    """Return the slot that one part of a move names: 25 for the bar, 0 for off.

    :raises NotationError: If the part is not a point.
    """
    found = _POINT.fullmatch(part)
    if found is None:
        msg = (
            f"{token} is not a move: each point is bar, off or a number from 1 to "
            "24, and slashes join them, as in 13/7"
        )
        raise NotationError(msg)
    name = found.group(1)
    if name == "bar":
        return BAR
    if name == "off":
        return OFF
    number = int(name)
    if not 1 <= number <= _HIGHEST_POINT:
        msg = f"{token} names point {number}, but the points are numbered 1 to 24"
        raise NotationError(msg)
    return number


def _check_move(start: int, end: int, token: str) -> None:
    """Raise :class:`NotationError` unless the move is written the way moves go.

    A move goes from the bar or a point, to a lower point or off the board.
    """
    if start == OFF:
        msg = f"{token} starts a move off the board, but off only ends a move"
        raise NotationError(msg)
    if end == BAR:
        msg = f"{token} ends a move on the bar, but bar only starts a move"
        raise NotationError(msg)
    if end >= start:
        msg = (
            f"{token} moves backwards, but a checker moves from a higher point to a "
            "lower one"
        )
        raise NotationError(msg)


def _moves(play: Play) -> list[_Move]:
    """Return the start and the end of each of ``play``'s moves."""
    return [(move.from_point, move.to_point) for move in play.moves]


def _flow(moves: Iterable[_Move]) -> dict[int, int]:
    """Return the net movement of ``moves``: arrivals minus departures, per slot.

    Slots where as many checkers arrive as leave are left out, so a chain and its
    joined form have the same flow: ``24/18 18/13`` and ``24/13`` both give
    ``{24: -1, 13: 1}``.
    """
    flow: Counter[int] = Counter()
    for start, end in moves:
        flow[start] -= 1
        flow[end] += 1
    return {slot: count for slot, count in flow.items() if count}


def _listed(texts: Sequence[str]) -> str:
    """Join ``texts`` for a message: ``a or b``, ``a, b or c``."""
    return f"{', '.join(texts[:-1])} or {texts[-1]}"
