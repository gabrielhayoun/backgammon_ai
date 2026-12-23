"""Match settings, the score, and the state of a game and of a match.

A match is always in one :class:`Phase`, and the transition table of the match
decider (ADR-004) is keyed by it.
"""

from dataclasses import dataclass, field
from enum import Enum

from backgammon_engine.board import Board
from backgammon_engine.cube import Cube, is_valid_cube_value
from backgammon_engine.dice import Dice
from backgammon_engine.errors import (
    DicePhaseError,
    InvalidSettingsError,
    InvalidStateError,
)
from backgammon_engine.side import Side
from backgammon_engine.variants import STANDARD, Variant

__all__ = ["GameState", "MatchSettings", "MatchState", "Phase", "Score"]


class Phase(Enum):
    """The phase a match is in, which decides the commands it accepts (ADR-004).

    Only :attr:`AWAITING_PLAY` has dice on the board.
    """

    TURN_START = "turn_start"
    """The side on turn may double, offer to resign, or roll."""

    AWAITING_PLAY = "awaiting_play"
    """The dice are rolled and the side on turn must play them."""

    CUBE_OFFERED = "cube_offered"
    """The side on turn has doubled; its opponent must take or drop."""

    RESIGN_OFFERED = "resign_offered"
    """The side on turn has offered to resign; its opponent must accept or reject."""

    GAME_OVER = "game_over"
    """A game has ended and the next one has not started."""

    MATCH_OVER = "match_over"
    """The match has ended."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Score:
    """The points each side has won so far in the match.

    :param white: White's points.
    :param black: Black's points.
    :raises InvalidStateError: If a score is negative.

    >>> Score(white=3, black=1).of(Side.BLACK)
    1
    """

    white: int = 0
    black: int = 0

    def __post_init__(self) -> None:
        """Refuse a negative score."""
        for side in Side:
            if self.of(side) < 0:
                msg = (
                    f"{side.name.title()}'s score cannot be negative, "
                    f"not {self.of(side)}"
                )
                raise InvalidStateError(msg)

    def of(self, side: Side) -> int:
        """Return the points ``side`` has won.

        :param side: The side to read.
        """
        return self.white if side is Side.WHITE else self.black


@dataclass(frozen=True, slots=True, kw_only=True)
class MatchSettings:
    """How a match is played: its length, its rules, its cube limit and its variant.

    :param length: The points a side needs to win the match, or ``None`` for a money
        game.
    :param crawford: Whether the Crawford rule applies; matches only.
    :param jacoby: Whether the Jacoby rule applies; money games only.
    :param max_cube: The highest value the cube may reach, a power of two; 1 turns
        doubling off.
    :param variant: The variant played; standard backgammon by default.
    :raises InvalidSettingsError: If the length is below 1, a rule cannot apply to
        this kind of match, or ``max_cube`` is not a power of two.

    >>> MatchSettings(length=5, crawford=True, jacoby=False, max_cube=64).variant
    Variant(name='standard', checkers_per_side=15)
    """

    length: int | None
    crawford: bool
    jacoby: bool
    max_cube: int
    variant: Variant = STANDARD

    def __post_init__(self) -> None:
        """Refuse a length, a rule or a cube limit that cannot apply."""
        if self.length is not None and self.length < 1:
            msg = (
                "a match is played to at least 1 point (or the length is None for a "
                f"money game), not {self.length}"
            )
            raise InvalidSettingsError(msg)
        if self.length is None and self.crawford:
            msg = "the Crawford rule only applies to matches, not to money games"
            raise InvalidSettingsError(msg)
        if self.length is not None and self.jacoby:
            msg = (
                "the Jacoby rule only applies to money games, not to a match to "
                f"{self.length} points"
            )
            raise InvalidSettingsError(msg)
        if not is_valid_cube_value(self.max_cube):
            msg = (
                "the maximum cube is a power of two (1 turns doubling off), "
                f"not {self.max_cube}"
            )
            raise InvalidSettingsError(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class GameState:
    """One game of a match: the position, whose turn it is, the cube and the dice.

    It holds what a player needs to choose a play or a cube action. Its only
    invariants are those of its parts: whether dice may be present depends on the
    match's phase, so :class:`MatchState` checks that.

    :param board: The position.
    :param turn: The side whose turn it is: it doubles, rolls and plays. While a
        double or a resignation is offered, its opponent answers.
    :param cube: The doubling cube; centred at 1 by default.
    :param dice: The dice to play, or ``None`` until they are rolled.

    >>> from backgammon_engine.board import starting_board
    >>> GameState(board=starting_board(), turn=Side.WHITE).cube
    Cube(value=1, owner=None)
    """

    board: Board
    turn: Side
    cube: Cube = field(default_factory=Cube)
    dice: Dice | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class MatchState:
    """A match: its settings, its phase, the score and the game being played.

    Building one checks that the game has dice exactly while a play is awaited, then
    that the game's board belongs to the match's variant and that its cube does not
    pass the match's maximum.

    :param settings: How the match is played.
    :param phase: The phase the match is in.
    :param score: The points each side has won; none by default.
    :param game: The game in progress, or the one that just ended; ``None`` before
        the first game.
    :raises DicePhaseError: If the game has dice while no play is awaited, or none
        while one is.
    :raises InvalidStateError: If the board belongs to another variant, or the cube
        is above the maximum.

    >>> settings = MatchSettings(length=5, crawford=True, jacoby=False, max_cube=64)
    >>> MatchState(settings=settings, phase=Phase.GAME_OVER).score
    Score(white=0, black=0)
    """

    settings: MatchSettings
    phase: Phase
    score: Score = field(default_factory=Score)
    game: GameState | None = None

    def __post_init__(self) -> None:
        """Check the dice against the phase, then the game against the settings."""
        has_dice = self.game is not None and self.game.dice is not None
        awaiting_play = self.phase is Phase.AWAITING_PLAY
        if has_dice and not awaiting_play:
            msg = (
                "dice stay on the board only while a play is awaited, "
                f"not in {self.phase.name}"
            )
            raise DicePhaseError(msg)
        if awaiting_play and not has_dice:
            msg = "the match awaits a play, so its game needs dice to play"
            raise DicePhaseError(msg)
        if self.game is None:
            return
        variant = self.game.board.variant
        if variant != self.settings.variant:
            msg = (
                f"the board belongs to the {variant.name} variant, but the match "
                f"plays {self.settings.variant.name}"
            )
            raise InvalidStateError(msg)
        if self.game.cube.value > self.settings.max_cube:
            msg = (
                f"the cube is at {self.game.cube.value}, above the maximum of "
                f"{self.settings.max_cube} for this match"
            )
            raise InvalidStateError(msg)
