# Implementation Plan: e2e workflow with nightly properties and benchmark

**File:** `.knowledge/artifacts/tickets/BG-18/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-18/spec.md`
**Task ID:** BG-18
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Completed here (uncommitted; the commit points are squashed into a single
BG-18 commit after review); K005 and K006, the first runs on GitHub, are the owner's

---

## Progress Summary

**Status:** Every P### step and K001 to K004 are done; nothing is committed, pushed or
triggered; K005 and K006 wait for the owner
**Last Updated:** 2026-12-24
**Completed Steps:** 12 / 12

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `conf/BG-18-e2e-nightly-workflow`, created from `main` at `dd4a94a` (BG-17
  merged).
- `uv sync` (PyPI) and `npm ci --prefix frontend` (public npm registry).
- The workflow change is approved with the build plan (`AGENTS.md`, ticket notes); no
  workflow is triggered, nothing is pushed or committed, and no GitHub setting is changed
  by this run. Read-only `gh` calls (release dates of the new actions, timings of recent
  `ci.yml` runs) are allowed.
- BG-17's image `backgammon-ai-e2e:1.65.2` is in the local Docker store (for I005).
- Throwaway checks and their outputs live in the session's scratch directory, never in the
  repository (deleting files is not possible in this environment).

**Open questions (from spec Q###)**
- All decided in the spec. Q003 (the make interface), Q006 (the split and its timeouts),
  Q007 (the benchmark artefact), Q009 (permissions, concurrency, pins) and Q016 (the first
  manual run on the branch) need the owner's confirmation.

**Risks (from spec R###)**
- **R001-EMULATED-BASELINES**: checked by the first pull-request run (K005); fallback
  `task: baselines` (P005).
- **R002-SMALLER-PRIVATE-RUNNER**: watched in K005 (Q015).
- **R003-MINUTES**: the gate and the timeouts (P005); the documents (P010).
- **R004-CACHE-SIZE**, **R005-LOAD-COST**, **R006-DISK**: K005 records the build step and
  the cache.
- **R007-ESTIMATE-ERROR**: K006 records each package's duration.
- **R008-STORAGE**: 7-day retention (P005).

## 1. Implementation Strategy

- **Checks first (Y415).** Workflows cannot run locally, so the tests are static: a
  throwaway rules script (U003) written before the YAML and run red, the dry-run outputs
  of the e2e targets recorded before the Makefile changes (U005), then `check-yaml` and
  actionlint.
- **Then the Makefile**, since the workflow calls it: run-only targets, the tag printer,
  `PYTEST_ARGS`; checked by dry runs and cheap real runs.
- **Then the workflows**: `e2e.yml`, the `ci.yml` filters, Dependabot; actionlint once at
  the end of the YAML work.
- **Then the local runs** of every target the workflows call, and the documents.
- **Last, the full validation** (`make check`, `make docs`, `make validate-context`,
  `pre-commit`) and the checklist for the owner's first runs.
- **Constraints.** ADR-001 (make is the entry point; GNU Make 3.81); nothing under
  `backend/` or `frontend/src/` changes; no package is added.
- **No commits.** Everything stays uncommitted on `conf/BG-18-e2e-nightly-workflow`; the
  commit points below are squashed into a single BG-18 commit after review.

## 1b. Related Documentation (Optional)

- Spec: `.knowledge/artifacts/tickets/BG-18/spec.md`
- Ticket: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-01-ENGINE-BOARD.md`
  (BG-18) and `EPIC-02-PLAYABLE-SLICE.md` (BG-30 extends the workflow)
- Blueprint: Component 11 (Tooling, CI, Containers and Docs), Risk 10; PRD: FR-503, SM-02
- ADRs: `ADR-001-toolchain-and-workspace.md`, `ADR-007-svg-board-html-overlay.md`
- Specs it builds on: `.knowledge/artifacts/tickets/BG-17/spec.md` (Q010, Q011, Q016, Q017,
  Q019, R001), `.knowledge/artifacts/tickets/BG-7/spec.md` (Q011, the profiles),
  `.knowledge/artifacts/tickets/BG-9/spec.md` (Q012, the benchmark)
- Similar code: `.github/workflows/ci.yml` (style, versions, `ci-ok`),
  `.github/workflows/docs.yml` (the `vars.PAGES_ENABLED` gate)

## 2. Requirements Traceability

- **F001-PR-TRIGGER**: P005
- **F002-IMAGE-ONCE-WITH-CACHE**: P005
- **F003-RUN-IN-THE-IMAGE**: P004 (target), P005 (step)
- **F004-FAILURE-UPLOAD**: P005
- **F005-NIGHTLY-TRIGGERS**, **F006-NIGHTLY-GATE**: P005
- **F007-PROPERTIES-MATRIX**: P004 (`PYTEST_ARGS`), P005
- **F008-BENCHMARK-ARTEFACT**: P005, P009 (I004)
- **F009-BASELINES-ON-DEMAND**: P004 (target), P005
- **F010-HYGIENE**: P005
- **F011-MAKE-TARGETS**: P004
- **F012-CI-CONTRACTS-PATHS**: P006
- **F013-DEPENDABOT-COOLDOWN**, **F014-DEPENDABOT-PLAYWRIGHT-GROUP**: P007
- **F015-DOCUMENTATION**: P010
- **N001** to **N008**: P004 to P008 (reviewed at K001, K002), P011
- **E001** to **E013**: by construction in P005 (conditions, `overwrite`, `ignore-error`,
  `fail-fast`), checked by U002 and U003; E013 documented (P010)
- **S001** to **S009**: K001 to K004; **S010**: K005, K006 (the owner's)
- **Deferred**: making the workflow required (Q010); BG-30's game tests; draft skips and
  rehearsal inputs (Q005)

## 2b. Testing Strategy (High-Level)

- **Static tests first**: U003's rules script is written from the spec before the YAML and
  must fail first; U005's "before" outputs are recorded before the Makefile changes.
- **Real runs where cheap**: `make bench`, `make test-properties` (default and with
  `PYTEST_ARGS`), `make e2e-image-tag`; `make e2e-docker-run` against BG-17's local image
  if the machine's load allows (I005).
- **The integration tests are the first GitHub runs** (I006 to I008): the owner starts and
  checks them; K005 and K006 list what to look at.

## 3. Implementation Steps (P###)

### Work Package: Documents first

- [x] **P001-SPEC**: write `spec.md` from the ticket, BG-17's spec, the existing workflows
  and the measured timings
  - **Implements**: all F, N, E, Q
  - **Files affected**: **W001**: `.knowledge/artifacts/tickets/BG-18/spec.md` (create)
  - **Code quality**: Follows Y304 (decisions say why)
  - **Validation**: read through against the ticket's AC and DoD

- [x] **P002-PLAN**: write this plan
  - **Files affected**: **W002**: `.knowledge/artifacts/tickets/BG-18/plan.md` (create)
  - **Dependencies**: P001
  - **Validation**: every F and S maps to a step or a checkpoint (section 2)

### Work Package: Checks first

- [x] **P003-STATIC-CHECKS**: write the throwaway rules script (U003) and record the "before"
  outputs (U005)
  - **What to do**:
    1. In the scratch directory, a Python script that loads the three YAML files and the
       Makefile and asserts U003's rules, one message per broken rule.
    2. Run it: it fails (no `e2e.yml`, no `contracts/**` in `ci.yml`, no cooldown).
    3. Keep `make -n e2e-docker`, `make -n e2e-update`, `make -n test-properties` and
       `make help` from before the change.
  - **Implements**: U003, U005 (setup)
  - **Files affected**: none in the repository
  - **Code quality**: Follows Y415 (checks before the change), Y315 (messages that say what
    broke)
  - **Validation**: the script runs and fails for the expected reasons only

### Work Package: Makefile

- [x] **P004-MAKE-TARGETS**: the run-only targets, the tag printer and `PYTEST_ARGS`
  - **What to do**:
    1. Move the two `docker run` pipelines into `E2E_SUITE` and `E2E_BASELINES`;
       `e2e-docker` and `e2e-update` keep `e2e-image` as prerequisite and run them.
    2. Add `e2e-docker-run`, `e2e-update-run` and `e2e-image-tag` with help lines; add them
       to `.PHONY`.
    3. Append `$(PYTEST_ARGS)` to `test-properties`, with a comment for the nightly use.
  - **Interface/contract notes**: A001 to A004; the image tag stays
    `backgammon-ai-e2e:<@playwright/test version>`.
  - **Implements**: F003, F007 (args), F009 (target), F011; C005
  - **Files affected**: **W003**: `Makefile` (modify)
  - **Code quality**: Follows Y108, Y304; Avoids Z109 (one source for the tag), Z113
  - **Dependencies**: P003
  - **Validation**: U004, U005, I001, I002 (K001)

### Work Package: Workflows

- [x] **P005-E2E-WORKFLOW**: write `.github/workflows/e2e.yml`
  - **What to do**:
    1. Triggers (F001, F005), `permissions`, `concurrency` (F010).
    2. `browser-suite`: gate, timeout, checkout, A003 into outputs, Buildx, the build
       (F002), the suite or the baselines (F003, F009), the uploads (F004, M003).
    3. `properties`: gate, matrix M005, uv, A004 with `HYPOTHESIS_PROFILE=nightly` (F007).
    4. `benchmark`: gate, uv, `tee` with `pipefail`, the summary, the upload (F008).
  - **Implements**: F001 to F010; C001 to C004; L001, L002; M001 to M006
  - **Files affected**: **W004**: `.github/workflows/e2e.yml` (create)
  - **Code quality**: Follows Y102, Y300, Y304, Y406, Y411; Avoids Z305, Z309, Z400
  - **Dependencies**: P004
  - **Validation**: U001, U003 (the `e2e.yml` rules)

- [x] **P006-CI-PATHS**: `contracts/**` in `ci.yml`'s backend and frontend filters
  - **Implements**: F012; C006
  - **Files affected**: **W005**: `.github/workflows/ci.yml` (modify)
  - **Code quality**: Follows Y304
  - **Validation**: U001, U003 (the `ci.yml` rules, `ci-ok` unchanged)

- [x] **P007-DEPENDABOT**: the cooldowns and the Playwright group
  - **Implements**: F013, F014; C007
  - **Files affected**: **W006**: `.github/dependabot.yml` (modify)
  - **Code quality**: Follows Y304
  - **Validation**: U001, U003 (the Dependabot rules)

- [x] **P008-ACTIONLINT**: run actionlint once on the workflows
  - **What to do**: `uvx` with `--exclude-newer` 14 days back, so the release is at least
    14 days old; shellcheck as well if it can be found the same way; nothing is added to
    the project.
  - **Implements**: U002
  - **Dependencies**: P005, P006
  - **Validation**: no finding (K002)

### Work Package: Local runs

- [x] **P009-LOCAL-RUNS**: run the targets the workflows call
  - **What to do**: I003 (`make test-properties`), I004 (the benchmark through `tee` into
    the scratch directory), I005 (`make e2e-docker-run` with BG-17's image, if the load
    allows).
  - **Implements**: I003 to I005
  - **Dependencies**: P004
  - **Validation**: each command exits 0; durations recorded (K003)

### Work Package: Documents

- [x] **P010-DOCUMENTS**: the documents of F015
  - **What to do**:
    1. `README.md`: the E2E badge between CI and Docs; the engineering-practices line.
    2. `CONTRIBUTING.md`: a "Continuous integration" section: the two workflows, reading a
       failure, updating baselines, Playwright bumps, the nightly run and its gate.
    3. `03-daily-workflow.md`: the new targets and `PYTEST_ARGS`; a "Continuous
       integration" section with the same topics in full; the Playwright-bump procedure
       under the baselines; its index line.
    4. `02-repository-tour.md`: `e2e.yml` in the tree comment, the workflows row and M1.
    5. `AGENTS.md`: the 14-day rule; e2e in CI and the nightly run in Testing; manual
       workflow runs and `NIGHTLY_ENABLED` under "Approval required".
    6. `frontend/README.md`: CI's run of the suite and the Playwright-bump procedure.
  - **Implements**: F015; S008
  - **Files affected**: **W007** to **W013**
  - **Code quality**: the knowledge-docs rules (one H1, no skipped levels, links only within
    the folder); Prettier for the frontend README
  - **Dependencies**: P005 to P007
  - **Validation**: `make docs`; `make lint-frontend` (Prettier)

### Work Package: Validation

- [x] **P011-FULL-VALIDATION**: everything the brief asks
  - **Run**: `make check`; `make docs`; `make validate-context`; `uv run pre-commit run
    --files <every created or changed file>`; U003 once more
  - **Implements**: S009
  - **Dependencies**: P003 to P010
  - **Validation**: K004

- [x] **P012-FIRST-RUNS-CHECKLIST**: write K005 and K006 for the owner, with what to record
  - **Implements**: S010 (handed over)
  - **Files affected**: W002
  - **Dependencies**: P011
  - **Validation**: each item names where to look and what to do if it fails

## 4. File Change Summary (W###)

- [x] **W001**: `.knowledge/artifacts/tickets/BG-18/spec.md` (create; P001)
- [x] **W002**: `.knowledge/artifacts/tickets/BG-18/plan.md` (create; P002, P012)
- [x] **W003**: `Makefile` (modify; C005; P004)
- [x] **W004**: `.github/workflows/e2e.yml` (create; C001 to C004; P005)
- [x] **W005**: `.github/workflows/ci.yml` (modify; C006; P006)
- [x] **W006**: `.github/dependabot.yml` (modify; C007; P007)
- [x] **W007**: `README.md` (modify; C008; P010)
- [x] **W008**: `CONTRIBUTING.md` (modify; C008; P010)
- [x] **W009**: `.knowledge/00-getting-started/03-daily-workflow.md` (modify; C008; P010)
- [x] **W010**: `.knowledge/00-getting-started/index.md` (modify; C008; P010)
- [x] **W011**: `.knowledge/00-getting-started/02-repository-tour.md` (modify; C008; P010)
- [x] **W012**: `AGENTS.md` (modify; C008; P010)
- [x] **W013**: `frontend/README.md` (modify; C008; P010)

## 5. Integration Points (G###) (Optional)

- **G001-WORKFLOW-TO-MAKEFILE**: `e2e.yml` calls `e2e-image-tag`, `e2e-docker-run`,
  `e2e-update-run`, `test-properties` and `bench`. **Contract**: A001 to A004.
  **Implemented in**: P004, P005.
- **G002-BUILD-TO-RUN**: the build loads `<tag>`; the run targets compute the same tag.
  **Contract**: L002. **Implemented in**: P005.
- **G003-NIGHTLY-TO-PROFILES**: `HYPOTHESIS_PROFILE=nightly` reaches `backend/conftest.py`
  for one package at a time. **Contract**: BG-7's profiles. **Implemented in**: P005.
- **G004-WORKFLOW-TO-BG-30**: BG-30 adds its game tests to the `browser-suite` job and its
  paths to F001. **Implemented in**: later (BG-30).

## 6. Testing Checkpoints (K###)

- [x] **K001-MAKEFILE**: the targets exist and expand as designed
  - **After step**: P004
  - **Run**: `make help`; `make -n e2e-docker`, `e2e-update`, `e2e-docker-run`,
    `e2e-update-run`, compared with the "before" outputs; `make --silent e2e-image-tag`;
    `make test-properties PYTEST_ARGS="backend/server --durations=5"`
  - **Validates**: U004, U005, I001, I002
- [x] **K002-WORKFLOWS-STATIC**: the YAML is valid and follows the rules
  - **After step**: P008
  - **Run**: `uv run pre-commit run check-yaml --files <the three YAML files>`; the rules
    script; actionlint
  - **Validates**: U001 to U003
- [x] **K003-LOCAL-RUNS**: the targets the workflows call run here
  - **After step**: P009
  - **Run**: I003 to I005
  - **Validates**: F003, F007, F008
- [x] **K004-FULL-VALIDATION**: everything the brief asks
  - **After step**: P011
  - **Run**: `make check`; `make docs`; `make validate-context`; `uv run pre-commit run
    --files <every created or changed file>`
  - **Validates**: S009
- [ ] **K005-FIRST-PR-RUN** (the owner's, after pushing the branch and opening the pull
  request; the pull request changes `e2e.yml` and the `Makefile`, so it starts the job)
  - **Check**:
    1. The pull request shows "E2E / Browser suite (Playwright in the Linux image)"; `ci.yml`
       runs its backend, frontend and context jobs (the `Makefile` and `ci.yml` changed)
       and `ci-ok` is green.
    2. The build step's summary: a cold build on this first run (no cache to import),
       ending with the cache export; note its duration. A second run (a new push, or
       "Re-run jobs") should show `npm ci` as cached: note the warm duration, to judge
       whether the cache pays for the image's copy into Docker (R005).
    3. The suite step: "249 passed" and no "flaky" line at the end of the log; note the
       step's duration (BG-17: 8.5 to 8.7 minutes under emulation here). Watch the six
       Chromium axe scans of the 66-board pages (`accessibility-fixtures.spec.ts`, 25 s
       each here, 60 s allowed).
    4. If screenshot tests fail (BG-17 R001): download `playwright-report`, look at the
       diffs. Many baselines off by a few anti-aliased pixels means the runner renders
       differently from the emulated image: run `gh workflow run e2e.yml --ref
       conf/BG-18-e2e-nightly-workflow -f task=baselines`, download `visual-baselines`,
       copy it over `frontend/e2e/__screenshots__/`, review and commit; the next run must
       be green. Any other difference is a real failure.
    5. If tests time out, pages crash or tests turn flaky (R002: 2 CPUs and 8 GB): a
       follow-up lowers `workers` in `playwright.config.ts`, with the run as evidence.
    6. If the build fails for disk space (R006): a follow-up frees space on the runner or
       builds with `make e2e-image` instead.
    7. Actions > Caches: the size of the `e2e-image` entries next to the uv and npm ones
       (R004).
  - **Validates**: I006; S001, S002, S010; R001, R002, R004 to R006
- [ ] **K006-FIRST-NIGHTLY-RUN** (the owner's)
  - **Check**:
    1. Start it once the pull request's E2E job has run: `gh workflow run e2e.yml --ref
       conf/BG-18-e2e-nightly-workflow` (Q016); if GitHub refuses, start it from `main`
       after the merge (Actions > E2E > Run workflow, `task: nightly`).
    2. Six jobs, all green: the browser suite, four "Properties at 100,000 examples" jobs
       and the benchmark.
    3. Each properties job's duration and its 20 slowest tests, against L003 (engine 95 to
       135 minutes, the others a few minutes): with the measurements, the timeouts can come
       down to about 1.5 times the durations (a workflow change, so with approval).
    4. The benchmark job's summary shows the table, and the run has the
       `movegen-benchmark` artefact.
    5. The minutes the run used (Settings > Billing), to decide about the schedule.
    6. The next night: the scheduled run shows every job skipped while `NIGHTLY_ENABLED`
       is unset.
  - **Validates**: I007; S003, S004, S010; R007

## 7. Commit Points (X###)

Commits wait for the owner: this run leaves every change uncommitted on
`conf/BG-18-e2e-nightly-workflow`, and the commit points below are squashed into a single
BG-18 commit after review.

- [ ] **X001-SPEC-AND-PLAN**: the spec and the plan (squashed into a single BG-18 commit
  after review)
  - **After step**: P002
  - **Includes files**: W001, W002
  - **Message template**: `docs: add the BG-18 spec and plan (BG-18)`
- [ ] **X002-MAKE-TARGETS**: the run-only targets, the tag printer and `PYTEST_ARGS`
  (squashed into a single BG-18 commit after review)
  - **After step**: P004
  - **Includes files**: W003
  - **Message template**: `build: add run-only e2e targets and PYTEST_ARGS (BG-18)`
- [ ] **X003-WORKFLOWS**: `e2e.yml`, the `ci.yml` filters and Dependabot (squashed into a
  single BG-18 commit after review)
  - **After step**: P008
  - **Includes files**: W004, W005, W006
  - **Message template**: `ci: add the e2e workflow with the nightly run (BG-18)`
- [ ] **X004-DOCUMENTS**: the documents (squashed into a single BG-18 commit after review)
  - **After step**: P010
  - **Includes files**: W007 to W013
  - **Message template**: `docs: document the e2e workflow and the nightly run (BG-18)`

Suggested message for the single commit:
`ci: add the e2e workflow with nightly properties and benchmark (BG-18)`.

## 8. Final Validation & Acceptance

- Functional validation: F001 to F015 (K001 to K004; K005 and K006 for the runs)
- Non-functional validation: N001 to N008 (review, U002, U003)
- Edge cases: E001 to E013 (U003, by construction; E013 in the documents)
- Manual testing: the owner's first runs (K005, K006)
- Acceptance criteria: S001 to S009 here; S010 on GitHub

## 9. Rollback Plan

- Safe stop points: X001 to X004 (each leaves a green tree)
- Revert procedure: the work is uncommitted, so discard the BG-18 changes on the branch;
  after the squash commit, revert that single commit. If only the nightly misbehaves,
  unset `NIGHTLY_ENABLED` (nothing else changes); if the pull-request job misbehaves, it is
  not required, so pull requests can still merge while it is fixed.

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- **Nothing ran on GitHub.** By the brief, this run triggers no workflow and pushes
  nothing: S010 (I006 to I008) is the owner's, with K005 and K006 as the checklist.
- **actionlint needed three attempts to install, and ran once.** No `actionlint-py` release
  ships wheels, so `uvx` builds it, and the build downloads the actionlint binary from
  GitHub with Python's `urllib`. Under Python 3.13 that download fails on this network's
  TLS-intercepting proxy (its root certificate's basic constraints are not marked
  critical, which 3.13's strict X.509 check rejects); `--no-build` finds no wheel. With
  `--python 3.12` (uv's managed 3.12.12, without the strict check) the build passed. The
  lint itself ran once (a first invocation stopped at a wrong flag, `-color=never`,
  before linting). Nothing was added to the project.

## Lessons Learned

- GitHub's docs give private repositories' runners 2 CPUs and 8 GB, public ones 4 CPUs and
  16 GB: BG-17 Q017's "four cores" holds only once the repository is public.
- The cost of the 100,000-example run can be estimated from the `ci` profile: every
  property's example count is the profile's or a fixed fraction of it, so the nightly
  properties cost about 50 times the `ci` ones; CI's own step timings give the runner's
  speed (1.7 to 2.3 times slower than this Mac).
- `make -n` before and after a Makefile refactor, compared command by command, proves a
  recipe moved into a variable expands to the same shell code, even under GNU Make 3.81.
- Evaluating each job's `if` for every event of the design table (a throwaway script)
  catches gate mistakes that YAML and actionlint cannot see.
- Backticks inside single quotes trip shellcheck's SC2016; a `~~~` fence writes the same
  Markdown code block into the job summary without them.

## Key Decisions and Deviations From Plan

- **The `task` input and `make e2e-update-run`** (Q008) were added to the plan's design
  before implementation: BG-17 R001 leaves the runner-rendered baselines to BG-18.
- **The orchestrator's input on Dependabot pull request #33** became Q013: Playwright in a
  group of its own, first, and the re-rendering procedure in the documents.
- **`persist-credentials: false`** on every checkout of `e2e.yml` (Q009), a hardening
  `ci.yml` does not have yet; `ci.yml` was only given its path filters, as asked.
- **A `~~~text` fence** in the benchmark's job summary instead of backticks (shellcheck
  SC2016).
- **`AGENTS.md`** also gained the 14-day age rule (the brief's "repository's rule", stated
  nowhere else) and the approval line for manual runs and repository variables.
- **`frontend/README.md`** gained two sentences (CI's run of the suite, Dependabot's
  Playwright pull requests); the workflow's path filter ignores Markdown in `frontend/`,
  so such edits do not start the browser suite.

## Validation Results

All commands ran on 2026-12-24 from the worktree, on the final tree, while other agents
loaded the machine (load averages noted).

| Command | Result |
|---|---|
| Rules script (U003), before the change | Fails, for the expected reasons only: no `e2e.yml`, no new targets, no `PYTEST_ARGS`, no `contracts/**`, no cooldown or Playwright group |
| Rules script (U003), after | "All BG-18 workflow rules hold": triggers, paths, gate (every job's `if` evaluated for 8 event combinations of L001), timeouts, pins, uploads, matrix equal to `PY_PACKAGES`, `ci.yml` filters and `ci-ok`, Dependabot |
| `uv run pre-commit run check-yaml` on the three YAML files (U001) | Passed |
| actionlint 1.7.12 with shellcheck, `uvx --python 3.12 --exclude-newer 2026-12-10 --from actionlint-py --with shellcheck-py` (U002) | 0 errors in `e2e.yml` and `ci.yml`; shellcheck enabled (only the unused pyflakes rule disabled) |
| `make -n` of `e2e-docker`, `e2e-update`, `test-properties`, before and after (U005) | The same commands; `e2e-docker-run` and `e2e-update-run` are exactly the run halves (GNU Make 3.81) |
| `make help` (U004) | Lists `e2e-image-tag`, `e2e-docker-run`, `e2e-update-run` and `PYTEST_ARGS` |
| `make --silent e2e-image-tag` (I001) | `version=1.65.2` and `tag=backgammon-ai-e2e:1.65.2` |
| `make test-properties PYTEST_ARGS="backend/server --durations=5"` (I002) | 344 passed in 0.93 s, the server's tests only, with durations |
| `HYPOTHESIS_PROFILE=nightly make test-properties PYTEST_ARGS="backend/engine/tests/test_hypothesis_profiles.py -v"` (G003) | 4 passed: one file run alone loads the `nightly` profile |
| `make test-properties` (I003), load 3.7 to 7.9 | 2,530 passed in 96.5 s (97.5 s for the target) |
| `make --silent bench \| tee <scratch file>` with `pipefail` (I004) | Exit 0; the file holds the platform line and the table (fast generator 12.3 times the reference) |
| `make e2e-docker-run` with BG-17's image (I005), load 6 rising to 26 | Exit 0: 248 passed and 1 flaky in 9.9 minutes (607 s for the target); the Chromium axe scan of the 66-board page in Midnight crashed its page once and passed on its retry |
| `make check`, load 14 to 19 | Exit 0 in 206 s: ruff, formatting, 10 import contracts kept, deptry clean, mypy clean; 2,530 backend tests at 100% coverage (engine 1,600 statements and 444 branches at 100%); ESLint, Prettier, `tsc`; 1,184 Vitest tests in 45 files with the gates; 170 context files valid |
| `make docs` | Build succeeded with warnings as errors; the daily-workflow page renders its "Continuous integration" section |
| `make validate-context` | 170 XML files valid |
| `uv run pre-commit run --files <the 13 created or changed files>` | Every hook that applies passes (whitespace, end of files, YAML, merge conflicts, large files, private keys, ESLint and Prettier) |
| Rules script and dry-run comparison, on the final tree | Both pass |

Timings used for the estimates (L003): this Mac, `ci` profile, per package: engine 66.3 s,
AI 13.6 s, protocol 5.7 s, server 1.0 s; `dev` profile: engine 4.8 s, the three others
14.6 s. CI's `make test-properties` step on `main`, 2026-12-24: 146 s and 197 s (runs
51599863381 and 51601698376, read with `gh run view`).
