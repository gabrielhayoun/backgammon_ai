"""The transposition table: values the fast search has worked out, kept for reuse.

Within one decision the search meets the same position again and again: two rolls
that move the same checkers the same distance (4-1 and 3-2 both play 13/8), two
orders of the same plays, an opponent's replies to different rolls that land on the
same position. A position's value depends only on the position, the plies left and
the search's settings, so the fast search
(:class:`~backgammon_ai.search.fast.FastExpectiminimax`) works it out once, keeps it
here, and finds it the next time (spec BG-48, Q002):

- **the key** (:func:`table_key`) is the position, seen by its side on roll, and the
  plies left: its 52 counts, the side on roll's first, then the plies, as 53 bytes.
  The side on roll is part of the position, so no colour is needed;
- **the bound**: a table holds at most ``capacity`` entries, about 160 bytes each,
  :data:`DEFAULT_TABLE_SIZE` unless told: some 21 MB at most;
- **the eviction** is by generations: new entries go into the current generation of
  ``capacity // 2`` entries; when it is full it becomes the old generation, and the
  previous old one is dropped whole. An entry found in the old generation is copied
  into the current one, so the entries still in use survive a turnover.

Every value a table holds is exact, so its size and its evictions change only the
speed of a search, never a value or a choice. A table serves one search's settings
(evaluator, filter and variant) and one decision: the search bot makes a new one for
each decision, so it keeps no state between them (ADR-012).
"""

from typing import Final

from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.search.evaluator import Position

__all__ = ["DEFAULT_TABLE_SIZE", "TranspositionTable", "table_key"]

DEFAULT_TABLE_SIZE: Final = 1 << 17
"""Entries a table holds unless told: 131,072, about 21 MB at most. On a 2-ply
benchmark a table eight times larger found 2% more positions (spec BG-48, Q002)."""

_MINIMUM_CAPACITY: Final = 2
"""The smallest table: two generations of one entry."""


def table_key(position: Position, plies: int) -> bytes:
    """Return the key of ``position`` searched ``plies`` deep.

    It is the side on roll's 26 counts, its opponent's 26, then the plies, one byte
    each: the fast search refuses variants with more than 255 checkers a side and
    depths above 255 plies, which a byte cannot hold.

    :param position: The position, seen by its side on roll.
    :param plies: How many plies deep its value is searched: 0 for the evaluator's.
    :return: 53 bytes, equal for equal positions and depths, and only for them.

    >>> from backgammon_engine import STANDARD
    >>> start = Position(STANDARD.start_layout, STANDARD.start_layout)
    >>> len(table_key(start, 1)), table_key(start, 1) == table_key(start, 0)
    (53, False)
    """
    return bytes(position.on_roll + position.opponent + (plies,))


class TranspositionTable:
    """A bounded store of exact values, by key, evicted by generations.

    It counts its lookups and how many found a value, for the benchmark's hit rate.

    :param capacity: The most entries it holds: a whole number, 2 or more.
    :raises InvalidConfigurationError: If ``capacity`` is not such a number.

    >>> table = TranspositionTable(capacity=4)
    >>> table.put(b"a", 0.25)
    >>> table.get(b"a"), table.get(b"b"), table.hit_rate
    (0.25, None, 0.5)
    """

    __slots__ = ("_current", "_generation", "_previous", "capacity", "hits", "lookups")

    def __init__(self, capacity: int = DEFAULT_TABLE_SIZE) -> None:
        """Check the capacity and start empty."""
        if type(capacity) is not int or capacity < _MINIMUM_CAPACITY:
            msg = (
                "capacity: a table holds a whole number of entries, 2 or more, not "
                f"{capacity!r}"
            )
            raise InvalidConfigurationError(msg)
        self.capacity = capacity
        self.hits = 0
        self.lookups = 0
        self._generation = capacity // 2
        self._current: dict[bytes, float] = {}
        self._previous: dict[bytes, float] = {}

    def __len__(self) -> int:
        """Return how many entries the table holds, in both generations."""
        return len(self._current) + len(self._previous)

    @property
    def hit_rate(self) -> float:
        """The share of lookups that found a value: 0 before the first lookup."""
        return self.hits / self.lookups if self.lookups else 0.0

    def get(self, key: bytes) -> float | None:
        """Return the value kept for ``key``, or ``None`` if the table has none.

        A value found in the old generation is copied into the current one.
        """
        self.lookups += 1
        value = self._current.get(key)
        if value is None:
            value = self._previous.get(key)
            if value is None:
                return None
            self.put(key, value)
        self.hits += 1
        return value

    def put(self, key: bytes, value: float) -> None:
        """Keep ``value`` for ``key``, turning the generations over when full."""
        if len(self._current) >= self._generation:
            self._previous = self._current
            self._current = {}
        self._current[key] = value
