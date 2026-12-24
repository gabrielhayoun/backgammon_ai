"""The baseline cube rule of the M2 policy bots, until the cube strategy of M4.

Neither the heuristic bot (BG-32) nor PubEval (BG-33) can judge the cube: their
evaluations rank plays, but estimate no winning or gammon chances. Tesauro said as much
of PubEval, which "can only be used for move selection, not doubling decisions". Until
the TD network's ``CubeStrategy`` arrives (M4), both bots follow the rule below, which
needs no evaluation:

    Never double; take every double.

It is the random bot's rule too, so every game is decided on the board. The two
functions take the whole request, so a richer baseline can replace them without
changing their callers. BG-32's spec owns the rule, which the blueprint left open;
BG-33 put it here so that both bots share one. Resignation offers are answered by the
rule every policy bot shares (:mod:`backgammon_ai.resignation`).
"""

from backgammon_ai.decisions import Action, DecisionRequest
from backgammon_ai.policy import CubeAction, DoubleResponse

__all__ = ["baseline_cube_action", "baseline_double_response"]


def baseline_cube_action(request: DecisionRequest) -> CubeAction:  # noqa: ARG001
    """Never double: roll.

    :param request: A request to roll, in which the side may double.
    :return: ``ROLL``.
    """
    return Action.ROLL


def baseline_double_response(request: DecisionRequest) -> DoubleResponse:  # noqa: ARG001
    """Take every double.

    :param request: A request to respond to a double.
    :return: ``TAKE``.
    """
    return Action.TAKE
