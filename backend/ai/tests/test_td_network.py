"""The TD network: its parameters, its forward pass, and its initial weights (BG-53).

The forward pass is checked against a pure-Python reference that runs the network
neuron by neuron with ``math.exp`` (``ai_test_td``), on random networks: the ticket
asks for agreement to 1e-6; float64 arithmetic gives it to 1e-12 (spec Q003).
"""

import pickle
import warnings
from typing import Final

import numpy as np
import pytest
from ai_test_td import (
    SEED,
    TOLERANCE,
    drawn_positions,
    reference_inputs,
    reference_outputs,
    seeded_network,
)
from hypothesis import given
from hypothesis import strategies as st

from backgammon_ai.search import Position
from backgammon_ai.td import (
    HIDDEN_UNITS,
    INITIAL_SCALE,
    INPUTS,
    OUTPUTS,
    InvalidNetworkError,
    TDNetwork,
    encode,
    encode_batch,
    random_network,
)
from backgammon_engine import STANDARD

SEEDED: Final = seeded_network()
START: Final = Position(STANDARD.start_layout, STANDARD.start_layout)


def arrays(network: TDNetwork) -> list[list[float]]:
    """Return a network's four arrays, flattened, in their order."""
    return [
        network.hidden_weights.ravel().tolist(),
        network.hidden_biases.tolist(),
        network.output_weights.ravel().tolist(),
        network.output_biases.tolist(),
    ]


def shaped(hidden: int) -> dict[str, np.ndarray]:
    """Return arrays of the right shapes for ``hidden`` hidden units, all zeros."""
    return {
        "hidden_weights": np.zeros((INPUTS, hidden)),
        "hidden_biases": np.zeros(hidden),
        "output_weights": np.zeros((hidden, OUTPUTS)),
        "output_biases": np.zeros(OUTPUTS),
    }


# -------------------------------------------------------- the parameters


def test_the_network_has_196_inputs_80_hidden_units_and_5_outputs_by_default() -> None:
    assert (INPUTS, HIDDEN_UNITS, OUTPUTS) == (196, 80, 5)
    assert SEEDED.hidden_units == HIDDEN_UNITS
    assert SEEDED.hidden_weights.shape == (196, 80)
    assert SEEDED.hidden_biases.shape == (80,)
    assert SEEDED.output_weights.shape == (80, 5)
    assert SEEDED.output_biases.shape == (5,)


def test_it_keeps_read_only_float64_copies_of_its_arrays() -> None:
    given_arrays = {
        name: array.astype(np.float32) + 1 for name, array in shaped(3).items()
    }

    network = TDNetwork(**given_arrays)  # type: ignore[arg-type]  # float32 on purpose
    given_arrays["hidden_weights"][0, 0] = 7

    assert network.hidden_weights[0, 0] == 1.0
    for array in (
        network.hidden_weights,
        network.hidden_biases,
        network.output_weights,
        network.output_biases,
    ):
        assert array.dtype == np.float64
        assert not array.flags.writeable
    with pytest.raises(ValueError, match="read-only"):
        network.output_biases[0] = 1.0


@pytest.mark.parametrize(
    ("name", "shape", "message"),
    [
        ("hidden_weights", (0, 3), r"hidden_weights: an \(I, H\) array"),
        ("hidden_weights", (196,), r"hidden_weights: an \(I, H\) array"),
        ("hidden_weights", (196, 0), r"hidden_weights: an \(I, H\) array"),
        ("hidden_weights", (196, 4), r"hidden_biases: a \(4,\) array"),
        ("hidden_biases", (4,), r"hidden_biases: a \(3,\) array"),
        ("output_weights", (3, 4), r"output_weights: a \(3, 5\) array"),
        ("output_biases", (5, 1), r"output_biases: a \(5,\) array"),
    ],
)
def test_it_refuses_arrays_that_make_no_i_h_5_network(
    name: str, shape: tuple[int, ...], message: str
) -> None:
    given_arrays = shaped(3)
    given_arrays[name] = np.zeros(shape)

    with pytest.raises(InvalidNetworkError, match=message):
        TDNetwork(**given_arrays)


@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf])
def test_it_refuses_a_weight_that_is_not_finite(bad: float) -> None:
    given_arrays = shaped(2)
    given_arrays["output_weights"][1, 4] = bad

    with pytest.raises(InvalidNetworkError, match="output_weights: finite"):
        TDNetwork(**given_arrays)


def test_a_pickled_network_is_equal_and_read_only_too() -> None:
    copy = pickle.loads(pickle.dumps(SEEDED))  # noqa: S301 - bytes this test made

    assert arrays(copy) == arrays(SEEDED)
    assert not copy.hidden_weights.flags.writeable


