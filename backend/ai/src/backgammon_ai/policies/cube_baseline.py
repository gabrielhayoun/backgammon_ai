"""The baseline cube rule that the M2 policy bots share (spec BG-32, Q003).

Before the TD network can estimate winning and gammon chances (M4), no built-in bot
can judge a double in a middle game. Both M2 policy bots, Heuristic and PubEval,
follow this one rule until M4's ``CubeStrategy`` replaces it: double only in a race
that is clearly won, take unless a race is lost, and never make a cube decision that
a match score makes absurd.

**Doubling**, by the side on roll (:func:`baseline_cube_action`):

1. In a match, never when a single win at the current cube already gives the side
   the match: a double could only help the opponent.
2. In a match, at once when a single win already gives the opponent the match (the
   trailer after the Crawford game): the double costs nothing.
3. Otherwise only in a pure race, by the Keith count: double when the roller's count
   plus a seventh exceeds the opponent's by at most 4 pips, and redouble, with the
   cube already its own, by at most 3.

**Answering a double** (:func:`baseline_double_response`):

1. In a match, take when a drop would give the doubler the match.
2. In contact, take: the bot never gives up a game it could still win.
3. In a pure race, take when the doubler's count plus a seventh exceeds the taker's by
   at least 2 pips, and drop otherwise.

The Keith count (:func:`~backgammon_ai.policies.race.keith_count`) is a pip count
adjusted for wastage; its margins are money-play rules, kept in matches too.
"""

from typing import Final

from backgammon_ai.decisions import Action, DecisionRequest
from backgammon_ai.policies.race import in_contact, keith_count
from backgammon_ai.policy import CubeAction, DoubleResponse
from backgammon_engine import Counts, WinLevel, game_points

__all__ = ["baseline_cube_action", "baseline_double_response"]

_SEVENTHS: Final = 7
"""The rule compares counts in sevenths of a pip, so that the roller's added seventh
stays a whole number: ``8R - 7O`` is seven times ``R * 8/7 - O``."""

_DOUBLE_MARGIN: Final = 4
"""Pips: the roller doubles a centred cube when its count plus a seventh exceeds the
opponent's by at most this."""

_REDOUBLE_MARGIN: Final = 3
"""Pips: the roller redoubles a cube it owns when its count plus a seventh exceeds the
opponent's by at most this."""

_TAKE_MARGIN: Final = 2
"""Pips: a double is taken when the doubler's count plus a seventh exceeds the
taker's by at least this."""


def baseline_cube_action(request: DecisionRequest) -> CubeAction:
    """Decide whether the side on roll doubles, by the baseline rule.

    :param request: A request to roll. A request that does not allow a double is
        answered with a roll.
    :return: ``DOUBLE`` or ``ROLL``.
    """
    if Action.DOUBLE not in request.options:
        return Action.ROLL
    state = request.state
    game = request.game
    side = request.side
    length = state.settings.length
    if length is not None:
        single = game_points(state.settings, game.cube, WinLevel.SINGLE)
        if length - state.score.of(side) <= single:
            return Action.ROLL
        if length - state.score.of(side.opponent) <= single:
            return Action.DOUBLE
    mine = game.board.counts(side)
    theirs = game.board.counts(side.opponent)
    if in_contact(mine, theirs):
        return Action.ROLL
    margin = _DOUBLE_MARGIN if game.cube.is_centred else _REDOUBLE_MARGIN
    if _sevenths_over(mine, theirs) <= margin * _SEVENTHS:
        return Action.DOUBLE
    return Action.ROLL


def baseline_double_response(request: DecisionRequest) -> DoubleResponse:
    """Decide whether to take the opponent's double, by the baseline rule.

    :param request: A request to answer a double. The side on turn has doubled; the
        side that answers is ``request.side``.
    :return: ``TAKE`` or ``DROP``.
    """
    state = request.state
    game = request.game
    taker = request.side
    doubler = taker.opponent
    length = state.settings.length
    if length is not None:
        dropped = game_points(state.settings, game.cube, WinLevel.SINGLE)
        if length - state.score.of(doubler) <= dropped:
            return Action.TAKE
    mine = game.board.counts(taker)
    theirs = game.board.counts(doubler)
    if in_contact(mine, theirs):
        return Action.TAKE
    if _sevenths_over(theirs, mine) >= _TAKE_MARGIN * _SEVENTHS:
        return Action.TAKE
    return Action.DROP


def _sevenths_over(roller: Counts, other: Counts) -> int:
    """Return how far the roller's count plus a seventh exceeds the other side's.

    Both are Keith counts; the result is in sevenths of a pip, negative when the
    roller's falls short.
    """
    return (_SEVENTHS + 1) * keith_count(roller) - _SEVENTHS * keith_count(other)
