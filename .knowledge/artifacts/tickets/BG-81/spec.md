# Spec: Final end-to-end acceptance

**File:** `.knowledge/artifacts/tickets/BG-81/spec.md`
**Task ID:** BG-81
**Created:** 2026-12-28
**Author:** Hayoun-Gabriel
**Status:** Implemented on `test/BG-81-final-acceptance`, uncommitted; what waits for the owner is in the report (UAT-22, the OpenAI credit, the tag)

---

## Overview

- **Summary.** Close the project with evidence:
  - a fresh clone in a clean directory passes `make setup check docs validate-context` (UAT-01), and the stack starts without Docker (UAT-04);
  - one acceptance report, `acceptance-report.md`, lists every scenario of the PRD's section 10.1 with its status, its evidence and its date;
  - the suites and the measurements are run once more where the code has changed (the browser stack suite, the properties at the nightly profile, the coverage gates, the contract check, the three benchmarks);
  - a dependency and secret review, and `SECURITY.md` read against the final design;
  - the documents are made to match the code, the PRD's checklist and the blueprint get their final statuses, ADR-016 is accepted as the local-only decision;
  - a changelog and release notes are drafted for the owner to tag.
- **Problem.** Every ticket had its own tests, but nothing says in one place that the PRD's scenarios hold on the code as it is, that a stranger can set it up, or that the documents still describe it. Several documents were written before the scope change, the Docker-free decision and the later bots.
- **Goals.** Nothing is marked passed without evidence; a scenario that cannot be run here is marked so, with the reason and what would run it. Out of scope: new features, changes to `.github/`, paid model calls, Docker, tagging or publishing a release.

## Success Criteria

- **S001-FRESH-CLONE**: on a clone of `origin/main` in a clean directory, `make setup check docs validate-context` exits 0 (UAT-01, AC 1).
- **S002-NO-DOCKER-START**: the production build served by the app over a native PostgreSQL answers on a free port and a 5-point match against Random is played to its end with the right score (UAT-04, AC 1; the substitution for `make docker-up` is recorded).
- **S003-REPORT**: every UAT of section 10.1 (UAT-01 to UAT-26, the removed ones marked) has a status, evidence and a date; the owner-dependent ones say what waits for the owner (AC 2).
- **S004-SUITES**: the whole stack suite in Chromium with axe, the properties at the nightly profile one package at a time (a package that would run past about an hour is reported as partial, with how far it got), the coverage gates, `make check-types` and `make bench`, the search benchmark and `make bench-server` are recorded (AC 3).
- **S005-REVIEW**: a Python audit and an npm audit with their findings, the git history searched once for secrets by a pinned one-off tool and by a documented script, `SECURITY.md` read against the final design (AC 4).
- **S006-DOCS-MATCH**: every command of the README and the getting-started chapter runs as written (natively); every index lists every page; the architecture page lists ADR-011, 013, 015, 016, 017, 018 and 019 with their real status; `AGENTS.md`'s status and tree are current (AC 5).
- **S007-STATUSES**: the PRD's 10.2 checklist is ticked from the report, the PRD and the blueprint carry their final status, the open questions are closed or carried to a "later" list with a reason, the blueprint's risks say how each ended (AC 6).
- **S008-RELEASE**: `CHANGELOG.md` at the root and `release-notes.md` here are drafted; nothing is tagged, published or pushed (AC 7).
- **S009-QUALITY**: `nice -n 10 make check`, `make docs` and `uv run pre-commit run --files ...` pass.

## Requirements Analysis

**Functional Requirements**

- **F001-FRESH-CLONE**: clone `origin/main` into the session's scratch folder, over the owner's GitHub account, and run the four targets there with a PostgreSQL server for the database tests (Q001).
- **F002-REPORT**: one table row for each of the 26 scenarios, in the PRD's order, with the evidence named so that a reader can run it (Q002).
- **F003-RUNS**: the suites of S004, run natively and recorded with their command, date, duration and machine load (Q003).
- **F004-REVIEW**: S005, with the commands and the findings in the report (Q004).
- **F005-DOCUMENTS**: S006 and S007, each a small edit to an existing page (Q005 to Q007).
- **F006-RELEASE**: S008 (Q008).

