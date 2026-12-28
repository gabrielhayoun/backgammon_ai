"""Look up the strategy notes that fit a position: BM25 over the corpus (BG-86).

The retriever is plain Python with no model, no network and no dependency. A position
is described (:func:`~backgammon_ai.llm.strategy.position.describe`) as a bag of
keywords in the corpus's own vocabulary; each section of the corpus is scored against
it with BM25 (Lucene's IDF, ``k1`` 1.5, ``b`` 0.75), a section's title counting twice;
the best ones are returned, ties broken by the corpus order, so a position always gets
the same sections in the same order.

>>> retriever = Retriever(load_corpus())
>>> retriever.rank(("opening", "6-1", "6-1", "6-1"))[0][0].title
'Opening 6-1'
"""

import math
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from functools import cache
from typing import Final

from backgammon_ai.decisions import DecisionRequest
from backgammon_ai.llm.strategy.corpus import Section, load_corpus
from backgammon_ai.llm.strategy.position import describe

__all__ = ["DEFAULT_K", "Retriever", "notes_for", "retrieve", "tokens"]

DEFAULT_K: Final = 3
"""How many sections a position gets unless told."""

K1: Final = 1.5
B: Final = 0.75
"""BM25's term saturation and length normalisation."""

_TOKEN: Final = re.compile(r"\d-\d|[a-z0-9]+")
"""A word, or a roll such as ``6-1``, kept whole."""

NOTES_HEADING: Final = (
    "Strategy notes (general theory, picked for this position by a keyword search; "
    "some may not apply):"
)
"""The first line of the notes a message carries."""


def tokens(text: str) -> list[str]:
    """Split a text into lower-case words and rolls.

    >>> tokens("Opening 6-1: make the 5-point.")
    ['opening', '6-1', 'make', 'the', '5', 'point']
    """
    return _TOKEN.findall(text.lower())


class Retriever:
    """BM25 over a corpus.

    :param sections: The corpus, in the order that breaks ties.
    """

    __slots__ = ("_average", "_documents", "_idf", "sections")

    def __init__(self, sections: Sequence[Section]) -> None:
        """Index the sections: each one's term counts, and each term's IDF."""
        self.sections = tuple(sections)
        self._documents = [
            Counter(tokens(section.title) * 2 + tokens(section.text))
            for section in self.sections
        ]
        lengths = [sum(document.values()) for document in self._documents]
        self._average = sum(lengths) / len(lengths) if lengths else 0.0
        frequency: Counter[str] = Counter()
        for document in self._documents:
            frequency.update(document.keys())
        count = len(self._documents)
        self._idf = {
            term: math.log(1 + (count - n + 0.5) / (n + 0.5))
            for term, n in frequency.items()
        }

    def rank(self, query: Iterable[str]) -> tuple[tuple[Section, float], ...]:
        """Score every section against the query, best first.

        :param query: Words; a word given twice counts twice.
        :return: Each section with its score, by score and then corpus order.
        """
        weights = Counter(query)
        scored = [
            (section, self._score(document, weights))
            for section, document in zip(self.sections, self._documents, strict=True)
        ]
        return tuple(sorted(scored, key=lambda item: -item[1]))

    def _score(self, document: Counter[str], weights: Counter[str]) -> float:
        """Return the BM25 score of one document for the weighted query."""
        length = sum(document.values())
        norm = K1 * (1 - B + B * length / self._average)
        total = 0.0
        for term, weight in weights.items():
            count = document.get(term, 0)
            if count:
                total += weight * self._idf[term] * count * (K1 + 1) / (count + norm)
        return total


@cache
def _default() -> Retriever:
    """Return the retriever of the corpus that ships with the package."""
    return Retriever(load_corpus())


def retrieve(
    request: DecisionRequest, *, k: int = DEFAULT_K, retriever: Retriever | None = None
) -> tuple[Section, ...]:
    """Return the ``k`` sections that fit the position of a play request best.

    :param request: A request to play.
    :param k: How many sections; the corpus's whole size at most.
    :param retriever: The retriever of another corpus (BG-90); the packaged notes'
        by default.
    """
    ranked = (retriever or _default()).rank(describe(request).keywords())
    return tuple(section for section, _ in ranked[: max(k, 0)])


def notes_for(
    request: DecisionRequest, *, k: int = DEFAULT_K, retriever: Retriever | None = None
) -> str:
    """Write the notes block of a decision message: a heading and one line a section.

    :param request: A request to play.
    :param k: How many sections.
    :param retriever: The retriever of another corpus (BG-90); the packaged notes'
        by default.
    :return: The block; empty when ``k`` is 0.
    """
    sections = retrieve(request, k=k, retriever=retriever)
    if not sections:
        return ""
    return "\n".join(
        [NOTES_HEADING, *(f"- {section.title}: {section.text}" for section in sections)]
    )
