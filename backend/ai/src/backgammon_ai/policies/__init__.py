"""The built-in policies: the bots that implement the ``Policy`` contract.

- :class:`RandomPolicy` plays at random, the bottom rung of the ladder.
- :class:`HeuristicPolicy` plays the play a hand-written evaluation scores best
  (:mod:`~backgammon_ai.policies.heuristic`); it is also every agent's fallback.
- :class:`PubEvalPolicy` plays the play Tesauro's published PubEval scores best
  (:mod:`~backgammon_ai.policies.pubeval`), the benchmark of the ladder.
- :mod:`~backgammon_ai.policies.cube_baseline` holds the cube rule the M2 policy bots
  share until the TD network's cube strategy (M4), and
  :mod:`~backgammon_ai.policies.race` the race measures it reads.

The n-ply search (M3) builds on them in :mod:`backgammon_ai.search`, with the
evaluators of :mod:`backgammon_ai.evaluators`; the TD-Gammon network (M4) follows.

>>> import random
>>> from backgammon_ai.policy import Policy
>>> policy: Policy = RandomPolicy(random.Random(1))
>>> policy = HeuristicPolicy()
>>> benchmark: Policy = PubEvalPolicy()
"""

from backgammon_ai.policies.cube_baseline import (
    baseline_cube_action,
    baseline_double_response,
)
from backgammon_ai.policies.heuristic import (
    Features,
    HeuristicPolicy,
    features,
    shots,
)
from backgammon_ai.policies.pubeval import PubEvalPolicy
from backgammon_ai.policies.race import in_contact, keith_count, wastage
from backgammon_ai.policies.random_policy import RandomPolicy

__all__ = [
    "Features",
    "HeuristicPolicy",
    "PubEvalPolicy",
    "RandomPolicy",
    "baseline_cube_action",
    "baseline_double_response",
    "features",
    "in_contact",
    "keith_count",
    "shots",
    "wastage",
]