**Non-Functional Requirements**

- **N001-NO-DOCKER**: no `docker` command is run; every criterion that names Docker is run by its native equivalent and the substitution is written down (Q001, Q003).
- **N002-MUTED**: browsers are Chromium only, which Playwright launches muted; WebKit and Firefox play the game's sounds aloud and are recorded as not run, at the owner's request.
- **N003-NO-PAID-CALL**: no LLM call. UAT-25 rests on recorded evidence (BG-65, BG-83, BG-86), and is the owner's to repeat in the browser.
- **N004-CPU**: `nice -n 10` for the checks and `nice -n 19` for the long property runs; one property package at a time; ports 8181 and 3181 for the runs of this ticket, and the browser stack suite's own free ports.
- **N005-NO-COMMIT**: nothing is committed, pushed or tagged; `.github/` is untouched.

**Dependencies**

- **D001-EARLIER-EVIDENCE**: BG-30 (stack suite, the first 5-point match), BG-46 (persistence, replay, the restart), BG-62 (MCP, UAT-22 pending), BG-72 (M5, UAT-24), BG-75 (performance), BG-77 (Lighthouse), BG-85 (no Docker).

**Edge Cases**

- **E001-TLS-INTERCEPTION**: this machine's network re-signs TLS with a certificate that Python 3.13's strict verification refuses, so `pip-audit` runs under Python 3.12 (no code change; the project itself runs on 3.13).
- **E002-STALE-EVIDENCE**: earlier evidence is reused only where nothing it covered has changed; the report says which run is which and re-runs the rest.

**Out of Scope**

