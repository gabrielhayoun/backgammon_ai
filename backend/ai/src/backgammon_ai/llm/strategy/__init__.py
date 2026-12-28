"""Strategy knowledge for the LLM players: a corpus, a retriever, three modes (BG-86).

The corpus (:mod:`~backgammon_ai.llm.strategy.corpus`) is original strategy notes in
Markdown, written for this project from general backgammon theory. The retriever
(:mod:`~backgammon_ai.llm.strategy.retriever`) describes a position
(:mod:`~backgammon_ai.llm.strategy.position`) and ranks the notes with BM25. An LLM
agent's ``strategy`` chooses what its prompt holds:

- ``none``: nothing added; today's prompt, byte for byte (the default everywhere);
- ``rag``: the best three sections for each position, in the decision's user message;
- ``primer``: the whole corpus, in the cached system prompt.

>>> parse_strategy("rag")
'rag'
"""

from typing import Final, Literal

from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.llm.strategy.corpus import ExternalCorpus, load_external_corpus

__all__ = [
    "STRATEGIES",
    "ExternalCorpus",
    "Strategy",
    "load_external_corpus",
    "parse_strategy",
]

type Strategy = Literal["none", "rag", "primer"]
"""What strategy knowledge an agent's prompt holds."""

STRATEGIES: Final[tuple[Strategy, ...]] = ("none", "rag", "primer")
"""The strategies, the default first."""


def parse_strategy(text: str) -> Strategy:
    """Read a strategy word, in any case.

    :param text: ``none``, ``rag`` or ``primer``.
    :raises InvalidConfigurationError: If it is none of them; the message names the
        three.
    """
    word = text.strip().lower()
    for strategy in STRATEGIES:
        if word == strategy:
            return strategy
    msg = f"a strategy is none, rag or primer, not {text!r}"
    raise InvalidConfigurationError(msg)
