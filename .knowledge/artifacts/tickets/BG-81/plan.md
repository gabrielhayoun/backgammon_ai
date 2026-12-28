# Implementation Plan: Final end-to-end acceptance

**File:** `.knowledge/artifacts/tickets/BG-81/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-81/spec.md`
**Task ID:** BG-81
**Created:** 2026-12-28
**Author:** Hayoun-Gabriel
**Status:** Done, uncommitted (one BG-81 commit after review); the owner's steps are in the report

---

## Progress Summary

**Status:** Done. The commit point (X001) stays unchecked, for the owner. The nightly properties passed in the protocol, server, engine and training packages; the AI package's run is partial (38% in 60 minutes, none failed), as the ticket allows.
**Last Updated:** 2026-12-28
**Completed Steps:** 12 / 12

---

## 0. Preconditions and Risks

- Branch `test/BG-81-final-acceptance` from `origin/main` (`c5e3a75`), in its own worktree. No commit, push, tag or pull request by the agent; `.github/` is untouched. Scripts and logs are in the session's scratch folder, the fresh clone too.
- No Docker (every criterion that names it is run by its native equivalent, spec Q003), Chromium only in browsers, no paid model call, ports 8181 and 3181 for the ticket's own runs.
- Risks: R001 (the engine's properties may pass the two-hour limit of one command), R002 (the machine is shared), R003 (owner-dependent scenarios).

## 1. Implementation Strategy

- **The longest run first, in the background:** the fresh clone's `make check`; the light work (audits, documents, the report's skeleton) meanwhile; then the browser runs; the benchmarks when the machine is quietest; the properties alongside everything, at the lowest priority.
- **Fix what is small, record what is not:** four small defects of the suites' own were found and fixed, with their tests; the rest is in the report's findings.

## 2. Requirements Traceability

| Spec item | Steps | Checks |
|---|---|---|
| S001, F001, Q001 | P002 | the clone's four targets |
| S002, UAT-04 | P003 | `full-match.spec.ts`, the app on 8181 |
| S003, F002, Q002 | P007 | `acceptance-report.md` |
| S004, F003 | P003, P004, P005 | the runs' logs |
| S005, F004, Q004 | P006 | the audits and the scan |
| S006, F005, Q005 | P008 | the commands run as written, the indexes script |
| S007, Q006, Q007 | P009 | the PRD and the blueprint |
| S008, Q008 | P010 | `CHANGELOG.md`, `release-notes.md` |
| S009 | P011, P012 | K001 to K003 |

## 3. Implementation Steps (P###)

- [x] **P001-SPEC-PLAN**: this spec and plan.
- [x] **P002-FRESH-CLONE**: clone `origin/main`, `make setup check docs validate-context` there (exit 0).
- [x] **P003-STACK-SUITE**: `make e2e-native` on PostgreSQL; the failing arena keyboard spec fixed (F1); the operator project run alone (F2); the whole-match spec added and its flag forwarded (F3); the whole match played.
- [x] **P004-BENCHMARKS**: `make bench`, `make bench-search`, `make bench-server`, `make bench-server-check`.
- [x] **P005-PROPERTIES**: the nightly profile, one package at a time, at `nice -n 19` (protocol, server, engine and training complete; the AI package partial, 38% in 60 minutes).
- [x] **P006-REVIEW**: `pip-audit`, `npm audit`, `detect-secrets`, the history script, `SECURITY.md`.
- [x] **P007-REPORT**: the UAT table with the evidence run or read for each, and the live runs of UAT-13, 15, 19, 23 and 24 (native, on port 8181).
- [x] **P008-DOCUMENTS**: README, getting-started pages, `AGENTS.md`, ADR-016, the architecture page, the deployment page, `SECURITY.md`, the playground config (F4).
- [x] **P009-STATUSES**: the PRD (status, prerequisites, open questions, the Later list, the checklist of 10.2, the change log) and the blueprint (status, outcomes of the phase and of each risk).
- [x] **P010-RELEASE**: `CHANGELOG.md` and `release-notes.md`.
- [x] **P011-VALIDATE**: `nice -n 10 make check`, `make docs`.
- [x] **P012-PRE-COMMIT**: `uv run pre-commit run --files <changed files>`.

## 4. File Change Summary (W###)

- **W001** `.knowledge/artifacts/tickets/BG-81/` (spec, plan, acceptance report, release notes), `CHANGELOG.md`.
- **W002** `.knowledge/` (the PRD, the blueprint, ADR-016, the architecture page, the getting-started pages, the deployment page and the operations index), `README.md`, `AGENTS.md`, `SECURITY.md`.
- **W003** `frontend/e2e/stack/full-match.spec.ts` (new), `frontend/e2e/stack/keyboard.spec.ts`, `frontend/scripts/native-stack.ts` and its test, `frontend/scripts/e2e-native.ts`, `frontend/playwright.config.ts`.

## 5. Testing Checkpoints (K###)

- [x] **K001-CHECK**: `nice -n 10 make check` in the worktree.
- [x] **K002-DOCS**: `make docs`.
- [x] **K003-PRE-COMMIT**: `uv run pre-commit run --files <changed files>`.

## 6. Commit Points (X###)

- [ ] **X001-BG-81**: one commit, by the owner; the tag of release 0.1.0 is the owner's too.

## 7. Validation Results

The results, the departures from the spec and the findings are in `acceptance-report.md`. The departures: the properties' order was changed to put the engine first, because the AI package looked like running for more than an hour (it did: it was stopped at 38% after 60 minutes); and the first `make e2e-native` ran WebKit and the iPhone profile through a defect of the runner, which is fixed (F2).
