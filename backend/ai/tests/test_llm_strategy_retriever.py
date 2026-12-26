"""The position description and the BM25 retriever (BG-86): deterministic, no model."""

import pytest
from ai_test_claude import play_request

from backgammon_ai.decisions import DecisionRequest
from backgammon_ai.llm.strategy.corpus import Section, load_corpus
from backgammon_ai.llm.strategy.position import describe, roll_name
from backgammon_ai.llm.strategy.retriever import (
    DEFAULT_K,
    NOTES_HEADING,
    Retriever,
    notes_for,
    retrieve,
    tokens,
)
from backgammon_engine import (
    DIE_FACES,
    Board,
    Dice,
    DieFace,
    Side,
    counts_from,
    starting_board,
)

ROLLS = [(high, low) for high in DIE_FACES for low in DIE_FACES if low < high]


def request(
    white: dict[int, int], black: dict[int, int], dice: Dice | None = None
) -> DecisionRequest:
    """Return White's request to play ``dice`` on a board written by hand."""
    board = Board(white=counts_from(white), black=counts_from(black))
    return play_request(board, Side.WHITE, dice or Dice(5, 3))


def opening(dice: Dice) -> DecisionRequest:
    """Return White's request to play ``dice`` from the starting position."""
    return play_request(starting_board(), Side.WHITE, dice)


RACE = request({13: 3, 8: 3, 6: 4, 5: 3, 4: 2}, {11: 3, 8: 3, 6: 4, 5: 3, 4: 2})
BEAR_OFF = request(
    {6: 3, 5: 3, 4: 3, 3: 2, 2: 2, 1: 2}, {6: 3, 5: 3, 4: 3, 3: 2, 2: 2, 1: 2}
)
BEAR_OFF_AGAINST_CONTACT = request(
    {6: 3, 5: 3, 4: 3, 3: 2, 2: 2, 0: 2}, {24: 2, 6: 3, 5: 3, 4: 3, 3: 2, 2: 2}
)
ENTERING_WITH_A_HIT = request(
    {25: 1, 24: 1, 13: 5, 8: 3, 6: 5}, {24: 2, 13: 5, 8: 3, 6: 4, 5: 1}
)
ANCHORS_AND_PRIME = request(
    {22: 2, 20: 2, 13: 1, 8: 2, 7: 2, 6: 2, 5: 2, 4: 2}, {13: 5, 8: 4, 6: 4, 4: 2}
)
AFTER_AN_OPENING_MOVE = request(
    {24: 2, 13: 5, 8: 3, 6: 5}, {24: 2, 13: 3, 8: 2, 7: 2, 6: 5, 5: 1}, Dice(4, 2)
)


def titles(position: DecisionRequest, k: int = DEFAULT_K) -> list[str]:
    """Return the titles of the sections the position gets."""
    return [section.title for section in retrieve(position, k=k)]


def test_the_starting_position_is_an_opening_move_with_its_roll() -> None:
    position = describe(opening(Dice(1, 6)))

    assert (position.phase, position.roll) == ("opening", "6-1")
    assert position.first_move
    assert not position.reply
    assert (position.pips, position.opponent_pips) == (167, 167)
    assert position.points == (24, 13, 8, 6)
    assert position.blots == ()
    assert position.anchors == ()  # the back checkers of the start are no anchor
    assert (position.back, position.opponent_back) == (2, 2)
    assert (position.home_points, position.opponent_home_points) == (1, 1)
    assert not position.hit
    assert position.contact


def test_the_opponents_points_are_in_the_movers_numbering() -> None:
    position = describe(opening(Dice(6, 1)))

    assert position.opponent_points == (19, 17, 12, 1)
    assert position.opponent_on_bar == 0


def test_after_an_opening_move_the_mover_is_replying() -> None:
    position = describe(AFTER_AN_OPENING_MOVE)

    assert position.reply
    assert not position.first_move
    assert position.phase == "opening"
    assert position.opponent_blots == (20,)
    assert position.roll == "4-2"
    assert "replying" in position.keywords()


def test_a_race_is_a_race_and_says_who_leads() -> None:
    position = describe(RACE)

    assert (position.phase, position.contact) == ("race", False)
    assert position.pips > position.opponent_pips
    assert position.keywords()[:2] == ("race", "pip")
    assert "behind" in position.keywords()


