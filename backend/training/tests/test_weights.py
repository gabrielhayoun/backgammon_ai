"""The learner's writable weights agree with the read-only network, to the last bit."""

import pickle

import numpy as np
import pytest

from backgammon_ai.td import INPUTS, InvalidNetworkError, TDNetwork, random_network
from backgammon_training.weights import Weights


def test_the_forward_pass_is_the_networks_to_the_last_bit() -> None:
    network = random_network(4, hidden_units=7, scale=0.7)
    weights = Weights.from_network(network)
    inputs = np.random.default_rng(1).uniform(0.0, 2.0, (9, INPUTS))

    hidden, outputs = weights.forward(inputs)

    np.testing.assert_array_equal(outputs, network.forward(inputs))
    np.testing.assert_array_equal(hidden, network.hidden_layer(inputs))
    np.testing.assert_array_equal(
        weights.forward(inputs[0])[1], network.forward(inputs[0])
    )


def test_weights_are_writable_copies_of_the_network() -> None:
    network = random_network(4, hidden_units=3)

    weights = Weights.from_network(network)
    weights.hidden_weights += 1.0

    assert weights.hidden_weights.flags.writeable
    assert not network.hidden_weights.flags.writeable
    assert not np.array_equal(weights.hidden_weights, network.hidden_weights)


def test_the_network_of_weights_is_a_snapshot() -> None:
    weights = Weights.random(5, hidden_units=3, scale=0.1)
    network = weights.network()

    weights.output_biases += 1.0

    assert isinstance(network, TDNetwork)
    assert not np.array_equal(network.output_biases, weights.output_biases)
    assert network.hidden_units == weights.hidden_units == 3


def test_random_weights_are_the_networks_random_draw() -> None:
    weights = Weights.random(6, hidden_units=5, scale=0.2)
    network = random_network(6, hidden_units=5, scale=0.2)

    np.testing.assert_array_equal(weights.hidden_weights, network.hidden_weights)
    np.testing.assert_array_equal(weights.output_biases, network.output_biases)


def test_a_copy_changes_apart_from_the_original() -> None:
    weights = Weights.random(7, hidden_units=2, scale=0.1)

    copy = weights.copy()
    copy.hidden_biases += 1.0

    assert not np.array_equal(copy.hidden_biases, weights.hidden_biases)
    np.testing.assert_array_equal(copy.hidden_weights, weights.hidden_weights)


def test_weights_pickle_for_the_workers() -> None:
    weights = Weights.random(8, hidden_units=4, scale=0.1)

    revived = pickle.loads(pickle.dumps(weights))  # noqa: S301 - our own bytes

    np.testing.assert_array_equal(revived.output_weights, weights.output_weights)


def test_weights_with_other_shapes_make_no_network() -> None:
    weights = Weights.random(8, hidden_units=4, scale=0.1)
    weights.output_biases = np.zeros(3)

    with pytest.raises(InvalidNetworkError, match="output_biases"):
        weights.network()
