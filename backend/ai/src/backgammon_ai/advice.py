"""What an LLM player may be handed besides the position: an engine's ranking (BG-91).

The LLM players choose their plays alone, or with strategy notes (BG-86, BG-90). BG-91
gives them two other aids, and a third role, and this module holds the contracts
between the agent, which writes them into its prompt (:mod:`backgammon_ai.llm`), and
the arena, which computes them (:mod:`backgammon_ai.arena.llm_aids`):

- an :class:`Advisor` ranks a decision's legal plays by an engine's equity, best
  first: the ``advice`` strategy shows the model the engine's top plays and lets it
  choose, and ``explain`` plays the engine's first play and asks the model why;
- an :class:`ExampleSource` finds solved positions like the decision's, with the same
  roll: the ``examples`` strategy shows the model a few, each with the engine's best
  play there.

Neither contract imports the network: the arena builds them, so the agent's package
stays free of numpy, as the import contracts require.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from backgammon_ai.decisions import DecisionRequest

__all__ = ["Advisor", "Example", "ExampleSource", "RankedPlay"]


@dataclass(frozen=True, slots=True, kw_only=True)
class RankedPlay:
    """One legal play as an engine values it.

    :param play_id: The play's number in the decision: its index in ``request.plays``.
    :param equity: The cubeless equity the engine expects after the play, for the side
        that plays it, in points per game from -3 to +3.
    :param win: The engine's chance that this side wins the game, after the play.
    :param gammon: Its chance that this side wins a gammon or a backgammon.
    """

    play_id: int
    equity: float
    win: float
    gammon: float


class Advisor(Protocol):
    """Ranks a decision's legal plays by an engine's equity."""

    @property
    def label(self) -> str:
        """How the prompt names the engine, such as ``TD Expert Deep, 1-ply``."""
        ...

    def rank(self, request: DecisionRequest) -> Sequence[RankedPlay]:
        """Return every legal play of ``request``, the engine's best first.

        :param request: A play decision with at least one legal play.
        :return: One ranked play per legal play.
        """
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Example:
    """A solved position like a decision's: the same roll, the engine's best play.

    :param on_roll: The checkers of the side to play, in its own numbering: index 0
        borne off, 1 to 24 the points, 25 the bar.
    :param opponent: The opponent's checkers, in the opponent's own numbering.
    :param dice: The roll, the higher die first.
    :param best: The engine's best play there, in notation.
    :param second: Its next best play, in notation.
    :param margin: The equity the next best play gives away against the best.
    """

    on_roll: tuple[int, ...]
    opponent: tuple[int, ...]
    dice: tuple[int, int]
    best: str
    second: str
    margin: float


class ExampleSource(Protocol):
    """Finds solved positions like a decision's."""

    def similar(self, request: DecisionRequest) -> Sequence[Example]:
        """Return a few solved positions like ``request``'s, with its roll.

        :param request: A play decision.
        :return: The closest positions first; none when no position has the roll.
        """
        ...
