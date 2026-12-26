"""Commentary: the line a seat says, cleaned, bounded, beside an event (BG-66).

The values refuse any text that cleaning would change, the cleaner makes untrusted model
output plain, and the template writes a network bot's chances.
"""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from backgammon_ai.decisions import Comment
from backgammon_engine import Side
from backgammon_server.application import (
    COMMENTARY_KINDS,
    MAX_COMMENTARY_LENGTH,
    RECENT_COMMENTARY,
    Commentary,
    Remark,
    SideChances,
    UserId,
    analysis_line,
    clean_commentary,
    is_plain,
    number_remarks,
    remark_of,
)

BOT = UserId("bot-claude-opus-5-5")


def chances(win: float, gammon: float) -> SideChances:
    return SideChances(win=win, gammon=gammon, backgammon=0.0, equity=0.0)


def test_the_bounds_and_the_kinds_are_the_ones_the_wire_states() -> None:
    assert MAX_COMMENTARY_LENGTH == 200
    assert RECENT_COMMENTARY == 20
    assert COMMENTARY_KINDS == ("comment", "analysis", "notice")


@pytest.mark.parametrize(
    ("text", "cleaned"),
    [
        ("Making my five-point.", "Making my five-point."),
        ("  Making my\n five-point.  ", "Making my five-point."),
        ("one\r\ntwo\tthree\u2028four\u00a0five", "one two three four five"),
        ("zero\u200bwidth\u202eflip\ufeff", "zerowidthflip"),
        ("bell\x07 and nul\x00 and del\x7f", "bell and nul and del"),
        ("private\ue000 unassigned\u0378 lone\ud800", "private unassigned lone"),
        ("<b>bold</b> & [link](x) > 5", "<b>bold</b> & [link](x) > 5"),
        ("Café — dés", "Café — dés"),
        ("", ""),
        (" \n\t ", ""),
        ("\u200b\u200c", ""),
    ],
)
def test_cleaning_makes_one_plain_line(text: str, cleaned: str) -> None:
    assert clean_commentary(text) == cleaned


def test_a_longer_line_is_cut_to_the_bound_and_ends_with_an_ellipsis() -> None:
    cleaned = clean_commentary("word " * 100)

    assert len(cleaned) <= MAX_COMMENTARY_LENGTH
    assert cleaned.endswith("word…")
    assert is_plain(cleaned)


def test_a_line_of_exactly_the_bound_is_kept_whole() -> None:
    line = "a" * MAX_COMMENTARY_LENGTH

    assert clean_commentary(line) == line
    assert clean_commentary(line + "a") == "a" * (MAX_COMMENTARY_LENGTH - 1) + "…"


@given(st.text())
def test_cleaning_always_gives_a_line_that_is_plain_or_empty(text: str) -> None:
    cleaned = clean_commentary(text)

    assert cleaned == "" or is_plain(cleaned)
    assert clean_commentary(cleaned) == cleaned


@pytest.mark.parametrize(
    ("text", "plain"),
    [
        ("Making my five-point.", True),
        ("a", True),
        ("a" * MAX_COMMENTARY_LENGTH, True),
        ("", False),
        ("a" * (MAX_COMMENTARY_LENGTH + 1), False),
        ("two\nlines", False),
        ("two  spaces", False),
        (" padded", False),
        ("zero\u200bwidth", False),
    ],
)
def test_a_line_is_plain_when_cleaning_would_not_change_it(
    text: str, plain: bool
) -> None:
    assert is_plain(text) is plain


@pytest.mark.parametrize("text", ["", "two\nlines", "x" * 201, "bidi\u202eflip"])
def test_a_remark_refuses_a_text_that_is_not_plain(text: str) -> None:
    with pytest.raises(ValueError, match="plain line of 1 to 200 characters") as caught:
        Remark(author=BOT, side=Side.BLACK, kind="comment", text=text)

    assert text not in str(caught.value) or text == ""


@pytest.mark.parametrize("text", ["", "two\nlines", "x" * 201])
def test_commentary_refuses_a_text_that_is_not_plain(text: str) -> None:
    with pytest.raises(ValueError, match="plain line"):
        Commentary(seq=3, author=BOT, side=Side.WHITE, kind="notice", text=text)


@pytest.mark.parametrize("seq", [0, -1])
def test_commentary_belongs_to_an_event_of_the_log(seq: int) -> None:
    with pytest.raises(ValueError, match="from 1"):
        Commentary(seq=seq, author=BOT, side=Side.WHITE, kind="analysis", text="ok")


def test_a_remark_is_numbered_by_the_event_it_belongs_to() -> None:
    remark = Remark(author=BOT, side=Side.BLACK, kind="analysis", text="TD 2-ply: ok")

    assert remark.at(14) == Commentary(
        seq=14, author=BOT, side=Side.BLACK, kind="analysis", text="TD 2-ply: ok"
    )


def test_what_a_seat_says_becomes_a_remark_with_its_text_cleaned() -> None:
    comment = Comment(kind="comment", text="  Hit\nthe blot!\u200b ")

    assert remark_of(BOT, Side.WHITE, comment) == Remark(
        author=BOT, side=Side.WHITE, kind="comment", text="Hit the blot!"
    )


@pytest.mark.parametrize("comment", [None, Comment(kind="notice", text=" \u200b\n ")])
def test_a_seat_that_said_nothing_makes_no_remark(comment: Comment | None) -> None:
    assert remark_of(BOT, Side.WHITE, comment) is None


@pytest.mark.parametrize(
    ("win", "gammon", "line"),
    [
        (0.612, 0.18, "TD 2-ply: wins 61%, gammon 18%"),
        (0.5, 0.0, "TD 2-ply: wins 50%, gammon 0%"),
        (1.0, 1.0, "TD 2-ply: wins 100%, gammon 100%"),
        (0.2049, 0.0051, "TD 2-ply: wins 20%, gammon 1%"),
    ],
)
def test_the_analysis_line_has_a_fixed_template(
    win: float, gammon: float, line: str
) -> None:
    assert analysis_line("TD 2-ply", chances(win, gammon)) == line
    assert is_plain(line)


def test_a_commands_remarks_are_numbered_by_its_first_event_and_in_a_set_order() -> (
    None
):
    other = UserId("bot-td-2ply")
    remarks = (
        Remark(author=other, side=Side.BLACK, kind="analysis", text="b"),
        Remark(author=BOT, side=Side.BLACK, kind="notice", text="a"),
        Remark(author=BOT, side=Side.BLACK, kind="comment", text="c"),
    )

    numbered = number_remarks(remarks, 7)

    assert [(line.seq, line.author, line.kind) for line in numbered] == [
        (7, BOT, "comment"),
        (7, BOT, "notice"),
        (7, other, "analysis"),
    ]
    assert number_remarks((), 7) == ()


def test_two_remarks_of_one_author_and_kind_cannot_share_an_event() -> None:
    twice = (
        Remark(author=BOT, side=Side.BLACK, kind="comment", text="a"),
        Remark(author=BOT, side=Side.BLACK, kind="comment", text="b"),
    )

    with pytest.raises(ValueError, match="one remark of each kind per author"):
        number_remarks(twice, 2)
