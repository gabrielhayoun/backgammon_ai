"""Cutting a scanned book's OCR into corpus sections (BG-90), on text of our own.

No test holds a line of any real book: the pages are made here from invented text
placed where a real page would put it (a running head, a chapter's title in big letters,
sub-headings after a gap, a board's numbers and checkers, captions, a page number).
"""

import json
from pathlib import Path

import pytest

from backgammon_ai.llm.strategy.books import (
    BookError,
    BookInfo,
    OcrLine,
    OcrPage,
    build_chapters,
    chunk_book,
    quoting,
    read_ocr,
    slugify,
    split_sentences,
    write_chapters,
)
from backgammon_ai.llm.strategy.corpus import read_corpus

WIDTH = 1170
HEIGHT = 1650
BODY = 30
PITCH = 28

BOOK = BookInfo(title="Dice Notes", author="A. Writer", year=1999, slug="dice-notes")


def line(
    text: str, y: int, *, x: int = 160, height: int = BODY, width: int | None = None
) -> OcrLine:
    """Return a line of text with its box; the width is the text's by default."""
    wide = min(len(text) * 10, 820) if width is None else width
    return OcrLine(text=text, x0=x, y0=y, x1=x + wide, y1=y + height)


def body(texts: list[str], start: int) -> list[OcrLine]:
    """Return full-width lines of body text, one pitch apart, from ``start``."""
    return [
        line(text, start + number * PITCH, width=820)
        for number, text in enumerate(texts)
    ]


def page(*lines: OcrLine) -> OcrPage:
    """Return a page of the given lines."""
    return OcrPage(width=WIDTH, height=HEIGHT, lines=lines)


def opener(number: int, title: str, *rest: OcrLine) -> OcrPage:
    """Return a chapter's first page: its number and title in big letters."""
    return page(
        line(f"CHAPTER {number}.", 160, height=55, x=650),
        line(title, 240, height=50, x=500),
        *rest,
    )


FILLER = [
    "A spare checker is one that bears on a point and is free to move there.",
    "Keep your spares in the outer board so that the next roll can use them.",
    "Do not pile them on the same point because a spare must see new points.",
]
"""Three full lines of invented advice."""


def test_the_front_matter_is_left_out_and_the_chapters_are_found() -> None:
    cover = page(line("Contents", 160, height=110), *body(FILLER, 400))
    first = opener(1, "RULES", *body(FILLER, 480))
    second = opener(2, "SAFE PLAY", *body(FILLER, 480))

    chapters = build_chapters([cover, first, second], min_words=1)

    assert [(item.label, item.title) for item in chapters] == [
        ("Chapter 1", "Rules"),
        ("Chapter 2", "Safe Play"),
    ]
    assert [item.heading for item in chapters] == [
        "Chapter 1. Rules",
        "Chapter 2. Safe Play",
    ]
    assert "Contents" not in str(chapters)


def test_a_title_in_capitals_runs_over_several_lines_and_keeps_roman_numerals() -> None:
    first = page(
        line("CHAPTER 6.", 160, height=55, x=650),
        line("PART II: RUNNING", 240, height=46, x=500),
        line("RACE", 295, height=45, x=800),
        *body(FILLER, 480),
    )

    (chapter,) = build_chapters([first], min_words=1)

    assert chapter.title == "Part II: Running Race"


def test_a_blank_page_is_skipped_and_small_words_of_a_title_stay_small() -> None:
    first = opener(8, "QUICK DICE VS. SLOW DICE AND THE I POINT", *body(FILLER, 480))

    (chapter,) = build_chapters([page(), first, page()], min_words=1)

    assert chapter.title == "Quick Dice vs. Slow Dice and the I Point"


def test_a_heading_after_a_gap_starts_a_new_section_of_the_chapter() -> None:
    texts = [
        *body(FILLER, 480),
        line("Count the Shots", 640, width=240),
        *body(FILLER[:2], 700),
    ]

    (chapter,) = build_chapters([opener(3, "SHOTS", *texts)], min_words=1)

    assert [title for title, _ in chapter.sections] == ["Shots", "Count the Shots"]
    assert chapter.sections[0][1].startswith("A spare checker")
    assert chapter.sections[1][1].startswith("A spare checker")
    assert len(chapter.sections[0][1].split()) > len(chapter.sections[1][1].split())


def test_a_short_line_inside_a_paragraph_is_not_a_heading() -> None:
    texts = [
        *body(FILLER, 480),
        line("Without a stop", 564, width=240),
        *body(FILLER, 592),
    ]

    (chapter,) = build_chapters(
        [opener(3, "SHOTS", *texts)], min_words=1, max_words=1000
    )

    assert len(chapter.sections) == 1


