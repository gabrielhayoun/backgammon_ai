# Implementation Plan: TD model variants: expert inputs, larger and deeper networks, named models

**File:** `.knowledge/artifacts/tickets/BG-87/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-87/spec.md`
**Task ID:** BG-87
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted (one BG-87 commit after review)

---

## Progress Summary

**Status:** Done. All 12 steps and the 2 checkpoints passed. The commit point (X001) stays unchecked, for a single BG-87 commit after review.
**Last Updated:** 2026-12-27
**Completed Steps:** 12 / 12

---

## 0. Preconditions and Risks

- Branch `ft/BG-87-td-variants` from `origin/main`, in its own worktree. No commit, push or merge by the agent; `.github/` is untouched. Scratch files, the smoke runs and their logs live in the session's scratch folder.
- Risks: R001 (speed) is met by the bit-mask count and measured first; R002 (the over-count) is recorded; R003 (a shared machine) means speeds are lower bounds.

## 1. Implementation Strategy

- **The proofs first:** the gradient test, the worked game and the reference learner for two layers were written with the backward pass, and the one-layer code path was left as it was.
- **Measure, then decide:** the encoding's cost and its agreement with the engine were measured before the design settled; the escape definition changed once because of what the comparison showed (Q003).
- **The trainings last:** one process at a time under `nice -n 10`, with the code final.

## 2. Requirements Traceability

| Spec item | Steps | Tests |
|---|---|---|
| S001, S002, Q001 to Q003 | P002, P003 | U001, U002 |
| S003, Q004 | P004, P005 | U003, U005 |
| S004, Q005 | P004 | U004 |
| S005, Q007, Q008 | P006, P007 | U006, U007 |
| S006, Q006, Q009 | P008 | U008 |
| S007, Q010 | P009 | M001 |
| S008 | P010, P011, P012 | K001, K002 |

## 3. Implementation Steps (P###)

- [x] **P001-SPEC-PLAN**: the spec and this plan.
- [x] **P002-EXPERT-ENCODING**: tests U001, then `td/encoding.py` (`position_counts`, `raw_inputs`), `td/expert.py` and `td/encodings.py` (Q001, Q002).
- [x] **P003-ENGINE-AGREEMENT**: test U002 and the measure of the speed; the escape definition (Q003) and the landing rule settled here.
- [x] **P004-NETWORK-AND-FILES**: tests U003 and U004, then `TDNetwork`, `random_network`, `Model`, manifest format 3, the evaluator and the bots (Q004, Q005).
- [x] **P005-LEARNER**: tests U005, then `Weights`, `Traces`, `accumulate_deep`, `update` (Q004).
- [x] **P006-SETTINGS-RUNS-CLI**: tests U006, then `TrainingSettings`, `play_game`, the evaluations, `TrainingRun`, `backgammon-train`'s flags (Q007).
- [x] **P007-GATE-AND-PROMOTION**: tests U007, then the gate's encodings, `promote(name=)`, `--name`, `ModelNameError` (Q008).
- [x] **P008-NAMES-AND-BOTS**: tests U008, then `model_names.py` and the registry's entries (Q006, Q009).
- [x] **P009-SMOKE-TRAININGS**: the five 2,000-game runs, the 200-game checks, the speeds (Q010).
- [x] **P010-DOCS**: ADR-019, the variants page, the AI chapter's pages and index, the READMEs.
- [x] **P011-TICKETS**: BG-87 and BG-88 in the epic and the overview.
- [x] **P012-VALIDATE**: K002, after rebasing onto `origin/main`.

## 4. File Change Summary (W###)

- **W001** `backend/ai/src/backgammon_ai/` (`model_names.py`, `td/expert.py`, `td/encodings.py` new; `td/network.py`, `td/model.py`, `td/encoding.py`, `td/evaluator.py`, `td/bots.py`, `td/champion.py`, `td/__init__.py`, `arena/registry.py` changed).
- **W002** `backend/ai/tests/` (`test_td_expert.py`, `test_td_expert_engine.py`, `test_model_names.py` new; `ai_test_td.py`, `test_td_network.py`, `test_td_model.py`, `test_td_package.py`, `test_arena_registry.py`, `test_llm_arena.py` changed).
- **W003** `backend/training/src/backgammon_training/` (`weights.py`, `learner.py`, `settings.py`, `selfplay.py`, `evaluation.py`, `campaign.py`, `cli.py`, `gating.py`, `promotion.py`, `gating_cli.py`, `errors.py`, `__init__.py`).
- **W004** `backend/training/tests/` (`test_named_models.py` new; `training_test_support.py`, `gating_test_support.py`, `test_gradient.py`, `test_learner.py`, `test_weights.py`, `test_settings.py`, `test_selfplay.py`, `test_evaluation.py`, `test_campaign.py`, `test_cli.py`, `test_package.py` changed).
- **W005** `.knowledge/` (`artifacts/architecture/ADR-019-td-model-variants.md`, `architecture.md`; `03-ai/19-td-variants.md`, `index.md`, `04-arena.md`, `09-td-network.md`, `11-td-training.md`, `12-td-champion.md`; the epic file and the tickets overview; this spec and plan) and the two READMEs.

## 5. Testing Checkpoints (K###)

- [x] **K001-UNIT**: `uv run pytest backend/ai backend/training` green; the engine at 100% branch coverage and the AI and training packages at their gates; mypy, ruff and import-linter clean.
- [x] **K002-GATES**: `make check`, `make docs`, `uv run pre-commit run --files <changed files>`. Not run: `make test-properties` (CI's).

## 6. Commit Points (X###)

- [ ] **X001-TD-VARIANTS**: the spec and the plan, ADR-019, the code and its tests, the docs and the tickets (one BG-87 commit, after review).

## 7. Validation Results

The speeds, the agreement with the engine and the smoke trainings are in `.knowledge/03-ai/19-td-variants.md`; the commands are in the spec's Q010.
