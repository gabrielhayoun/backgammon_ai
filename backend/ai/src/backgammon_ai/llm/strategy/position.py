"""Describe the position on roll, to look up strategy notes for it (BG-86).

:func:`describe` reads a play request and gives a :class:`PositionDescription`: the
game phase, the pip counts, each side's blots, made points and bar, the anchors and
the checkers back, the home board and the longest prime of each side, and whether a
legal play hits. Everything is in the numbering of the side to play, as the prompt
is: its points run from 24, where its back checkers start, down to 1; the bar is
point 25 and the opponent's bar point 0.

:meth:`PositionDescription.keywords` turns the description into the words the
retriever looks for, in the corpus's own vocabulary.

>>> from backgammon_ai.decisions import pending_decision
>>> from backgammon_engine import CreateMatch, Dice, MatchDecider, MatchSettings
>>> from backgammon_engine import SeatId, StartGame
>>> decider = MatchDecider()
>>> settings = MatchSettings(length=None, crawford=False, jacoby=False, max_cube=1)
>>> create = CreateMatch(settings=settings, white=SeatId("a"), black=SeatId("b"))
>>> state = decider.fold(decider.decide(None, create))
>>> state = decider.fold(decider.decide(state, StartGame(opening=Dice(6, 1))), state)
>>> request = pending_decision(state)
>>> assert request is not None
>>> description = describe(request)
>>> description.phase, description.roll, description.first_move
('opening', '6-1', True)
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final, Literal

from backgammon_ai.decisions import DecisionRequest
from backgammon_engine import BAR, OFF, POINTS, Dice, pip_count

__all__ = ["PositionDescription", "describe", "roll_name"]

type GamePhase = Literal["opening", "contact", "race", "bear-off"]
"""The game phase: the first moves, the fight, the pure race, the bear-off."""

_OPENING_PIPS: Final = 145
"""Both sides still count at least this many pips in the opening: the start is 167."""

_HOME: Final = 6
"""Home board points run 1 to 6."""

_FIRST_OPPONENT_HOME: Final = 19
"""The opponent's home board is the mover's points 19 to 24."""

_ROLL_WEIGHT: Final = 4
"""An opening roll counts this many times in the query: it must lead."""

_DEEPEST: Final = 24
"""The mover's 24-point: where its back checkers start."""

_MADE: Final = 2
"""A point is made with this many checkers."""

_LOW_PRIME: Final = 3
_STRONG_BOARD: Final = 3
_BACK_GAME: Final = 2
_MANY_BACK: Final = 3
_TRAPPED_BY: Final = 4
"""Thresholds: a prime worth the word, a board that matters, two anchors, and the
checkers back that need to escape."""


@dataclass(frozen=True, slots=True, kw_only=True)
class PositionDescription:
    """What the notes' search needs to know about a position, in the mover's numbering.

    :param phase: ``opening``, ``contact``, ``race`` or ``bear-off``.
    :param roll: The dice, the higher first (``6-1``); empty without dice.
    :param first_move: Whether both sides are still at the starting position.
    :param reply: Whether the mover is at the starting position and the opponent has
        moved: the answer to an opening play.
    :param pips: The mover's pip count.
    :param opponent_pips: The opponent's.
    :param blots: The points of the mover's single checkers, the highest first.
    :param opponent_blots: The same for the opponent, in the mover's numbering.
    :param points: The mover's made points (two or more checkers), highest first.
    :param opponent_points: The opponent's made points, in the mover's numbering.
    :param anchors: The mover's made points in the opponent's home board (19 to 24).
    :param on_bar: The mover's checkers on the bar.
    :param opponent_on_bar: The opponent's.
    :param borne_off: The mover's checkers borne off.
    :param opponent_borne_off: The opponent's.
    :param back: The mover's checkers in the opponent's home board or on the bar.
    :param opponent_back: The opponent's checkers in the mover's home board or on
        the bar.
    :param home_points: How many points of its home board the mover holds.
    :param opponent_home_points: How many the opponent holds of its own.
    :param prime: The mover's longest run of consecutive made points.
    :param opponent_prime: The opponent's.
    :param hit: Whether one of the legal plays hits a blot.
    :param contact: Whether the two sides can still hit each other.
    """

    phase: GamePhase
    roll: str
    first_move: bool
    reply: bool
    pips: int
    opponent_pips: int
    blots: tuple[int, ...]
    opponent_blots: tuple[int, ...]
    points: tuple[int, ...]
    opponent_points: tuple[int, ...]
    anchors: tuple[int, ...]
    on_bar: int
    opponent_on_bar: int
    borne_off: int
    opponent_borne_off: int
    back: int
    opponent_back: int
    home_points: int
    opponent_home_points: int
    prime: int
    opponent_prime: int
    hit: bool
    contact: bool

    def keywords(self) -> tuple[str, ...]:
        """Return the words to look for, a word repeated to weigh it more.

        They are the corpus's own words: the roll, the phase, ``hit``, ``blot``,
        ``anchor``, ``prime``, ``race``, ``gammon`` and their kin. A race has only the
        words of the race, and a bear-off those of the bear-off, with a blot's when
        contact remains.
        """
        words: list[str] = [*_phase_words(self), *_roll_words(self)]
        if self.phase in ("opening", "contact"):
            words += _fight_words(self)
            words += _structure_words(self)
        elif self.phase == "race" or not self.contact:
            words += _race_words(self)
        return tuple(words)