def test_a_line_with_a_final_stop_or_a_lower_case_start_is_not_a_heading() -> None:
    texts = [
        *body(FILLER, 480),
        line("It ends here.", 640, width=240),
        *body(FILLER[:1], 700),
        line("and goes on", 780, width=240),
        *body(FILLER[:1], 840),
    ]

    (chapter,) = build_chapters([opener(3, "SHOTS", *texts)], min_words=1)

    assert len(chapter.sections) == 1


def test_a_word_cut_at_the_end_of_a_line_is_mended_across_lines_and_pages() -> None:
    first = opener(
        4,
        "SPARES",
        line("Keep a spare in the outer board for the next dou-", 480, width=820),
    )
    second = page(
        line("Spares", 60, width=120),
        line("ble roll that comes your way.", 160, width=300),
    )

    (chapter,) = build_chapters([first, second], min_words=1)

    assert chapter.sections[0][1] == (
        "Keep a spare in the outer board for the next double roll that comes your way."
    )


def test_running_heads_page_numbers_and_the_drawings_of_a_board_are_dropped() -> None:
    drawing = [
        line("24 23 22 21 20 19", 560, height=20, width=170),
        line("XXXXX", 590, height=14, width=130),
        line("OOOO", 600, height=12, width=100),
        line("13 14 15 16 17 18", 1000, height=20, width=170),
        line("xxxx", 700, height=120, width=30),
        line(
            "\u0399\u039b\u0391\u039b", 720, height=30, width=100
        ),  # a drawing read as Greek
    ]
    foot = line("191", 1600, height=20, width=40)
    head = line("Safe Play", 60, height=26, width=200)
    number = line("190", 60, height=26, width=50, x=900)

    (chapter,) = build_chapters(
        [opener(5, "BOARDS", head, number, *body(FILLER, 480), *drawing, foot)],
        min_words=1,
    )

    (text,) = [text for _, text in chapter.sections]
    assert text == " ".join(FILLER)


def test_a_caption_is_kept_and_written_as_a_sentence_in_its_own_column() -> None:
    captions = [
        line("Position 8", 800, width=104, x=300),
        line("Position 9", 800, width=104, x=710),
        line("(X 4-1 12/8, 7/6)", 830, width=190, x=260),
        line("(\u00d7 3-2 9/6, 9/7)", 830, width=200, x=665),
    ]

    (chapter,) = build_chapters(
        [opener(5, "BOARDS", *body(FILLER, 480), *captions)], min_words=1
    )

    (text,) = [text for _, text in chapter.sections]
    assert text.endswith("Position 8 (X 4-1 12/8, 7/6). Position 9 (X 3-2 9/6, 9/7).")


def test_a_caption_is_never_taken_for_a_heading() -> None:
    texts = [
        *body(FILLER, 480),
        line("Position 3", 640, width=104),
        *body(FILLER[:1], 700),
    ]

    (chapter,) = build_chapters([opener(3, "SHOTS", *texts)], min_words=1)

    assert len(chapter.sections) == 1
    assert "Position 3." in chapter.sections[0][1]


def test_a_divider_between_parts_is_skipped_and_front_matter_words_open_chapters() -> (
    None
):
    divider = page(
        line("Section II", 150, height=110, x=500), line("Basics", 360, height=72)
    )
    glossary = page(
        line("Glossary", 170, height=150, x=800),
        *body(FILLER, 480),
    )

    chapters = build_chapters(
        [opener(1, "RULES", *body(FILLER, 480)), divider, glossary], min_words=1
    )

    assert [(item.label, item.heading) for item in chapters] == [
        ("Chapter 1", "Chapter 1. Rules"),
        ("Glossary", "Glossary"),
    ]
    assert "Basics" not in str(chapters)


def test_text_after_a_divider_waits_for_the_next_chapter() -> None:
    divider = page(line("Section I", 150, height=110, x=500), *body(FILLER, 480))

    (chapter,) = build_chapters(
        [opener(1, "RULES", *body(FILLER, 480)), divider], min_words=1
    )

    assert chapter.sections == [("Rules", " ".join(FILLER))]


def test_a_book_without_a_chapter_is_refused() -> None:
    with pytest.raises(BookError, match="no chapter"):
        build_chapters([page(*body(FILLER, 400))])


def test_a_long_section_is_cut_at_sentences_into_equal_titled_parts() -> None:
    sentences = [
        f"Spare number {number} stays where it can see new points."
        for number in range(12)
    ]
    lines = [
        line(text, 480 + number * PITCH, width=820)
        for number, text in enumerate(sentences)
    ]

    (chapter,) = build_chapters(
        [opener(1, "SPARES", *lines)], min_words=5, max_words=40
    )

    titles = [title for title, _ in chapter.sections]
    assert titles == ["Spares", "Spares (2)", "Spares (3)"]
    assert all(len(text.split()) <= 40 for _, text in chapter.sections)
    assert " ".join(text for _, text in chapter.sections) == " ".join(sentences)
    assert all(text.endswith(".") for _, text in chapter.sections)


