"""Writing a play in the notation players use, and finding the play a model wrote."""

import pytest
from hypothesis import given
from hypothesis import strategies as st
from mcp_builders import OPENING_PLAYS, move, play

from backgammon_mcp.notation import NO_MOVE, find_plays, write_play
from backgammon_protocol import PlayView


def test_a_play_is_written_as_its_moves_from_the_movers_side() -> None:
    assert write_play(OPENING_PLAYS[0]) == "24/18 18/17"


def test_a_hit_is_starred_and_the_bar_and_the_tray_have_names() -> None:
    hit = play(3, move(25, 20, 5, hit=True), move(3, 0, 4))

    assert write_play(hit) == "bar/20* 3/off"


def test_a_roll_that_allows_no_move_is_written_in_words() -> None:
    assert write_play(play(0)) == NO_MOVE == "no move"


@pytest.mark.parametrize(
    "text",
    [
        "24/18 18/17",
        "18/17 24/18",
        "  24/18   18/17 ",
        "24/18/17",
        "24/18* 18/17*",
        "24/18, 18/17",
    ],
)
def test_the_notation_matches_whatever_the_order_the_spacing_or_the_stars(
    text: str,
) -> None:
    assert find_plays(text, OPENING_PLAYS) == (OPENING_PLAYS[0],)


def test_a_double_may_be_written_with_a_count() -> None:
    doubles = play(0, move(8, 5, 3), move(8, 5, 3), move(6, 3, 3), move(6, 3, 3))

    assert find_plays("8/5(2) 6/3(2)", (doubles,)) == (doubles,)


def test_the_bar_and_the_tray_are_found_by_name_in_any_case() -> None:
    entering = play(2, move(25, 20, 5), move(6, 0, 6))

    assert find_plays("BAR/20 6/Off", (entering,)) == (entering,)


@pytest.mark.parametrize("text", ["", "no move", "No Moves", "pass", "none"])
def test_a_roll_with_no_move_is_found_by_any_word_for_it(text: str) -> None:
    empty = play(0)

    assert find_plays(text, (empty,)) == (empty,)
    assert find_plays(text, OPENING_PLAYS) == ()


@pytest.mark.parametrize(
    "text",
    [
        "24/18",
        "24/18 18/17 6/5",
        "13/7 8/7x",
        "24-18 18-17",
        "24/ 18/17",
        "26/18 18/17",
        "24/99 18/17",
        "0/18 18/17",
        "(2)",
        "24/18(x) 18/17",
        "off/6 18/17",
    ],
)
def test_text_that_is_no_legal_play_matches_nothing(text: str) -> None:
    assert find_plays(text, OPENING_PLAYS) == ()


def test_two_plays_that_differ_only_in_their_dice_both_match() -> None:
    low = play(4, move(3, 0, 3))
    high = play(5, move(3, 0, 4))

    assert find_plays("3/off", (low, high)) == (low, high)


moves = st.tuples(
    st.integers(1, 25), st.integers(0, 24), st.integers(1, 6), st.booleans()
).map(lambda parts: move(parts[0], parts[1], parts[2], hit=parts[3]))


@given(st.lists(moves, max_size=4))
def test_what_is_written_for_a_play_is_found_as_that_play(
    steps: list[dict[str, int | bool]],
) -> None:
    candidate = play(7, *steps)

    assert find_plays(write_play(candidate), (candidate,)) == (candidate,)


@given(st.lists(moves, min_size=2, max_size=4), st.randoms(use_true_random=False))
def test_the_order_of_the_moves_does_not_matter(
    steps: list[dict[str, int | bool]], random_source: object
) -> None:
    candidate = play(7, *steps)
    shuffled = list(steps)
    random_source.shuffle(shuffled)  # type: ignore[attr-defined]
    reordered: PlayView = play(7, *shuffled)

    assert find_plays(write_play(reordered), (candidate,)) == (candidate,)
