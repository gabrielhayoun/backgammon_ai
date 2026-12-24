"""Variants as data: a start layout and a number of checkers per side.

A variant that changes only where the checkers start, and how many there are, plugs
in as one more :class:`Variant` in :data:`VARIANTS`, with no change to the rules
code. Only standard backgammon is registered for now.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final, NewType

from backgammon_engine.errors import InvalidVariantError, UnknownVariantError
from backgammon_engine.points import POINTS, SLOTS, Counts, counts_from, opposite

__all__ = ["STANDARD", "VARIANTS", "Variant", "VariantName", "get_variant"]

VariantName = NewType("VariantName", str)
"""The name a variant is registered under."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """A way to play that differs from standard backgammon only in how it starts.

    Both sides start from the same layout, each in its own pip numbers. The layout
    is left out of the ``repr``, which stays short.

    :param name: The name the variant is registered under.
    :param start_layout: One side's 26 counts at the start of a game, as described
        in :mod:`backgammon_engine.points`.
    :param checkers_per_side: How many checkers each side plays with.
    :raises InvalidVariantError: If there is no checker, if the layout does not hold
        exactly ``checkers_per_side`` checkers in 26 non-negative slots, or if both
        sides would start on the same point.

    >>> STANDARD
    Variant(name='standard', checkers_per_side=15)
    >>> STANDARD.start_layout[24], STANDARD.start_layout[6]
    (2, 5)
    """

    name: VariantName
    start_layout: Counts = field(repr=False)
    checkers_per_side: int

    def __post_init__(self) -> None:
        """Check that the layout gives both sides the same, possible start."""
        if self.checkers_per_side < 1:
            msg = (
                "a variant needs at least one checker per side, "
                f"not {self.checkers_per_side}"
            )
            raise InvalidVariantError(msg)
        if len(self.start_layout) != SLOTS:
            msg = (
                f"a start layout has {SLOTS} slots (off, the 24 points and the bar), "
                f"not {len(self.start_layout)}"
            )
            raise InvalidVariantError(msg)
        if min(self.start_layout) < 0:
            msg = f"a start layout cannot hold negative counts: {self.start_layout}"
            raise InvalidVariantError(msg)
        placed = sum(self.start_layout)
        if placed != self.checkers_per_side:
            msg = (
                f"the start layout places {placed} checkers, but the variant has "
                f"{self.checkers_per_side} per side"
            )
            raise InvalidVariantError(msg)
        for point in POINTS:
            if self.start_layout[point] > 0 and self.start_layout[opposite(point)] > 0:
                msg = (
                    "both sides start from the layout, so checkers on points "
                    f"{point} and {opposite(point)} would put both sides on one point"
                )
                raise InvalidVariantError(msg)


STANDARD: Final = Variant(
    name=VariantName("standard"),
    start_layout=counts_from({24: 2, 13: 5, 8: 3, 6: 5}),
    checkers_per_side=15,
)
"""Standard backgammon: 15 checkers a side, two on the 24-point, five on the 13,
three on the 8 and five on the 6."""

VARIANTS: Final[Mapping[VariantName, Variant]] = MappingProxyType(
    {STANDARD.name: STANDARD}
)
"""Every registered variant, by name. The mapping is read-only."""


def get_variant(name: str) -> Variant:
    """Return the variant registered under ``name``.

    :param name: A variant's name, such as ``"standard"``.
    :return: The registered variant.
    :raises UnknownVariantError: If no variant has that name; the message lists the
        names that exist.

    >>> get_variant("standard") is STANDARD
    True
    """
    variant = VARIANTS.get(VariantName(name))
    if variant is None:
        known = ", ".join(sorted(VARIANTS))
        msg = f"no variant is called {name!r}; registered variants: {known}"
        raise UnknownVariantError(msg)
    return variant
