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


# ------------------------------------------------------- two layers, other inputs


def test_the_forward_pass_of_two_layers_is_the_networks_to_the_last_bit() -> None:
    network = random_network(4, hidden_layers=(7, 5), inputs=229, scale=0.7)
    weights = Weights.from_network(network)
    inputs = np.random.default_rng(1).uniform(0.0, 2.0, (9, 229))

    first, last, outputs = weights.forward_layers(inputs)

    np.testing.assert_array_equal(outputs, network.forward(inputs))
    np.testing.assert_array_equal(first, network.hidden_layer(inputs))
    np.testing.assert_array_equal(last, network.second_layer(first))
    np.testing.assert_array_equal(weights.forward(inputs)[0], last)
    assert (weights.layers, weights.inputs, weights.second_units) == ((7, 5), 229, 5)


def test_the_two_layers_of_weights_survive_a_copy_a_network_and_a_draw() -> None:
    weights = Weights.random(3, hidden_layers=(4, 2), inputs=229, scale=0.5)
    copy = weights.copy()
    assert copy.second_weights is not None
    assert weights.second_weights is not None
    copy.second_weights += 1.0
    network = weights.network()

    assert not np.array_equal(copy.second_weights, weights.second_weights)
    assert network.layers == (4, 2)
    assert network.second_weights is not None
    np.testing.assert_array_equal(network.second_weights, weights.second_weights)
    assert Weights.from_network(network).layers == (4, 2)
    np.testing.assert_array_equal(
        Weights.random(3, hidden_layers=(4, 2), inputs=229, scale=0.5).second_biases,
        weights.second_biases,
    )


def test_weights_of_one_layer_have_no_second_one() -> None:
    weights = Weights.random(3, hidden_units=4, scale=0.5)

    assert weights.second_weights is None
    assert weights.second_units is None
    assert weights.layers == (4,)
    assert weights.copy().second_biases is None
