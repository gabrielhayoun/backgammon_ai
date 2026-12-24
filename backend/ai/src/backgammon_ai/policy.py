"""The ``Policy`` contract: a bot's decisions, computed synchronously (ADR-012).

A policy answers three questions, each about a request built by
:func:`~backgammon_ai.decisions.pending_decision`: which play to make, whether to
double before rolling, and whether to take or drop a double. It runs on the CPU
without waiting on anything, so the arena, the search and training call it directly,
and the server runs it in the process pool, through
:class:`~backgammon_ai.policy_agent.PolicyAgent`.

:func:`policy_decision` is how a policy bot answers any request: it settles forced
decisions and resignation answers itself, asks the policy everything else, and
checks the answer. It is also what the pool's workers run.

Policies are values. A worker decides with a copy of the policy, so a policy must be
picklable, and its decisions may depend only on its configuration and the request:
state it changed while deciding would be lost.
"""

from typing import Literal, Protocol

from backgammon_ai.decisions import (
    Action,
    Decision,
    DecisionKind,
    DecisionRequest,
    check_decision,
    forced_decision,
)
from backgammon_ai.resignation import answer_resignation
from backgammon_engine import PlayId

__all__ = ["CubeAction", "DoubleResponse", "Policy", "policy_decision"]

type CubeAction = Literal[Action.DOUBLE, Action.ROLL]
"""A policy's answer before rolling: double, or roll without doubling."""

type DoubleResponse = Literal[Action.TAKE, Action.DROP]
"""A policy's answer to the opponent's double: take or drop."""


class Policy(Protocol):
    """A bot's decisions, computed synchronously on the CPU.

    A policy is asked only when there is a real choice: never for a forced decision
    (a single legal play, or a roll when the cube may not be turned), and never to
    answer a resignation offer, which every policy bot answers by the same rule
    (:mod:`backgammon_ai.resignation`). It must be picklable and stateless.

    Implementations may subclass the protocol explicitly, so that the type checker
    checks each method where the class is defined, or simply provide the methods.
    """

    __slots__ = ()

    def choose_play(self, request: DecisionRequest) -> PlayId:
        """Return the id of the play to make: an index into ``request.plays``.

        :param request: A request to play, with at least two legal plays.
        """
        ...

    def cube_action(self, request: DecisionRequest) -> CubeAction:
        """Decide, at the start of the turn, whether to double before rolling.

        :param request: A request to roll, in which the side may double.
        """
        ...

    def respond_double(self, request: DecisionRequest) -> DoubleResponse:
        """Take or drop the double the opponent offers.

        :param request: A request to respond to a double.
        """
        ...


def policy_decision(policy: Policy, request: DecisionRequest) -> Decision:
    """Return the decision that ``policy`` makes for ``request``.

    A forced decision is returned without asking the policy, and so is the answer to
    a resignation offer (:func:`~backgammon_ai.resignation.answer_resignation`).
    Every other request goes to the matching method, and its answer must be one the
    request allows.

    :param policy: The policy that decides.
    :param request: The decision to make.
    :return: A decision that ``request`` allows.
    :raises InvalidDecisionError: If the policy's answer is not allowed: a play id
        out of range, or the wrong action.

    >>> from backgammon_ai.decisions import pending_decision
    >>> from backgammon_ai.policies import RandomPolicy
    >>> from backgammon_engine import CreateMatch, Dice, MatchDecider, MatchSettings
    >>> from backgammon_engine import SeatId, StartGame
    >>> import random
    >>> decider = MatchDecider()
    >>> settings = MatchSettings(length=1, crawford=False, jacoby=False)
    >>> create = CreateMatch(settings=settings, white=SeatId("a"), black=SeatId("b"))
    >>> state = decider.fold(decider.decide(None, create))
    >>> state = decider.fold(
    ...     decider.decide(state, StartGame(opening=Dice(3, 1))), state
    ... )
    >>> request = pending_decision(state)
    >>> decision = policy_decision(RandomPolicy(random.Random(7)), request)
    >>> decision.action, request.allows(decision)
    (<Action.PLAY: 'play'>, True)
    """
    forced = forced_decision(request)
    if forced is not None:
        return forced
    match request.kind:
        case DecisionKind.ROLL:
            decision = Decision(action=policy.cube_action(request))
        case DecisionKind.PLAY:
            decision = Decision(action=Action.PLAY, play_id=policy.choose_play(request))
        case DecisionKind.RESPOND_DOUBLE:
            decision = Decision(action=policy.respond_double(request))
        case _:
            decision = answer_resignation(request)
    check_decision(request, decision)
    return decision
