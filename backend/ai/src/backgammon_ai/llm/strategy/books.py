"""Cut a book's OCR into short titled sections: a local strategy corpus (BG-90).

The owner's books are copyrighted scans that stay on the owner's machine, in the
git-ignored ``documents/`` folder. ``backend/ai/scripts/book_ocr.py`` reads a scan into
``ocr.jsonl``: for each book page, its lines of text with their boxes. This module is
the second step. It finds the chapters and the headings from the layout alone, drops
the running heads, the page numbers and the drawings of the boards (keeping their
captions), joins the lines, and cuts each chapter into sections of about the size of
the packaged notes (30 to 90 words, a few longer) written as ``NN-chapter.md`` files,
which :func:`~backgammon_ai.llm.strategy.corpus.read_corpus` reads like any corpus::

    # Dice Notes (A. Writer, 1999), Chapter 3. Shots
    ## Count the Shots
    The text of the section, on one line.

Nothing here holds any book's text: the tests use text of their own.

>>> split_sentences("It hits. It is safe! Is it? Yes.")
['It hits.', 'It is safe!', 'Is it?', 'Yes.']
"""

import json
import math
import re
import statistics
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path
from typing import Final

from backgammon_ai.llm.errors import LlmError

__all__ = [
    "QUOTE_WORDS",
    "BookError",
    "BookInfo",
    "BookStats",
    "Chapter",
    "OcrLine",
    "OcrPage",
    "book_runs",
    "build_chapters",
    "chunk_book",
    "quoting",
    "read_ocr",
    "slugify",
    "split_sentences",
    "write_chapters",
]

MIN_WORDS: Final = 30
"""A section shorter than this is joined to its neighbour."""

MAX_WORDS: Final = 90
"""A section longer than this is cut at its sentences into equal parts."""

QUOTE_WORDS: Final = 6
"""A run of this many words that a text shares with a book is a quotation of it."""

_BAND: Final = 0.08
"""The top of a page, as a fraction of its height, where the running head sits."""

_FOOT: Final = 0.93
"""The bottom of a page, as a fraction of its height, where a page number may sit."""

_LARGE: Final = 1.3
"""A line this many times taller than the body text is a title."""

_GAP: Final = 1.6
"""A heading follows a gap of this many line pitches."""

_AFTER: Final = 1.15
"""A heading is followed by a gap of at least this many line pitches."""

_NARROW: Final = 0.8
"""A heading is narrower than this fraction of the body text."""

_HEADING_WORDS: Final = 12
"""A heading has at most this many words."""

_MIN_LETTERS: Final = 3
"""A line with fewer letters than this is a number or a speck of a drawing."""

_MIN_ALPHA: Final = 0.6
"""A section whose characters are mostly not letters (a table) is dropped."""

_CHAPTER: Final = re.compile(r"chapter\s+(\d+)\.?", re.IGNORECASE)
_FRONT: Final = re.compile(
    r"(introduction|preface|foreword|glossary|tables|appendix|index|bibliography)\.?",
    re.IGNORECASE,
)
_DIVIDER: Final = re.compile(r"section\s+[ivxl|]+\.?", re.IGNORECASE)
_CAPTION: Final = re.compile(
    r"(position|roll|alternate|correct play|diagram|figure)\b|[XO] to play|\(",
    re.IGNORECASE,
)
_STACKED: Final = re.compile(
    r"(?<=\))\s+(?=(?:Position|Alternate|Correct|Roll|Diagram|Figure)\b)"
)
"""Where a second caption starts under the first in one column."""
_DRAWING: Final = re.compile("[XxOo0\u00d7*\u2022\\-\u2014\u00b7.,'\u2019\"|=~_^\\s]+")
_SENTENCE: Final = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"“(])")


class BookError(LlmError, ValueError):
    """A book's OCR or description is not what the chunker reads."""


