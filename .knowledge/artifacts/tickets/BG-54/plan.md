# Implementation Plan: `backgammon_training`: TD(λ) self-play with a gradient test

**File:** `.knowledge/artifacts/tickets/BG-54/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-54/spec.md`
**Task ID:** BG-54
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted (one BG-54 commit after review)

---

## Progress Summary

**Status:** Done. All 13 steps and the 2 checkpoints passed. The commit point (X001) stays unchecked, for a single BG-54 commit after review.
**Last Updated:** 2026-12-25
**Completed Steps:** 13 / 13

---

## 0. Preconditions and Risks

- Branch `ft/BG-54-td-training` from `main` at `7dfa79c` ("feat(ai): merge the TD network, its encoding, model files and evaluator (BG-53) (#64)"), in its own worktree; `uv sync` has run.
- numpy 2.5.5 is already in the lock (the AI package's); no new third-party package.
- No commit, push, merge or rebase. Prototypes and their outputs live in the session's scratch folder. No long training campaign: that is BG-55.
- Risks: R001 (sign errors) is checked by the gradient test, the hand-worked game and the reference learner; R002 (no convergence) by the 2,000-game run; R003 (speed) by the measure of Q009; R004 (endless games) by the given-up count.

## 1. Implementation Strategy

- **Correct before fast (PY600, PY601):** the flip, the targets, the backward pass and the update first, proved three ways (finite differences, a hand-worked game, an independent learner); then self-play, then the run; the speed measured at the end.
- **Test first (Y415):** each step writes its tests, sees them fail, then writes the code until the tests, mypy and ruff pass.
- **The arena is the oracle of the rules:** self-play is checked against the arena's games on the same dice.
- **Measure, then decide:** processes were built because the ticket asks for them, and measured: the learner's serial replay limits them (Q009), so one process stays the default.

## 2. Requirements Traceability

| Spec item | Steps | Tests |
|---|---|---|
| S001, Q001, Q011 | P002, P012 | U008 |
| S002, Q008 | P004 | U001 |
| S003, F001, Q002 | P003 | U002 |
| S004, F003, Q003 | P005 | U003 |
| S005, F004, Q004 | P006 | U004 |
| S006, F007, Q005 | P009 | U006 |
| S007, F005, F006, F008, Q006, Q007 | P007, P008, P009, P010 | U005, U006, U007 |
| S008, Q009, Q010 | P009, P011 | U006, M001 |
| S009 | P002 | U008 |
| S010 | P012, P013 | K001, K002 |

## 3. Implementation Steps (P###)

- [x] **P001-SPEC-PLAN**: this plan and the spec.
- [x] **P002-PACKAGE**: `backend/training` (`pyproject.toml`, `src/backgammon_training`, `tests`), `uv lock`, the root `pyproject.toml` (ruff `src`, coverage, pytest path, import contracts), `Makefile`, `docs/conf.py`, `.gitignore`, `.dockerignore`; the lock's closure for the server checked (Q001, Q011).
- [x] **P003-TARGETS**: tests U002, then `targets.py` and `errors.py` (Q002).
- [x] **P004-WEIGHTS-AND-GRADIENT**: tests U005 (weights) and U001 with the numeric Jacobian in `training_test_support.py`, then `weights.py` and the backward pass of `learner.py` (Q001, Q008). Measured: the largest disagreement 1.0e-10.
- [x] **P005-LEARNER**: tests U003 (the worked game, the reference learner in the helpers), then `TDLearner.learn_game` and `update` (Q003). The hand calculation had one slip (an entry of `A delta`); the code matched the corrected one and the reference.
- [x] **P006-SELF-PLAY**: tests U004, then `selfplay.py` (Q004); the arena differential first, over 30 prototype games: the same points in every game.
- [x] **P007-SETTINGS**: tests U005, then `settings.py` (Q003). The schedule is written `a (1 - p) + b p` so both ends are exact.
- [x] **P008-EVALUATION**: tests U007 (evaluation), then `evaluation.py` (Q007); 25.7 ms a game.
- [x] **P009-RUN**: tests U006, then `campaign.py`: rounds, workers, checkpoints, resume, the curve, the speed (Q005, Q006, Q009). The prototype of 3,000 games showed an endless game, which became the given-up rule (Q004, E004).
- [x] **P010-COMMAND**: tests U007, then `cli.py` and the package's `__init__.py` (Q006).
- [x] **P011-MEASURE**: the profile of 60 games, the throughput of one process and of workers, the diagnostic runs (Q009, Q010), the 2,000-game run with its log and curve.
- [x] **P012-DOCS**: the training page in the AI chapter and its index; `architecture.md`; `AGENTS.md`; the package README; the AI README, the arena page, the network page and the bot ladder.
- [x] **P013-VALIDATE**: K002.

## 4. File Change Summary (W###)

- **W001** `backend/training/` (new): `pyproject.toml`, `README.md`, `src/backgammon_training/` (`__init__.py`, `py.typed`, `errors.py`, `targets.py`, `weights.py`, `learner.py`, `selfplay.py`, `settings.py`, `evaluation.py`, `campaign.py`, `cli.py`).
- **W002** `backend/training/tests/` (new): `training_test_support.py`, `test_gradient.py`, `test_targets.py`, `test_learner.py`, `test_selfplay.py`, `test_settings.py`, `test_weights.py`, `test_evaluation.py`, `test_campaign.py`, `test_cli.py`, `test_package.py`.
- **W003** Root `pyproject.toml` (ruff, coverage, pytest path, import contracts), `Makefile`, `docs/conf.py`, `.gitignore`, `.dockerignore`, `uv.lock`.
- **W004** `.knowledge/03-ai/11-td-training.md` (new), `index.md`, `03-bot-ladder.md`, `04-arena.md`, `09-td-network.md`; `.knowledge/artifacts/architecture/architecture.md`; `AGENTS.md`; `backend/ai/README.md`; this plan and the spec.

## 5. Testing Checkpoints (K###)

- [x] **K001-UNIT**: `uv run pytest backend/training` green, the package at 100% line and branch coverage (620 statements, 76 branches); `uv run lint-imports`, mypy, ruff and deptry clean.
- [x] **K002-GATES**: `make check`, `make docs`, `uv run pre-commit run --files <changed files>`. Not run: `make test-properties` (CI's).

## 6. Commit Points (X###)

- [ ] **X001-TRAINING**: the spec and the plan, the package and its tests, the shared files, the docs (one BG-54 commit, after review).

## 7. Validation Results

- `make check`: green; 6,177 backend tests and 2,453 frontend tests pass; backend coverage 100%; `backgammon_training` at 100% line and branch coverage (620 statements, 76 branches).
- The package's 240 tests (doctests included) take about 8 seconds at the default Hypothesis profile.
- `uv run lint-imports`: 24 contracts kept, the three new or changed ones among them (numpy's importers, the arena's, nothing imports the training package, and the training package stays off the server's stack); `deptry` and `uv lock --check` agree.
- `make docs`: green. A first build found three names that other packages also define (`EndlessGameError`, `InvalidSettingsError`, `Clock`) and that made the arena's cross-references ambiguous: the training package's are now `UnfinishedGameError`, `TrainingSettingsError` and `TimeSource`.
- `uv run pre-commit run --files <changed files>`: green (ruff, mypy, import-linter, file hygiene).
- The manual run (M001): 2,000 games, `-2.335` to `-1.730` points a game against PubEval, 93 games a second, in the training page.
