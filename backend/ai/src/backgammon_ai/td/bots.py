"""The TD bots of the ladder: the champion's search, with its model loaded once.

A TD bot is the n-ply search (:class:`~backgammon_ai.search.SearchPolicy`) over a
:class:`~backgammon_ai.td.evaluator.TDEvaluator` on the committed champion (spec
BG-56): :func:`td_policy` builds it, and :func:`champion_evaluator` loads the
champion, once for the process, so that every bot, and every match of an arena run
that builds its bots again, shares one network.

The bot decides the doubling cube with a cube strategy, over the network's chances of
the position (spec BG-58); a bot without one follows the baseline rule.

A model that cannot be read is refused when the bot is built, never at its first
decision. A pickled bot carries its network's arrays, about 130 KB, which a worker
unpickles for every decision it makes; measured through a real pool, that adds about
24 microseconds to a round trip of 270 (spec BG-56, Q003), so the arena's bot stays a
plain search policy that decides, pickled, exactly as the original (ADR-012).

The server's seat differs (spec BG-63, Q004): :class:`ChampionPolicy` is only its
settings, and finds the champion through the process's cache, so a decision pickles a
few dozen bytes and no worker reads or unpickles the network per decision. A pool
whose workers start with :func:`warm_champion` load it once each, at their start.
"""

import functools
import logging
from pathlib import Path
from typing import Final, override

from backgammon_ai.cube import STANDARD_STRATEGY, CubeStrategy
from backgammon_ai.decisions import DecisionRequest
from backgammon_ai.policy import CubeAction, DoubleResponse, Policy
from backgammon_ai.search.cube_play import CubePlayer
from backgammon_ai.search.expectiminimax import DEFAULT_TOP_K, check_settings
from backgammon_ai.search.fast import check_budget, check_depth
from backgammon_ai.search.policy import SearchPolicy
from backgammon_ai.td.champion import CHAMPION_FOLDER, load_champion
from backgammon_ai.td.errors import ModelFileError
from backgammon_ai.td.evaluator import TDEvaluator
from backgammon_engine import PlayId

__all__ = [
    "DEADLINE_BUDGET",
    "ChampionPolicy",
    "champion_evaluator",
    "td_policy",
    "warm_champion",
]

_LOGGER: Final = logging.getLogger(__name__)

DEADLINE_BUDGET: Final = 4.0
"""Seconds: the budget of a server seat's search, a second below the 5 s deadline of
a built-in bot (ADR-012), for the pool and for the chance node the search stops at
(spec BG-56, Q005)."""


def champion_evaluator(folder: Path | None = None) -> TDEvaluator:
    """Return the evaluator of the champion in ``folder``, loaded once per process.

    The evaluator keeps no state, so every bot may share it. A folder that cannot be
    loaded is not remembered: the next call tries it again.

    :param folder: The champion's folder; the committed one when omitted.
    :raises ~backgammon_ai.td.errors.ModelFileError: If the folder holds no champion
        this code reads (see :func:`~backgammon_ai.td.champion.load_champion`).
    """
    return _evaluator(CHAMPION_FOLDER if folder is None else folder)


@functools.cache
def _evaluator(folder: Path) -> TDEvaluator:
    """Load the champion in ``folder`` and return its evaluator; kept per folder."""
    model = load_champion(folder)
    return TDEvaluator(model.network, model.encoding)


