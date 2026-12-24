"""``SearchPolicy``: the bot that plays the play the search values best.

It looks ``plies`` plies past each play with expectiminimax
(:class:`~backgammon_ai.search.expectiminimax.Expectiminimax`), over an
:class:`~backgammon_ai.search.evaluator.Evaluator` it is given, and plays the best
value, the lowest play id among equals. At 0 plies it is the evaluator's own greedy
bot; at 1 ply it also weighs everything the opponent can roll and reply.

Its cube decisions follow the baseline rule of the M2 policy bots
(:mod:`~backgammon_ai.policies.cube_baseline`) until the M4 cube strategy; the
search's values are cubeless and the evaluators know nothing of gammons, so they
cannot judge a double yet. Resignation offers are answered by the rule every policy
bot shares (ADR-012), and it never offers to resign.
"""

from typing import Final, override

from backgammon_ai.decisions import DecisionRequest
from backgammon_ai.policies.cube_baseline import (
    baseline_cube_action,
    baseline_double_response,
)
from backgammon_ai.policy import CubeAction, DoubleResponse, Policy
from backgammon_ai.search.evaluator import Evaluator, Position
from backgammon_ai.search.expectiminimax import (
    DEFAULT_TOP_K,
    Expectiminimax,
    check_settings,
)
from backgammon_engine import PlayId

__all__ = ["DEFAULT_PLIES", "SearchPolicy"]

DEFAULT_PLIES: Final = 1
"""The depth a search bot plays at unless told: one roll of the opponent ahead, which
decides in tens of milliseconds where 2 plies take seconds (spec BG-47, Q009)."""


class SearchPolicy(Policy):
    """Plays the play whose value, searched ``plies`` deep, is the highest.

    It keeps only its settings, so a pickled copy in a worker process decides
    exactly as the original, and the same request always gets the same play, as
    long as the evaluator keeps no state either (ADR-012).

    :param evaluator: Values the positions the search stops at.
    :param plies: How many plies to look past each play: 0 plays the evaluator's
        greedy choice; 1 averages over the opponent's rolls and best replies.
    :param top_k: How many plays to search at each node searched 1 ply or more,
        chosen by their 0-ply values.
    :raises InvalidConfigurationError: If ``plies`` is not a whole number at least 0,
        or ``top_k`` one at least 1.

    >>> from backgammon_ai.decisions import pending_decision
    >>> from backgammon_ai.evaluators import HeuristicEvaluator
    >>> from backgammon_ai.notation import play_notation
    >>> from backgammon_engine import CreateMatch, Dice, MatchDecider, MatchSettings
    >>> from backgammon_engine import SeatId, StartGame
    >>> decider = MatchDecider()
    >>> settings = MatchSettings(length=1, crawford=False, jacoby=False)
    >>> create = CreateMatch(settings=settings, white=SeatId("a"), black=SeatId("b"))
    >>> state = decider.fold(decider.decide(None, create))
    >>> state = decider.fold(
    ...     decider.decide(state, StartGame(opening=Dice(3, 1))), state
    ... )
    >>> request = pending_decision(state)
    >>> policy = SearchPolicy(HeuristicEvaluator(), plies=1)
    >>> play_notation(request.plays[policy.choose_play(request)])
    '8/5 6/5'
    """

    __slots__ = ("evaluator", "plies", "top_k")

    def __init__(
        self,
        evaluator: Evaluator,
        plies: int = DEFAULT_PLIES,
        top_k: int = DEFAULT_TOP_K,
    ) -> None:
        """Check the settings and keep them."""
        check_settings(plies, top_k)
        self.evaluator = evaluator
        self.plies = plies
        self.top_k = top_k

    @override
    def choose_play(self, request: DecisionRequest) -> PlayId:
        """Return the id of the play with the highest value; the lowest of equals."""
        board = request.game.board
        side = request.side
        position = Position(
            on_roll=board.counts(side), opponent=board.counts(side.opponent)
        )
        search = Expectiminimax(self.evaluator, top_k=self.top_k, variant=board.variant)
        values = search.play_values(position, request.plays, plies=self.plies)
        best_id = 0
        best: float | None = None
        for play_id, value in enumerate(values):
            if value is not None and (best is None or value > best):
                best_id, best = play_id, value
        return PlayId(best_id)

    @override
    def cube_action(self, request: DecisionRequest) -> CubeAction:
        """Double or roll by the baseline cube rule."""
        return baseline_cube_action(request)

    @override
    def respond_double(self, request: DecisionRequest) -> DoubleResponse:
        """Take or drop by the baseline cube rule."""
        return baseline_double_response(request)