def test_a_short_tail_stays_with_the_part_before_it() -> None:
    sentences = [
        f"Spare number {number} stays where it can see new points."
        for number in range(4)
    ]
    sentences.append("The end.")
    lines = [
        line(text, 480 + number * PITCH, width=820)
        for number, text in enumerate(sentences)
    ]

    (chapter,) = build_chapters(
        [opener(1, "SPARES", *lines)], min_words=13, max_words=30
    )

    # Cut alone, it would be a second part of 12 words: too short to stand.
    assert [title for title, _ in chapter.sections] == ["Spares"]
    assert chapter.sections[0][1] == " ".join(sentences)


def test_a_short_section_joins_the_one_before_it_or_after_it() -> None:
    texts = [
        line("A tiny start.", 480, width=120),
        line("Real Heading", 580, width=200),
        *body(FILLER, 640),
        line("Tail Heading", 780, width=200),
        line("Tiny.", 840, width=60),
    ]

    (chapter,) = build_chapters([opener(1, "SPARES", *texts)], min_words=8)

    assert [title for title, _ in chapter.sections] == ["Real Heading"]
    text = chapter.sections[0][1]
    assert text.startswith("A tiny start. A spare checker")
    assert text.endswith("Tiny.")


def test_the_chapters_are_written_as_corpus_files_that_the_loader_reads(
    tmp_path: Path,
) -> None:
    texts = [
        *body(FILLER, 480),
        line("Count the Shots", 640, width=240),
        *body(FILLER, 700),
    ]
    chapters = build_chapters(
        [opener(3, "SHOTS", *texts), opener(4, "RACES", *body(FILLER, 480))],
        min_words=1,
    )

    counts = write_chapters(tmp_path, BOOK, chapters)

    assert counts == (2, 3, 3 * len(" ".join(FILLER).split()))
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "00-chapter-shots.md",
        "01-chapter-races.md",
    ]
    sections = read_corpus(tmp_path)
    assert [(item.topic, item.title) for item in sections] == [
        ("Dice Notes (A. Writer, 1999), Chapter 3. Shots", "Shots"),
        ("Dice Notes (A. Writer, 1999), Chapter 3. Shots", "Count the Shots"),
        ("Dice Notes (A. Writer, 1999), Chapter 4. Races", "Races"),
    ]
    assert sections[0].text == " ".join(FILLER)


def test_a_second_run_replaces_its_own_files_and_touches_no_other(
    tmp_path: Path,
) -> None:
    other = tmp_path / "09-other.md"
    other.write_text("# Another Book, Chapter 1\n\n## T\n\nText.\n", encoding="utf-8")
    stale = tmp_path / "05-chapter-old-name.md"
    stale.write_text(
        f"# {BOOK.citation}, Chapter 1\n\n## T\n\nOld.\n", encoding="utf-8"
    )
    chapters = build_chapters([opener(1, "RULES", *body(FILLER, 480))], min_words=1)

    write_chapters(tmp_path, BOOK, chapters)

    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "00-chapter-rules.md",
        "09-other.md",
    ]


def test_a_section_of_figures_is_dropped_as_a_table(tmp_path: Path) -> None:
    figures = [
        line(
            f"Shots {row} 12 36 11 25 14 33 17 28 19 31 11 12 36 11 25 14 33",
            480 + row * PITCH,
            width=820,
        )
        for row in range(3)
    ]
    chapters = build_chapters(
        [opener(1, "RULES", *body(FILLER, 480)), opener(2, "TABLES", *figures)],
        min_words=1,
    )

    counts = write_chapters(tmp_path, BOOK, chapters)

    assert counts[:2] == (1, 1)


def test_a_book_with_nothing_to_keep_is_refused(tmp_path: Path) -> None:
    with pytest.raises(BookError, match="no section was kept"):
        write_chapters(tmp_path, BOOK, [])


def test_more_than_a_hundred_chapters_are_refused(tmp_path: Path) -> None:
    chapters = build_chapters([opener(1, "RULES", *body(FILLER, 480))], min_words=1)

    with pytest.raises(BookError, match="at most 100"):
        write_chapters(tmp_path, BOOK, chapters * 101)


def ocr_file(folder: Path, pages: list[OcrPage]) -> None:
    """Write pages as ``book_ocr.py`` does: a scan holds two."""
    scans = []
    for number in range(0, len(pages), 2):
        scans.append(
            {
                "scan": number // 2,
                "pages": [
                    {
                        "width": item.width,
                        "height": item.height,
                        "lines": [
                            {
                                "text": entry.text,
                                "score": 1.0,
                                "box": [entry.x0, entry.y0, entry.x1, entry.y1],
                            }
                            for entry in item.lines
                        ],
                    }
                    for item in pages[number : number + 2]
                ],
            }
        )
    # Out of order on purpose: the reader sorts the scans.
    text = "\n".join(json.dumps(scan) for scan in reversed(scans))
    (folder / "ocr.jsonl").write_text(text + "\n", encoding="utf-8")


