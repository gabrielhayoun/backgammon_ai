"""Match settings, the score, and the state of a game and of a match.

A match is always in one :class:`Phase`, and the transition table of the match
decider (ADR-004, :mod:`backgammon_engine.match`) is keyed by it. The decider also
records how much a game is won by (:class:`WinLevel`) and where each game stands
under the Crawford rule (:class:`CrawfordStatus`).
"""

from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Final

from backgammon_engine.board import Board
from backgammon_engine.cube import DEFAULT_MAX_CUBE, Cube, is_valid_cube_value
from backgammon_engine.dice import Dice
from backgammon_engine.errors import (
    DicePhaseError,
    InvalidSettingsError,
    InvalidStateError,
)
from backgammon_engine.side import Side
from backgammon_engine.variants import STANDARD, Variant

__all__ = [
    "CrawfordStatus",
    "GameState",
    "MatchSettings",
    "MatchState",
    "Phase",
    "Score",
    "WinLevel",
]


class Phase(Enum):
    """The phase a match is in, which decides the commands it accepts (ADR-004).

    The dice are on the board while a play is awaited (:attr:`AWAITING_PLAY`), and
    stay there while a resignation offered after rolling is pending
    (:attr:`RESIGN_OFFERED`); no other phase has dice.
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
    """A game has ended and the next one has not started; a new match starts here."""

    MATCH_OVER = "match_over"
    """The match has ended."""


class WinLevel(Enum):
    """How much a game is won by: a single game, a gammon or a backgammon.

    A resignation is offered at a level too: the resigning side concedes a win of that
    size.

    >>> WinLevel.GAMMON.multiplier
    2
    """

    SINGLE = "single"
    """The loser has borne off at least one checker."""

    GAMMON = "gammon"
    """The loser has borne off no checker."""

    BACKGAMMON = "backgammon"
    """The loser has borne off no checker, and still has one on the bar or in the
    winner's home board."""

    @property
    def multiplier(self) -> int:
        """How many times the cube's value a win at this level scores: 1, 2 or 3."""
        return _MULTIPLIERS[self]


_MULTIPLIERS: Final = MappingProxyType(
    {WinLevel.SINGLE: 1, WinLevel.GAMMON: 2, WinLevel.BACKGAMMON: 3}
)


class CrawfordStatus(Enum):
    """Where a game stands under the Crawford rule.

    In a match played with the Crawford rule, the game that starts right after a side
    first reaches one point from victory is the Crawford game, played without the
    cube; every later game is post-Crawford, with the cube again. A one-point match,
    a match without the rule and a money game have no Crawford game.
    """

    NONE = "none"
    """The rule plays no part in the game: a money game, a match without the rule,
    or no side one point from victory yet."""

    CRAWFORD = "crawford"
    """The Crawford game: nobody may double."""

    POST_CRAWFORD = "post_crawford"
    """A game after the Crawford game: the cube is back."""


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
        doubling off. :data:`~backgammon_engine.cube.DEFAULT_MAX_CUBE`, 64, by
        default.
    :param variant: The variant played; standard backgammon by default.
    :raises InvalidSettingsError: If the length is below 1, a rule cannot apply to
        this kind of match, or ``max_cube`` is not a power of two.

    >>> settings = MatchSettings(length=5, crawford=True, jacoby=False)
    >>> settings.max_cube, settings.variant
    (64, Variant(name='standard', checkers_per_side=15))
    """

    length: int | None
    crawford: bool
    jacoby: bool
    max_cube: int = DEFAULT_MAX_CUBE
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

    Building one checks, in this order:

    - that the game has dice while a play is awaited, keeps them at most while a
      resignation offered after rolling is pending, and has none in any other phase;
    - that a turn, a play, a double or a resignation has a game in progress;
    - that a resignation level is recorded exactly while a resignation is pending,
      and a winner exactly once the match is over;
    - that the game number is not negative;
    - that a Crawford or post-Crawford game belongs to a match with the Crawford
      rule, and that nobody has doubled in the Crawford game;
    - then that the game's board belongs to the match's variant, and that its cube
      does not pass the match's maximum.

    :param settings: How the match is played.
    :param phase: The phase the match is in.
    :param score: The points each side has won; none by default.
    :param game: The game in progress, or the one that just ended; ``None`` before
        the first game, and while a new game waits for the opening roll that sets it
        up.
    :param game_number: The number of that game, from 1; 0 before the first game.
    :param crawford: Where that game stands under the Crawford rule.
    :param resignation: The level offered while a resignation is pending.
    :param winner: The side that won the match, once it is over.
    :raises DicePhaseError: If the game has dice where the phase allows none, or none
        while a play is awaited.
    :raises InvalidStateError: If another of the rules above is broken.

    >>> settings = MatchSettings(length=5, crawford=True, jacoby=False)
    >>> state = MatchState(settings=settings, phase=Phase.GAME_OVER)
    >>> state.score, state.game_number, state.crawford
    (Score(white=0, black=0), 0, <CrawfordStatus.NONE: 'none'>)
    """

    settings: MatchSettings
    phase: Phase
    score: Score = field(default_factory=Score)
    game: GameState | None = None
    game_number: int = 0
    crawford: CrawfordStatus = CrawfordStatus.NONE
    resignation: WinLevel | None = None
    winner: Side | None = None

    def __post_init__(self) -> None:
        """Check the dice and the phase, the match's progress, then the game."""
        _check_dice(self)
        _check_progress(self)
        if self.game is not None:
            _check_game(self, self.game)