def _phase_words(position: PositionDescription) -> list[str]:
    """Return the words of the phase."""
    match position.phase:
        case "opening":
            return ["opening", "aims", "aims", "aims"]
        case "race":
            return ["race", "pip", "count", "racing", "efficiently", "bearing"]
        case "bear-off" if position.contact:
            return [
                *("bear", "off", "safely", "against", "contact", "blot", "shots"),
                *("clearing", "odd", "even"),
            ]
        case "bear-off":
            return ["bear-off", "bear", "off", "without", "contact", "gaps"]
        case _:
            return ["contact", "points", "builders"]


def _roll_words(position: PositionDescription) -> list[str]:
    """Return the roll, weighted, in an opening move, and a reply's own words."""
    words: list[str] = []
    if position.roll and (position.first_move or position.reply):
        words += [position.roll] * _ROLL_WEIGHT
        if position.roll[0] == position.roll[-1]:
            words += ["doubles"] * _ROLL_WEIGHT
    if position.reply:
        words += ["replying", "opponent", "play"]
    return words


def _fight_words(position: PositionDescription) -> list[str]:
    """Return the words of hitting, blots and the bar."""
    words: list[str] = []
    if position.hit:
        words += ["hit", "hitting", "tempo", "return", "shots"]
    if position.blots:
        words += ["blot", "blots", "shots", "safe"]
    if position.opponent_blots:
        words += ["attack", "blot"]
    if position.opponent_on_bar:
        words += ["blitz", "bar", "closeout", "tempo", "board"]
    if position.on_bar:
        words += ["bar", "entering", "board", "gammon"]
    return words


def _structure_words(position: PositionDescription) -> list[str]:
    """Return the words of anchors, back checkers and primes."""
    words: list[str] = []
    if position.anchors:
        words += ["anchor", "anchors", "holding", "game"]
    if len(position.anchors) >= _BACK_GAME:
        words += ["back", "game", "timing"]
    if position.prime >= _LOW_PRIME:
        words += ["prime", "priming", "building"]
    if position.back >= _MANY_BACK or position.opponent_prime >= _TRAPPED_BY:
        words += ["escaping", "escape", "trapped", "prime", "back", "checkers"]
    if position.home_points >= _STRONG_BOARD and position.opponent_back:
        words += ["blitz", "closeout", "gammon", "board"]
    if position.opponent_home_points >= _STRONG_BOARD and position.back:
        words += ["gammon", "saving", "board", "strong", "danger"]
    return words


def _race_words(position: PositionDescription) -> list[str]:
    """Return who leads the race, in words."""
    if position.pips < position.opponent_pips:
        return ["ahead", "leader", "lead"]
    if position.pips > position.opponent_pips:
        return ["behind", "deficit"]
    return []


