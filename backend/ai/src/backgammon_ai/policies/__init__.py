"""The built-in policies: the bots that implement the ``Policy`` contract.

Only the random bot exists so far. The heuristic bot (BG-32) and Tesauro's PubEval
(BG-33) join it in M2; n-ply search (M3) and the TD-Gammon network (M4) follow.

>>> import random
>>> from backgammon_ai.policy import Policy
>>> policy: Policy = RandomPolicy(random.Random(1))
"""

from backgammon_ai.policies.random_policy import RandomPolicy

__all__ = ["RandomPolicy"]
