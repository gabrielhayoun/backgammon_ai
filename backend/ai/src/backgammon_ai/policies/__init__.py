"""The built-in policies: the bots that implement the ``Policy`` contract.

The random bot and Tesauro's PubEval exist so far. The heuristic bot (BG-32) joins
them in M2; n-ply search (M3) and the TD-Gammon network (M4) follow.

>>> import random
>>> from backgammon_ai.policy import Policy
>>> policy: Policy = RandomPolicy(random.Random(1))
>>> benchmark: Policy = PubEvalPolicy()
"""

from backgammon_ai.policies.pubeval import PubEvalPolicy
from backgammon_ai.policies.random_policy import RandomPolicy

__all__ = ["PubEvalPolicy", "RandomPolicy"]
