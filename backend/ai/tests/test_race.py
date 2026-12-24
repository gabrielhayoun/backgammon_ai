"""The race measures: contact, the wastage of a home board, and the Keith count."""

import pytest

from backgammon_ai.policies.race import in_contact, keith_count, wastage
from backgammon_engine import STANDARD, Counts, counts_from

START = STANDARD.start_layout
"""Either side's checkers at the start: 2 on the 24-point, 5 on the 13, 3 on the 8
and 5 on the 6."""

HOME = counts_from({6: 3, 5: 3, 4: 3, 3: 3, 2: 1, 1: 1, 0: 1})
"""A home board that bears off well: no wastage."""


@pytest.mark.parametrize(
    ("mine", "theirs", "contact"),
    [
        pytest.param(START, START, True, id="the start"),
        pytest.param(HOME, HOME, False, id="both sides home"),
        pytest.param(
            counts_from({20: 1, 0: 14}),
            counts_from({4: 1, 0: 14}),
            False,
            id="passed: my 20 is their 5, behind their checker on their 4",
        ),
        pytest.param(
            counts_from({20: 1, 0: 14}),
            counts_from({6: 1, 0: 14}),
            True,
            id="their checker on their 6 must still pass mine on their 5",
        ),
        pytest.param(
            counts_from({25: 1, 0: 14}),
            counts_from({1: 1, 0: 14}),
            True,
            id="a checker on the bar has every opposing checker ahead",
        ),
        pytest.param(
            counts_from({0: 15}),
            counts_from({24: 15}),
            False,
            id="a side that has borne everything off",
        ),
    ],
)
def test_contact_lasts_while_a_checker_has_opposing_checkers_ahead(
    mine: Counts, theirs: Counts, contact: bool
) -> None:
    assert in_contact(mine, theirs) is contact
    assert in_contact(theirs, mine) is contact


@pytest.mark.parametrize(
    ("placed", "expected"),
    [
        pytest.param({6: 3, 5: 3, 4: 3, 3: 3, 2: 1, 1: 1, 0: 1}, 0, id="none"),
        pytest.param({6: 3, 5: 3, 4: 3, 3: 3, 1: 3}, 4, id="3 on the 1-point"),
        pytest.param({6: 3, 5: 3, 4: 3, 3: 3, 2: 3}, 2, id="3 on the 2-point"),
        pytest.param({6: 3, 5: 3, 4: 4, 3: 5}, 2, id="5 on the 3-point"),
        pytest.param({6: 5, 5: 5, 3: 3, 2: 1, 1: 1}, 1, id="the 4-point empty"),
        pytest.param({3: 3, 2: 1, 1: 1, 0: 10}, 3, id="4, 5 and 6 empty"),
        pytest.param({13: 5, 8: 4, 3: 3, 2: 1, 1: 1, 0: 1}, 3, id="outside: gaps only"),
        pytest.param({3: 5, 2: 5, 1: 5}, 2 * 4 + 4 + 2 + 3, id="everything wasted"),
    ],
)
def test_wastage_adds_the_keith_counts_adjustments(
    placed: dict[int, int], expected: int
) -> None:
    assert wastage(counts_from(placed)) == expected


def test_the_keith_count_is_the_pip_count_plus_the_wastage() -> None:
    # 167 pips; the empty 4- and 5-points add 2.
    assert keith_count(START) == 169
    # 3 + 5 + 7 pips; the empty 4- and 6-points add 2.
    assert keith_count(counts_from({3: 1, 5: 1, 7: 1, 0: 12})) == 15 + 2


def test_a_checker_on_the_bar_counts_25_pips() -> None:
    assert keith_count(counts_from({25: 1, 6: 1, 5: 1, 4: 1, 0: 11})) == 25 + 15
