# Implementation Plan: Shareable clips of the recorded games

**File:** `.knowledge/artifacts/tickets/BG-89/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-89/spec.md`
**Task ID:** BG-89
**Created:** 2026-12-28
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `ft/BG-89-shareable-clips` for the owner's review

---

## Progress Summary

**Status:** Every P### step is done; the commit point waits for the review
**Last Updated:** 2026-12-28
**Completed Steps:** 8 / 8

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-89-shareable-clips` from `origin/main` (BG-79, BG-83, BG-86 are merged).
- No commit, push or pull request; no change under `.github/`; no Docker; no LLM call; Chromium only (muted,
  headless, Playwright's defaults, BG-85's storage state); port 3189, never 3000 or 8000.

**Open questions:** all decided in the spec (Q001 to Q014).

**Risks:** R001 and R002 of the spec.

## 1. Implementation Strategy

- The data first (Python, test first), then the page, the pictures, the composition, the runner, the clips,
  the documents.
- The same positions come from the engine, never from the page (ADR-003).

## 2. Requirements Traceability

- F001: P001; F002: P002; F003: P003; F004: P004; F005, F006: P005; F007: P006; F008: P007.
- N001 to N005: P003, P005, P004, P006; S001 to S005: P006 to P008.

## 3. Implementation Steps (P###)

- [x] **P001. The converter** (`backend/ai/scripts/clip_data.py`, `backend/ai/tests/test_clip_data.py`):
  tests first with a recorded game of two random policies; frames, ranges, limits, names, listings, the
  command. `pyproject.toml`: `pythonpath` and `mypy_path` for `backend/ai/scripts`.
- [x] **P002. The board page** (`dev/clip.html`, `src/dev/clip/`): the frame's schema, the view, the
  outlines, the page's `showClipFrame`; vitest for each.
- [x] **P003. The boards spec** (`e2e/clip/boards.spec.ts`, `support.ts`, `playwright.clip.config.ts`):
  one picture for each distinct frame, `boards.json`, `theme.json`.
- [x] **P004. The composer** (`backend/ai/scripts/compose_clip.py`, `tests/test_clip_compose.py`): the caption's
  layout first (wrap, fit, truncate), then the cards and the play pictures, the safe area, the animated WebP,
  the timeline, the player page, the command.
- [x] **P005. The video and the runner** (`e2e/clip/video.spec.ts`, `scripts/clip.ts`, `scripts/clip-args.ts`
  with its test, `package.json`, the ignore files, `tsconfig.e2e.json`, the Makefile's `clip`, `clips`,
  `clip-smoke`).
- [x] **P006. The candidates and the clips**: the five stretches chosen from the records (comments listed
  with `--list`, results and the pip swings scanned), the manifest, three clips rendered and looked at
  frame by frame; the title card, the names and the caption fixed where they were not good.
- [x] **P007. Documents**: the page `03-ai/21-shareable-clips.md` and its index entry, the frontend README,
  `AGENTS.md`, the daily workflow.
- [x] **P008. Validation**: `nice -n 10 make check`, `make docs`, `pre-commit run --files ...`.

## 4. Commands

```bash
make clip-smoke                       # the whole pipeline at 270 pixels, about 20 seconds
make clip ID="double-hit closeout td-backgammon"   # the three clips rendered for the ticket
make clips                            # all five
```
