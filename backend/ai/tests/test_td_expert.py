"""The expert encoding: 196 raw inputs, then 33 hand-crafted ones (BG-87).

The start position's 33 values are written out by hand. Every other input is checked
against ``reference_expert``, which computes them point by point in plain Python, on
hand-built positions and on drawn ones; the shots and the escapes are checked on
positions whose rolls were counted by hand, and against the engine in
``test_td_expert_engine``.
"""

import math
from collections.abc import Mapping
from typing import Final

import numpy as np
import pytest
from ai_test_td import drawn_positions, reference_expert
from hypothesis import given, settings
from hypothesis import strategies as st

from backgammon_ai.search import Position
from backgammon_ai.td import (
    ENCODING_ID,
    EXPERT_ID,
    EXPERT_INPUTS,
    INPUTS,
    SHARED_FEATURES,
    SIDE_FEATURES,
    InvalidNetworkError,
    encode_batch,
    encode_expert_batch,
    expert_features,
    get_encoding,
    position_counts,
    shots_and_escapes,
)
from backgammon_engine import STANDARD, counts_from

START: Final = Position(STANDARD.start_layout, STANDARD.start_layout)
NAMES: Final = [feature.name for feature in SIDE_FEATURES]


def features(on_roll: Mapping[int, int], opponent: Mapping[int, int]) -> list[float]:
    """Return the 33 expert inputs of a position written as two placements."""
    position = Position(counts_from(on_roll), counts_from(opponent))
    values: list[float] = expert_features(position_counts([position]))[0].tolist()
    return values


def named(values: list[float]) -> dict[str, tuple[float, float]]:
    """Return each side feature's pair of values, the side on roll's first."""
    return {name: (values[i], values[15 + i]) for i, name in enumerate(NAMES)}


# ---------------------------------------------------------------- the layout


def test_the_encoding_is_196_raw_inputs_and_33_more() -> None:
    assert (len(SIDE_FEATURES), len(SHARED_FEATURES)) == (15, 3)
    assert EXPERT_INPUTS == INPUTS + 2 * 15 + 3 == 229
    assert EXPERT_ID == "expert-v1"
    assert get_encoding(EXPERT_ID).inputs == 229
    assert get_encoding(ENCODING_ID).inputs == 196


def test_the_features_are_named_in_the_order_the_documentation_lists_them() -> None:
    assert NAMES == [
        "pips",
        "blots",
        "exposure",
        "escapes",
        "prime",
        "home_points",
        "anchors",
        "advanced_anchor",
        "back",
        "home",
        "spares",
        "stack",
        "made_points",
        "rearmost",
        "crossovers",
    ]
    assert [feature.name for feature in SHARED_FEATURES] == [
        "contact",
        "race_lead",
        "pip_ratio",
    ]
    assert all(feature.meaning for feature in (*SIDE_FEATURES, *SHARED_FEATURES))


def test_an_unknown_encoding_is_refused() -> None:
    with pytest.raises(InvalidNetworkError, match="no encoding is named 'x'"):
        get_encoding("x")


def test_the_raw_block_is_the_champions_encoding_bit_for_bit() -> None:
    expert = encode_expert_batch([START])

    np.testing.assert_array_equal(expert[:, :INPUTS], encode_batch([START]))
    assert expert.shape == (1, 229)


# ------------------------------------------------ the start position, by hand


def test_every_input_of_the_start_position() -> None:
    start_side = [
        167 / 200,  # pips: 2 x 24 + 5 x 13 + 3 x 8 + 5 x 6
        0.0,  # blots
        0.0,  # exposure: no blot to shoot at
        15 / 36,  # escapes: 6-2, 6-3, 6-4, 6-5, 5-3, 5-4 twice each, and 2-2, 3-3, 4-4
        1 / 6,  # prime: no two made points side by side
        1 / 6,  # home_points: the 6-point
        1 / 6,  # anchors: the opponent's ace point
        0.0,  # advanced_anchor
        2 / 15,  # back
        5 / 15,  # home
        7 / 13,  # spares: 3 + 1 + 3
        5 / 15,  # stack
        4 / 7,  # made_points: 6, 8, 13 and 24
        24 / 25,  # rearmost
        34 / 60,  # crossovers: 2 x 4 + 5 x 3 + 3 x 2 + 5 x 1
    ]
    expected = [*start_side, *start_side, 1.0, 0.0, 0.5]

    values = expert_features(position_counts([START]))[0]

    np.testing.assert_allclose(values, expected, rtol=0, atol=1e-15)
    assert len(values) == 33


