"""``CubePlayer``: a search bot's cube decisions, delegated to a strategy (spec BG-58).

A :class:`~backgammon_ai.search.SearchPolicy` values plays, and the cubeless equity it
searches on says nothing of gammons, so by itself it can only follow the baseline cube
rule. Given a :class:`CubePlayer`, it hands its two cube methods to it. The player does
the three things a strategy does not:

- it reads the match: :func:`situation_of` turns a decision request into the
  :class:`~backgammon_ai.cube.situation.CubeSituation` for the side that decides;
- it asks an evaluator for the position's chances, the five outputs of the TD network
  for the side on roll (:meth:`~backgammon_ai.td.evaluator.TDEvaluator.probabilities`),
  once for each cube decision;
- it puts the question to a :class:`~backgammon_ai.cube.strategy.CubeStrategy`, which
  knows only numbers.

Like a policy, a player keeps only its strategy and its evaluator, so a pickled copy
decides as the original (ADR-012).
"""

from collections.abc import Sequence
from typing import Protocol

from backgammon_ai.cube import Chances, ChanceValues, CubeSituation, CubeStrategy
from backgammon_ai.decisions import Action, DecisionRequest
from backgammon_ai.policy import CubeAction, DoubleResponse
from backgammon_ai.search.evaluator import Position
from backgammon_engine import Side

__all__ = ["ChanceEvaluator", "CubePlayer", "situation_of"]


class ChanceEvaluator(Protocol):
    """Gives the chances of each result for positions: the TD evaluator does."""

    __slots__ = ()

    def probabilities(self, positions: Sequence[Position]) -> Sequence[ChanceValues]:
        """Return the chances of each result for the side on roll in each position.

        :param positions: Positions of games in progress.
        :return: One set of chances for each, in order.
        """
        ...


def situation_of(request: DecisionRequest) -> CubeSituation:
    """Return the cube's situation for the side that owes ``request``.

    The cube shows its value before any double: in a request to answer a double, the
    cube has not been turned yet. In a money game the scores are left out.

    :param request: A request to roll or to answer a double.
    """
    state = request.state
    rules = state.settings
    cube = request.game.cube
    in_match = rules.length is not None
    side = request.side
    return CubeSituation(
        cube=cube.value,
        centred=cube.is_centred,
        max_cube=rules.max_cube,
        length=rules.length,
        my_score=state.score.of(side) if in_match else 0,
        their_score=state.score.of(side.opponent) if in_match else 0,
        crawford=state.crawford,
        crawford_rule=rules.crawford,
        jacoby=rules.jacoby,
    )


class CubePlayer:
    """Decides a bot's doubling cube: asks for the chances, asks the strategy.

    :param strategy: Decides whether to double and whether to take.
    :param chances: Gives the position's chances; the TD bots' evaluator.
    """

    __slots__ = ("chances", "strategy")

    def __init__(self, strategy: CubeStrategy, chances: ChanceEvaluator) -> None:
        """Keep the strategy and the evaluator."""
        self.strategy = strategy
        self.chances = chances

    def cube_action(self, request: DecisionRequest) -> CubeAction:
        """Decide, before rolling, whether to double.

        :param request: A request to roll. One that does not allow a double is
            answered with a roll, without asking the evaluator.
        :return: ``DOUBLE`` or ``ROLL``.
        """
        if Action.DOUBLE not in request.options:
            return Action.ROLL
        chances = self._chances(request, request.side)
        if self.strategy.should_double(situation_of(request), chances):
            return Action.DOUBLE
        return Action.ROLL

    def respond_double(self, request: DecisionRequest) -> DoubleResponse:
        """Take or drop the opponent's double.

        :param request: A request to answer a double; the doubler is on turn.
        :return: ``TAKE`` or ``DROP``.
        """
        doubler_chances = self._chances(request, request.side.opponent)
        if self.strategy.should_take(situation_of(request), doubler_chances.flipped()):
            return Action.TAKE
        return Action.DROP

    def _chances(self, request: DecisionRequest, roller: Side) -> Chances:
        """Return the chances of ``roller``, who is about to roll, in the position."""
        board = request.game.board
        position = Position(
            on_roll=board.counts(roller), opponent=board.counts(roller.opponent)
        )
        [values] = self.chances.probabilities([position])
        return Chances.of(values)
