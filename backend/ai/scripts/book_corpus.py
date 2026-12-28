r"""Make a local strategy corpus from the books in ``documents/`` (BG-90).

The owner keeps copyrighted backgammon books as scanned PDFs in ``documents/``, which is
git-ignored. Their text, the OCR of it and every file derived from it stay there and are
never committed. ``make book-corpus`` runs the first command for every PDF, one at a
time; the second is how a record is checked before it is committed.

From the repository's root::

    uv run python backend/ai/scripts/book_corpus.py build [--documents DIR]
        [--only STEM] [--chunk-only] [--min-words N] [--max-words N]
    uv run python backend/ai/scripts/book_corpus.py audit CORPUS PATH... [--words N]
    uv run python backend/ai/scripts/book_corpus.py redact CORPUS SOURCE TARGET
        [--words N]

``build`` takes each ``DIR/STEM.pdf`` (``documents`` by default). An optional
``DIR/STEM.json`` names the book, ``{"title": ..., "author": ..., "year": ...,
"slug": ...}``; without it the title is the file's name. For a book it:

1. reads the scans into ``DIR/derived/SLUG/ocr.jsonl`` with ``book_ocr.py``, a pinned
   one-off tool that ``uv`` installs in an environment of its own (macOS only; it
   resumes where it stopped, and ``--chunk-only`` skips it);
2. cuts the text into sections, one ``NN-chapter.md`` file for each chapter, in the same
   folder, which is a corpus that the arena reads with ``--strategy rag
   --strategy-corpus DIR/derived/SLUG``.

It prints numbers only: pages, chapters, sections, words. A folder that holds several
books' folders is a corpus too, of all of them.

``audit`` reads the models' comments in gzipped JSON Lines records (or in every record
under a folder) and counts those that share a run of ``--words`` words (six by default)
with the corpus at ``CORPUS``. It never prints a comment or a word of the book, and
exits 1 if any comment quotes it.

``redact`` copies the records under ``SOURCE`` to ``TARGET`` (the same names, in the
same folders; ``TARGET`` may be ``SOURCE``) with each such comment replaced by a marker,
which is how records are made fit to commit: a model's comment may repeat a common
phrase of the book, and the owner's rule is that no more than a few words of it are ever
committed. The records themselves hold no prompt and no retrieved section.
"""

import argparse
import gzip
import json
import subprocess
import sys
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Final

from backgammon_ai.llm.strategy.books import (
    MAX_WORDS,
    MIN_WORDS,
    QUOTE_WORDS,
    BookError,
    BookInfo,
    book_runs,
    chunk_book,
    quoting,
    slugify,
)
from backgammon_ai.llm.strategy.corpus import CorpusError, load_external_corpus

__all__ = ["REDACTED", "audit", "book_info", "build", "main", "redact"]

REDACTED: Final = "[removed: repeats a run of words of the book]"
"""What replaces a comment that quotes the book."""

OCR: Final = Path(__file__).with_name("book_ocr.py")
"""The one-off OCR tool, which ``uv run --script`` runs with its own pinned packages."""


def book_info(pdf: Path) -> BookInfo:
    """Describe a book from the JSON beside its PDF, or from the file's name.

    :param pdf: ``DIR/STEM.pdf``; ``DIR/STEM.json`` is read if it exists.
    :raises BookError: If the JSON is not an object with a title.
    """
    sidecar = pdf.with_suffix(".json")
    if sidecar.is_file():
        try:
            data = json.loads(sidecar.read_text("utf-8"))
        except json.JSONDecodeError as error:
            msg = f"{sidecar} is not JSON: {error}"
            raise BookError(msg) from error
        return BookInfo.from_json(data, fallback_slug=pdf.stem)
    return BookInfo(
        title=pdf.stem.replace("_", " ").title(), slug=slugify(pdf.stem, digits=True)
    )


def build(
    documents: Path,
    *,
    only: str | None = None,
    chunk_only: bool = False,
    min_words: int = MIN_WORDS,
    max_words: int = MAX_WORDS,
) -> int:
    """OCR and chunk every PDF of ``documents``, one at a time; return the status."""
    pdfs = sorted(documents.glob("*.pdf"))
    if only is not None:
        pdfs = [pdf for pdf in pdfs if pdf.stem == only]
    if not pdfs:
        sys.stderr.write(f"no PDF to read in {documents}\n")
        return 1
    for pdf in pdfs:
        book = book_info(pdf)
        folder = documents / "derived" / book.slug
        sys.stdout.write(f"{pdf.name} -> {folder}\n")
        if not chunk_only:
            subprocess.run(  # noqa: S603 - our own pinned tool, run through uv
                ["uv", "run", "--script", str(OCR), str(pdf), str(folder)],  # noqa: S607
                check=True,
            )
        stats = chunk_book(folder, book, min_words=min_words, max_words=max_words)
        sys.stdout.write(
            f"  {stats.pages} pages, {stats.chapters} chapters, "
            f"{stats.sections} sections, {stats.words:,} words"
            f" ({stats.dropped} dropped as tables)\n"
        )
    return 0