# ------------------------------------- the shots and the escapes, by hand


def test_a_blot_three_pips_from_a_checker_is_hit_by_14_rolls_of_36() -> None:
    # Side 1's two checkers on its 22 stand 3 pips from side 0's blot on its 6 (side 1's
    # 19). Hit by a 3 (11 rolls), by 2-1 (2: either die first, 21 and 20 are open) or by
    # 1-1 (1: three steps).
    values = named(features({1: 2, 6: 1}, {22: 2, 5: 1}))

    assert values["exposure"] == (14 / 36, 0.0)
    assert values["blots"] == (0.25, 0.25)
    assert values["escapes"] == (1.0, 1.0)  # nothing in front of either rearmost


def test_a_made_point_blocks_the_path_of_a_combined_roll() -> None:
    # As above, but side 0 holds side 1's 21 and 20 (its own 4 and 5): neither 2-1 order
    # can pass, and 1-1 stops at 21. Only the 3s still hit.
    values = named(features({1: 2, 4: 2, 5: 2, 6: 1}, {22: 2}))

    assert values["exposure"][0] == 11 / 36


def test_a_full_prime_stops_every_roll_of_a_checker_behind_it() -> None:
    # Side 1 holds its 7 to 12 (side 0's 18 to 13) in front of side 0's lone checker on
    # its 24: it needs 12 pips and 6-6 meets the made 18.
    prime = dict.fromkeys(range(7, 13), 2)
    values = named(features({24: 1}, prime))

    assert values["escapes"][0] == 0.0
    assert values["prime"][1] == 1.0


def test_a_five_point_prime_leaves_one_escape_6_5() -> None:
    # Side 1 holds its 7 to 11 (side 0's 18 to 14), its 12 open: side 0 reaches 13 from
    # 24 with 6 then 5 or 5 then 6, over 18 or 19, one of them open each way.
    prime = dict.fromkeys(range(7, 12), 2)
    values = named(features({24: 1}, prime))

    assert values["escapes"][0] == 2 / 36
    assert values["prime"][1] == 5 / 6


def test_a_checker_on_the_bar_enters_only_where_the_board_is_open() -> None:
    # Side 1 holds its 1 to 5 (side 0's 24 to 20) and has a blot on its 6 (side 0's
    # 19): side 0's bar checker enters with a 6 only, hitting the blot, and that
    # escapes the made points.
    home = dict.fromkeys(range(1, 6), 2) | {6: 1}
    values = named(features({25: 1, 12: 2}, home))

    assert values["escapes"][0] == 11 / 36
    assert values["exposure"][1] == 11 / 36
    assert values["exposure"][0] == 0.0
    assert values["back"][0] == 1 / 15  # the bar counts as back
    assert values["rearmost"][0] == 1.0


def test_two_checkers_on_the_bar_enter_with_both_dice_and_play_nothing_else() -> None:
    # Side 1's 6 is the only open point of its home board (side 0's 19) and holds a
    # blot. Side 0 enters both checkers with 6-6 (one roll); any roll with one 6 enters
    # one and the other die cannot enter, so the blot is hit by every roll with a 6.
    home = dict.fromkeys(range(1, 6), 2) | {6: 1}
    values = named(features({25: 2}, home))

    assert values["exposure"][1] == 11 / 36


