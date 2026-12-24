"""Move generation: which checker moves and which plays the rules allow.

:mod:`~backgammon_engine.movegen.reference` is the reference generator, written to be
obviously right rather than fast. It decides what one checker may do with one die
(:func:`legal_moves`), applies moves to a board (:func:`apply_move`,
:func:`apply_play`), and lists every legal play of a roll (:func:`reference_plays`).
The fast generator that serves the AI and the legal-move graph that serves the
interface are checked against it.

>>> from backgammon_engine import Dice, Side, starting_board
>>> len(reference_plays(starting_board(), Side.WHITE, Dice(6, 5)))
7
"""

from backgammon_engine.movegen.reference import (
    apply_move,
    apply_play,
    legal_moves,
    reference_plays,
)

__all__ = ["apply_move", "apply_play", "legal_moves", "reference_plays"]
