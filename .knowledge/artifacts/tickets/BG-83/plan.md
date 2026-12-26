# Implementation Plan: Recorded tournament of the LLM models and the TD network, and the comparison report

**File:** `.knowledge/artifacts/tickets/BG-83/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-83/spec.md`
**Task ID:** BG-83
**Created:** 2026-12-25
**Status:** Completed

---

## Progress Summary

**Status:** Implemented on `test/BG-83-llm-tournament`; left uncommitted for the owner.
**Last Updated:** 2026-12-25
**Completed Steps:** 12 / 12

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branched from `origin/main` at `f3f9968` (BG-82 merged). The owner's keys are in a git-ignored `.env` that no tool opens; the arena reads it through `--env-file`, given its path in the main checkout (the worktree has no copy). Docker is off.
- The ledger held 0.0128 dollars for the day at the start; the cap passed to every run is 90 (the tournament's whole budget, shared with the day's other runs), and 80 for the main phase, which leaves the rest for the dearest model.

**Open questions:** none; Q001 to Q009 are decided in the spec. **Risks:** R001 to R004 of the spec.

## 1. Implementation Strategy

- **Order.** The means first (a money round-robin, so that games run in parallel, and the ledger's safety), then a calibration run of each Claude model against `random` to measure the cost and the latency per game, then the tournament in stages sized by those numbers and run in the background while the report's code is written test-first, then the report on the real records, the page and the docs.
- **Test-first** (Y415); the AI suite runs at each checkpoint, and no test reaches a network.
- **Boundaries** (ADR-002, ADR-014): the report and the judge import no SDK; the judge imports the TD package only through the command, when it asks for the champion (PY614), and numpy stays inside `backgammon_ai.td`.

## 2. Requirements Traceability

- **F001**: P001. **F002**, **F005**: P003, P004. **F003**: P005, P006. **F004**: P007. **F006**: P002. **F007**: P008 to P011.
- **S001**, **S005**, **S006**: P008 to P011. **S002**: P005 to P007. **S003**: P003, P010. **S004**: P011. **S007**: P012.

## 3. Implementation Steps (P###)

- [x] **P001-MONEY-ROUND-ROBIN**: `MatchSeries` takes money settings; `roundrobin --money` with its report words, timing line and refusal of `--length`; a recorded money round-robin replayed to the final position. **Files**: `arena/matches.py`, `roundrobin.py`, `roundrobin_cli.py`, their tests. **Validation**: the round-robin, matches and recorded-run tests.
- [x] **P002-LEDGER-AND-WRITER**: serialise the ledger's saves (a test that fails without it), and sync-flush the record after each session. **Files**: `arena/spend.py`, `recording.py`, their tests.
- [x] **P003-RECORD-READING**: `CallRecord.from_json` and `walk_session`. **Files**: `arena/recording.py`, `tests/test_arena_recording.py`.
- [x] **P004-JUDGE**: `arena/llm_judge.py`: `Judge`, `Valuation`, `Judgement`, `JudgementCache`, `judge_session` with `--sample`; tests on policy bots and a heuristic evaluator. **Files**: `arena/llm_judge.py`, `tests/test_arena_llm_judge.py`, `tests/ai_test_tournament.py`.
- [x] **P005-REPORT-READING**: `arena/llm_report.py`: `Game`, `load_games`, `record_files`, `bot_results`, `pair_results`, `cost_results`. **Files**: `arena/llm_report.py`, `tests/test_arena_llm_report.py`.
- [x] **P006-REPORT-QUALITY-AND-RATINGS**: `quality_results` with the cluster interval, `judge_games`, `rating_log`, `build_report`, the Markdown and the JSON.
- [x] **P007-REPORT-COMMAND**: `llm_report_cli.py`, the `llm-report` word in the arena's `main`, the reserved name in the registry, the exports. **Files**: `arena/llm_report_cli.py`, `cli.py`, `registry.py`, `__init__.py`, `tests/test_arena_llm_report_cli.py`.
- [x] **P008-GPT-CHECK**: one recorded `gpt-6-luna` game against `random` under 0.5 dollars: every call answered 429 `credit_balance_exhausted`, so the GPT models stay out (Q009).
- [x] **P009-CALIBRATION**: each Claude model against `random`, four games each, to measure cost and latency (stage `s0`).
- [x] **P010-TOURNAMENT**: the stages of the page, one arena process at a time, in the background; the policy-only references; then the report on the records (`llm-report`, the ratings), with the 2-ply sample.
- [x] **P011-PAGE-AND-DOCS**: `17-llm-tournament.md`, the chapter index, the arena page, the LLM players page, the AI README, `AGENTS.md`, the epic and the ticket overview, the spec and this plan.
- [x] **P012-VALIDATION**: `make check`, `make docs`, `uv run pre-commit run --files <changed files>`; the AI package at 100% line and branch coverage.