def test_the_die_that_does_not_enter_is_played_on_after_the_entry() -> None:
    # One checker on the bar, a spare on 10. Side 1 holds its 1 to 4 (side 0's 24 to
    # 21), so side 0 enters on its 20 with a 5 or on its 19 with a 6, where side 1's
    # blot sits. Hit by every roll with a 6 (11), and by 5-1 (2): enter on 20, step to
    # 19. Not by 5-5: 20, 15, 10, 5 stop short.
    home = {1: 2, 2: 2, 3: 2, 4: 2, 6: 1}
    values = named(features({25: 1, 10: 1}, home))

    assert values["exposure"][1] == 13 / 36


def test_only_the_die_that_lands_on_a_blot_hits_from_the_bar() -> None:
    # Side 1 holds its 1 to 3 and has a blot on its 4 (side 0's 21); its 5 and 6 are
    # open. Only a 4 enters on the blot, and no other die moves a checker up to it.
    home = {1: 2, 2: 2, 3: 2, 4: 1}
    values = named(features({25: 1}, home))

    assert values["exposure"][1] == 11 / 36


def test_nothing_in_front_of_the_rearmost_checker_means_every_roll_escapes() -> None:
    values = named(features({3: 2, 4: 1}, {20: 2}))

    assert values["escapes"] == (1.0, 1.0)


# ----------------------------------------------------- the counted inputs


def test_the_other_inputs_of_a_position_of_every_kind_agree_with_the_reference() -> (
    None
):
    positions = [
        Position(counts_from({1: 2, 6: 5, 8: 3, 13: 5}), STANDARD.start_layout),
        Position(counts_from({0: 13, 1: 2}), counts_from({0: 8, 2: 7})),
        Position(
            counts_from({25: 2, 20: 2, 21: 3, 3: 4, 9: 1}), counts_from({4: 3, 5: 9})
        ),
        Position(counts_from({0: 15}), counts_from({20: 15})),
        Position(counts_from({1: 15}), counts_from({1: 15})),
    ]
    for position in positions:
        got = expert_features(position_counts([position]))[0].tolist()
        want = reference_expert(position)
        for index, expected in enumerate(want):
            if not math.isnan(expected):
                assert got[index] == pytest.approx(expected, abs=1e-15), index


def test_the_longest_prime_counts_consecutive_made_points_only() -> None:
    values = named(features({2: 2, 3: 2, 6: 2, 7: 2, 8: 2, 9: 2, 10: 2}, {20: 1}))

    assert values["prime"][0] == 5 / 6  # 6 to 10, not 2 to 3
    assert values["made_points"][0] == 1.0  # 7 of 7


def test_a_prime_of_seven_points_counts_as_a_full_prime() -> None:
    values = named(features(dict.fromkeys(range(2, 9), 2), {20: 1}))

    assert values["prime"][0] == 1.0
    assert values["made_points"][0] == 1.0


def test_anchors_and_the_advanced_anchor() -> None:
    values = named(features({20: 2, 24: 2, 22: 3}, {5: 2}))

    assert values["anchors"][0] == 3 / 6
    assert values["advanced_anchor"][0] == 1.0  # the opponent's 5-point
    assert values["advanced_anchor"][1] == 0.0
    assert named(features({21: 2}, {5: 2}))["advanced_anchor"][0] == 1.0  # the 4-point
    assert named(features({22: 2}, {5: 2}))["advanced_anchor"][0] == 0.0


def test_the_shared_inputs_when_the_race_is_on() -> None:
    values = features({1: 2, 2: 3}, {1: 1, 3: 6})

    contact, lead, ratio = values[-3:]
    assert (contact, lead) == (0.0, (19 - 8) / 100)
    assert ratio == 8 / (8 + 19)


def test_the_race_lead_is_kept_between_minus_one_and_one() -> None:
    values = features({1: 1}, {24: 15})

    assert values[-2] == 1.0
    assert values[-1] == 1 / (1 + 360)


# -------------------------------------------------------- properties