def test_a_book_is_chunked_from_its_ocr_file_into_its_folder(tmp_path: Path) -> None:
    pages = [
        opener(1, "RULES", *body(FILLER, 480)),
        page(*body(FILLER, 160)),
        opener(2, "SPARES", *body(FILLER, 480)),
        page(line("Roll", 160, width=80)),
    ]
    ocr_file(tmp_path, pages)

    stats = chunk_book(tmp_path, BOOK, min_words=1, max_words=1000)

    assert (stats.pages, stats.chapters, stats.sections) == (4, 2, 2)
    assert stats.words == 3 * len(" ".join(FILLER).split()) + 1
    assert stats.dropped == 0
    assert read_corpus(tmp_path)[0].text.startswith("A spare checker")


def test_ocr_that_is_missing_or_empty_is_refused(tmp_path: Path) -> None:
    with pytest.raises(BookError, match="run the OCR step first"):
        read_ocr(tmp_path / "ocr.jsonl")
    (tmp_path / "ocr.jsonl").write_text('{"scan": 0, "pages": []}\n', encoding="utf-8")
    with pytest.raises(BookError, match="holds no page"):
        read_ocr(tmp_path / "ocr.jsonl")


def test_a_book_is_described_by_its_title_author_and_year() -> None:
    assert BOOK.citation == "Dice Notes (A. Writer, 1999)"
    assert BookInfo(title="Plain", slug="plain").citation == "Plain"
    assert BookInfo(title="T", slug="t", author="A").citation == "T (A)"
    info = BookInfo.from_json(
        {
            "title": "Dice Notes",
            "author": "A. Writer",
            "year": 1999,
            "slug": "My Book 2!",
        },
        fallback_slug="file",
    )
    assert (info.slug, info.year) == ("my-book-2", 1999)
    bare = BookInfo.from_json({"title": "Only", "year": "1999"}, fallback_slug="a_file")
    assert (bare.slug, bare.year, bare.author) == ("a-file", None, "")
    bad_ones: list[object] = [{}, [], {"title": 3}]
    for bad in bad_ones:
        with pytest.raises(BookError, match="JSON object with a title"):
            BookInfo.from_json(bad, fallback_slug="x")


def test_names_are_made_of_letters_and_hyphens() -> None:
    assert slugify("Chapter 3. Count the Shots") == "chapter-count-the-shots"
    assert slugify("1999") == "book"
    assert slugify("Writer, Dice Notes (1999)", digits=True) == "writer-dice-notes-1999"


def test_sentences_are_split_after_a_stop_before_a_capital() -> None:
    assert split_sentences("It is safe (i.e., sound). Is it? (Yes.) No! Fine.") == [
        "It is safe (i.e., sound).",
        "Is it?",
        "(Yes.) No!",
        "Fine.",
    ]


def test_a_comment_that_repeats_a_run_of_the_book_is_found_without_being_shown() -> (
    None
):
    book = ["Keep your spares in the outer board so that the next roll can use them."]
    comments = [
        "Safe play: keep a spare in a quiet corner.",
        "I want to keep your spares in the outer board here.",
        "Next roll can use them, says the note.",
        "",
    ]

    assert quoting(comments, book) == [1]
    assert quoting(comments, book, words=5) == [1, 2]
    assert quoting(comments, []) == []
    assert quoting([], book) == []


def test_a_quotation_is_found_whatever_the_case_the_marks_or_the_apostrophe() -> None:
    book = ["It's the SPARE that counts, not the point; it's the spare checker!"]

    assert quoting(["so IT\u2019S the spare that counts, not here"], book) == [0]


def test_captions_stacked_in_one_column_are_two_captions_and_the_zero_is_a_letter() -> (
    None
):
    captions = [
        line("Alternate Move 1:", 800, width=170, x=300),
        line("Diagram 7 for O", 826, width=130, x=300),
        line("(0 4-1 2/9)", 852, width=140, x=300),
        line("Alternate Move 2:", 1000, width=170, x=300),
        line("(O 4-1 20/21*, 8/12)", 1026, width=210, x=300),
    ]

    (chapter,) = build_chapters(
        [opener(5, "BOARDS", *body(FILLER, 480), *captions)], min_words=1
    )

    (text,) = [text for _, text in chapter.sections]
    assert text.endswith(
        "Alternate Move 1: Diagram 7 for O (O 4-1 2/9). "
        "Alternate Move 2: (O 4-1 20/21*, 8/12)."
    )