def test_a_bear_off_without_contact_and_against_it() -> None:
    free = describe(BEAR_OFF)
    against = describe(BEAR_OFF_AGAINST_CONTACT)

    assert (free.phase, free.contact) == ("bear-off", False)
    assert (against.phase, against.contact) == ("bear-off", True)
    assert against.borne_off == 2
    assert "without" in free.keywords()
    assert "against" in against.keywords()
    assert "without" not in against.keywords()


def test_a_checker_on_the_bar_and_a_hit_among_the_plays() -> None:
    position = describe(ENTERING_WITH_A_HIT)

    assert position.on_bar == 1
    assert position.back == 2
    assert position.hit
    assert position.blots == (24,)
    assert position.opponent_blots == (20,)
    assert {"hit", "bar", "entering"} <= set(position.keywords())


def test_the_opponent_on_the_bar_is_the_movers_point_zero() -> None:
    position = describe(
        request({13: 3, 8: 2, 6: 3, 5: 2, 4: 3, 3: 2}, {25: 1, 13: 5, 8: 3, 6: 4, 5: 2})
    )

    assert position.opponent_on_bar == 1
    assert position.opponent_back == 1
    assert {"blitz", "closeout"} <= set(position.keywords())


def test_anchors_and_a_prime_are_read_from_the_made_points() -> None:
    position = describe(ANCHORS_AND_PRIME)

    assert position.anchors == (22, 20)
    assert position.prime == 5  # points 4 to 8
    assert position.blots == (13,)
    assert {"anchor", "holding", "prime", "priming"} <= set(position.keywords())
    assert {"back", "game"} <= set(position.keywords())


def test_a_doubles_roll_adds_the_word_for_doubles() -> None:
    keywords = describe(opening(Dice(4, 4))).keywords()

    assert keywords.count("4-4") == keywords.count("doubles") == 4


def test_a_roll_is_named_with_the_higher_die_first_and_no_dice_have_no_name() -> None:
    assert roll_name(Dice(1, 6)) == roll_name(Dice(6, 1)) == "6-1"
    assert roll_name(Dice(3, 3)) == "3-3"
    assert roll_name(None) == ""


@pytest.mark.parametrize(("high", "low"), ROLLS)
def test_an_opening_roll_gets_its_own_section_among_the_three(
    high: DieFace, low: DieFace
) -> None:
    assert f"Opening {high}-{low}" in titles(opening(Dice(low, high)))


def test_the_first_section_of_an_opening_roll_is_its_own_or_the_general_aims() -> None:
    for high, low in ROLLS:
        assert titles(opening(Dice(high, low)))[0] in {
            f"Opening {high}-{low}",
            "Opening aims",
        }


@pytest.mark.parametrize("pip", DIE_FACES)
def test_a_double_gets_the_opening_doubles(pip: DieFace) -> None:
    assert "Opening doubles" in titles(opening(Dice(pip, pip)))


def test_a_reply_to_an_opening_play_gets_the_replying_notes_and_the_roll() -> None:
    found = titles(AFTER_AN_OPENING_MOVE)

    assert "Replying to an opening play" in titles(AFTER_AN_OPENING_MOVE, k=5)
    assert "Opening 4-2" in titles(AFTER_AN_OPENING_MOVE, k=5)
    assert len(found) == DEFAULT_K


def test_a_race_gets_the_race_notes() -> None:
    assert titles(RACE)[0] == "The race"
    assert "Racing efficiently" in titles(RACE)


def test_a_bear_off_gets_the_notes_that_fit_contact_or_none() -> None:
    assert titles(BEAR_OFF)[0] == "Bear-off without contact"
    assert titles(BEAR_OFF_AGAINST_CONTACT)[0] == "Bearing off safely against contact"


def test_a_hit_among_the_plays_gets_the_hitting_notes() -> None:
    position = request(
        {24: 2, 13: 4, 9: 1, 8: 3, 6: 5}, {24: 1, 23: 1, 13: 5, 8: 3, 6: 5}, Dice(6, 4)
    )

    hitting = {
        section.title
        for section in load_corpus()
        if section.topic == "Hitting, blots and shots"
    }
    assert describe(position).hit
    assert set(titles(position)) <= hitting | {"Opening aims"}
    assert set(titles(position)) & hitting


