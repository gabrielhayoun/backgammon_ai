"""The strategy corpus (BG-86): original Markdown notes, short titled sections."""

import re
from pathlib import Path

import pytest

from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.llm.strategy import STRATEGIES, parse_strategy
from backgammon_ai.llm.strategy.corpus import (
    CorpusError,
    corpus_text,
    load_corpus,
    parse_sections,
    read_corpus,
)

FOLDER = Path(__file__).parents[1] / "src/backgammon_ai/llm/strategy"

ROLLS = [f"{high}-{low}" for high in range(2, 7) for low in range(1, high)]
"""The 15 non-double rolls an opening can start with, higher die first."""


def test_the_corpus_has_six_topics_in_file_order() -> None:
    topics = list(dict.fromkeys(section.topic for section in load_corpus()))

    assert topics == [
        "Openings",
        "Points, primes, slots and splits",
        "Hitting, blots and shots",
        "Blitzes, anchors, holding games and back games",
        "The race, the pip count and the bear-off",
        "Gammon chances",
    ]


def test_every_section_is_short_and_titled_and_the_titles_are_unique() -> None:
    sections = load_corpus()

    assert len(sections) >= 50
    assert len({section.title for section in sections}) == len(sections)
    for section in sections:
        assert section.title.strip() == section.title
        assert 25 <= len(section.text.split()) <= 160, section.title


@pytest.mark.parametrize("roll", ROLLS)
def test_each_of_the_fifteen_non_double_rolls_has_its_opening_section(
    roll: str,
) -> None:
    titles = {section.title: section.text for section in load_corpus()}

    assert f"Opening {roll}" in titles
    assert re.search(
        r"\bPlay \d+/\d+|\bThree plays|\bTwo plays", titles[f"Opening {roll}"]
    )


def test_the_corpus_covers_the_topics_the_ticket_names() -> None:
    titles = {section.title for section in load_corpus()}

    for wanted in (
        "Opening doubles",
        "Making points",
        "Building a prime",
        "Slotting",
        "Splitting the back checkers",
        "Hitting loose in your home board",
        "Breaking a good point to hit",
        "Leaving return shots",
        "Tempo hits",
        "The blitz",
        "Anchors",
        "The holding game",
        "The back game",
        "The pip count",
        "The race",
        "Bearing off safely against contact",
        "Playing for the gammon",
        "Saving the gammon",
    ):
        assert wanted in titles, wanted


def test_every_file_says_it_was_written_for_the_project_from_no_one_book() -> None:
    files = sorted(FOLDER.glob("[0-9][0-9]-*.md"))

    assert len(files) == 6
    for path in files:
        head = path.read_text(encoding="utf-8").split("\n## ")[0]
        assert "Written for this project" in head, path.name
        assert "not taken from any one book" in head, path.name


def test_the_notes_name_no_author_and_hold_no_link() -> None:
    text = corpus_text()

    for book in ("Magriel", "Robertie", "Trice", "Woolsey", "Jacoby", "Bagai"):
        assert book not in text
    assert not re.search(r"https?://", text)


def test_the_corpus_text_lists_each_topic_once_with_its_titled_sections() -> None:
    text = corpus_text()

    assert text.startswith("Openings\n\nOpening aims: ")
    assert text.count("\nGammon chances\n") == 1
    assert text.count("\nOpening 6-1: ") == 1
    assert "## " not in text


def test_a_file_is_split_at_its_second_level_headings() -> None:
    sections = parse_sections(
        "01-x.md",
        "# Topic\n\n> provenance, not a section\n\n## One\n\nFirst line\n"
        "second line.\n\nAnother paragraph.\n\n## Two\n\nText.\n",
    )

    assert [(item.topic, item.title) for item in sections] == [
        ("Topic", "One"),
        ("Topic", "Two"),
    ]
    assert sections[0].text == "First line second line. Another paragraph."


def test_a_file_without_a_topic_is_refused() -> None:
    with pytest.raises(CorpusError, match=r"01-x\.md has no # heading"):
        parse_sections("01-x.md", "## One\n\nText.\n")


def test_a_section_without_text_is_refused() -> None:
    with pytest.raises(CorpusError, match=r"'One' of 01-x\.md has no text"):
        parse_sections("01-x.md", "# Topic\n\n## One\n\n## Two\n\nText.\n")


def test_a_folder_is_read_in_file_order_and_other_files_are_ignored(
    tmp_path: Path,
) -> None:
    (tmp_path / "02-b.md").write_text("# B\n\n## b1\n\nText b.\n", encoding="utf-8")
    (tmp_path / "01-a.md").write_text("# A\n\n## a1\n\nText a.\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Not a corpus file\n", encoding="utf-8")

    assert [section.title for section in read_corpus(tmp_path)] == ["a1", "b1"]


def test_a_folder_without_sections_is_refused(tmp_path: Path) -> None:
    with pytest.raises(CorpusError, match="holds no section"):
        read_corpus(tmp_path)


def test_the_strategies_are_the_notes_then_the_engine_aids_with_none_first() -> None:
    assert STRATEGIES == ("none", "rag", "primer", "advice", "examples", "explain")
    words = ("none", " RAG ", "Primer", "advice", "EXAMPLES", "Explain")
    assert [parse_strategy(word) for word in words] == [
        "none",
        "rag",
        "primer",
        "advice",
        "examples",
        "explain",
    ]


def test_an_unknown_strategy_is_refused_naming_the_six() -> None:
    with pytest.raises(
        InvalidConfigurationError,
        match="none, rag, primer, advice, examples or explain",
    ):
        parse_strategy("embeddings")
