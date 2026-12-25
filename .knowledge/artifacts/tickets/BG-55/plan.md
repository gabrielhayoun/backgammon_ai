# Implementation Plan: Gating and the first champion

**File:** `.knowledge/artifacts/tickets/BG-55/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-55/spec.md`
**Task ID:** BG-55
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted (one BG-55 commit after review)

---

## Progress Summary

**Status:** Done. All 12 steps and the 2 checkpoints passed. The commit point (X001) stays unchecked, for a single BG-55 commit after review.
**Last Updated:** 2026-12-25
**Completed Steps:** 12 / 12

---

## 0. Preconditions and Risks

- Branch `ft/BG-55-gating-champion` from `main` at `598b7d3` ("feat(training): merge TD(lambda) self-play training with a gradient test (BG-54) (#68)"), in its own worktree; `uv sync` has run.
- The campaign had already been run by the owner with BG-54's command (`champion-s1`, 300,000 games, seed 1), so this ticket starts no campaign; it gates that run's last checkpoint.
- No new package. No commit, push, merge or rebase. `.github/` is untouched. Scratch files and the run folders live in the session's scratch folder; the run's own folder is never modified (the gate ran on a copy).
- Risks: R001 (no convergence) was settled by the curve before the gate was built; R002 (selection) by taking the last checkpoint and a seed the curve did not use; R003 (float32) by gating the rounded network; R004 (dirty tree) by recording `-dirty` in the commit field.

## 1. Implementation Strategy

- **Test first (Y415):** format 2's tests were written before the loader changed; the report, the gate, the promotion and the commands each had their tests before their code, and the tests that need the committed champion were written before it existed and failed until it was promoted.
- **A report that cannot ride on another file:** the gate plays the candidate as it will ship and names the hash of that file; promotion recomputes the hash from the candidate's folder.
- **Real run last:** the gate and the promotion were run on the owner's machine once the code was final; the same games were then replayed through the arena's interface from the committed folder, to prove the champion reproduces the report.

## 2. Requirements Traceability

| Spec item | Steps | Tests |
|---|---|---|
| S001, S002, Q003, Q004, Q005 | P005, P006 | U004, U006 |
| S003, Q007, Q010 | P007 | U005, U006 |
| S004, Q002, Q008 | P002 | U001 |
| S005, S006, S007, Q009, Q011, Q012 | P003, P009, P010 | U002 |
| S008 | P009 | U002 |
| S009, Q013 | P011, P012 | K001, K002 |
| F003, Q006 | P004 | U003 |

## 3. Implementation Steps (P###)

- [x] **P001-SPEC-PLAN**: the spec and this plan.
- [x] **P002-FORMAT-2**: tests U001, then `GatingSummary`, `Model.gating`, `weights_digest`, `stored_network` and the loader's two versions in `backgammon_ai.td.model`; the existing version tests moved from "1 only" to "1 and 2" (Q002, Q008).
- [x] **P003-CHAMPION-MODULE**: tests U002 (the loader's half), then `backgammon_ai.td.champion`: `CHAMPION_FOLDER`, `REPORT_FILE`, `has_champion`, `load_champion` (Q009).
- [x] **P004-REPORT**: tests U003, then `gating_report.py` and the errors (Q006).
- [x] **P005-GAMES**: `evaluate_against_network` beside `evaluate_against_pubeval`, tested (Q004). A network against itself ends every pair level: measured, and used as the failing gate of the tests.
- [x] **P006-GATE**: tests U004, then `gating.py`: the rule, the commit, `run_gate`, `format_gate` (Q001 to Q006). A 4-hidden-unit network of seed 2 plays itself for ever from the gate's seed 0, which showed that the command must turn the arena's `EndlessGameError` into exit status 2.
- [x] **P007-PROMOTION**: tests U005, then `promotion.py`: `check_promotion`, `promote`, the scratch-folder write (Q007, Q010).
- [x] **P008-COMMANDS**: tests U006, then `gating_cli.py`, the two scripts in `backend/training/pyproject.toml`, and the package's exports and test (Q001).
- [x] **P009-THE-RUN**: the owner's campaign's last checkpoint, copied; `backgammon-gate` over 10,000 games (passed: +0.3866, +0.3609 to +0.4123, 107.4 seconds); `backgammon-promote` into `models/champion/` (65,638 bytes); the same games replayed through the arena's interface from the committed folder (identical numbers, 109.7 seconds) (Q011, Q012).
- [x] **P010-CHAMPION-TESTS**: tests U002 (the committed half), run against the committed champion: it loads, its hash agrees with its manifest and its report, it is under the large-file limit, it beats Random over 200 games; the gate and CLI tests that use it as a strong candidate.
- [x] **P011-DOCS**: the champion page and its index entry, the network page (format 2, the loader, `load_champion`), the training page, the bot ladder, `architecture.md`, `AGENTS.md`, `.knowledge/index.md`, the two package READMEs, and the spec's numbers.
- [x] **P012-VALIDATE**: K002.

## 4. File Change Summary (W###)

- **W001** `backend/ai/src/backgammon_ai/td/` (`model.py` changed; `champion.py` new; `__init__.py`); `backend/ai/src/backgammon_ai/models/champion/` (new: `weights.npz`, `manifest.json`, `gating-report.json`).
- **W002** `backend/ai/tests/` (`ai_test_td.py`, `test_td_model.py`, `test_td_package.py` changed; `test_td_gating_format.py` and `test_td_champion.py` new).
- **W003** `backend/training/src/backgammon_training/` (`gating_report.py`, `gating.py`, `promotion.py`, `gating_cli.py` new; `errors.py`, `evaluation.py`, `__init__.py` changed); `backend/training/pyproject.toml`.
- **W004** `backend/training/tests/` (`gating_test_support.py`, `test_gating_report.py`, `test_gating.py`, `test_promotion.py`, `test_gating_cli.py` new; `test_evaluation.py`, `test_package.py` changed).
- **W005** `.knowledge/03-ai/` (`12-td-champion.md` new; `index.md`, `03-bot-ladder.md`, `09-td-network.md`, `11-td-training.md`), `.knowledge/index.md`, `.knowledge/artifacts/architecture/architecture.md`, `AGENTS.md`, `backend/ai/README.md`, `backend/training/README.md`, this plan and the spec.

## 5. Testing Checkpoints (K###)

- [x] **K001-UNIT**: `uv run pytest backend/ai backend/training` green; `backgammon_training` and `backgammon_ai.td` at 100% line and branch coverage (1,624 statements, 284 branches); mypy, ruff and import-linter clean.
- [x] **K002-GATES**: `make check`, `make docs`, `uv run pre-commit run --files <changed files>`. Not run: `make test-properties` (CI's).

## 6. Commit Points (X###)

- [ ] **X001-GATING-CHAMPION**: the spec and the plan, the format 2 loader, the gate and the promotion with their tests, the champion and its report, the docs (one BG-55 commit, after review).

## 7. Validation Results

See the pull request: the exact commands, the seed, the interval and the timings are in `.knowledge/03-ai/12-td-champion.md`.
