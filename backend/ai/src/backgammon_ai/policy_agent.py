"""``PolicyAgent``: a policy as a seat, run in the process pool within a deadline.

This is how the server seats a built-in bot (ADR-012): the match session asks the
agent, the agent asks its policy in a worker process, and whatever happens there, the
match gets a legal decision in time. A decision that needs no policy (a forced one,
or the answer to a resignation offer) is made in-process at once; every other one
goes to the pool, and if the pool cannot bring it back within the deadline, the
injected fallback policy decides, in-process.
"""

import logging
from typing import Final, override

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import (
    Decision,
    DecisionKind,
    DecisionRequest,
    forced_decision,
)
from backgammon_ai.errors import (
    DeadlineExceededError,
    InvalidConfigurationError,
    PolicyFailedError,
    PolicyPoolError,
    PoolClosedError,
    WorkerLostError,
)
from backgammon_ai.fallbacks import report_fallback
from backgammon_ai.policy import Policy, policy_decision
from backgammon_ai.pool import PolicyPool
from backgammon_ai.resignation import answer_resignation

__all__ = ["PolicyAgent"]

_LOGGER: Final = logging.getLogger(__name__)

_REASONS: Final = (
    (DeadlineExceededError, "deadline"),
    (WorkerLostError, "worker_lost"),
    (PolicyFailedError, "policy_failed"),
    (PoolClosedError, "pool_closed"),
)
"""Why a pool could not decide, by the error it raised, as the fallback reports it."""


def _reason_of(error: PolicyPoolError) -> str:
    """Return the word for the pool's failure: ``pool_error`` for any other."""
    for kind, reason in _REASONS:
        if isinstance(error, kind):
            return reason
    return "pool_error"


class PolicyAgent(Agent):
    """An agent that thinks with a policy in the process pool, within a deadline.

    It never stalls a match and never answers with an illegal decision:

    - a forced decision, or the answer to a resignation offer, is made at once,
      in-process, without the policy or the pool;
    - every other decision is made by ``policy`` in ``pool``, within ``deadline``;
    - when the deadline passes, a worker dies, the policy raises or answers what the
      request does not allow, the policy cannot be pickled, or the pool is closed,
      the agent logs a warning and returns ``fallback``'s decision.

    The fallback decides in-process, on the event loop, so it must be quick: the
    heuristic bot in production, the random bot or a scripted policy in tests.
    Cancelling a call to :meth:`decide` cancels the decision; nothing falls back.

    :param policy: The policy that decides; it must be picklable.
    :param pool: The process pool, shared with the other agents.
    :param fallback: The policy that decides when ``policy`` cannot.
    :param deadline: How many seconds a decision may take in the pool.
    :raises InvalidConfigurationError: If ``deadline`` is not a positive number.
    """

    __slots__ = ("deadline", "fallback", "policy", "pool")

    def __init__(
        self, policy: Policy, *, pool: PolicyPool, fallback: Policy, deadline: float
    ) -> None:
        """Keep the policy, the pool, the fallback and the deadline."""
        if not deadline > 0:
            msg = f"a deadline is a positive number of seconds, not {deadline}"
            raise InvalidConfigurationError(msg)
        self.policy = policy
        self.pool = pool
        self.fallback = fallback
        self.deadline = deadline

    @override
    async def decide(self, request: DecisionRequest) -> Decision:
        """Return the policy's decision, or the fallback's when the policy cannot.

        :param request: The decision the match awaits from this seat.
        :return: A decision ``request`` allows.
        """
        forced = forced_decision(request)
        if forced is not None:
            return forced
        if request.kind is DecisionKind.RESPOND_RESIGN:
            return answer_resignation(request)
        try:
            return await self.pool.decide(self.policy, request, deadline=self.deadline)
        except PolicyPoolError as error:
            _LOGGER.warning(
                "%s did not decide (%s); %s decides the %s request instead",
                type(self.policy).__name__,
                error,
                type(self.fallback).__name__,
                request.kind.value,
            )
            report_fallback(_reason_of(error))
            return policy_decision(self.fallback, request)
