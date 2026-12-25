"""The doubling cube's strategy: whether to double and whether to take (spec BG-58).

A :class:`CubeStrategy` answers the cube's two questions from numbers: the cube's
:class:`CubeSituation` and the position's :class:`Chances`, the network's five outputs
for the side on roll. It knows no network and no match, so it is tested with numbers
and replaced without touching either (the search's
:class:`~backgammon_ai.search.CubePlayer` delegates a policy's cube decisions to one):

- :mod:`~backgammon_ai.cube.chances` and :mod:`~backgammon_ai.cube.situation` hold the
  two values, with the bounds the strategy puts on the network's gammon chances;
- :mod:`~backgammon_ai.cube.janowski` holds :class:`JanowskiStrategy`, Rick Janowski's
  model of the cube for money games, with a cube-life index of 0.68 and the Jacoby rule;
- :mod:`~backgammon_ai.cube.equity_table` and :mod:`~backgammon_ai.cube.kazaross_xg2`
  hold :class:`MatchEquityTable` and the Kazaross-XG2 table as data;
- :mod:`~backgammon_ai.cube.match` holds :class:`MatchStrategy`, the same lines in
  match-winning chances, with the Crawford and post-Crawford games and the dead cube;
- :mod:`~backgammon_ai.cube.standard` holds :class:`StandardStrategy`, which asks the
  first about a money game and the second about a match: the TD bots' strategy.

The package imports the engine and the AI package's errors only, and no numpy. Every
public name of the modules is importable from here.

>>> from backgammon_ai.cube import STANDARD_STRATEGY, Chances, CubeSituation
>>> even = Chances(0.5, 0.0, 0.0, 0.0, 0.0)
>>> STANDARD_STRATEGY.should_double(CubeSituation(), even)
False
>>> STANDARD_STRATEGY.should_take(CubeSituation(), even)
True
"""

from backgammon_ai.cube.chances import (
    MAX_BACKGAMMON_SHARE,
    MAX_GAMMON_SHARE,
    Chances,
    ChanceValues,
)
from backgammon_ai.cube.equity_table import KAZAROSS_XG2, MatchEquityTable
from backgammon_ai.cube.janowski import (
    DEFAULT_CUBE_LIFE,
    JanowskiStrategy,
    check_cube_life,
    take_point,
)
from backgammon_ai.cube.match import MatchStrategy
from backgammon_ai.cube.situation import CubeSituation
from backgammon_ai.cube.standard import STANDARD_STRATEGY, StandardStrategy
from backgammon_ai.cube.strategy import CubeStrategy

__all__ = [
    "DEFAULT_CUBE_LIFE",
    "KAZAROSS_XG2",
    "MAX_BACKGAMMON_SHARE",
    "MAX_GAMMON_SHARE",
    "STANDARD_STRATEGY",
    "ChanceValues",
    "Chances",
    "CubeSituation",
    "CubeStrategy",
    "JanowskiStrategy",
    "MatchEquityTable",
    "MatchStrategy",
    "StandardStrategy",
    "check_cube_life",
    "take_point",
]