- A deployment, a public repository, WebKit and Firefox runs, Lighthouse (BG-77's run of 2026-12-26 stands, the pages being unchanged in kind), new tests of the engine or the server.

## Technical Approach

- **The clone is the first run and the longest** (about an hour of `make check`), so it starts first, in the background, and everything that is light is done meanwhile. The heavy runs then go one at a time.
- **UAT-04 with no Compose.** `make db-local-up`, `make db-migrate`, then the app on port 8181 with `BG_STATIC_DIR` on the production build, as the Running it page describes; the match is played by a spec (`frontend/e2e/stack/full-match.spec.ts`, opt-in with `E2E_FULL_MATCH=1`) that the report found missing: before it, the whole 5-point match was a script outside the repository (BG-30, BG-46).
- **The stack suite natively.** `E2E_DATABASE_URL=… make e2e-native` builds the frontend, starts the app on a scratch PostgreSQL database with the fake Anthropic API and the operator's bridge, and runs Chromium and the `operator` project.

### Related ADRs

- `ADR-016` (deployment, accepted here as the local-only decision), `ADR-015` (docs stack), `ADR-017`, `ADR-018`, `ADR-019`.

### Code Quality Considerations

- Y406, Y416, Z301, Z309 (the ticket's own list); the new spec follows the stack suite's rule (it reads the legal moves the page offers and never assumes a roll).

## Detailed Component Design

- **C001-REPORT**: `acceptance-report.md`: a header (commit, machine, date, the substitutions), the UAT table, the runs, the review, the findings and what waits for the owner.
- **C002-FULL-MATCH-SPEC**: one Playwright spec, skipped unless `E2E_FULL_MATCH=1`: it plays turns until the room says the match is over, then checks the winner's score is at least 5, the loser's less than 5 and the score line equal to the result.
- **C003-DOCUMENT-EDITS**: ADR-016's status and a decision section; the architecture page's hosting paragraph and ADR list; the deployment page's decision section; `SECURITY.md`, `README.md`, `AGENTS.md`; the PRD's checklist, open questions and statuses; the blueprint's status and risks; the epic file's ticket boxes; `CHANGELOG.md`, `release-notes.md`.

## Testing Strategy

- **K001-FRESH**: the clone's four targets.
- **K002-STACK**: `make e2e-native` in Chromium on PostgreSQL, and the opt-in full match.
- **K003-PROPERTIES**: `HYPOTHESIS_PROFILE=nightly` for each backend package.
- **K004-GATES**: `nice -n 10 make check` here (it includes the coverage gates, the contract check and the size budget), `make docs`, `pre-commit`.

## Risk Assessment

- **R001-LENGTH**: the engine's nightly properties took 95 to 135 minutes on a CI runner. A command is stopped after two hours, so the run is reported as it ended: complete, or partial with the tests that finished.
- **R002-SHARED-MACHINE**: the clone's `make check` and the properties run together, so timings (and the benchmarks, which are run after them) carry the machine's load, which the report writes down.
- **R003-OWNER-DEPENDENT**: UAT-22 (IT and Security approval), UAT-25 (a live key) and the ChatGPT live play (OpenAI credit) cannot be closed here; they are marked and never passed.

## Open Questions

Every question is decided.

### Q001-FRESH-CLONE

**Decision:** `git clone` over https with the owner's GitHub credentials (`gh auth git-credential`), since the repository is private and the default SSH key is another account's; `BG_TEST_DATABASE_URL` names the native PostgreSQL at `127.0.0.1:55499` so that the PostgreSQL tests run and are not skipped.
**Rationale:** a skipped test is not evidence; the owner's standing decision replaces the testcontainer.

### Q002-THE-STATUS-WORDS

**Decision:** **Passed** (with the evidence run or read on the date given), **Passed earlier** (evidence from an earlier ticket that nothing since has changed, with the run that would repeat it), **Partly run** (what ran and what did not), **Owner's step** (waits on the owner, with the reason), **Removed** (the PRD says so).
**Rationale:** the ticket says nothing is marked passed without evidence and that a scenario which cannot be run is reported as such.

### Q003-NATIVE-EQUIVALENTS

**Decision:** `make docker-up` by `make db-local-up`, `make db-migrate` and the app on 8181 serving the production build; `make e2e-docker` and `make e2e-stack` by `make e2e-native` (Chromium, muted) and, for the playground suite, `npm run e2e -- --project=chromium` (its screenshots compare only in the Linux image, so the baselines are reported as not re-compared); the PostgreSQL tests by `BG_TEST_DATABASE_URL`.
**Rationale:** the owner's standing decisions (BG-85).

### Q004-AUDIT-TOOLS

**Decision:** `uvx --python 3.12 --exclude-newer 2026-12-14 pip-audit==2.10.1` over `uv export --frozen --all-packages --all-groups --all-extras --no-emit-workspace` (a release at least 14 days old, nothing installed globally); `npm audit` in `frontend/` (all dependencies, then without development ones); secrets by `detect-secrets==1.5.0` over the tracked tree and by a script over `git log -p --all` for secret-shaped strings (it prints only the first characters of a hit), plus a search of every file name ever committed.
**Rationale:** the ticket asks for a pinned one-off command and a documented script; `git log -p --all` is the whole history.

### Q005-ADR-016

**Decision:** ADR-016 is Proposed, not accepted, so it may be edited: its status becomes "Accepted: local-only", a section at the top of the decision records the owner's decision of 2026-12-28 (no deployment accounts, the repository stays private), and the free-host check stays as the evidence. The deployment page and the architecture page say the same.
**Rationale:** the ADR rules forbid rewriting an accepted ADR; this one becomes accepted by this edit, and its research is kept as written.

### Q006-OPEN-QUESTIONS

**Decision:** every open question of the PRD's table is closed with how it ended, or moved to a "Later" list with a reason (localisation, the commentary of other bots, and the like), as the ticket allows.
**Rationale:** a closed project with open questions invites the question of whether it is closed.

### Q007-FINAL-STATUS

**Decision:** the PRD's status becomes "Delivered (2026-12-28), with three owner-dependent items"; the blueprint's `status` becomes `delivered` with the same note; M6's ticket boxes in the epic file are ticked where the ticket is done.
**Rationale:** the project is complete except for what only the owner can do, and the documents say so.

### Q008-RELEASE

**Decision:** version `0.1.0`, the first release; `CHANGELOG.md` in Keep a Changelog form with one entry, and release notes in prose for a reader who has not followed the project. The version is not written into any package file, and nothing is tagged.
**Rationale:** the ticket drafts the entry and the notes and leaves the tag to the owner; a version number in the packages is the owner's call.

## Results

The results, the departures from this spec and the findings are in `acceptance-report.md`.
