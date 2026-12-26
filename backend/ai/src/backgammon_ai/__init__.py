"""Backgammon bots: the Policy and Agent contracts, and the bots built on them.

The package defines two contracts that never mix synchronous and asynchronous code
(ADR-012):

- a :class:`Policy` computes a bot's decisions synchronously, on the CPU: the arena,
  the search and training call it directly;
- an :class:`Agent` is the asynchronous seat contract that the server's matches call.

Both speak one vocabulary: :func:`pending_decision` builds the
:class:`DecisionRequest` a match awaits, a :class:`Decision` answers it, and
:func:`to_command` turns the decision into the engine's command. A policy becomes an
agent through :class:`PolicyAgent`, which runs it in a :class:`PolicyPool` of worker
processes within a deadline, with a fallback policy. :class:`RandomPolicy` is the
first bot, :class:`HeuristicPolicy`, which plays by a hand-written evaluation, the
first real one and every agent's fallback, and :class:`PubEvalPolicy`, which plays
by Tesauro's published evaluation, the benchmark of the ladder;
:func:`baseline_cube_action` and :func:`baseline_double_response` are the cube rule
the M2 policy bots share. :func:`play_notation` writes plays as text, and
:func:`find_play` finds the legal play a text names.

Every public name of the modules is importable from the package itself. The
server's application layer imports :mod:`backgammon_ai.agent` and
:mod:`backgammon_ai.decisions` instead, which leave the process machinery out. The
arena, :mod:`backgammon_ai.arena`, is the command line built on top of the package:
its names are imported from it, never from here. So are those of the n-ply search,
:mod:`backgammon_ai.search`, and of its evaluators, :mod:`backgammon_ai.evaluators`,
packages of their own built on the policies.

>>> import random
>>> from backgammon_engine import CreateMatch, Dice, MatchDecider, MatchSettings
>>> from backgammon_engine import SeatId, StartGame
>>> decider = MatchDecider()
>>> settings = MatchSettings(length=1, crawford=False, jacoby=False)
>>> create = CreateMatch(settings=settings, white=SeatId("a"), black=SeatId("b"))
>>> state = decider.fold(decider.decide(None, create))
>>> state = decider.fold(decider.decide(state, StartGame(opening=Dice(4, 2))), state)
>>> request = pending_decision(state)
>>> request.kind, request.side, len(request.plays)
(<DecisionKind.PLAY: 'play'>, <Side.WHITE: 'white'>, 18)
>>> request.allows(policy_decision(RandomPolicy(random.Random(1)), request))
True
"""

from importlib.metadata import version

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import (
    Action,
    Comment,
    CommentKind,
    Decision,
    DecisionKind,
    DecisionRequest,
    check_decision,
    forced_decision,
    pending_decision,
    to_command,
)
from backgammon_ai.errors import (
    AiError,
    DeadlineExceededError,
    InvalidConfigurationError,
    InvalidDecisionError,
    InvalidRequestError,
    NotationError,
    PolicyFailedError,
    PolicyPoolError,
    PoolClosedError,
    WorkerLostError,
)
from backgammon_ai.notation import find_play, play_notation
from backgammon_ai.policies import (
    Features,
    HeuristicPolicy,
    PubEvalPolicy,
    RandomPolicy,
    baseline_cube_action,
    baseline_double_response,
    features,
    in_contact,
    keith_count,
    shots,
    wastage,
)
from backgammon_ai.policy import CubeAction, DoubleResponse, Policy, policy_decision
from backgammon_ai.policy_agent import PolicyAgent
from backgammon_ai.pool import PolicyPool, PoolLoad
from backgammon_ai.resignation import answer_resignation, best_reachable_level

__all__ = [
    "Action",
    "Agent",
    "AiError",
    "Comment",
    "CommentKind",
    "CubeAction",
    "DeadlineExceededError",
    "Decision",
    "DecisionKind",
    "DecisionRequest",
    "DoubleResponse",
    "Features",
    "HeuristicPolicy",
    "InvalidConfigurationError",
    "InvalidDecisionError",
    "InvalidRequestError",
    "NotationError",
    "Policy",
    "PolicyAgent",
    "PolicyFailedError",
    "PolicyPool",
    "PolicyPoolError",
    "PoolClosedError",
    "PoolLoad",
    "PubEvalPolicy",
    "RandomPolicy",
    "WorkerLostError",
    "__version__",
    "answer_resignation",
    "baseline_cube_action",
    "baseline_double_response",
    "best_reachable_level",
    "check_decision",
    "features",
    "find_play",
    "forced_decision",
    "in_contact",
    "keith_count",
    "pending_decision",
    "play_notation",
    "policy_decision",
    "shots",
    "to_command",
    "wastage",
]

__version__: str = version("backgammon-ai")