def test_its_fields_cannot_be_reassigned() -> None:
    with pytest.raises(AttributeError):
        SEEDED.hidden_biases = np.zeros(80)  # type: ignore[misc]  # frozen on purpose


# ------------------------------------------------------- the forward pass


def test_the_seeded_network_matches_the_reference_on_the_start() -> None:
    expected = reference_outputs(SEEDED, reference_inputs(START))

    outputs = SEEDED.forward(encode(START))

    assert outputs.shape == (OUTPUTS,)
    assert outputs.tolist() == pytest.approx(expected, abs=TOLERANCE, rel=0)


@given(
    positions=st.lists(drawn_positions(), min_size=1, max_size=4),
    hidden=st.integers(min_value=1, max_value=8),
    seed=st.integers(min_value=0, max_value=2**32),
)
def test_the_forward_pass_matches_the_reference_on_random_networks(
    positions: list[Position], hidden: int, seed: int
) -> None:
    network = random_network(seed, hidden_units=hidden, scale=1.0)

    outputs = network.forward(encode_batch(positions))

    assert outputs.shape == (len(positions), OUTPUTS)
    for row, position in zip(outputs.tolist(), positions, strict=True):
        expected = reference_outputs(network, reference_inputs(position))
        assert row == pytest.approx(expected, abs=TOLERANCE, rel=0)


@given(positions=st.lists(drawn_positions(), min_size=1, max_size=20))
def test_a_row_of_a_batch_is_the_row_alone(positions: list[Position]) -> None:
    inputs = encode_batch(positions)

    batch = SEEDED.forward(inputs)

    for index, row in enumerate(batch):
        alone = SEEDED.forward(inputs[index : index + 1])[0]
        assert np.abs(row - alone).max() <= TOLERANCE
        assert ((row >= 0) & (row <= 1)).all()


def test_the_layers_compose_into_the_forward_pass() -> None:
    inputs = encode_batch([START, START])

    hidden = SEEDED.hidden_layer(inputs)

    assert hidden.shape == (2, HIDDEN_UNITS)
    assert np.array_equal(SEEDED.output_layer(hidden), SEEDED.forward(inputs))


def test_huge_activations_saturate_without_overflowing() -> None:
    given_arrays = shaped(1)
    given_arrays["hidden_biases"][0] = -1e6
    given_arrays["output_biases"][:] = [1e6, -1e6, 1e6, -1e6, 0]
    network = TDNetwork(**given_arrays)

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        outputs = network.forward(encode(START))

    assert outputs.tolist() == [1.0, 0.0, 1.0, 0.0, 0.5]


# ---------------------------------------------------- the initial weights


def test_a_random_network_is_the_same_for_the_same_seed() -> None:
    assert arrays(random_network(SEED)) == arrays(SEEDED)
    assert arrays(random_network(SEED + 1)) != arrays(SEEDED)


def test_its_weights_are_drawn_uniformly_within_the_scale() -> None:
    network = random_network(7, hidden_units=12, scale=0.25)

    values = np.concatenate([np.ravel(array) for array in arrays(network)])

    assert network.hidden_units == 12
    assert values.size == 196 * 12 + 12 + 12 * 5 + 5
    assert np.abs(values).max() <= 0.25
    assert values.min() < -0.2
    assert values.max() > 0.2
    assert INITIAL_SCALE == 0.1
    assert np.abs(np.concatenate(arrays(SEEDED))).max() <= INITIAL_SCALE


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        ({"seed": -1}, "seed: a whole number, 0 or more"),
        ({"seed": True}, "seed: a whole number, 0 or more"),
        ({"seed": 1.5}, "seed: a whole number, 0 or more"),
        ({"hidden_units": 0}, "hidden_units: a whole number, 1 or more"),
        ({"hidden_units": False}, "hidden_units: a whole number, 1 or more"),
        ({"scale": 0.0}, "scale: a positive, finite number"),
        ({"scale": float("inf")}, "scale: a positive, finite number"),
        ({"scale": True}, "scale: a positive, finite number"),
    ],
)
def test_random_networks_refuse_settings_they_cannot_draw(
    settings: dict[str, object], message: str
) -> None:
    arguments: dict[str, object] = {"seed": 1} | settings

    with pytest.raises(InvalidNetworkError, match=message):
        random_network(**arguments)  # type: ignore[arg-type]  # wrong on purpose


# ------------------------------------------------ a second hidden layer, other inputs


