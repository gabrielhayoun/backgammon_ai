"""Strategy knowledge for the LLM players: a corpus, a retriever, three modes (BG-86).

The corpus (:mod:`~backgammon_ai.llm.strategy.corpus`) is original strategy notes in
Markdown, written for this project from general backgammon theory. The retriever
(:mod:`~backgammon_ai.llm.strategy.retriever`) describes a position
(:mod:`~backgammon_ai.llm.strategy.position`) and ranks the notes with BM25. An LLM
agent's ``strategy`` chooses what its prompt holds:

- ``none``: nothing added; today's prompt, byte for byte (the default everywhere);
- ``rag``: the best three sections for each position, in the decision's user message;
- ``primer``: the whole corpus, in the cached system prompt.

BG-91 adds three modes that hand the model an engine's work instead of notes
(:mod:`backgammon_ai.advice`):

- ``advice``: the engine's top plays and their equities, in the decision's message;
- ``examples``: solved positions like the decision's, with the same roll;
- ``explain``: the engine's first play is played, and the model explains it.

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

type Strategy = Literal["none", "rag", "primer", "advice", "examples", "explain"]
"""What strategy knowledge an agent's prompt holds."""

STRATEGIES: Final[tuple[Strategy, ...]] = (
    "none",
    "rag",
    "primer",
    "advice",
    "examples",
    "explain",
)
"""The strategies, the default first."""


def parse_strategy(text: str) -> Strategy:
    """Read a strategy word, in any case.

    :param text: ``none``, ``rag``, ``primer``, ``advice``, ``examples`` or
        ``explain``.
    :raises InvalidConfigurationError: If it is none of them; the message names the
        six.
    """
    word = text.strip().lower()
    for strategy in STRATEGIES:
        if word == strategy:
            return strategy
    msg = f"a strategy is none, rag, primer, advice, examples or explain, not {text!r}"
    raise InvalidConfigurationError(msg)
