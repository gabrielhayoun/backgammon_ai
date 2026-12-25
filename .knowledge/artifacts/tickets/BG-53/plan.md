# Implementation Plan: TD network: Tesauro encoding, forward pass, model files and `TDEvaluator`

**File:** `.knowledge/artifacts/tickets/BG-53/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-53/spec.md`
**Task ID:** BG-53
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted (one BG-53 commit after review)

---

## Progress Summary

**Status:** Done. All 11 steps and the 2 checkpoints passed. The commit point (X001) stays unchecked, for a single BG-53 commit after review.
**Last Updated:** 2026-12-25
**Completed Steps:** 11 / 11

---

## 0. Preconditions and Risks

- Branch `ft/BG-53-td-network-evaluator` from `main` at `65a45ac` ("feat(server): merge the Bot API, a bot WebSocket and a REST long-poll (BG-50) (#61)"), in its own worktree; `uv sync` has run.
- numpy 2.5.5 is the newest release and was uploaded on 2026-11-15, more than 14 days before the ticket (checked with `uv pip compile --exclude-newer`, and in the lock's upload times).
- No commit, push, merge or rebase. Prototypes and their outputs live in the session's scratch folder.
- Risks: R001 (sign errors) is checked by the flip properties and the search's reference check; R002 (format drift) by the loader's refusals; R003 (batch dependence) by a property; R004 (import cost) by a fresh-interpreter test and import-linter.

## 1. Implementation Strategy

- **Measure, then write (PY601):** prototype the encoder, the forward pass, the batch invariance and the archive writer in the scratch folder; keep the fastest encoder that stays plain.
- **Test first (Y415):** each step writes its tests, sees them fail, then writes the code until the tests, mypy and ruff pass.
- **The search's reference stays the oracle:** the network is checked through `Expectiminimax`, as the heuristic is.

## 2. Requirements Traceability

| Spec item | Steps | Tests |
|---|---|---|
| S001, Q001 to Q007 | P001, P010 | K002 |
| S002, F001, Q002 | P003 | U001, U002 |
| S003, F002, Q003 | P004 | U003, U004 |
| S004, F003, Q004 | P005 | U005 |
| S005, F004, F006, Q005 | P006 | U006 |
| S006, F005, Q006 | P007 | U007, I001 |
| S007, Q007 | P002, P008 | I002 |
| S008 | P006 | every test through `ai_test_td` |
| S009, F007, F008, Q008 | P009, P010, P011 | I003, K001, K002 |

## 3. Implementation Steps (P###)

- [x] **P001-SPEC-PLAN-ADR**: this plan, the spec and ADR-013 (with the ADR index in `architecture.md`).
- [x] **P002-NUMPY**: `uv add --package backgammon-ai 'numpy==2.5.5'`; the package test of the runtime dependencies; the import contracts (Q001, Q007).
- [x] **P003-ENCODING**: tests U001 and U002, then `td/encoding.py` and `td/errors.py` (Q002); the prototype's bytes-and-comparisons encoder (107 µs a batch of 300, against 346 µs converting the tuples).
- [x] **P004-NETWORK**: tests U003 and U004 with the pure-Python reference in `ai_test_td.py`, then `td/network.py` (Q003).
- [x] **P005-OUTPUTS**: tests U005, then `td/outputs.py` (Q004).
- [x] **P006-MODEL-FILES**: tests U006 and the seeded-model helper, then `td/model.py` (Q005).
- [x] **P007-EVALUATOR**: tests U007 and I001, then `td/evaluator.py` and `td/__init__.py` (Q006).
- [x] **P008-IMPORTS**: test I002; the package's exports test (Q001).
- [x] **P009-BENCHMARK**: test I003, then the evaluator table of `search_benchmark.py`; the 60-game run recorded in the spec (Q008): the network at 1.1 million positions a second in batches of 300.
- [x] **P010-DOCS**: the network page in the AI chapter and its index; the bot ladder, the search page, `architecture.md`, the AI README and the evaluators' docstring.
- [x] **P011-VALIDATE**: K002.

## 4. File Change Summary (W###)

- **W001** `backend/ai/src/backgammon_ai/td/` (new): `__init__.py`, `encoding.py`, `network.py`, `outputs.py`, `model.py`, `evaluator.py`, `errors.py`.
- **W002** `backend/ai/tests/ai_test_td.py`, `test_td_encoding.py`, `test_td_network.py`, `test_td_outputs.py`, `test_td_model.py`, `test_td_evaluator.py`, `test_td_package.py` (new); `test_package.py` (the dependencies); `test_fast_search.py` (the benchmark's smoke run).
- **W003** `backend/ai/pyproject.toml`, `uv.lock`, root `pyproject.toml` (import contracts).
- **W004** `backend/ai/benchmarks/search_benchmark.py` (the evaluator table); `backend/ai/src/backgammon_ai/evaluators/__init__.py` (docstring).
- **W005** `.knowledge/artifacts/architecture/ADR-013-numpy-td-training.md` (new), `architecture.md`.
- **W006** `.knowledge/03-ai/09-td-network.md` (new), `index.md`, `03-bot-ladder.md`, `08-search.md`; `backend/ai/README.md`; this plan and the spec.

## 5. Testing Checkpoints (K###)

- [x] **K001-UNIT**: `uv run pytest backend/ai` green, the AI package at 100% coverage; `uv run lint-imports`, mypy and ruff clean.
- [x] **K002-GATES**: `make check`, `make docs`, `uv run pre-commit run --files <changed files>` (CI runs `make test-properties`).

## 6. Commit Points (X###)

- [ ] **X001-TD-NETWORK**: the spec and the plan, ADR-013, numpy, the `td` package and its tests, the benchmark, the docs (one BG-53 commit, after review).

## 7. Validation Results

- `make check`: green; 5,736 backend tests and 2,453 frontend tests pass; backend coverage 100%, the AI package at 100% line and branch coverage (2,744 statements, 556 branches), `backgammon_ai.td` included (441 statements, 82 branches).
- The 219 new TD tests take about 50 s at CI's profile of 2,000 examples a property (`HYPOTHESIS_PROFILE=ci`, those files only).
- `uv run lint-imports`: 22 contracts kept, the new numpy contract among them (a probe import of numpy in the search broke it, as it should); `deptry` and `uv lock --check` agree.
- `make docs` and `uv run pre-commit run --files <changed files>`: green.