def test_a_second_layer_composes_the_three_layers() -> None:
    network = random_network(5, hidden_layers=(6, 4), inputs=229, scale=0.5)
    x = np.random.default_rng(1).uniform(0.0, 1.0, (3, 229))

    first = 1 / (1 + np.exp(-(x @ network.hidden_weights + network.hidden_biases)))
    assert network.second_weights is not None
    assert network.second_biases is not None
    second = 1 / (1 + np.exp(-(first @ network.second_weights + network.second_biases)))
    expected = 1 / (
        1 + np.exp(-(second @ network.output_weights + network.output_biases))
    )

    np.testing.assert_allclose(network.forward(x), expected, atol=TOLERANCE, rtol=0)
    assert network.layers == (6, 4)
    assert (network.inputs, network.hidden_units) == (229, 6)
    assert network.output_weights.shape == (4, OUTPUTS)
    np.testing.assert_array_equal(
        network.forward(x),
        network.output_layer(network.second_layer(network.hidden_layer(x))),
    )


def test_a_network_of_one_layer_has_no_second_layer() -> None:
    assert SEEDED.layers == (80,)
    assert SEEDED.second_weights is None
    with pytest.raises(InvalidNetworkError, match="no second layer"):
        SEEDED.second_layer(np.zeros(80))


def test_a_champion_shaped_network_computes_what_it_always_did_to_the_last_bit() -> (
    None
):
    inputs = np.random.default_rng(3).uniform(0.0, 1.0, (5, INPUTS))
    hidden = 0.5 + 0.5 * np.tanh(
        0.5 * (inputs @ SEEDED.hidden_weights + SEEDED.hidden_biases)
    )
    outputs = 0.5 + 0.5 * np.tanh(
        0.5 * (hidden @ SEEDED.output_weights + SEEDED.output_biases)
    )

    np.testing.assert_array_equal(SEEDED.forward(inputs), outputs)


def test_a_one_layer_draw_is_the_same_whatever_the_new_arguments() -> None:
    plain = random_network(11, hidden_units=7)
    spelled = random_network(11, hidden_layers=(7,), inputs=INPUTS)

    assert arrays(plain) == arrays(spelled)


def test_a_pickled_deep_network_is_equal_and_read_only() -> None:
    deep = random_network(2, hidden_layers=(5, 3))
    copy = pickle.loads(pickle.dumps(deep))  # noqa: S301 - bytes this test made

    assert copy.layers == (5, 3)
    np.testing.assert_array_equal(copy.second_weights, deep.second_weights)
    assert not copy.second_weights.flags.writeable
    assert not copy.second_biases.flags.writeable


@pytest.mark.parametrize(
    ("second_weights", "second_biases", "message"),
    [
        (np.zeros((4, 2)), None, "come together"),
        (None, np.zeros(2), "come together"),
        (np.zeros((3, 2)), np.zeros(2), "second_weights: a \\(4, H2\\) array"),
        (np.zeros((4, 0)), np.zeros(0), "second_weights: a \\(4, H2\\) array"),
        (np.zeros(4), np.zeros(2), "second_weights: a \\(4, H2\\) array"),
        (np.zeros((4, 2)), np.zeros(3), "second_biases: a \\(2,\\) array"),
    ],
)
def test_a_second_layer_must_fit_the_first(
    second_weights: np.ndarray | None, second_biases: np.ndarray | None, message: str
) -> None:
    given_arrays = {
        "hidden_weights": np.zeros((INPUTS, 4)),
        "hidden_biases": np.zeros(4),
        "output_weights": np.zeros((2, OUTPUTS)),
        "output_biases": np.zeros(OUTPUTS),
    }

    with pytest.raises(InvalidNetworkError, match=message):
        TDNetwork(
            **given_arrays,
            second_weights=second_weights,
            second_biases=second_biases,
        )


def test_the_output_weights_of_a_deep_network_follow_the_second_layer() -> None:
    with pytest.raises(InvalidNetworkError, match="output_weights: a \\(2, 5\\) array"):
        TDNetwork(
            np.zeros((INPUTS, 4)),
            np.zeros(4),
            np.zeros((4, OUTPUTS)),
            np.zeros(OUTPUTS),
            np.zeros((4, 2)),
            np.zeros(2),
        )


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        ({"hidden_layers": ()}, "one or two layers"),
        ({"hidden_layers": (3, 3, 3)}, "one or two layers"),
        ({"hidden_layers": (3, 0)}, "hidden_units: a whole number, 1 or more"),
        ({"inputs": 0}, "inputs: a whole number, 1 or more"),
        ({"inputs": True}, "inputs: a whole number, 1 or more"),
    ],
)
def test_random_networks_refuse_layers_and_inputs_they_cannot_draw(
    settings: dict[str, object], message: str
) -> None:
    arguments: dict[str, object] = {"seed": 1} | settings

    with pytest.raises(InvalidNetworkError, match=message):
        random_network(**arguments)  # type: ignore[arg-type]  # wrong on purpose