@dataclass(frozen=True, slots=True, kw_only=True)
class BookInfo:
    """What names a book.

    :param title: Its title.
    :param author: Its author; empty when unknown.
    :param year: Its year of publication, if known.
    :param slug: The name of its folder of derived files, which is the corpus's label.
    """

    title: str
    slug: str
    author: str = ""
    year: int | None = None

    @property
    def citation(self) -> str:
        """The book as a heading names it: ``Title (Author, Year)``."""
        extra = ", ".join(part for part in (self.author, str(self.year or "")) if part)
        return f"{self.title} ({extra})" if extra else self.title

    @classmethod
    def from_json(cls, data: object, *, fallback_slug: str) -> "BookInfo":
        """Read a book's description from the JSON a sidecar holds.

        :param data: An object with ``title`` and optionally ``author``, ``year`` and
            ``slug``.
        :param fallback_slug: The slug when the object names none.
        :raises BookError: If it is not an object with a title.
        """
        if not isinstance(data, dict) or not isinstance(data.get("title"), str):
            msg = "a book's description is a JSON object with a title"
            raise BookError(msg)
        year = data.get("year")
        return cls(
            title=data["title"],
            author=str(data.get("author", "")),
            year=year if isinstance(year, int) else None,
            slug=slugify(str(data.get("slug") or fallback_slug), digits=True),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class OcrLine:
    """One line of text read from a page, with its box in pixels from the top left."""

    text: str
    x0: int
    y0: int
    x1: int
    y1: int

    @property
    def height(self) -> int:
        """The box's height."""
        return self.y1 - self.y0

    @property
    def width(self) -> int:
        """The box's width."""
        return self.x1 - self.x0


@dataclass(frozen=True, slots=True, kw_only=True)
class OcrPage:
    """One book page: its size and its lines."""

    width: int
    height: int
    lines: tuple[OcrLine, ...]


@dataclass(slots=True)
class _Draft:
    """A section being built: a heading and the lines under it."""

    title: str
    parts: list[str] = field(default_factory=list)


@dataclass(slots=True)
class Chapter:
    """A chapter: its label, its title and its sections.

    :param label: ``Chapter 5`` or a front matter word such as ``Glossary``.
    :param title: The chapter's own title, such as ``Shots``.
    :param sections: Each section's title and text, in book order.
    """

    label: str
    title: str
    sections: list[tuple[str, str]] = field(default_factory=list)

    @property
    def heading(self) -> str:
        """The chapter as a file's heading names it."""
        if self.title and self.title.lower() != self.label.lower():
            return f"{self.label}. {self.title}"
        return self.label


@dataclass(frozen=True, slots=True, kw_only=True)
class BookStats:
    """What a book came to, in numbers only."""

    pages: int
    chapters: int
    sections: int
    words: int
    dropped: int


def slugify(text: str, *, digits: bool = False) -> str:
    """Make a name of letters and hyphens, for a folder or a file.

    :param text: Any text.
    :param digits: Keep the digits too: a folder's name may hold them, but a corpus
        file's name (``NN-topic.md``) may not.

    >>> slugify("A. Writer: Count the Shots!")
    'a-writer-count-the-shots'
    >>> slugify("Writer, Dice Notes (1999)", digits=True)
    'writer-dice-notes-1999'
    """
    slug = re.sub(r"[^a-z0-9]+" if digits else r"[^a-z]+", "-", text.lower()).strip("-")
    return slug or "book"


def split_sentences(text: str) -> list[str]:
    """Split a text after its full stops, question and exclamation marks."""
    return [part for part in _SENTENCE.split(text.strip()) if part]


def read_ocr(path: Path) -> tuple[OcrPage, ...]:
    """Read ``ocr.jsonl``: its pages in book order, a scan's left page first.

    :param path: The file ``book_ocr.py`` wrote.
    :raises BookError: If it is missing or holds no page.
    """
    if not path.is_file():
        msg = f"no OCR at {path}: run the OCR step first"
        raise BookError(msg)
    scans = sorted(
        (json.loads(line) for line in path.read_text("utf-8").splitlines() if line),
        key=lambda scan: int(scan["scan"]),
    )
    pages = tuple(
        OcrPage(
            width=int(page["width"]),
            height=int(page["height"]),
            lines=tuple(
                OcrLine(text=line["text"], x0=box[0], y0=box[1], x1=box[2], y1=box[3])
                for line in page["lines"]
                for box in [line["box"]]
            ),
        )
        for scan in scans
        for page in scan["pages"]
    )
    if not pages:
        msg = f"the OCR at {path} holds no page"
        raise BookError(msg)
    return pages


def _alpha(text: str) -> int:
    """Count a text's letters."""
    return sum(char.isalpha() for char in text)


def _is_drawing(line: OcrLine) -> bool:
    """Whether a line is part of a board's drawing: numbers, checkers, specks."""
    text = line.text.strip()
    if _alpha(text) < _MIN_LETTERS and not _CAPTION.match(text):
        return True
    if _DRAWING.fullmatch(text):
        return True
    if sum(char.isascii() and char.isalpha() for char in text) < 0.6 * _alpha(text):
        return True  # a drawing misread as letters of another alphabet
    return line.height > 2 * max(line.width, 1)


def _tidy(text: str) -> str:
    """Collapse a line's spaces; read a caption's ``(0 4-1`` as ``(O 4-1``.

    A cross (the multiplication sign) opening a caption is read as the player's ``X``.

    >>> _tidy("Diagram 7 for O  (0 4-1 20/21, 8/12)")
    'Diagram 7 for O (O 4-1 20/21, 8/12)'
    """
    text = re.sub(r"\s+", " ", text.replace("(\u00d7", "(X").replace("\u00a0", " "))
    return re.sub(r"\(0 (?=\d-\d)", "(O ", text).strip()


def _is_title(line: OcrLine, body: float) -> bool:
    """Whether a line under a chapter's number is part of its title: big or capitals."""
    text = _tidy(line.text)
    return line.height >= _LARGE * body or (
        text.isupper() and len(text.split()) <= _HEADING_WORDS and line.height > body
    )


_SMALL: Final = frozenset({"a", "an", "and", "as", "at", "by", "for", "in", "of", "on"})
_SMALL_MORE: Final = frozenset({"or", "the", "to", "vs", "vs."})
_ROMAN: Final = re.compile(r"[ivxl]+")


def _title_case(text: str) -> str:
    """Write a title of capitals in title case, keeping Roman numerals.

    >>> _title_case("PART II: RUNNING RACE AND THE BAR")
    'Part II: Running Race and the Bar'
    """
    words = []
    for number, word in enumerate(text.lower().split()):
        bare = word.strip(":.,")
        if (_ROMAN.fullmatch(bare) and len(bare) > 1) or bare == "i":
            words.append(word.upper())
        elif number and bare in _SMALL | _SMALL_MORE:
            words.append(word)
        else:
            words.append(word[:1].upper() + word[1:])
    return " ".join(words)


def _caption_columns(lines: Sequence[OcrLine]) -> list[str]:
    """Write a run of caption lines: each column of the page top to bottom."""
    columns: list[list[OcrLine]] = []
    for line in sorted(lines, key=lambda item: item.x0 + item.x1):
        centre = (line.x0 + line.x1) / 2
        for column in columns:
            last = column[-1]
            if abs((last.x0 + last.x1) / 2 - centre) < 200:  # noqa: PLR2004
                column.append(line)
                break
        else:
            columns.append([line])
    captions = []
    for column in columns:
        text = _tidy(" ".join(item.text for item in sorted(column, key=_top)))
        for caption in _STACKED.split(text):
            captions.append(
                caption if caption.endswith((".", "!", "?")) else caption + "."
            )
    return captions


def _top(line: OcrLine) -> tuple[int, int]:
    """Sort a line by its top and then its left."""
    return (line.y0, line.x0)


@dataclass(frozen=True, slots=True)
class _Item:
    """What a page holds, in reading order: a kind and a text."""

    kind: str  # "chapter", "divider", "heading", "text" or "caption"
    text: str
    label: str = ""


def _page_items(page: OcrPage) -> list[_Item]:
    """Read one page into chapter starts, headings, captions and text lines."""
    kept = sorted(
        (
            line
            for line in page.lines
            if line.y1 >= _BAND * page.height
            and not (line.y0 > _FOOT * page.height and line.text.strip().isdigit())
            and not _is_drawing(line)
        ),
        key=_top,
    )
    if not kept:
        return []
    long = [line for line in kept if len(line.text) >= 30]  # noqa: PLR2004
    body = long or kept
    height = statistics.median(line.height for line in body)
    width = max(line.width for line in body)
    pitches = [b.y0 - a.y0 for a, b in pairwise(kept) if b.y0 > a.y0]
    close = [pitch for pitch in pitches if pitch < 2 * height]
    pitch = statistics.median(close) if close else height
    items: list[_Item] = []
    captions: list[OcrLine] = []

    def flush() -> None:
        items.extend(_Item("caption", text) for text in _caption_columns(captions))
        captions.clear()

    index = 0
    while index < len(kept):
        line = kept[index]
        text = _tidy(line.text)
        large = line.height >= _LARGE * height
        chapter = _CHAPTER.fullmatch(text)
        front = _FRONT.fullmatch(text) if large else None
        divider = _DIVIDER.fullmatch(text) if large else None
        if chapter or front or divider:
            flush()
            index += 1
            title: list[str] = []
            while index < len(kept) and _is_title(kept[index], height):
                title.append(_tidy(kept[index].text))
                index += 1
            if chapter:
                items.append(
                    _Item("chapter", " ".join(title), f"Chapter {chapter.group(1)}")
                )
            elif front:
                items.append(_Item("chapter", "", text.rstrip(".").title()))
            else:
                items.append(_Item("divider", ""))
            continue
        if _CAPTION.match(text):
            captions.append(line)
            index += 1
            continue
        flush()
        before = line.y0 - kept[index - 1].y0 if index else math.inf
        after = kept[index + 1].y0 - line.y0 if index + 1 < len(kept) else math.inf
        heading = (
            len(text.split()) <= _HEADING_WORDS
            and text[:1].isupper()
            and not text.endswith((".", ",", ";", ":"))
            and line.width < _NARROW * width
            and before >= _GAP * pitch
            and after >= _AFTER * pitch
        )
        items.append(_Item("heading" if heading else "text", text))
        index += 1
    flush()
    return items


def _join(parts: Iterable[str]) -> str:
    """Join lines into a text, mending the words a line break cut in two."""
    text = ""
    for part in parts:
        if not text:
            text = part
        elif re.search(r"[a-z]-$", text) and part[:1].islower():
            text = text[:-1] + part
        else:
            text = f"{text} {part}"
    return text


def build_chapters(
    pages: Sequence[OcrPage], *, min_words: int = MIN_WORDS, max_words: int = MAX_WORDS
) -> list[Chapter]:
    """Find the chapters and cut each into sections.

    Everything before the first chapter (the cover, the contents, the copyright page)
    is left out, and so are the dividers between the book's parts.

    :param pages: The book's pages, from :func:`read_ocr`.
    :param min_words: A section with fewer words joins the one before it.
    :param max_words: A section with more words is cut at its sentences.
    :raises BookError: If no chapter is found.
    """
    chapters: list[Chapter] = []
    drafts: list[list[_Draft]] = []
    skipping = False
    for page in pages:
        for item in _page_items(page):
            if item.kind == "chapter":
                skipping = False
                chapters.append(Chapter(label=item.label, title=_title_case(item.text)))
                drafts.append([_Draft(title="")])
            elif item.kind == "divider":
                skipping = True
            elif not chapters or skipping:
                continue
            elif item.kind == "heading":
                drafts[-1].append(_Draft(title=item.text))
            else:
                drafts[-1][-1].parts.append(
                    item.text
                    if item.kind == "text" or item.text.endswith(".")
                    else item.text + "."
                )
    if not chapters:
        msg = "no chapter found in the book's pages"
        raise BookError(msg)
    for chapter, chapter_drafts in zip(chapters, drafts, strict=True):
        chapter.sections = _sections(chapter, chapter_drafts, min_words, max_words)
    return [chapter for chapter in chapters if chapter.sections]


def _sections(
    chapter: Chapter, drafts: Sequence[_Draft], min_words: int, max_words: int
) -> list[tuple[str, str]]:
    """Turn a chapter's drafts into sections: short ones joined, long ones cut."""
    blocks: list[tuple[str, str]] = []
    for draft in drafts:
        text = _join(draft.parts)
        if not text:
            continue
        title = draft.title or chapter.title or chapter.label
        if blocks and len(text.split()) < min_words:
            blocks[-1] = (blocks[-1][0], f"{blocks[-1][1]} {text}")
        else:
            blocks.append((title, text))
    if len(blocks) > 1 and len(blocks[0][1].split()) < min_words:
        (_, first), (title, second) = blocks[0], blocks[1]
        blocks[:2] = [(title, f"{first} {second}")]
    sections: list[tuple[str, str]] = []
    for title, text in blocks:
        sections.extend(_cut(title, text, min_words, max_words))
    return sections


def _cut(
    title: str, text: str, min_words: int, max_words: int
) -> list[tuple[str, str]]:
    """Cut a long text at its sentences into equal parts, each titled."""
    words = len(text.split())
    if words <= max_words:
        return [(title, text)]
    count = math.ceil(words / max_words)
    target = words / count
    parts: list[list[str]] = [[]]
    for sentence in split_sentences(text):
        if (
            len(parts) < count
            and parts[-1]
            and sum(len(s.split()) for s in parts[-1]) >= target
        ):
            parts.append([])
        parts[-1].append(sentence)
    if len(parts) > 1 and sum(len(s.split()) for s in parts[-1]) < min_words:
        parts[-2].extend(parts.pop())  # a short tail stays with the part before it
    return [
        (title if number == 1 else f"{title} ({number})", " ".join(sentences))
        for number, sentences in enumerate(parts, start=1)
    ]


def write_chapters(
    folder: Path, book: BookInfo, chapters: Sequence[Chapter]
) -> tuple[int, int, int]:
    """Write ``NN-chapter.md`` for each chapter, and return what was kept.

    Sections that are mostly figures, the book's tables, are left out. The files an
    earlier run wrote for this book (those whose heading names it) are replaced, so a
    chapter named otherwise leaves no stale file; no other file is touched.

    :param folder: The book's folder of derived files.
    :param book: The book.
    :param chapters: From :func:`build_chapters`.
    :return: How many chapters, sections and words were written.
    :raises BookError: If there are more than 100 chapters, or no section is kept.
    """
    if len(chapters) > 100:  # noqa: PLR2004
        msg = "a corpus holds at most 100 chapter files"
        raise BookError(msg)
    folder.mkdir(parents=True, exist_ok=True)
    for stale in folder.glob("[0-9][0-9]-*.md"):
        # The files of an earlier run, which this run may name otherwise: its own only.
        if stale.read_text("utf-8").startswith(f"# {book.citation}, "):
            stale.unlink()
    written = 0
    sections = 0
    words = 0
    for number, chapter in enumerate(chapters):
        kept = [
            (title, text)
            for title, text in chapter.sections
            if _alpha(text) >= _MIN_ALPHA * len(text.replace(" ", ""))
        ]
        if not kept:
            continue
        name = f"{number:02d}-{slugify(chapter.heading)}.md"
        lines = [
            f"# {book.citation}, {chapter.heading}",
            "",
            "A local copy of a copyrighted book: never commit it.",
            "",
        ]
        for title, text in kept:
            lines += [f"## {title}", "", text, ""]
        (folder / name).write_text("\n".join(lines), encoding="utf-8")
        written += 1
        sections += len(kept)
        words += sum(len(text.split()) for _, text in kept)
    if not sections:
        msg = "no section was kept from the book"
        raise BookError(msg)
    return written, sections, words


def chunk_book(
    folder: Path,
    book: BookInfo,
    *,
    min_words: int = MIN_WORDS,
    max_words: int = MAX_WORDS,
) -> BookStats:
    """Cut the OCR in ``folder`` into the section files of the corpus beside it.

    :param folder: The book's folder of derived files, holding ``ocr.jsonl``.
    :param book: The book.
    :param min_words: See :func:`build_chapters`.
    :param max_words: See :func:`build_chapters`.
    :return: The numbers of pages, chapters, sections and words, and of the sections
        dropped as tables.
    """
    pages = read_ocr(folder / "ocr.jsonl")
    chapters = build_chapters(pages, min_words=min_words, max_words=max_words)
    count = sum(len(chapter.sections) for chapter in chapters)
    written, sections, words = write_chapters(folder, book, chapters)
    return BookStats(
        pages=len(pages),
        chapters=written,
        sections=sections,
        words=words,
        dropped=count - sections,
    )


_WORD: Final = re.compile(r"[a-z0-9']+")


def _runs(text: str, size: int) -> set[tuple[str, ...]]:
    """Return every run of ``size`` consecutive words of a text, in lower case."""
    words = _WORD.findall(text.lower().replace("\u2019", "'"))
    return {tuple(words[i : i + size]) for i in range(len(words) - size + 1)}


def book_runs(texts: Iterable[str], words: int = QUOTE_WORDS) -> set[tuple[str, ...]]:
    """Return every run of ``words`` words of the texts, to check many comments."""
    book: set[tuple[str, ...]] = set()
    for text in texts:
        book |= _runs(text, words)
    return book


def quoting(
    comments: Iterable[str],
    texts: Iterable[str],
    *,
    words: int = QUOTE_WORDS,
    book: set[tuple[str, ...]] | None = None,
) -> list[int]:
    """Find the comments that repeat a run of words of the book.

    What a record or a report commits must hold no more than a few words of a
    copyrighted book. This reads each comment, in order, against the book's texts and
    says which share ``words`` words in a row with it; it never returns the words.

    :param comments: The texts to check, such as the models' comments.
    :param texts: The book's sections.
    :param words: The length of a run that counts as a quotation.
    :param book: The runs of the book from :func:`book_runs`, when many calls share
        them; ``texts`` is then not read.
    :return: The positions of the comments that quote the book.
    """
    runs = book_runs(texts, words) if book is None else book
    return [
        position
        for position, comment in enumerate(comments)
        if _runs(comment, words) & runs
    ]