@settings(max_examples=60, deadline=None)
@given(positions=st.lists(drawn_positions(), min_size=1, max_size=12))
def test_every_input_stays_within_its_bounds(positions: list[Position]) -> None:
    values = encode_expert_batch(positions)[:, INPUTS:]

    for side in (0, 1):
        for index, feature in enumerate(SIDE_FEATURES):
            column = values[:, side * 15 + index]
            assert (column >= feature.low).all(), feature.name
            assert (column <= feature.high).all(), feature.name
    for index, feature in enumerate(SHARED_FEATURES):
        column = values[:, 30 + index]
        assert (column >= feature.low).all(), feature.name
        assert (column <= feature.high).all(), feature.name
    assert np.isfinite(values).all()


@settings(max_examples=60, deadline=None)
@given(positions=st.lists(drawn_positions(), min_size=1, max_size=12))
def test_swapping_the_sides_swaps_the_blocks(positions: list[Position]) -> None:
    swapped = [Position(p.opponent, p.on_roll) for p in positions]

    one = encode_expert_batch(positions)
    other = encode_expert_batch(swapped)

    np.testing.assert_array_equal(
        one[:, INPUTS : INPUTS + 15], other[:, INPUTS + 15 : INPUTS + 30]
    )
    np.testing.assert_array_equal(
        one[:, INPUTS + 15 : INPUTS + 30], other[:, INPUTS : INPUTS + 15]
    )
    np.testing.assert_array_equal(one[:, INPUTS + 30], other[:, INPUTS + 30])  # contact
    np.testing.assert_allclose(one[:, INPUTS + 31], -other[:, INPUTS + 31], atol=1e-15)
    np.testing.assert_allclose(
        one[:, INPUTS + 32], 1 - other[:, INPUTS + 32], atol=1e-15
    )
    np.testing.assert_array_equal(one[:, :98], other[:, 98:INPUTS])
    np.testing.assert_array_equal(one[:, 98:INPUTS], other[:, :98])


@settings(max_examples=60, deadline=None)
@given(positions=st.lists(drawn_positions(), min_size=1, max_size=12))
def test_the_raw_block_equals_the_raw_encoding(positions: list[Position]) -> None:
    np.testing.assert_array_equal(
        encode_expert_batch(positions)[:, :INPUTS], encode_batch(positions)
    )


@settings(max_examples=60, deadline=None)
@given(positions=st.lists(drawn_positions(), min_size=1, max_size=12))
def test_the_counted_inputs_agree_with_the_reference(positions: list[Position]) -> None:
    values = encode_expert_batch(positions)[:, INPUTS:]

    for row, position in zip(values, positions, strict=True):
        for index, expected in enumerate(reference_expert(position)):
            if not math.isnan(expected):
                assert row[index] == pytest.approx(expected, abs=1e-12), index


@settings(max_examples=40, deadline=None)
@given(positions=st.lists(drawn_positions(), min_size=2, max_size=8))
def test_a_row_of_a_batch_is_the_row_alone(positions: list[Position]) -> None:
    batch = encode_expert_batch(positions)

    for row, position in zip(batch, positions, strict=True):
        np.testing.assert_array_equal(row, encode_expert_batch([position])[0])


def test_the_shares_are_whole_numbers_of_36ths() -> None:
    positions = [
        START,
        Position(counts_from({25: 1, 12: 2}), counts_from({1: 2, 6: 1})),
    ]
    exposure, escapes = shots_and_escapes(position_counts(positions))

    for share in (*exposure.ravel(), *escapes.ravel()):
        assert share * 36 == pytest.approx(round(share * 36), abs=1e-9)
        assert 0.0 <= share <= 1.0


def test_an_empty_batch_has_no_rows() -> None:
    assert encode_expert_batch([]).shape == (0, 229)


def test_a_count_over_255_is_refused() -> None:
    too_many = Position((0,) * 25 + (256,), (0,) * 26)

    with pytest.raises(InvalidNetworkError, match="between 0 and 255"):
        encode_expert_batch([too_many])
