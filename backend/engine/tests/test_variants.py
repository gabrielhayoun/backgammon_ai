"""Variants as data, and the registry that holds standard backgammon."""

import pytest

from backgammon_engine.errors import InvalidVariantError, UnknownVariantError
from backgammon_engine.points import Counts, counts_from
from backgammon_engine.variants import (
    STANDARD,
    VARIANTS,
    Variant,
    VariantName,
    get_variant,
)

# One checker on each of the 24, 23 and 22 points, as in Hypergammon. Tests only:
# the variant is never registered.
THREE_CHECKERS = counts_from({24: 1, 23: 1, 22: 1})


def test_standard_backgammon_starts_two_five_three_five() -> None:
    assert STANDARD.name == "standard"
    assert STANDARD.checkers_per_side == 15
    assert STANDARD.start_layout == counts_from({24: 2, 13: 5, 8: 3, 6: 5})


def test_a_variant_with_another_layout_and_checker_count_is_plain_data() -> None:
    variant = Variant(
        name=VariantName("three"), start_layout=THREE_CHECKERS, checkers_per_side=3
    )

    assert variant.start_layout == THREE_CHECKERS
    assert variant.checkers_per_side == 3


def test_the_repr_leaves_the_layout_out() -> None:
    assert repr(STANDARD) == "Variant(name='standard', checkers_per_side=15)"


@pytest.mark.parametrize(
    ("layout", "checkers", "message"),
    [
        pytest.param(THREE_CHECKERS, 0, "not 0$", id="no checker"),
        pytest.param(THREE_CHECKERS[:-1], 3, "not 25$", id="a slot short"),
        pytest.param((*THREE_CHECKERS, 0), 3, "not 27$", id="a slot too many"),
        pytest.param(
            counts_from({24: 4, 23: -1}), 3, "negative", id="a negative count"
        ),
        pytest.param(THREE_CHECKERS, 4, "places 3 .* has 4", id="a checker missing"),
        pytest.param(
            counts_from({24: 1, 1: 1, 22: 1}),
            3,
            "points 1 and 24",
            id="both sides would start on one point",
        ),
    ],
)
def test_inconsistent_variants_are_refused(
    layout: Counts, checkers: int, message: str
) -> None:
    with pytest.raises(InvalidVariantError, match=message):
        Variant(
            name=VariantName("broken"), start_layout=layout, checkers_per_side=checkers
        )


def test_only_standard_backgammon_is_registered() -> None:
    assert dict(VARIANTS) == {"standard": STANDARD}


def test_the_registry_is_read_only() -> None:
    with pytest.raises(TypeError):
        VARIANTS[VariantName("hyper")] = STANDARD  # type: ignore[index]  # on purpose


def test_a_variant_is_found_by_its_name() -> None:
    assert get_variant("standard") is STANDARD


def test_an_unknown_name_is_refused_with_the_names_that_exist() -> None:
    with pytest.raises(UnknownVariantError, match=r"'nackgammon'.*: standard$"):
        get_variant("nackgammon")
