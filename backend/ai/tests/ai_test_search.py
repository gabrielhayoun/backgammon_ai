"""Positions, requests and clocks for the fast search's tests (BG-48).

The fast search is checked against the reference search on positions of three kinds:
small ones Hypothesis draws, with one to three checkers a side, where even a 2-ply
reference search is quick; positions met in seeded games of the 0-ply bot, as the
bots meet them; and hand-built ones. Clocks here move on by a fixed step each time
they are read, so that a time budget runs out at a known point of the search.
"""

import random
from collections.abc import Sequence

import strategies
from hypothesis import strategies as st

from backgammon_ai.decisions import Action, DecisionRequest
from backgammon_ai.evaluators import HeuristicEvaluator
from backgammon_ai.search import Expectiminimax, Position
from backgammon_engine import (
    DIE_FACES,
    OFF,
    Board,
    Dice,
    GameState,
    MatchSettings,
    MatchState,
    Phase,
    Play,
    Side,
    Variant,
    VariantName,
    apply_play,
    counts_from,
    legal_plays,
    starting_board,
)

type Decision = tuple[Position, tuple[Play, ...]]
"""A position, the side to play on roll, and the legal plays of its roll."""


def position_of(board: Board, side: Side) -> Position:
    """Return ``board`` seen by ``side``, on roll."""
    return Position(on_roll=board.counts(side), opponent=board.counts(side.opponent))


def play_request(board: Board, side: Side, dice: Dice) -> DecisionRequest:
    """Return the request to play ``dice`` on ``board``, in a money game."""
    match_settings = MatchSettings(
        length=None, crawford=False, jacoby=False, variant=board.variant
    )
    state = MatchState(
        settings=match_settings,
        phase=Phase.AWAITING_PLAY,
        game=GameState(board=board, turn=side, dice=dice),
        game_number=1,
    )
    return DecisionRequest(
        state=state,
        options=frozenset({Action.PLAY}),
        plays=legal_plays(board, side, dice),
    )


@st.composite
def small_variants(draw: st.DrawFn) -> Variant:
    """Draw a variant with one to three checkers a side."""
    checkers = draw(st.integers(min_value=1, max_value=3))
    return Variant(
        name=VariantName("small"),
        start_layout=counts_from({6: checkers}),
        checkers_per_side=checkers,
    )


def small_positions() -> st.SearchStrategy[tuple[Board, Side, Dice]]:
    """Draw a board of a small variant, the side to move and its roll."""
    return st.tuples(
        strategies.boards(variant=small_variants()),
        strategies.sides,
        strategies.dice_rolls,
    )


def first_best(values: Sequence[float | None]) -> int:
    """Return the index of the highest value, the first of equals; ``None`` loses."""
    best_id = 0
    best: float | None = None
    for play_id, value in enumerate(values):
        if value is not None and (best is None or value > best):
            best_id, best = play_id, value
    return best_id


def seeded_decisions(games: int, seed: int) -> list[Decision]:
    """Return every decision with a choice in ``games`` seeded games of the 0-ply bot.

    Each game starts from the starting position, White to move; the dice come from a
    random generator seeded with ``seed``, and both sides play the 0-ply choice of
    the heuristic evaluator, so the same arguments give the same decisions.
    """
    rng = random.Random(seed)  # noqa: S311 - a reproducible workload, not a secret
    search = Expectiminimax(HeuristicEvaluator())
    found: list[Decision] = []
    for _ in range(games):
        board, side = starting_board(), Side.WHITE
        while board.counts(side.opponent)[OFF] < board.variant.checkers_per_side:
            dice = Dice(rng.choice(DIE_FACES), rng.choice(DIE_FACES))
            plays = legal_plays(board, side, dice)
            position = position_of(board, side)
            choice = 0
            if len(plays) > 1:
                found.append((position, plays))
                choice = first_best(search.play_values(position, plays, plies=0))
            board = apply_play(board, side, plays[choice])
            side = side.opponent
    return found


class TickingClock:
    """A clock that moves on by ``step`` seconds each time it is read, from zero.

    :param step: The seconds each reading adds.
    """

    __slots__ = ("now", "readings", "step")

    def __init__(self, step: float = 1.0) -> None:
        """Start at zero."""
        self.step = step
        self.now = 0.0
        self.readings = 0

    def __call__(self) -> float:
        """Move on by one step and return the new time."""
        self.readings += 1
        self.now += self.step
        return self.now
