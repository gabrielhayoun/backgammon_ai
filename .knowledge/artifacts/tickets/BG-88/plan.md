# Implementation Plan: Train, compare and promote the TD variants

**File:** `.knowledge/artifacts/tickets/BG-88/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-88/spec.md`
**Task ID:** BG-88
**Created:** 2026-12-27
**Author:** Hayoun-Gabriel
**Status:** Done, uncommitted (one BG-88 commit after review)

---

## Progress Summary

**Status:** Done. The commit point (X001) stays unchecked, for the owner.
**Last Updated:** 2026-12-28
**Completed Steps:** 11 / 11

---

## 0. Preconditions and Risks

- Branch `test/BG-88-td-variants-training` from `origin/main`, in its own worktree. No commit, push or pull request by the agent; `.github/` is untouched. Run folders are under the git-ignored `runs/`, scripts and logs in the session's scratch folder.
- CPU: two training processes at most, under `nice -n 19` with one BLAS thread each; no Docker, no browser, no LLM; `uptime` before each long stage.
- Risks: R001 (about 4.5 hours of wall time), R002 (one seed), R003 (a busy machine).

## 1. Implementation Strategy

- **The protocol first** (this spec and plan), then the trainings in two background chains, which gate each model when its run ends; the catalogue's code and tests are written while they run, but run only after them (`make check` is not run during a training).
- **Measure, then decide:** the catalogue's variants are chosen from the gates, the speed and the ratings, not before.

## 2. Requirements Traceability

| Spec item | Steps | Checks |
|---|---|---|
| S001, Q001, Q002 | P002 | the four `curve.csv` |
| S002, Q003 | P003, P007 | gating reports |
| S003, Q006 | P005 | `champion/` unchanged (`git status`), `models/<name>/` |
| S004, Q004 | P004 | `td_models_speed.py` output |
| S005, Q005 | P006 | `ratings.json`, BG-63's order test |
| S006, Q007 | P008 | U001, U002 |
| S007, Q008 | P009 | `make docs` |
| S008 | P010, P011 | K001 |

## 3. Implementation Steps (P###)

- [x] **P001-SPEC-PLAN**: the spec and this plan, with the protocol, before any training.
- [x] **P002-TRAIN**: the four runs in two chains (raw-160 then expert-deep; expert-160 then expert-80), 300,000 games each, with their curves.
- [x] **P003-GATES**: for each run, the gate against the champion, then the gate against PubEval.
- [x] **P004-SPEED**: `backend/ai/benchmarks/td_models_speed.py` for the champion and the variants at 0 and 1 ply.
- [x] **P005-PROMOTE**: `backgammon-promote --name` for each variant that passed; `champion/` unchanged.
- [x] **P006-RATINGS**: the round-robin (a reduction that fits the budget) and `backgammon-arena ratings --out`.
- [x] **P007-PAIRWISE**: head-to-head gates between the variants, for the verdict.
- [x] **P008-CATALOGUE**: the new entries, a model seat, availability, tests (test first), the composition root and the commentary.
- [x] **P009-REPORT**: `20-td-variants-results.md`, the data folder, the indexes and the links.
- [x] **P010-VALIDATE**: `nice -n 10 make check`, `make docs`.
- [x] **P011-PRE-COMMIT**: `uv run pre-commit run --files <changed files>`.

## 4. File Change Summary (W###)

- **W001** `backend/ai/src/backgammon_ai/models/<name>/` (promoted models), `models/ratings.json`.
- **W002** `backend/server/src/backgammon_server/` (catalogue, composition root) and its tests; `backend/ai/src/backgammon_ai/td/` (`ModelPolicy`, `warm_models`) and its tests; `backend/ai/benchmarks/td_models_speed.py`.
- **W003** `.knowledge/` (`03-ai/20-td-variants-results.md`, `03-ai/index.md`, `03-ai/19-td-variants.md`, `03-ai/extras/td-variants-2026-12/`, this spec and plan, the epic file).

## 5. Testing Checkpoints (K###)

- [x] **K001-CHECK**: `nice -n 10 make check`, after the trainings.
- [x] **K002-DOCS**: `make docs`; `uv run pre-commit run --files <changed files>`.

## 6. Commit Points (X###)

- [ ] **X001-BG-88**: one commit, by the owner.

## 7. Validation Results

The numbers are in `.knowledge/03-ai/20-td-variants-results.md`; the departures from the spec (the resumed-options mistake, the ratings field) are in the spec's Results. `nice -n 10 make check` exits 0 (9,343 Python tests passed, 210 skipped for want of Docker; 3,038 frontend tests; backend coverage 98.35%); `make docs` builds with no warning; `uv run pre-commit run --files` on the 58 changed and new files passes. The browser suites were not run (they need Docker or a browser).
