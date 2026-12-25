"""The cube's situation, as the side that decides sees it.

:class:`CubeSituation` holds what a cube decision needs besides the position's
chances: the cube, the score and the rules (spec BG-58, Q002). It is a value of plain
numbers, so a strategy is tested without a match. ``search.cube_play`` builds it from a
decision request.
"""

from dataclasses import dataclass
from typing import Final

from backgammon_ai.errors import InvalidRequestError
from backgammon_engine import (
    DEFAULT_MAX_CUBE,
    CrawfordStatus,
    is_valid_cube_value,
)

__all__ = ["CubeSituation"]

_NO_AWAY: Final = "a money game has no score, so no points to go"


@dataclass(frozen=True, slots=True, kw_only=True)
class CubeSituation:
    """The cube and the score for the side that decides a cube question.

    For a double, the side is the one on roll, and the cube is centred or its own; for
    a take, the side is the one doubled. In both, the cube is worth what it shows
    before any double.

    :param cube: The value of the cube before the double.
    :param centred: Whether nobody owns the cube. A side that may double owns the cube
        when it is not centred.
    :param max_cube: The highest value the cube may reach.
    :param length: The points a side needs to win the match, or ``None`` for a money
        game.
    :param my_score: The points the deciding side has won; 0 in a money game.
    :param their_score: The points its opponent has won.
    :param crawford: Where the game stands under the Crawford rule.
    :param crawford_rule: Whether the match plays the Crawford rule.
    :param jacoby: Whether a money game plays the Jacoby rule: gammons count only once
        the cube has been turned.
    :raises InvalidRequestError: If a value cannot arise: a cube that is not a power of
        two or passes the maximum, a score in a money game or a score outside the
        match, a Crawford game without the rule or in a money game, or the Jacoby rule
        in a match.

    >>> situation = CubeSituation(
    ...     length=5, my_score=2, their_score=4, crawford_rule=True
    ... )
    >>> situation.my_away, situation.their_away
    (3, 1)
    """

    cube: int = 1
    centred: bool = True
    max_cube: int = DEFAULT_MAX_CUBE
    length: int | None = None
    my_score: int = 0
    their_score: int = 0
    crawford: CrawfordStatus = CrawfordStatus.NONE
    crawford_rule: bool = False
    jacoby: bool = False

    def __post_init__(self) -> None:
        """Check the cube, the match and the rules, in that order."""
        if not is_valid_cube_value(self.cube) or not is_valid_cube_value(self.max_cube):
            msg = (
                "the cube and its maximum are powers of two (1, 2, 4...), not "
                f"{self.cube} and {self.max_cube}"
            )
            raise InvalidRequestError(msg)
        if self.cube > self.max_cube:
            msg = (
                f"the cube shows {self.cube}, which passes the maximum {self.max_cube}"
            )
            raise InvalidRequestError(msg)
        if self.length is None:
            self._check_money_game()
        else:
            self._check_match(self.length)

    def _check_money_game(self) -> None:
        """Raise unless this is the situation of a money game."""
        if self.my_score or self.their_score:
            raise InvalidRequestError(_NO_AWAY)
        if self.crawford is not CrawfordStatus.NONE or self.crawford_rule:
            msg = "the Crawford rule only applies to matches, not to a money game"
            raise InvalidRequestError(msg)

    def _check_match(self, length: int) -> None:
        """Raise unless this is the situation of a game of a match to ``length``."""
        if length < 1:
            msg = f"a match is played to at least 1 point, not {length}"
            raise InvalidRequestError(msg)
        if self.jacoby:
            msg = "the Jacoby rule only applies to money games, not to a match"
            raise InvalidRequestError(msg)
        if not (0 <= self.my_score < length and 0 <= self.their_score < length):
            msg = (
                f"in a match to {length} a game in progress has scores of 0 up to "
                f"below the length, not {self.my_score} and {self.their_score}"
            )
            raise InvalidRequestError(msg)
        if self.crawford is not CrawfordStatus.NONE and not self.crawford_rule:
            msg = "a Crawford game belongs to a match that plays the Crawford rule"
            raise InvalidRequestError(msg)

    @property
    def my_away(self) -> int:
        """The points the deciding side needs to win the match.

        :raises InvalidRequestError: In a money game, which has no score.
        """
        return self._length() - self.my_score

    @property
    def their_away(self) -> int:
        """The points the opponent needs to win the match.

        :raises InvalidRequestError: In a money game, which has no score.
        """
        return self._length() - self.their_score

    def _length(self) -> int:
        """Return the match's length, or raise in a money game."""
        if self.length is None:
            raise InvalidRequestError(_NO_AWAY)
        return self.length