def td_policy(
    plies: int,
    *,
    top_k: int = DEFAULT_TOP_K,
    budget: float | None = None,
    folder: Path | None = None,
    cube_strategy: CubeStrategy | None = STANDARD_STRATEGY,
) -> SearchPolicy:
    """Return the TD bot that searches ``plies`` plies on the champion.

    The bot decides the doubling cube by ``cube_strategy`` on the champion's own chances
    of the position (spec BG-58): Janowski's model in money games and the match equity
    table in matches, unless another strategy is given.

    :param plies: How many plies to look past each play; 0 plays the network's
        greedy choice (see :class:`~backgammon_ai.search.SearchPolicy`).
    :param top_k: How many plays to search at each node searched 1 ply or more.
    :param budget: The seconds a decision may take, for a server seat, or ``None``
        for the fixed depth the arena plays, which repeats from a seed.
    :param folder: The champion's folder; the committed one when omitted.
    :param cube_strategy: Decides the cube; ``None`` for the baseline rule of the other
        bots (BG-32), which is what the arena's ``-baseline`` bots play.
    :raises ~backgammon_ai.td.errors.ModelFileError: If the champion cannot be loaded.
    :raises ~backgammon_ai.errors.InvalidConfigurationError: If a setting is out of
        range (see :class:`~backgammon_ai.search.SearchPolicy`).

    >>> bot = td_policy(1)
    >>> bot.plies, bot.top_k, bot.budget
    (1, 8, None)
    >>> bot.cube is not None, td_policy(1, cube_strategy=None).cube is None
    (True, True)
    """
    evaluator = champion_evaluator(folder)
    return SearchPolicy(
        evaluator,
        plies=plies,
        top_k=top_k,
        budget=budget,
        cube=None if cube_strategy is None else CubePlayer(cube_strategy, evaluator),
    )


class ChampionPolicy(Policy):
    """The TD bot of a server seat: its settings, and the champion found where it runs.

    It plays exactly as ``td_policy(plies, top_k=top_k, budget=budget)`` does, but keeps
    no network: a copy sent to a pool worker is three numbers, and the worker builds the
    bot once, from the champion that :func:`champion_evaluator` loads once per process.
    A worker that started with :func:`warm_champion` has loaded it already.

    :param plies: How many plies to look past each play.
    :param top_k: How many plays to search at each node searched 1 ply or more.
    :param budget: The seconds a decision may take, or ``None`` for a fixed depth.
    :raises ~backgammon_ai.errors.InvalidConfigurationError: If a setting is out of
        range; the champion is not read until a decision needs it.

    >>> import pickle
    >>> seat = ChampionPolicy(2, top_k=4, budget=DEADLINE_BUDGET)
    >>> len(pickle.dumps(seat)) < 200
    True
    """

    __slots__ = ("budget", "plies", "top_k")

    def __init__(
        self, plies: int, *, top_k: int = DEFAULT_TOP_K, budget: float | None = None
    ) -> None:
        """Check the settings and keep them."""
        check_settings(plies, top_k)
        check_depth(plies)
        if budget is not None:
            check_budget(budget)
        self.plies = plies
        self.top_k = top_k
        self.budget = budget

    @override
    def choose_play(self, request: DecisionRequest) -> PlayId:
        """Return the play the champion's search chooses."""
        return self._bot().choose_play(request)

    @override
    def cube_action(self, request: DecisionRequest) -> CubeAction:
        """Double or roll, by the cube strategy over the champion's chances."""
        return self._bot().cube_action(request)

    @override
    def respond_double(self, request: DecisionRequest) -> DoubleResponse:
        """Take or drop, by the cube strategy over the champion's chances."""
        return self._bot().respond_double(request)

    def _bot(self) -> SearchPolicy:
        """Return the search bot of these settings, built once per process."""
        return _seat_bot(self.plies, self.top_k, self.budget)


@functools.cache
def _seat_bot(plies: int, top_k: int, budget: float | None) -> SearchPolicy:
    """Build the TD bot of these settings on the champion; kept per process."""
    return td_policy(plies, top_k=top_k, budget=budget)


def warm_champion() -> None:
    """Load the champion in this process, so the first decision does not.

    It is a pool's worker initializer (``PolicyPool(initializer=warm_champion)``). It
    never raises: a champion that cannot be loaded is logged, and a decision that needs
    it fails in the worker, which the agent answers with its fallback.
    """
    try:
        champion_evaluator()
    except ModelFileError as error:
        _LOGGER.warning(
            "a pool worker cannot load the TD champion in %s: %s",
            CHAMPION_FOLDER,
            error,
        )
