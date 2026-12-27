"""The learning curve's measure: the network against PubEval, in duplicate-dice games.

Every so many games of a run, the network plays a short series against PubEval,
Tesauro's benchmark (BG-33), in the arena (BG-31): single money games without the cube,
in pairs that share their dice with the sides swapped, so that luck cancels in each
pair. The network plays at 0 plies, as the TD bots of the ladder do (spec BG-54, Q006).
The result is its points per game, with the interval of the arena's report, which is
the curve BG-55 reads.

The gate (BG-55) plays the same series, against PubEval or against the reigning
champion, a network that plays at 0 plies too (:func:`evaluate_against_network`).
"""

from backgammon_ai.arena import (
    PolicySeat,
    Seat,
    Series,
    Summary,
    play_series,
    summarize,
)
from backgammon_ai.policies import PubEvalPolicy
from backgammon_ai.search import SearchPolicy
from backgammon_ai.td import ENCODING_ID, TDEvaluator, TDNetwork

__all__ = ["evaluate_against_network", "evaluate_against_pubeval"]


def evaluate_against_pubeval(
    network: TDNetwork, *, games: int, seed: int, encoding: str = ENCODING_ID
) -> Summary:
    """Play ``network`` against PubEval and sum the games up, from the network's side.

    :param network: The network, which plays both its games of each pair as White and
        as Black in turn, at 0 plies.
    :param games: How many games: even, at least 4, so that there are two pairs.
    :param seed: The series' seed: the same seed gives the same dice at every call,
        so the points of two networks are measured on the same games.
    :param encoding: The name of the encoding the network reads.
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
    return _play(network, PolicySeat(PubEvalPolicy()), games, seed, encoding)


def evaluate_against_network(  # noqa: PLR0913 - two networks and their encodings
    network: TDNetwork,
    opponent: TDNetwork,
    *,
    games: int,
    seed: int,
    encoding: str = ENCODING_ID,
    opponent_encoding: str = ENCODING_ID,
) -> Summary:
    """Play ``network`` against another network and sum the games up, as the first's.

    Both play at 0 plies, in duplicate pairs, so the same two networks and the same
    seed give the same games. A network against itself ends every pair level: the two
    games of a pair are the same game with the sides swapped.

    :param network: The first network, which the summary is read from.
    :param opponent: The second network, such as the reigning champion.
    :param games: How many games: even, at least 4, so that there are two pairs.
    :param seed: The series' seed.
    :param encoding: The name of the encoding the first network reads.
    :param opponent_encoding: The name of the encoding the second network reads: a
        network of the expert encoding may play one of Tesauro's.
    :return: The summary, from ``network``'s side.
    :raises ~backgammon_ai.errors.InvalidConfigurationError: If ``games`` is odd or
        less than one.

    >>> from backgammon_ai.td import random_network
    >>> first = random_network(1, hidden_units=4)
    >>> summary = evaluate_against_network(first, first, games=4, seed=1)
    >>> summary.points_per_game
    0.0
    """
    benchmark = PolicySeat(
        SearchPolicy(TDEvaluator(opponent, opponent_encoding), plies=0)
    )
    return _play(network, benchmark, games, seed, encoding)


def _play(
    network: TDNetwork, opponent: Seat, games: int, seed: int, encoding: str
) -> Summary:
    """Play ``network`` against ``opponent`` in duplicate pairs, from its side."""
    series = Series(games=games, seed=seed, duplicate=True)
    candidate = PolicySeat(SearchPolicy(TDEvaluator(network, encoding), plies=0))
    return summarize(list(play_series(candidate, opponent, series)), series)
