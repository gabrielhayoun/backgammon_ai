"""The learning curve's measure: the network against PubEval, in duplicate-dice games.

Every so many games of a run, the network plays a short series against PubEval,
Tesauro's benchmark (BG-33), in the arena (BG-31): single money games without the cube,
in pairs that share their dice with the sides swapped, so that luck cancels in each
pair. The network plays at 0 plies, as the TD bots of the ladder do (spec BG-54, Q006).
The result is its points per game, with the interval of the arena's report, which is
the curve BG-55 reads.
"""

from backgammon_ai.arena import PolicySeat, Series, Summary, play_series, summarize
from backgammon_ai.policies import PubEvalPolicy
from backgammon_ai.search import SearchPolicy
from backgammon_ai.td import TDEvaluator, TDNetwork

__all__ = ["evaluate_against_pubeval"]


def evaluate_against_pubeval(network: TDNetwork, *, games: int, seed: int) -> Summary:
    """Play ``network`` against PubEval and sum the games up, from the network's side.

    :param network: The network, which plays both its games of each pair as White and
        as Black in turn, at 0 plies.
    :param games: How many games: even, at least 4, so that there are two pairs.
    :param seed: The series' seed: the same seed gives the same dice at every call,
        so the points of two networks are measured on the same games.
    :return: The summary: points per game with its 95% interval over the pairs, the
        win rate and the gammons and backgammons.
    :raises ~backgammon_ai.errors.InvalidConfigurationError: If ``games`` is odd or
        less than one.

    >>> from backgammon_ai.td import random_network
    >>> summary = evaluate_against_pubeval(
    ...     random_network(1, hidden_units=4), games=4, seed=1
    ... )
    >>> summary.games, summary.units
    (4, 2)
    """
    series = Series(games=games, seed=seed, duplicate=True)
    candidate = PolicySeat(SearchPolicy(TDEvaluator(network), plies=0))
    benchmark = PolicySeat(PubEvalPolicy())
    return summarize(list(play_series(candidate, benchmark, series)), series)
