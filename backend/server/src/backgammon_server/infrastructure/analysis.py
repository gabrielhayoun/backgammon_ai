"""The position analyser over the TD network: the committed champion, asked in a thread.

:class:`TDPositionAnalyser` implements the application's
:class:`~backgammon_server.application.ports.PositionAnalyser` with BG-53's
:class:`~backgammon_ai.td.TDEvaluator` (spec BG-64, F004). The champion is loaded once
for the process (:func:`champion_analyser`, which the composition root calls at
start-up), and a batch of positions is valued in one call of the network, in a worker
thread, so that the event loop is never held: the evaluator keeps no state and its
network is read-only, so threads may share it (ADR-012), and NumPy releases the
interpreter lock in its matrix products.

The network values a position for the side on roll, before the roll. The analyser
gives each position's chances for both sides from that single evaluation, flipping them
for the side that is not on roll, so the two views cannot disagree beyond rounding.

A network that is missing or fails never reaches a client: the analyser logs the cause
and answers ``None``, and a replay goes on without its analysis.
"""

import asyncio
import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Final, Protocol

from backgammon_ai.search import Position
from backgammon_ai.td import (
    CHAMPION_FOLDER,
    ModelFileError,
    Probabilities,
    champion_evaluator,
)
from backgammon_engine import Side
from backgammon_server.application.chances import (
    AnalysisPosition,
    PositionAnalysis,
    SideChances,
)
from backgammon_server.application.logs import event

__all__ = ["ProbabilityEvaluator", "TDPositionAnalyser", "champion_analyser"]

_LOGGER: Final = logging.getLogger(__name__)


class ProbabilityEvaluator(Protocol):
    """What the analyser needs of a network: chances of each result for a batch."""

    def probabilities(self, positions: Sequence[Position]) -> list[Probabilities]:
        """Return the side on roll's chances in each position, in order."""


class TDPositionAnalyser:
    """Values positions with a TD network, off the event loop.

    :param evaluator: The network's evaluator, shared by every caller; the champion's
        in the server (see :func:`champion_analyser`).
    """

    __slots__ = ("evaluator",)

    def __init__(self, evaluator: ProbabilityEvaluator) -> None:
        """Keep the evaluator."""
        self.evaluator = evaluator

    async def analyse(
        self, positions: Sequence[AnalysisPosition]
    ) -> tuple[PositionAnalysis, ...] | None:
        """Return both sides' chances in each position, in one batch.

        :param positions: The positions to value; the network is not asked for none.
        :return: One analysis each, in order; ``None`` if the network failed, after
            logging why.
        """
        if not positions:
            return ()
        try:
            return await asyncio.to_thread(self._analyse, positions)
        except Exception:  # nothing a numerical library raises may reach a client
            _LOGGER.exception(
                "the network failed on %d positions: no analysis",
                len(positions),
                extra=event("analysis.failed", total=len(positions)),
            )
            return None

    def _analyse(
        self, positions: Sequence[AnalysisPosition]
    ) -> tuple[PositionAnalysis, ...]:
        """Value the positions in one call of the network, for both sides."""
        chances = self.evaluator.probabilities(
            [
                Position(
                    position.board.counts(position.on_roll),
                    position.board.counts(position.on_roll.opponent),
                )
                for position in positions
            ]
        )
        return tuple(
            _analysis(position.on_roll, chance)
            for position, chance in zip(positions, chances, strict=True)
        )


def champion_analyser(folder: Path | None = None) -> TDPositionAnalyser | None:
    """Return the analyser over the champion, which is loaded once for the process.

    :param folder: The champion's folder; the committed one when omitted.
    :return: The analyser, or ``None``, after a warning, when the champion cannot be
        loaded: the server then starts and serves replays without their analysis.
    """
    try:
        evaluator = champion_evaluator(folder)
    except ModelFileError as error:
        _LOGGER.warning(
            "the TD champion in %s cannot be loaded, so replays carry no analysis: %s",
            CHAMPION_FOLDER if folder is None else folder,
            error,
            extra=event("analysis.unavailable"),
        )
        return None
    return TDPositionAnalyser(evaluator)


def _analysis(on_roll: Side, chances: Probabilities) -> PositionAnalysis:
    """Return both sides' chances, given the network's for the side on roll."""
    mine = _side(chances)
    theirs = _side(chances.flipped())
    if on_roll is Side.WHITE:
        return PositionAnalysis(white=mine, black=theirs)
    return PositionAnalysis(white=theirs, black=mine)


def _side(chances: Probabilities) -> SideChances:
    """Return one side's chances as the application's value."""
    return SideChances(
        win=chances.win,
        gammon=chances.win_gammon,
        backgammon=chances.win_backgammon,
        equity=chances.equity,
    )
