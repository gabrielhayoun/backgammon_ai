"""Seats: the players the arena asks for decisions, whatever they are.

The arena's loop knows one interface, :class:`Seat`: given the request the match
awaits, return a decision, synchronously. Each kind of player gets an adapter:

- :class:`PolicySeat` calls a policy in-process, through
  :func:`~backgammon_ai.policy.policy_decision`, which settles forced decisions and
  resignation answers before the policy is asked (ADR-012);
- :class:`AgentSeat` runs an asynchronous agent to completion on the event loop of
  an :class:`asyncio.Runner` shared by the whole run, so an agent that keeps a
  network client bound to its loop always finds the same one;
- the terminal's seat asks a person (:mod:`backgammon_ai.arena.terminal`).

A seat's decision goes to :func:`~backgammon_ai.decisions.to_command`, which checks
it against the request, and the decider checks the command again.
"""

import asyncio
from typing import Protocol, override

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import Decision, DecisionRequest
from backgammon_ai.policy import Policy, policy_decision

__all__ = ["AgentSeat", "PolicySeat", "Seat"]


class Seat(Protocol):
    """A player the arena asks for decisions, synchronously."""

    __slots__ = ()

    def decide(self, request: DecisionRequest) -> Decision:
        """Return the decision for ``request``.

        :param request: The decision the match awaits from this seat.
        """
        ...


class PolicySeat(Seat):
    """A seat whose policy decides in-process.

    :param policy: The policy that decides; it is called directly, with no process
        pool and no deadline.
    """

    __slots__ = ("policy",)

    def __init__(self, policy: Policy) -> None:
        """Keep the policy."""
        self.policy = policy

    @override
    def decide(self, request: DecisionRequest) -> Decision:
        """Return :func:`~backgammon_ai.policy.policy_decision` for the policy."""
        return policy_decision(self.policy, request)


class AgentSeat(Seat):
    """A seat whose asynchronous agent decides on a shared event loop.

    The arena waits for each decision: there is no deadline, so an agent that waits
    on the network keeps its own timeouts.

    :param agent: The agent that decides.
    :param runner: The runner whose event loop runs every decision. It belongs to
        the caller, which closes it at the end of the run.
    """

    __slots__ = ("agent", "runner")

    def __init__(self, agent: Agent, runner: asyncio.Runner) -> None:
        """Keep the agent and the runner."""
        self.agent = agent
        self.runner = runner

    @override
    def decide(self, request: DecisionRequest) -> Decision:
        """Run the agent's decision to completion on the runner's loop."""
        return self.runner.run(self.agent.decide(request))