def _comments(value: object) -> Iterator[str]:
    """Yield every text held under a ``comment`` key, however deep."""
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "comment" and isinstance(item, str):
                yield item
            else:
                yield from _comments(item)
    elif isinstance(value, list):
        for item in value:
            yield from _comments(item)


def _records(paths: Sequence[Path]) -> Iterator[Path]:
    """Yield the record files of the paths: a file itself, or those under a folder."""
    for path in paths:
        yield from sorted(path.rglob("*.jsonl.gz")) if path.is_dir() else [path]


def audit(corpus: Path, paths: Sequence[Path], *, words: int = QUOTE_WORDS) -> int:
    """Count the comments of records that quote the corpus; return 1 if any does."""
    texts = [section.text for section in load_external_corpus(corpus).sections]
    checked = quoted = 0
    for record in _records(paths):
        with gzip.open(record, "rt", encoding="utf-8") as stream:
            comments = [
                comment
                for line in stream
                if line.strip()
                for comment in _comments(json.loads(line))
            ]
        found = quoting(comments, texts, words=words)
        checked += len(comments)
        quoted += len(found)
        if found:
            sys.stdout.write(f"{record}: {len(found)} of {len(comments)} comments\n")
    sys.stdout.write(
        f"{checked:,} comments checked against {len(texts):,} sections, "
        f"{quoted} sharing {words} words in a row\n"
    )
    return 1 if quoted else 0


def _redacted(
    value: object, book: set[tuple[str, ...]], words: int
) -> tuple[object, int]:
    """Return a record line with its quoting comments replaced, and how many were."""
    if isinstance(value, dict):
        out: dict[str, object] = {}
        count = 0
        for key, item in value.items():
            if key == "comment" and isinstance(item, str):
                if quoting([item], [], words=words, book=book):
                    out[key], count = REDACTED, count + 1
                else:
                    out[key] = item
            else:
                out[key], more = _redacted(item, book, words)
                count += more
        return out, count
    if isinstance(value, list):
        results = [_redacted(item, book, words) for item in value]
        return [item for item, _ in results], sum(count for _, count in results)
    return value, 0


def redact(
    corpus: Path, source: Path, target: Path, *, words: int = QUOTE_WORDS
) -> int:
    """Copy the records of ``source`` to ``target`` without the comments that quote.

    :return: 0.
    """
    book = book_runs([s.text for s in load_external_corpus(corpus).sections], words)
    removed = copied = 0
    for record in _records([source]):
        relative = record.relative_to(source) if source.is_dir() else Path(record.name)
        with gzip.open(record, "rt", encoding="utf-8") as stream:
            lines = [json.loads(line) for line in stream if line.strip()]
        results = [_redacted(line, book, words) for line in lines]
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(destination, "wt", encoding="utf-8") as out:
            for line, _ in results:
                out.write(json.dumps(line, ensure_ascii=False) + "\n")
        removed += sum(count for _, count in results)
        copied += 1
    sys.stdout.write(f"{copied} records copied, {removed} comments replaced\n")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run ``build`` or ``audit``; return the exit status."""
    parser = argparse.ArgumentParser(description="Local book corpora (BG-90)")
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("build", help="OCR and chunk every PDF in documents/")
    make.add_argument("--documents", type=Path, default=Path("documents"))
    make.add_argument("--only", metavar="STEM", help="only this PDF, by its file stem")
    make.add_argument("--chunk-only", action="store_true", help="skip the OCR step")
    make.add_argument("--min-words", type=int, default=MIN_WORDS)
    make.add_argument("--max-words", type=int, default=MAX_WORDS)
    check = commands.add_parser("audit", help="find comments that quote a corpus")
    check.add_argument("corpus", type=Path)
    check.add_argument("paths", type=Path, nargs="+", metavar="PATH")
    check.add_argument("--words", type=int, default=QUOTE_WORDS)
    wipe = commands.add_parser("redact", help="copy records without quoting comments")
    wipe.add_argument("corpus", type=Path)
    wipe.add_argument("source", type=Path)
    wipe.add_argument("target", type=Path)
    wipe.add_argument("--words", type=int, default=QUOTE_WORDS)
    arguments = parser.parse_args(argv)
    try:
        if arguments.command == "build":
            return build(
                arguments.documents,
                only=arguments.only,
                chunk_only=arguments.chunk_only,
                min_words=arguments.min_words,
                max_words=arguments.max_words,
            )
        if arguments.command == "redact":
            return redact(
                arguments.corpus,
                arguments.source,
                arguments.target,
                words=arguments.words,
            )
        return audit(arguments.corpus, arguments.paths, words=arguments.words)
    except (BookError, CorpusError) as error:
        sys.stderr.write(f"book_corpus: error: {error}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
