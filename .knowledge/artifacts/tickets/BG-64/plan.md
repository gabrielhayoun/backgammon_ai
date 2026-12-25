# Implementation Plan: Position analysis: the network's probabilities for replays and commentary

**File:** `.knowledge/artifacts/tickets/BG-64/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-64/spec.md`
**Task ID:** BG-64
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted (one BG-64 commit after review)

---

## Progress Summary

**Status:** Done. All 9 steps and the 2 checkpoints passed. The commit point (X001) stays unchecked, for a single BG-64 commit after review.
**Last Updated:** 2026-12-25
**Completed Steps:** 9 / 9

---

## 0. Preconditions and Risks

- Branch `ft/BG-64-position-analysis` from `origin/main` (at the merge of BG-56), in its own worktree.
- No new package or dependency; no commit, push or pull request; `.github/` and `backgammon_ai` (the search policy, the cube code) are untouched.
- Risks: R001 (rounding of the flip) is met by tolerances in the tests; R002 (thread safety) by the evaluator's being stateless; R003 (a frame after a double is valued cubeless) is the viewer's to say (BG-70).

## 1. Implementation Strategy

- **Test first (Y415):** each layer's tests were written before its code, from the inside out: the protocol's models and mapper, then the application's values and functions against a fake port, then the adapter on the real champion, then the view, the route and the composition root.
- **Measure, then decide:** the network's cost was measured before the design was settled (Q005); it removed the cache the ticket asked for (Q006).
- **Contracts last:** `make gen-types` after the protocol and the route's description were final; the fixtures with their generator.

## 2. Requirements Traceability

| Spec item | Steps | Tests |
|---|---|---|
| S008, F005, Q002, Q011 | P002, P007 | U008 |
| S001, S006, F001, F002, F003, Q003, Q004, Q007, Q008, Q009 | P003, P004 | U001, U002, U003 |
| S002, S004, S007, F004, Q005, Q006 | P005 | U004, U005, M001 |
| S003, S005, F006, F007, Q010 | P006 | U006, U007 |
| S009, Q010 | P008 | K003 |
| S010, Q012 | P009 | K001, K002 |

## 3. Implementation Steps (P###)

- [x] **P001-SPEC-PLAN**: the spec and this plan.
- [x] **P002-PROTOCOL**: tests U008 (`test_analysis.py`, `test_history.py`, `test_package.py`), then `backgammon_protocol.analysis` (`SideChances`, `PositionAnalysis`), `ReplayFrame.analysis` (required, nullable) and `replay_frame(..., analysis=None)`; the fixtures' generator and the fixture `match-replay-analysed` (Q002, Q011).
- [x] **P003-VALUES-AND-PORT**: tests U001, then `application/chances.py` (`AnalysisPosition`, `SideChances`, `PositionAnalysis`) and the `PositionAnalyser` protocol in `ports.py`; the fake `RecordingAnalyser` in `server_fakes.py`.
- [x] **P004-USE-CASES**: tests U002 and U003, then `application/analysis.py` (`position_to_analyse`, `analyse_state`, `analyse_frames`) and `GetMatchReplay(analyser=...)` with `MatchReplay.analysis`; the harness takes an analyser (Q003, Q007, Q008, Q009).
- [x] **P005-ADAPTER**: tests U004 and U005 on the real champion, then `infrastructure/analysis.py` (`TDPositionAnalyser`, `champion_analyser`) (Q004, Q005, Q006).
- [x] **P006-DELIVERY-AND-WIRING**: tests U006 and U007, then `analysis_view` and `replay_view`, the route's description, `build_application(analyser=...)` and `Application.analyser` (Q010).
- [x] **P007-CONTRACT**: `make gen-types` (OpenAPI and the generated client), the fixtures regenerated, the frontend's type-check and tests unchanged.
- [x] **P008-MEASURE-AND-IMAGE**: the 400-frame replay's timing (Q005), the wheel's contents, the Dockerfile and `.dockerignore` read (Q010).
- [x] **P009-DOCS-AND-VALIDATE**: the REST page, the message reference, the overview's schema count, the network page, `architecture.md`, `contracts/README.md`; K002.

## 4. File Change Summary (W###)

- **W001** `backend/protocol/` (`analysis.py` new; `history.py`, `mappers.py`, `__init__.py`; tests `test_analysis.py` new, `test_history.py`, `test_package.py`, `protocol_fixtures.py`).
- **W002** `backend/server/src/backgammon_server/` (`application/chances.py`, `application/analysis.py`, `infrastructure/analysis.py` new; `application/ports.py`, `application/get_match_replay.py`, `application/__init__.py`, `api/views.py`, `api/history.py`, `api/__init__.py`, `main.py`).
- **W003** `backend/server/tests/` (`test_position_analysis.py`, `test_td_position_analyser.py` new; `test_get_match_replay.py`, `test_api_history.py`, `test_api_views.py`, `test_composition_root.py`, `test_package.py`, `server_harness.py`, `server_fakes.py`).
- **W004** `contracts/` (`openapi.json`, `fixtures/protocol-messages.json`, `README.md`) and `frontend/src/shared/api/generated/` (regenerated, never edited by hand).
- **W005** `.knowledge/` (`02-protocol/01-overview.md`, `03-message-reference.md`, `04-rest-api.md`, `03-ai/09-td-network.md`, `artifacts/architecture/architecture.md`, this plan and the spec).

## 5. Testing Checkpoints (K###)

- [x] **K001-UNIT**: `uv run pytest backend/protocol backend/server` green; the new modules at 100% line and branch coverage; mypy, ruff and import-linter clean.
- [x] **K002-GATES**: `make check` (contract drift included), `make docs`, `uv run pre-commit run --files <changed files>`. Not run: `make test-properties` (CI's).
- [x] **K003-IMAGE**: the champion's files are in the `backgammon-ai` wheel that the image's `uv sync --no-editable` builds, and no line of `.dockerignore` excludes them (Q010).

## 6. Commit Points (X###)

- [ ] **X001-POSITION-ANALYSIS**: the spec and the plan, the protocol models and the contract, the port, the use cases and the adapter with their tests, the docs (one BG-64 commit, after review).

## 7. Validation Results

See the spec's "Results" section for the timing, the coverage and the gates' output.
