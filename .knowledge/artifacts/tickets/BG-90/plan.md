# Implementation Plan: Retrieval from the owner's own books, kept local, and a recorded re-run of BG-86

**File:** `.knowledge/artifacts/tickets/BG-90/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-90/spec.md`
**Task ID:** BG-90
**Created:** 2026-12-28
**Status:** Completed

---

## Progress Summary

**Status:** On `test/BG-90-book-rag`; left uncommitted for the owner.
**Last Updated:** 2026-12-28
**Completed Steps:** 10 / 10

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branched from `origin/main` at `c5e3a75`. The book is at `documents/backgammon_bibles.pdf` in the main checkout (read through a symlink in this worktree's git-ignored `documents/`). The owner's keys are in the main checkout's git-ignored `.env`, passed to the arena with `--env-file` and never opened. Docker is off.
- The ledger held nothing for 2026-12-28 when the ticket started (`~/.cache/backgammon-ai/llm-spend.json`); the experiment's total stays under 35 dollars.

**Open questions:** none; the design is fixed in the spec. **Risks:** R001 to R004 of the spec.

## 1. Implementation Strategy

- **Order.** `.gitignore`; the OCR (a one-off tool, run once, measured); the chunker and the corpus loader; the option through the agent and the arena; the script and the target; then the smoke stage and the stages, one arena process at a time; the audit of the comments; the judge and the report; the page.
- **Boundaries** (ADR-002, ADR-014): `books.py` and the loader are inside `backgammon_ai.llm.strategy`, pure Python, no SDK; the arena reaches the loader only through `arena/llm_bots.py`, the one module that imports `backgammon_ai.llm`, so the arena's option is a plain path there and a `CorpusRef` (a frozen dataclass in `recording.py`) everywhere else.
- **Nothing book-shaped is committed**: `documents/` is ignored; tests invent their text; the committed records hold no prompt.

## 2. Requirements Traceability

- **S001**: P002. **S002**: P003. **S003**: P004. **S004**: P004, P007. **S005**: P005. **S006**: P006 to P008. **S007**: P001, P007, P010. **S008**: P006. **S009**: P010.

## 3. Implementation Steps (P###)

- [x] **P001-IGNORE**: `/documents/` in `.gitignore`; the book's description beside it (`documents/backgammon_bibles.json`, ignored).
- [x] **P002-OCR**: `book_ocr.py`; RapidOCR first, then `ocrmac`; all 208 scans under `nice -n 19`; quality measured on pages read by hand.
- [x] **P003-CHUNKS**: `books.py` and its tests, on invented pages; run on the book; the corpus's size.
- [x] **P004-OPTION**: `load_external_corpus`, the retriever's `retriever=`, `LlmAgent(strategy_corpus=)`, the factories, `CorpusRef`, `--strategy-corpus`, the header, the report's `rag:LABEL` and its comparison with the notes; tests.
- [x] **P005-TARGET**: `book_corpus.py` (`build`, `audit`), `make book-corpus`; tests.
- [x] **P006-SMOKE**: 4 games of Haiku with `rag` over the book, seed 1, under 1 dollar; the notes reach the prompt and the record names the corpus.
- [x] **P007-STAGES**: `m1` to `m3`, in the background, one arena process at a time, each under its cap; the comments audited; the records scanned for a key.
- [x] **P008-REPORT-RUN**: `llm-report` over the baseline, the notes' and the new records, judged; the figures committed.
- [x] **P009-PAGE-AND-DOCS**: `22-book-rag.md`, the indexes, the arena, LLM players and strategy pages, the AI README, `AGENTS.md`, the epic's table and ticket section, the tickets table, this spec and plan.
- [x] **P010-VALIDATION**: `nice -n 10 make check`, `make docs`, `uv run pre-commit run --files <changed files>`, `git status --porcelain --ignored -- documents`.
