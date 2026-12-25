"""The match equity table: the chance of winning a match from each score.

A **match equity table** (MET) gives, for a player who needs ``a`` more points against
an opponent who needs ``b``, the chance of winning the match when a game is about to
start. The match strategy (:mod:`backgammon_ai.cube.match`) values every result of a
game by it, so a take or a drop follows from the score (spec BG-58).

:data:`KAZAROSS_XG2` is the table the strategy plays on, from
:mod:`backgammon_ai.cube.kazaross_xg2`. Three things about a table:

- a score and its mirror add up to one: the table is made complementary when it is
  read, by taking each entry as the mean of itself and of the mirror's complement, since
  a table rounded to 0.1% disagrees with itself by that much;
- the entries with a side **one away** are those of the **Crawford game**; the games
  after it are **post-Crawford**, valued by a column of their own for the trailer
  (``post_crawford=True``);
- a match is worth 1 once the player needs no more points, and 0 once the opponent does.

A score beyond the table's size is cut at it, which is exact for a match to that many
points or fewer, and an approximation for a longer one (spec BG-58, E004).
"""

from collections.abc import Sequence

from backgammon_ai.cube.kazaross_xg2 import PERCENT, POST_CRAWFORD_PERCENT
from backgammon_ai.errors import InvalidConfigurationError

__all__ = ["KAZAROSS_XG2", "MatchEquityTable"]

_PERCENT: float = 100.0
_SLACK: float = 0.25
"""How far, in percent, a table's mirror entries may be from adding up to 100: the
rounding of a published table to 0.1% gives 0.1, and a typo gives more."""


class MatchEquityTable:
    """A match equity table, read from percentages.

    :param rows: The chance of winning, in percent, for the player ``a`` away (row
        ``a``, from 1) against the player ``b`` away (column ``b``): a square table. The
        entries with a side one away are the Crawford game's.
    :param post_crawford: The chance of the trailer ``n`` away against a leader one
        away after the Crawford game, in percent, for ``n`` from 1: as many as the
        table has rows.
    :raises InvalidConfigurationError: If the table is empty or not square, a column is
        missing, a value is not a percentage, the diagonal is not even, or a score and
        its mirror do not add up to 100%.

    >>> table = MatchEquityTable(
    ...     rows=((50.0, 60.0), (40.0, 50.0)), post_crawford=(50.0, 45.0)
    ... )
    >>> table.size, table.equity(1, 2), table.equity(2, 1)
    (2, 0.6, 0.4)
    >>> table.equity(0, 2), table.equity(2, 1, post_crawford=True)
    (1.0, 0.45)
    """

    __slots__ = ("_post", "_rows")

    def __init__(
        self, *, rows: Sequence[Sequence[float]], post_crawford: Sequence[float]
    ) -> None:
        """Check the table, make it complementary and keep it as chances."""
        size = len(rows)
        _check_shape(rows, post_crawford)
        self._rows = tuple(
            tuple(
                (rows[a][b] + _PERCENT - rows[b][a]) / 2.0 / _PERCENT
                for b in range(size)
            )
            for a in range(size)
        )
        self._post = tuple(value / _PERCENT for value in post_crawford)

    @property
    def size(self) -> int:
        """How many points away the table goes: 15 for Kazaross-XG2."""
        return len(self._rows)

    def equity(
        self, away: int, opponent_away: int, *, post_crawford: bool = False
    ) -> float:
        """Return the chance of winning the match for the player ``away`` points away.

        :param away: The points the player needs; 0 or less means it has won.
        :param opponent_away: The points its opponent needs; 0 or less means the
            opponent has won.
        :param post_crawford: Whether the game about to start is a post-Crawford one:
            when a side is one away, the trailer's chances come from the post-Crawford
            column and not from the table, which holds the Crawford game's.
        :return: A chance from 0 to 1. Scores beyond the table's size are cut at it.
        """
        if away <= 0:
            return 1.0
        if opponent_away <= 0:
            return 0.0
        mine = min(away, self.size)
        theirs = min(opponent_away, self.size)
        if post_crawford:
            if theirs == 1:
                return self._post[mine - 1]
            if mine == 1:
                return 1.0 - self._post[theirs - 1]
        return self._rows[mine - 1][theirs - 1]


def _check_shape(
    rows: Sequence[Sequence[float]], post_crawford: Sequence[float]
) -> None:
    """Raise :class:`InvalidConfigurationError` unless the table is a table."""
    size = len(rows)
    if size < 1:
        msg = "a match equity table has at least one row"
        raise InvalidConfigurationError(msg)
    if any(len(row) != size for row in rows):
        msg = f"a match equity table is square: {size} rows of {size} columns"
        raise InvalidConfigurationError(msg)
    if len(post_crawford) != size:
        msg = (
            f"the post-Crawford column has one entry for each of the {size} rows, "
            f"not {len(post_crawford)}"
        )
        raise InvalidConfigurationError(msg)
    values = [value for row in rows for value in row] + list(post_crawford)
    if not all(0.0 <= value <= _PERCENT for value in values):
        msg = "the table's values are percent, from 0 to 100"
        raise InvalidConfigurationError(msg)
    if any(rows[a][a] != _PERCENT / 2.0 for a in range(size)):
        msg = "a match between equals is even: 50% on the diagonal"
        raise InvalidConfigurationError(msg)
    if any(
        abs(rows[a][b] + rows[b][a] - _PERCENT) > _SLACK
        for a in range(size)
        for b in range(a)
    ):
        msg = (
            "a score and its mirror add up to 100%: each is the complement of the other"
        )
        raise InvalidConfigurationError(msg)


KAZAROSS_XG2: MatchEquityTable = MatchEquityTable(
    rows=PERCENT, post_crawford=POST_CRAWFORD_PERCENT
)
"""The Kazaross-XG2 table, 1 to 15 away, with its post-Crawford column (spec BG-58,
Q004)."""
