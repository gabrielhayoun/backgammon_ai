"""How policy bots answer resignation offers (ADR-012).

A side may offer to resign on its turn, conceding the game at a level: a single game,
a gammon or a backgammon. The ``Policy`` interface has no method for the answer,
because no policy can judge it before the TD network estimates gammon chances (M4).
Every policy bot answers by one rule instead, which needs no policy:

    Accept an offer worth at least as much as the most the bot could still win by
    playing on, with the cube as it stands; in a match, count only the points the bot
    still needs. Otherwise reject it.

Accepting then always gives at least the best result the board still allows, so the
bot never accepts less than it could win. The most it could still win comes from the
board alone (:func:`best_reachable_level`), so the rule is cheap and deterministic.
Policy bots never offer to resign themselves.
"""

from typing import Final

from backgammon_ai.decisions import Action, Decision, DecisionRequest
from backgammon_ai.errors import InvalidRequestError
from backgammon_engine import (
    BAR,
    OFF,
    POINTS,
    Board,
    Counts,
    Side,
    WinLevel,
    game_points,
    opposite,
)

__all__ = ["answer_resignation", "best_reachable_level"]

_HOME_POINTS: Final = 6
"""A side's home board is its points 1 to 6."""

_WINNERS_HOME: Final = tuple(opposite(point) for point in POINTS[:_HOME_POINTS])
"""The winner's home board, in the loser's numbering: the loser's points 24 to 19."""

_OPPOSITE_SUM: Final = 25
"""A point's two numbers add up to 25: my point ``p`` is my opponent's ``25 - p``."""


def best_reachable_level(board: Board, winner: Side) -> WinLevel:
    """Return the most ``winner`` could still win the game by, from ``board`` alone.

    - A single game, once the loser has borne off a checker: a gammon is gone.
    - A backgammon, while the loser has a checker on the bar or in the winner's home
      board, or while the two sides are still in contact, since a hit could still
      send a checker of the loser back.
    - A gammon otherwise: the sides have passed each other, and the loser's
      checkers can only move on toward its home.

    It is an upper bound, not a forecast: a level is reachable when no rule rules it
    out. Once the winner has borne off its last checker, it is the level won.

    :param board: The position.
    :param winner: The side whose win is measured.
    :return: The highest level still possible.

    >>> from backgammon_engine import counts_from
    >>> race = Board(white=counts_from({0: 10, 1: 5}), black=counts_from({6: 15}))
    >>> best_reachable_level(race, Side.WHITE)
    <WinLevel.GAMMON: 'gammon'>
    """
    loser = board.counts(winner.opponent)
    if loser[OFF] > 0:
        return WinLevel.SINGLE
    if (
        loser[BAR] > 0
        or any(loser[point] > 0 for point in _WINNERS_HOME)
        or _in_contact(board, winner)
    ):
        return WinLevel.BACKGAMMON
    return WinLevel.GAMMON


def answer_resignation(request: DecisionRequest) -> Decision:
    """Accept or reject the resignation ``request`` asks about, by the rule above.

    The offer and the best reachable level are both valued with
    :func:`~backgammon_engine.match.scoring.game_points`: the cube's value times the
    level's multiplier, or the cube's value alone under the Jacoby rule while the
    cube is centred. In a match, both are capped at the points the answering side
    needs to win the match, so an offer that wins the match is always accepted.

    :param request: A request to respond to a resignation offer.
    :return: ``ACCEPT`` or ``REJECT``.
    :raises InvalidRequestError: If no resignation is offered.
    """
    state = request.state
    level = state.resignation
    if level is None:
        msg = f"no resignation is offered: this is a {request.kind.value} decision"
        raise InvalidRequestError(msg)
    game = request.game
    side = request.side
    best = best_reachable_level(game.board, side)
    offered = game_points(state.settings, game.cube, level)
    reachable = game_points(state.settings, game.cube, best)
    length = state.settings.length
    if length is not None:
        needed = length - state.score.of(side)
        offered, reachable = min(offered, needed), min(reachable, needed)
    return Decision(action=Action.ACCEPT if offered >= reachable else Action.REJECT)


def _in_contact(board: Board, winner: Side) -> bool:
    """Tell whether a checker of one side still has the other's checkers ahead of it.

    Each side's rearmost checker, counted in its own numbering (the bar is 25), is
    on the same point as ``25 -`` that number in the other's: the sides are in
    contact while the two numbers add up to more than 25.
    """
    winners = _rearmost(board.counts(winner))
    losers = _rearmost(board.counts(winner.opponent))
    return winners + losers > _OPPOSITE_SUM


def _rearmost(counts: Counts) -> int:
    """Return the furthest slot from home that holds a checker; 0 if none does."""
    return max((slot for slot in (*POINTS, BAR) if counts[slot] > 0), default=OFF)
