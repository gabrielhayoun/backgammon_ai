# Implementation Plan: Strategy knowledge for the LLM players through retrieval, and a recorded experiment against TD-Gammon

**File:** `.knowledge/artifacts/tickets/BG-86/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-86/spec.md`
**Task ID:** BG-86
**Created:** 2026-12-26
**Status:** Completed

---

## Progress Summary

**Status:** Implemented on `test/BG-86-llm-strategy-rag`; left uncommitted for the owner.
**Last Updated:** 2026-12-26
**Completed Steps:** 10 / 10

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branched from `origin/main` at `37c5302`. The owner's keys are in the main checkout's git-ignored `.env`, passed to the arena with `--env-file` and never opened. Docker is off.
- The ledger held 47.62 dollars for 2026-12-26 at the start. The experiment's total stays under 60 dollars.

**Open questions:** none; the design is fixed in the spec. **Risks:** R001 to R004 of the spec.

## 1. Implementation Strategy

- **Order.** The corpus and the retriever, then the prompt and the agent, then the arena's option and the report, all test-first with fake clients; then a smoke stage under 1 dollar; then the stages, one arena process at a time in the background; then the judge and the report on the records; then the page.
- **Boundaries** (ADR-002, ADR-014): the strategy package is inside `backgammon_ai.llm`, imports the engine and the AI package's notation and decisions only, and no SDK; the arena reaches it only through `arena/llm_bots.py`, the one module allowed to import `backgammon_ai.llm`, so the arena's option is a plain word there.

## 2. Requirements Traceability

- **F001**: P001. **F002**, **F003**: P002. **F004**, **F005**: P003. **F006**: P004. **F007**: P005.
- **S001**: P001, P009. **S002**: P001. **S003**: P002. **S004**: P003, P004. **S005**: P004, P005. **S006**, **S007**: P006 to P008. **S008**: P010.

## 3. Implementation Steps (P###)

- [x] **P001-CORPUS**: the six Markdown files and `corpus.py`; tests on their shape and coverage of the topics.
- [x] **P002-RETRIEVER**: `position.py` and `retriever.py`; tests on described positions and the ranking.
- [x] **P003-PROMPT-AND-AGENT**: `prompt.py` (`system_prompt`, `decision_message(notes=)`), `LlmAgent(strategy=)`, the factories; tests with a scripted client for each mode and a byte-for-byte check of `none`.
- [x] **P004-ARENA-OPTION**: `--strategy` on both commands, `Instruments.strategy`, `build_agent`, the record header; tests.
- [x] **P005-REPORT**: `Game.strategy`, the `MODEL [STRATEGY]` labels, `compare_strategies`, the Markdown and JSON section; tests.
- [x] **P006-SMOKE**: 4 games each of `rag` and `primer`, Haiku, seed 1, under 1 dollar, read for sanity (the prompt holds the notes; the records note the strategy).
- [x] **P007-STAGES**: `r1` to `r4`, in the background, one process at a time, each under its cap.
- [x] **P008-REPORT-RUN**: `llm-report` over the baseline's `b1`, `b4`, `b6` and the new records, the judge's cache, the figures committed; the records scanned for anything that looks like a key.
- [x] **P009-PAGE-AND-DOCS**: `18-llm-strategy.md`, the chapter index, the arena, LLM players and tournament pages, the AI README, `AGENTS.md`, the epic's table and ticket section, the tickets table, this spec and plan.
- [x] **P010-VALIDATION**: `nice -n 10 make check`, `make docs`, `uv run pre-commit run --files <changed files>`.
