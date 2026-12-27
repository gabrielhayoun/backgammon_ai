"""The learning curve's measure: the network against PubEval in duplicate-dice games."""

import pytest

from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.td import random_network
from backgammon_training.evaluation import (
    evaluate_against_network,
    evaluate_against_pubeval,
)

NETWORK = random_network(1, hidden_units=8)


def test_the_network_plays_pairs_of_games_against_pubeval() -> None:
    summary = evaluate_against_pubeval(NETWORK, games=6, seed=1)

    assert (summary.games, summary.units) == (6, 3)
    assert summary.first.wins + summary.second.wins == 6
    assert summary.points_interval is not None
    interval = summary.points_interval
    assert interval.low <= summary.points_per_game <= interval.high


def test_the_same_seed_measures_the_same_games() -> None:
    first = evaluate_against_pubeval(NETWORK, games=6, seed=2)
    second = evaluate_against_pubeval(NETWORK, games=6, seed=2)

    assert first == second


def test_an_untrained_network_loses_to_pubeval() -> None:
    summary = evaluate_against_pubeval(random_network(1), games=10, seed=1)

    assert summary.points_per_game < 0


def test_duplicate_dice_need_an_even_number_of_games() -> None:
    with pytest.raises(InvalidConfigurationError, match="even"):
        evaluate_against_pubeval(NETWORK, games=5, seed=1)


def test_a_network_plays_another_network_in_pairs_with_the_same_dice() -> None:
    summary = evaluate_against_network(
        NETWORK, random_network(2, hidden_units=8), games=6, seed=1
    )

    assert (summary.games, summary.units) == (6, 3)
    assert summary.first.wins + summary.second.wins == 6
    assert (
        evaluate_against_network(
            NETWORK, random_network(2, hidden_units=8), games=6, seed=1
        )
        == summary
    )


def test_a_network_against_itself_ends_every_pair_level() -> None:
    summary = evaluate_against_network(NETWORK, NETWORK, games=8, seed=3)

    assert summary.points_per_game == 0
    assert summary.points_interval is not None
    assert (summary.points_interval.low, summary.points_interval.high) == (0, 0)


def test_a_network_against_a_network_needs_an_even_number_of_games() -> None:
    with pytest.raises(InvalidConfigurationError, match="even"):
        evaluate_against_network(NETWORK, NETWORK, games=3, seed=1)


# ----------------------------------------- the expert encoding, two layers (BG-87)


def test_an_expert_network_plays_pubeval_by_its_own_encoding() -> None:
    network = random_network(2, hidden_layers=(6, 3), inputs=229, scale=0.5)

    summary = evaluate_against_pubeval(network, games=4, seed=1, encoding="expert-v1")

    assert (summary.games, summary.units) == (4, 2)
    again = evaluate_against_pubeval(network, games=4, seed=1, encoding="expert-v1")
    assert summary == again


def test_networks_of_two_encodings_play_each_other_and_themselves_level() -> None:
    expert = random_network(2, hidden_units=6, inputs=229, scale=0.5)

    summary = evaluate_against_network(
        expert, NETWORK, games=4, seed=1, encoding="expert-v1"
    )
    itself = evaluate_against_network(
        expert,
        expert,
        games=4,
        seed=1,
        encoding="expert-v1",
        opponent_encoding="expert-v1",
    )

    assert summary.games == 4
    assert itself.points_per_game == 0.0