_DICE_PHASES: Final = frozenset({Phase.AWAITING_PLAY, Phase.RESIGN_OFFERED})
"""The phases whose game may have dice: a play is awaited, or a resignation offered
after rolling is pending."""

_IN_GAME_PHASES: Final = frozenset(
    {Phase.TURN_START, Phase.AWAITING_PLAY, Phase.CUBE_OFFERED, Phase.RESIGN_OFFERED}
)
"""The phases that act on a game in progress."""


def _check_dice(state: MatchState) -> None:
    """Raise :class:`DicePhaseError` unless the dice suit the phase."""
    has_dice = state.game is not None and state.game.dice is not None
    if has_dice and state.phase not in _DICE_PHASES:
        msg = (
            "dice stay on the board only while a play is awaited, or while a "
            "resignation offered after rolling is pending, "
            f"not in {state.phase.name}"
        )
        raise DicePhaseError(msg)
    if state.phase is Phase.AWAITING_PLAY and not has_dice:
        msg = "the match awaits a play, so its game needs dice to play"
        raise DicePhaseError(msg)


def _check_progress(state: MatchState) -> None:
    """Raise :class:`InvalidStateError` unless the match's progress is consistent.

    The game, the pending resignation and the winner must suit the phase, and the
    game number and the Crawford status must suit the match.
    """
    phase = state.phase
    if state.game is None and phase in _IN_GAME_PHASES:
        msg = f"a match in {phase.name} has a game in progress, but this one has none"
        raise InvalidStateError(msg)
    pending = phase is Phase.RESIGN_OFFERED
    if state.resignation is not None and not pending:
        msg = (
            "a resignation level is pending only in RESIGN_OFFERED, "
            f"not in {phase.name}"
        )
        raise InvalidStateError(msg)
    if pending and state.resignation is None:
        msg = "a match in RESIGN_OFFERED records the level of the resignation offered"
        raise InvalidStateError(msg)
    over = phase is Phase.MATCH_OVER
    if state.winner is not None and not over:
        msg = f"a match has a winner only once it is over, not in {phase.name}"
        raise InvalidStateError(msg)
    if over and state.winner is None:
        msg = "a match in MATCH_OVER records its winner"
        raise InvalidStateError(msg)
    if state.game_number < 0:
        msg = (
            f"the game number counts the games started, from 0, not {state.game_number}"
        )
        raise InvalidStateError(msg)
    if state.crawford is not CrawfordStatus.NONE and not state.settings.crawford:
        msg = (
            f"{state.crawford.name} needs a match with the Crawford rule, which this "
            "one does not have"
        )
        raise InvalidStateError(msg)


def _check_game(state: MatchState, game: GameState) -> None:
    """Raise :class:`InvalidStateError` unless the game suits the match."""
    if state.crawford is CrawfordStatus.CRAWFORD and game.cube != Cube():
        owner = "nobody" if game.cube.owner is None else game.cube.owner.name.title()
        msg = (
            "nobody doubles in the Crawford game, so its cube stays centred at 1, "
            f"not {game.cube.value} owned by {owner}"
        )
        raise InvalidStateError(msg)
    variant = game.board.variant
    if variant != state.settings.variant:
        msg = (
            f"the board belongs to the {variant.name} variant, but the match "
            f"plays {state.settings.variant.name}"
        )
        raise InvalidStateError(msg)
    if game.cube.value > state.settings.max_cube:
        msg = (
            f"the cube is at {game.cube.value}, above the maximum of "
            f"{state.settings.max_cube} for this match"
        )
        raise InvalidStateError(msg)
