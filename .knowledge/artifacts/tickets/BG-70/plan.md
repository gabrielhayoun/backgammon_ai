# Implementation Plan: Win-probability chart in the replay viewer

**File:** `.knowledge/artifacts/tickets/BG-70/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-70/spec.md`
**Task ID:** BG-70
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `ft/BG-70-win-probability-chart` for the owner's
review

---

## Progress Summary

**Status:** Every P### step and K### checkpoint is done; the commit point waits for the
review
**Last Updated:** 2026-12-25
**Completed Steps:** 8 / 8

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-70-win-probability-chart` from `origin/main` at `21f94f3` (BG-64 merged: the
  replay's frames carry `analysis` and the generated client has it).
- No commit, push or pull request; no change under `.github/`; the production stack on
  port 8000 stays as it is; the manual run uses 8110 (API) and 3110 (Vite).

**Open questions:** all decided in the spec (Q001 to Q014); Q003, Q006, Q007 and Q013 are
worth the owner's confirmation.

**Risks:** R001 (P005), R002 (P008), R003 (P002), R004 (P005).

## 1. Implementation Strategy

- Test first (Y415), from the leaves up: the pure domain; the wire mapping; the words; the
  components; the viewer; the documents and the manual run.
- Constraints: ADR-003, ADR-007, ADR-008, `.claude/rules/frontend.md`.

## 2. Requirements Traceability

- F002 to F005: P001, P002; F001: P003; F006 to F014: P004 to P006; F015: P007.
- N001 to N006, E001 to E009: the tests named per step; P008 (gates, manual run).

## 3. Implementation Steps (P###)

### Work Package: Domain and shared

- [x] **P001-SERIES-AND-SCALES**: `domain/replay/win-chart.ts`: `winSeries`, scales, paths,
  `chartFacts`, `pointAt` (U001, U003, U004), red first.
- [x] **P002-REDUCTION**: `reduceSeries` (U002) with its fast-check properties.
- [x] **P003-WIRE**: `PositionAnalysis` in `shared/match`, `toReplayFrame` (U006);
  `withAnalysis` in `src/test/replay-fixtures.ts`; existing frame literals get `analysis`.

### Work Package: Feature

- [x] **P004-WORDS**: `features/replay/chart-view.ts` (U005).
- [x] **P005-COMPONENTS**: `WinChartPlot`, `WinChartTable`, `WinChart`, `use-chart-seek.ts`
  (I001, I002).
- [x] **P006-VIEWER**: the section and the live-region sentence in `ReplayViewer`; page
  tests (I001, I003).

### Work Package: Documents and validation

- [x] **P007-DOCS**: `frontend/README.md`, the BG-64 mentions.
- [x] **P008-GATES-AND-MANUAL-RUN**: `make check`, `make docs`, `pre-commit`; coverage;
  the stack check in `e2e/stack/replay.spec.ts` and `make e2e-stack`; a Chromium run with
  screenshots and axe on the six presets.

## 4. File Change Summary (W###)

- [x] **W001**, **W002**: this spec and plan.
- [x] **W003**: `frontend/src/domain/replay/` (`win-chart.ts`, its tests, `index.ts`).
- [x] **W004**: `frontend/src/shared/match/` (types, mapping, tests), `frontend/src/test/`.
- [x] **W005**: `frontend/src/features/replay/` (chart files, viewer, tests).
- [x] **W006**: `frontend/e2e/stack/replay.spec.ts`, `frontend/README.md`, `.knowledge/` pages.

## 6. Testing Checkpoints (K###)

- [x] **K001-DOMAIN**: after P002: `npm --prefix frontend run test -- src/domain/replay`.
- [x] **K002-FEATURE**: after P006: `make lint-frontend typecheck-frontend test-frontend`.
- [x] **K003-END**: `make check`, `make docs`, `pre-commit` on the changed files,
  `make e2e-stack E2E_STACK_PROJECT=bg70e2e`.

## 7. Commit Points (X###)

- [ ] **X001-BG-70**: W001 to W006; `feat(frontend): add the win-probability chart to the
  replay viewer (BG-70)`. The owner commits.

## 9. Rollback Plan

- The work is uncommitted; restoring the listed files from `origin/main` and removing the new
  ones undoes it. No wire, server or generated-code change.

---

## Implementation Log (Populate During /implement)

- P001 to P006 in order, tests first. Red seen for the domain (module missing), the mapping
  (`analysis` absent from the domain frame), the words and the components; `npm ci` was
  needed first in the fresh worktree, so the very first run failed for that reason and the
  real red came after it.
- Validation: `make check` exit 0 (backend 7,355 tests, frontend 116 files and 2,544 tests,
  context and contract up to date); `make docs` builds; `uv run pre-commit run --files` on
  the changed and new files passes; `make e2e-stack E2E_STACK_PROJECT=bg70e2e` (see the
  report).
- Coverage of the touched areas (statements, branches, functions, lines): `domain/replay`
  100, 98.6, 100, 100; `shared/match` 98.2, 95.1, 100, 98.2; `features/replay` 89.6, 75.1,
  100, 100 (the gates count lines and functions of `features`, the React Compiler's cache
  branches aside).
- Manual run against 8110 and 3110, headless Chromium, with the server's real champion: a
  1-point match against Random (six turns, then a resignation), its replay, a click on the
  chart, the table, and the replay again in each of the six presets with axe including
  contrast and target size: no violation in any. Screenshots in the session's scratch
  folder (`bg70-chart-*.png`). The servers were stopped.

## Key Decisions and Deviations From Plan

- **No new visual baselines** (Q013): the viewer is outside the playground and needs a
  server; BG-72 owns the chart's end-to-end specs. No existing baseline changed.
- **The biggest swing leaves out a game's ending** (Q005, found by looking at the real
  chart): a chance of exactly 0 or 1 is a game's result (BG-64: the network never says it),
  so the step into it is not a swing; without this rule the summary always named the last
  move of a game.
- **The live region gained a sentence** (Q007): the stack specs that compared the last
  event's line with `toHaveText` exactly (`Black wins the match.`) now match its start,
  because the server's analysis puts the chance after it.
- **The chart's keys** (Q006): the section runs its own `useReplayKeys` on the same
  `go`, so the viewer's keys work from the table toggle without the SVG taking a tab stop.
- **The table lists the plotted points**, not every frame, so it stays bounded; it says when
  a replay was reduced.
- Nothing is staged or committed.
