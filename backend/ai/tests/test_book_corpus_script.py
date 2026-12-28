"""The local book corpus script (BG-90): the build step on OCR of our own; the audit."""

import gzip
import json
from pathlib import Path

import pytest
from book_corpus import REDACTED, audit, book_info, build, main, redact

from backgammon_ai.llm.strategy.books import BookError
from backgammon_ai.llm.strategy.corpus import load_external_corpus

TEXTS = [
    "Keep your spares in the outer board so that the next roll can use them.",
    "Do not pile them on the same point because a spare must see new points.",
    "A spare checker is one that bears on a point and is free to move there.",
]


def ocr_line(text: str, y: int, *, height: int = 30, x: int = 160) -> dict[str, object]:
    """Return an OCR line, full width unless it is a title."""
    return {"text": text, "score": 1.0, "box": [x, y, x + 820, y + height]}


def write_book(documents: Path, stem: str = "dice") -> Path:
    """Write ``stem.pdf`` (empty: the OCR is skipped) and the OCR of one chapter."""
    (documents / f"{stem}.pdf").write_bytes(b"%PDF-1.4\n")
    title = {"text": "CHAPTER 1.", "score": 1.0, "box": [650, 160, 975, 215]}
    name = {"text": "SPARES", "score": 1.0, "box": [500, 240, 950, 290]}
    lines = [ocr_line(text, 480 + number * 28) for number, text in enumerate(TEXTS)]
    page = {"width": 1170, "height": 1650, "lines": [title, name, *lines]}
    folder = documents / "derived" / "dice-notes"
    folder.mkdir(parents=True)
    scan = {"scan": 0, "pages": [page, {"width": 1170, "height": 1650, "lines": []}]}
    (folder / "ocr.jsonl").write_text(json.dumps(scan) + "\n", encoding="utf-8")
    (documents / f"{stem}.json").write_text(
        json.dumps(
            {"title": "Dice Notes", "author": "A. Writer", "slug": "dice-notes"}
        ),
        encoding="utf-8",
    )
    return folder


def test_a_book_is_described_by_the_json_beside_its_pdf_or_by_its_name(
    tmp_path: Path,
) -> None:
    (tmp_path / "plain_book.pdf").write_bytes(b"")
    plain = book_info(tmp_path / "plain_book.pdf")

    assert (plain.title, plain.slug, plain.author) == ("Plain Book", "plain-book", "")
    write_book(tmp_path)
    described = book_info(tmp_path / "dice.pdf")
    assert described.citation == "Dice Notes (A. Writer)"
    (tmp_path / "bad.pdf").write_bytes(b"")
    (tmp_path / "bad.json").write_text("{", encoding="utf-8")
    with pytest.raises(BookError, match="is not JSON"):
        book_info(tmp_path / "bad.pdf")


def test_build_cuts_each_pdf_into_a_corpus_beside_its_ocr(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = write_book(tmp_path)

    status = build(tmp_path, chunk_only=True, min_words=1)

    assert status == 0
    out = capsys.readouterr().out
    assert "dice.pdf ->" in out
    assert "1 pages" not in out
    assert "2 pages, 1 chapters, 1 sections," in out
    corpus = load_external_corpus(folder)
    assert corpus.label == "dice-notes"
    assert corpus.sections[0].text == " ".join(TEXTS)
    assert TEXTS[0] not in out


def test_build_with_no_pdf_says_so(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert build(tmp_path) == 1
    assert "no PDF to read" in capsys.readouterr().err
    write_book(tmp_path)
    assert build(tmp_path, only="other", chunk_only=True) == 1


def write_record(path: Path, comments: list[str]) -> Path:
    """Write a gzipped JSON Lines record whose step lines hold these comments."""
    lines = [{"type": "header"}] + [
        {"type": "step", "calls": [{"comment": comment, "model": "m"}]}
        for comment in comments
    ]
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        stream.write("\n".join(json.dumps(line) for line in lines) + "\n")
    return path


def test_audit_counts_the_comments_that_quote_the_corpus_and_shows_none(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = write_book(tmp_path)
    build(tmp_path, chunk_only=True, min_words=1)
    capsys.readouterr()
    clean = write_record(tmp_path / "clean.jsonl.gz", ["Hits are risky.", "Run."])
    quoted = write_record(
        tmp_path / "quoted.jsonl.gz",
        ["Fine.", "Remember: keep your spares in the outer board, as it says."],
    )

    assert audit(folder, [clean]) == 0
    assert "2 comments checked against 1 sections, 0 sharing 6 words" in (
        capsys.readouterr().out
    )
    assert audit(folder, [tmp_path]) == 1
    out = capsys.readouterr().out
    assert "quoted.jsonl.gz: 1 of 2 comments" in out
    assert "clean.jsonl.gz" not in out
    assert "spares" not in out
    assert audit(folder, [quoted], words=12) == 0


def test_the_command_reports_a_bad_corpus_or_book_as_an_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["audit", str(tmp_path / "missing"), str(tmp_path)]) == 2
    assert "is not a folder" in capsys.readouterr().err
    (tmp_path / "x.pdf").write_bytes(b"")
    assert main(["build", "--documents", str(tmp_path), "--chunk-only"]) == 2
    assert "run the OCR step first" in capsys.readouterr().err


def test_the_command_builds_and_audits(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = write_book(tmp_path)

    assert (
        main(
            ["build", "--documents", str(tmp_path), "--chunk-only", "--min-words", "1"]
        )
        == 0
    )
    record = write_record(tmp_path / "r.jsonl.gz", ["Nothing to see."])
    assert main(["audit", str(folder), str(record)]) == 0
    assert "1 comments checked" in capsys.readouterr().out


def test_redact_copies_the_records_replacing_only_the_comments_that_quote(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = write_book(tmp_path)
    build(tmp_path, chunk_only=True, min_words=1)
    source = tmp_path / "raw" / "stage"
    source.mkdir(parents=True)
    write_record(
        source / "a.jsonl.gz",
        ["Fine.", "Remember: keep your spares in the outer board, as it says."],
    )
    target = tmp_path / "clean"
    capsys.readouterr()

    assert main(["redact", str(folder), str(tmp_path / "raw"), str(target)]) == 0

    assert "1 records copied, 1 comments replaced" in capsys.readouterr().out
    copy = target / "stage" / "a.jsonl.gz"
    with gzip.open(copy, "rt", encoding="utf-8") as stream:
        comments = [
            call["comment"]
            for line in stream
            for call in json.loads(line).get("calls", [])
        ]
    assert comments == ["Fine.", REDACTED]
    assert audit(folder, [target]) == 0


def test_redact_may_rewrite_a_file_in_place(tmp_path: Path) -> None:
    folder = write_book(tmp_path)
    build(tmp_path, chunk_only=True, min_words=1)
    record = write_record(
        tmp_path / "r.jsonl.gz", ["Keep your spares in the outer board, it says."]
    )

    assert redact(folder, record, tmp_path) == 0

    assert audit(folder, [record]) == 0
