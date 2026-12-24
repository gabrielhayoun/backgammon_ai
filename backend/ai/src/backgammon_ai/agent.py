"""The ``Agent`` contract: the asynchronous seat a match asks for decisions (ADR-012).

The server's match sessions drive every bot seat through this one method. A policy
becomes an agent through :class:`~backgammon_ai.policy_agent.PolicyAgent`, which
runs it in the process pool within a deadline; an opponent that waits on the network,
such as the Claude opponent, implements the protocol directly.

This module and :mod:`backgammon_ai.decisions` are all that the server's application
layer imports from the AI package (ADR-002): neither pulls in the process machinery.
"""

from typing import Protocol

from backgammon_ai.decisions import Decision, DecisionRequest

__all__ = ["Agent"]


class Agent(Protocol):
    """A seat's decision maker: asked for a decision, it answers in its own time."""

    __slots__ = ()

    async def decide(self, request: DecisionRequest) -> Decision:
        """Return the decision for ``request``.

        An agent must answer with a decision that ``request`` allows, and should
        answer within the time the seat is given: ``PolicyAgent`` guarantees both,
        whatever its policy does.

        :param request: The decision the match awaits from this seat.
        """
        ...