def test_a_blitz_position_gets_the_blitz_notes() -> None:
    position = request(
        {13: 3, 9: 1, 8: 2, 7: 1, 6: 2, 5: 2, 4: 2, 24: 2},
        {25: 1, 24: 1, 13: 5, 8: 3, 6: 5},
        Dice(4, 2),
    )

    assert "The blitz" in titles(position)


def test_the_same_position_always_gets_the_same_sections_in_the_same_order() -> None:
    for position in (RACE, ANCHORS_AND_PRIME, opening(Dice(3, 1))):
        assert titles(position) == titles(position)
        assert retrieve(position) == retrieve(position)


def test_k_sets_how_many_sections_and_a_prefix_is_stable() -> None:
    five = titles(ANCHORS_AND_PRIME, k=5)

    assert len(five) == 5
    assert titles(ANCHORS_AND_PRIME, k=2) == five[:2]
    assert titles(ANCHORS_AND_PRIME, k=0) == []
    assert len(titles(ANCHORS_AND_PRIME, k=10_000)) == len(load_corpus())


def test_the_notes_block_is_a_heading_and_a_line_for_each_section() -> None:
    block = notes_for(opening(Dice(6, 1)))
    lines = block.splitlines()

    assert lines[0] == NOTES_HEADING
    assert len(lines) == 1 + DEFAULT_K
    assert lines[1].startswith("- Opening 6-1: Play 13/7 8/7 and make your bar point")
    assert all("\n" not in line for line in lines)
    assert notes_for(opening(Dice(6, 1)), k=0) == ""


def sections(*bodies: tuple[str, str]) -> list[Section]:
    """Return a toy corpus from (title, text) pairs."""
    return [Section(topic="T", title=title, text=text) for title, text in bodies]


def test_tokens_keep_a_roll_whole_and_split_the_rest() -> None:
    assert tokens("Opening 6-1: make the 5-point; bear-off.") == [
        "opening",
        "6-1",
        "make",
        "the",
        "5",
        "point",
        "bear",
        "off",
    ]


def test_bm25_puts_the_section_that_holds_the_word_first() -> None:
    retriever = Retriever(
        sections(("A", "apples and pears"), ("B", "hitting blots"), ("C", "nothing"))
    )

    ranked = retriever.rank(["hitting"])

    assert [section.title for section, _ in ranked] == ["B", "A", "C"]
    assert ranked[0][1] > 0
    assert ranked[1][1] == ranked[2][1] == 0


def test_a_rarer_word_counts_for_more_than_a_common_one() -> None:
    retriever = Retriever(
        sections(
            ("A", "common common rare"), ("B", "common"), ("C", "common"), ("D", "x")
        )
    )

    assert retriever.rank(["common", "rare"])[0][0].title == "A"
    assert retriever.rank(["rare"])[0][0].title == "A"


def test_a_word_asked_twice_counts_twice() -> None:
    retriever = Retriever(sections(("A", "alpha filler"), ("B", "beta filler")))

    assert retriever.rank(["alpha", "beta", "beta"])[0][0].title == "B"
    assert retriever.rank(["alpha", "alpha", "beta"])[0][0].title == "A"


def test_a_title_counts_twice_and_a_shorter_section_beats_a_longer_one() -> None:
    retriever = Retriever(
        sections(("Quiet", "alpha one two three four five six"), ("Alpha", "one"))
    )

    assert retriever.rank(["alpha"])[0][0].title == "Alpha"


def test_a_query_that_matches_nothing_keeps_the_corpus_order() -> None:
    retriever = Retriever(sections(("A", "one"), ("B", "two"), ("C", "three")))

    assert [section.title for section, _ in retriever.rank(["zzz"])] == ["A", "B", "C"]
    assert [section.title for section, _ in retriever.rank([])] == ["A", "B", "C"]


def test_an_empty_corpus_ranks_nothing() -> None:
    assert Retriever([]).rank(["alpha"]) == ()
