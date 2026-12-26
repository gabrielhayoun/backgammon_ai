"""Tell whoever asks an agent for a decision that a fallback decided instead (BG-73).

An agent never stalls a match: when its policy cannot decide, or its model may not be
called, a fallback policy decides, and the agent returns that decision like any other.
The caller of :meth:`~backgammon_ai.agent.Agent.decide`, the server's match session,
logs each decision of a bot with whether the fallback played (ADR-018) and counts the
fallbacks by reason (BG-74), so the agent that falls back says so on a side channel
that costs nothing when nobody listens:

- :func:`watching_fallbacks` opens a block in which :func:`report_fallback` appends its
  reason to a list;
- outside any block :func:`report_fallback` does nothing.

The list lives in a context variable, so two decisions that run at once never see each
other's reports: each task has its own.

>>> report_fallback("ignored: nobody is watching")
>>> with watching_fallbacks() as fallbacks:
...     report_fallback("deadline")
>>> fallbacks
['deadline']
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Final

__all__ = ["report_fallback", "watching_fallbacks"]

_REASONS: Final[ContextVar[list[str] | None]] = ContextVar(
    "backgammon_ai_fallback_reasons", default=None
)


@contextmanager
def watching_fallbacks() -> Iterator[list[str]]:
    """Collect the reasons of the fallbacks that decide inside the block.

    :return: The list the reasons are appended to, in the order they were reported:
        empty when no fallback played.
    """
    reasons: list[str] = []
    token = _REASONS.set(reasons)
    try:
        yield reasons
    finally:
        _REASONS.reset(token)


def report_fallback(reason: str) -> None:
    """Say that a fallback decided, if someone is watching.

    :param reason: A short stable word: ``deadline``, ``worker_lost``, ``refusal``,
        ``budget_spent``, and so on.
    """
    reasons = _REASONS.get()
    if reasons is not None:
        reasons.append(reason)
