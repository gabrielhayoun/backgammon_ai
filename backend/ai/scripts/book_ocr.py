# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "pypdfium2==5.15.2",
#     "ocrmac==1.0.1",
# ]
#
# [tool.uv]
# exclude-newer = "2026-12-14T00:00:00Z"
# ///
r"""Read a scanned book into text, on this machine only (BG-90).

The owner's books are scans with no text layer, and they are copyrighted: their text,
its OCR and what is derived from it stay in the git-ignored ``documents/`` folder and
are never committed. This is the first step of ``make book-corpus``. It renders each
scan with pypdfium2, splits it into its two book pages, and reads each with ocrmac, a
pip package that calls macOS's own Vision text recogniser (on the device: nothing is
uploaded, and no tesseract or model is installed). The dependencies are pinned in the
header above and installed by ``uv run --script`` into an environment of their own, so
nothing is installed globally or added to the project; both are older than two weeks
(``exclude-newer``). It runs on macOS only: RapidOCR, the portable choice, dropped the
spaces between the words of this book (see ``.knowledge/03-ai/22-book-rag.md``).

From the repository's root, under a low priority::

    nice -n 19 uv run --script backend/ai/scripts/book_ocr.py BOOK.pdf OUT_DIR \
        [--first N] [--last M]

It writes ``OUT_DIR/ocr.jsonl``, one line for each scan, and resumes where an earlier
run stopped (a scan already in the file is skipped). A scan is a landscape spread of
two book pages, or a portrait scan of a spread turned a quarter turn, which is turned
back; each half is one page, and each line of text has its box in pixels from the
page's top left::

    {"scan": 21, "pages": [{"width": 1169, "height": 1653, "lines": [
        {"text": "...", "score": 1.0, "box": [x0, y0, x1, y1]}, ...]}, ...]}

The chunking that follows (``book_corpus.py``) reads that file alone.
"""

import argparse
import importlib
import json
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Final, Protocol, Self

__all__ = ["main", "ocr_scan"]

DPI: Final = 200
"""The resolution a scan is rendered at: about its own, so that nothing is invented."""

LANGUAGES: Final = ["en-US"]
"""What the recogniser is told the text is in."""


class _Image(Protocol):
    """The part of a Pillow image that is used."""

    width: int
    height: int

    def convert(self, mode: str) -> Self:
        """Return the image in another colour mode."""
        ...

    def rotate(self, angle: float, *, expand: bool) -> Self:
        """Return the image turned counter-clockwise."""
        ...

    def crop(self, box: tuple[int, int, int, int]) -> Self:
        """Return a part of the image."""
        ...


class _Bitmap(Protocol):
    """The part of a pypdfium2 bitmap that is used."""

    def to_pil(self) -> _Image:
        """Return the bitmap as an image."""
        ...


class _PdfPage(Protocol):
    """The part of a pypdfium2 page that is used."""

    def render(self, *, scale: float) -> _Bitmap:
        """Draw the page."""
        ...


class _Pdf(Protocol):
    """The part of a pypdfium2 document that is used."""

    def __getitem__(self, index: int) -> _PdfPage:
        """Return one page."""
        ...

    def __len__(self) -> int:
        """Return the number of pages."""
        ...


class _Recognition(Protocol):
    """What ``ocrmac.OCR(...)`` holds: it recognises when asked."""

    def recognize(self) -> list[tuple[str, float, tuple[float, float, float, float]]]:
        """Return each line's text, confidence and box (fractions of the page)."""
        ...


class _Recogniser(Protocol):
    """The ``ocrmac.ocrmac.OCR`` class."""

    def __call__(
        self, image: _Image, *, language_preference: list[str], recognition_level: str
    ) -> _Recognition:
        """Prepare to read an image."""
        ...


def ocr_scan(pdf: _Pdf, index: int, ocr: _Recogniser) -> dict[str, object]:
    """Render one scan, turn it upright, split it into two pages and read each.

    :param pdf: The opened ``pypdfium2.PdfDocument``.
    :param index: The scan's place in the PDF, from 0.
    :param ocr: The ``ocrmac.ocrmac.OCR`` class.
    :return: The scan's record, as the module's header describes.
    """
    image = pdf[index].render(scale=DPI / 72).to_pil().convert("RGB")
    if image.height > image.width:
        # A spread scanned on its side: the text runs upwards, so turn it clockwise.
        image = image.rotate(-90, expand=True)
    middle = image.width // 2
    pages: list[dict[str, object]] = []
    for left, right in ((0, middle), (middle, image.width)):
        half = image.crop((left, 0, right, image.height))
        found = ocr(
            half, language_preference=LANGUAGES, recognition_level="accurate"
        ).recognize()
        lines = []
        for text, score, (x, y, width, height) in found:
            if not text.strip():
                continue
            # Vision's boxes are fractions of the page, from its bottom left.
            box = [
                x * half.width,
                (1 - y - height) * half.height,
                (x + width) * half.width,
                (1 - y) * half.height,
            ]
            lines.append(
                {
                    "text": text.strip(),
                    "score": round(float(score), 3),
                    "box": [round(value) for value in box],
                }
            )
        pages.append({"width": half.width, "height": half.height, "lines": lines})
    return {"scan": index, "pages": pages}


def _done(out: Path) -> set[int]:
    """Return the scans an earlier run already wrote."""
    if not out.exists():
        return set()
    done: set[int] = set()
    for line in out.read_text(encoding="utf-8").splitlines():
        if line.strip():
            done.add(int(json.loads(line)["scan"]))
    return done


def main(argv: Sequence[str] | None = None) -> int:
    """Read a PDF's scans into ``OUT_DIR/ocr.jsonl``; return the exit status."""
    parser = argparse.ArgumentParser(description="OCR a scanned book, locally (BG-90)")
    parser.add_argument("pdf", type=Path, help="the scanned book")
    parser.add_argument("out", type=Path, help="the folder for ocr.jsonl")
    parser.add_argument("--first", type=int, default=0, help="first scan (from 0)")
    parser.add_argument("--last", type=int, default=None, help="last scan (inclusive)")
    arguments = parser.parse_args(argv)

    pdfium = importlib.import_module("pypdfium2")
    ocr: _Recogniser = importlib.import_module("ocrmac.ocrmac").OCR
    pdf: _Pdf = pdfium.PdfDocument(str(arguments.pdf))
    last = len(pdf) - 1 if arguments.last is None else min(arguments.last, len(pdf) - 1)
    arguments.out.mkdir(parents=True, exist_ok=True)
    target = arguments.out / "ocr.jsonl"
    done = _done(target)
    started = time.perf_counter()
    todo = [i for i in range(arguments.first, last + 1) if i not in done]
    with target.open("a", encoding="utf-8") as stream:
        for count, index in enumerate(todo, start=1):
            record = ocr_scan(pdf, index, ocr)
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
            stream.flush()
            elapsed = time.perf_counter() - started
            sys.stderr.write(
                f"scan {index} ({count} of {len(todo)}), {elapsed:,.0f} s so far\n"
            )
    sys.stderr.write(
        f"read {len(todo)} scans in {time.perf_counter() - started:,.0f} s\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