def describe(request: DecisionRequest) -> PositionDescription:
    """Describe the position a play request asks about, from the mover's side.

    :param request: A request to play, with its dice and legal plays.
    :return: The description.
    """
    game = request.game
    board = game.board
    side = request.side
    mine = board.counts(side)
    theirs = board.counts(side.opponent)
    # The opponent's checkers in the mover's numbering: its bar is the mover's point 0.
    others = {25 - point: theirs[point] for point in POINTS if theirs[point]}
    others_bar = theirs[BAR]
    start = board.variant.start_layout
    mine_start = tuple(mine) == tuple(start)
    theirs_start = tuple(theirs) == tuple(start)
    pips = pip_count(board, side)
    opponent_pips = pip_count(board, side.opponent)
    rear = BAR if mine[BAR] else max((p for p in POINTS if mine[p]), default=OFF)
    opponent_rear = 0 if others_bar else min(others, default=BAR)
    contact = rear > opponent_rear
    opening = pips >= _OPENING_PIPS and opponent_pips >= _OPENING_PIPS
    # The two back checkers of the start are no anchor: that word is for a point made
    # on purpose, so the 24-point counts only once the opening is over.
    anchors = tuple(
        p
        for p in sorted(POINTS, reverse=True)
        if mine[p] >= _MADE
        and p >= _FIRST_OPPONENT_HOME
        and not (opening and p == _DEEPEST)
    )
    return PositionDescription(
        phase=_phase(
            rear=rear,
            contact=contact,
            opening=opening,
        ),
        roll=roll_name(game.dice),
        first_move=mine_start and theirs_start,
        reply=mine_start and not theirs_start,
        pips=pips,
        opponent_pips=opponent_pips,
        blots=tuple(p for p in sorted(POINTS, reverse=True) if mine[p] == 1),
        opponent_blots=tuple(
            sorted((p for p, n in others.items() if n == 1), reverse=True)
        ),
        points=tuple(p for p in sorted(POINTS, reverse=True) if mine[p] >= _MADE),
        opponent_points=tuple(
            sorted((p for p, n in others.items() if n >= _MADE), reverse=True)
        ),
        anchors=anchors,
        on_bar=mine[BAR],
        opponent_on_bar=others_bar,
        borne_off=mine[OFF],
        opponent_borne_off=theirs[OFF],
        back=mine[BAR] + sum(mine[p] for p in POINTS if p >= _FIRST_OPPONENT_HOME),
        opponent_back=others_bar + sum(n for p, n in others.items() if p <= _HOME),
        home_points=sum(mine[p] >= _MADE for p in POINTS if p <= _HOME),
        opponent_home_points=sum(
            n >= _MADE for p, n in others.items() if p >= _FIRST_OPPONENT_HOME
        ),
        prime=_longest_run(p for p in POINTS if mine[p] >= _MADE),
        opponent_prime=_longest_run(p for p, n in others.items() if n >= _MADE),
        hit=any(move.hit for play in request.plays for move in play.moves),
        contact=contact,
    )


def roll_name(dice: Dice | None) -> str:
    """Write a roll the way the corpus does, the higher die first.

    >>> roll_name(Dice(1, 6))
    '6-1'

    :param dice: The dice; ``None`` when there are none.
    :return: ``6-1``; empty without dice.
    """
    if dice is None:
        return ""
    high, low = sorted((dice.first, dice.second), reverse=True)
    return f"{high}-{low}"


def _phase(*, rear: int, contact: bool, opening: bool) -> GamePhase:
    """Tell the phase.

    The bear-off once every checker is home, else the race, the opening or the fight.
    """
    if rear <= _HOME:
        return "bear-off"
    if not contact:
        return "race"
    return "opening" if opening else "contact"


def _longest_run(points: Iterable[int]) -> int:
    """Return the length of the longest run of consecutive point numbers."""
    best = run = 0
    previous: int | None = None
    for point in sorted(points):
        run = run + 1 if previous is not None and point == previous + 1 else 1
        best = max(best, run)
        previous = point
    return best
