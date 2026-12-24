# Spec: e2e workflow with nightly properties and benchmark

**File:** `.knowledge/artifacts/tickets/BG-18/spec.md`
**Task ID:** BG-18
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `conf/BG-18-e2e-nightly-workflow`, uncommitted; the
first pull-request run and the first manual nightly run are the owner's to start and
check, see S010; Q003, Q006, Q007, Q009 and Q016 need the owner's confirmation)

---

## Overview

- **Summary.** Add `.github/workflows/e2e.yml`, the second workflow of FR-503:
  - on pull requests that touch what the browser suite tests, it builds BG-17's Linux
    image once, with its layers cached between runs, and runs the whole Playwright suite
    in it, as `make e2e-docker` does; on failure it keeps the HTML report and the traces;
  - by hand, and on a nightly schedule once the owner turns it on, it runs the suite, the
    Python properties at the `nightly` Hypothesis profile (100,000 examples), one job per
    backend package, and the move-generation benchmark, whose output it keeps;
  - by hand, it can also regenerate the visual baselines on a runner (BG-17 R001).
- **Also in this ticket.**
  - `ci.yml`: the backend and frontend jobs also run when only `contracts/` changes
    (BG-19 found that a change to the shared fixtures alone ran no tests).
  - `dependabot.yml`: a 14-day `cooldown` on every ecosystem, and Playwright in a group of
    its own, so that its bumps, which change the image's browsers, never ride along with
    routine updates.
  - `Makefile`: the small targets the workflow needs (run the suite or the baseline
    update in an image already built; print the image's version and tag) and a
    `PYTEST_ARGS` variable for `make test-properties`.
  - Documents: README badges, `CONTRIBUTING.md`, the daily-workflow and repository-tour
    pages, `AGENTS.md`, the frontend README.
- **Problem.** The browser suite (BG-17) and the 100,000-example properties (BG-7 to BG-12,
  BG-19 to BG-21) only run when someone remembers to run them. CI's required check runs
  neither: the suite needs browsers and Docker, and the strong properties take hours. The
  repository is private on GitHub's free plan, so every minute counts: 2,000 Linux
  minutes a month (about 386 used so far in December), after which GitHub blocks Actions,
  `ci.yml` included, until the next billing cycle.
- **Goals.** Catch drawing, theme, accessibility and fixture regressions on the pull
  request that causes them; run the expensive checks on demand now, and every night
  once the repository is public (free minutes); never charge backend-only pull requests;
  keep every job bounded by a timeout; leave a clear procedure for reading failures and
  for re-rendering baselines. PRD: FR-503, SM-02; blueprint Component 11, Risk 10.

## Success Criteria

- **S001-PR-SUITE**: a pull request that changes `frontend/` (other than Markdown),
  `contracts/fixtures/`, the `Makefile` or `e2e.yml` runs one job that builds the image
  once and runs the whole suite in it with `make e2e-docker-run`; a backend-only pull
  request starts nothing (ticket AC 1).
- **S002-FAILURE-ARTEFACTS**: when that job fails, `frontend/playwright-report` and
  `frontend/test-results` are uploaded as one artefact, kept 7 days (AC 3).
- **S003-NIGHTLY**: a scheduled or manual run executes the browser suite, `make
  test-properties` at `HYPOTHESIS_PROFILE=nightly` (one job per backend package) and
  `make bench`, whose output is a run artefact and appears in the run's summary (AC 2, 4).
- **S004-COST-GATE**: a scheduled run does nothing unless the repository variable
  `NIGHTLY_ENABLED` is `true`; a manual run always runs; every job has a
  `timeout-minutes`; the documents say how to turn the schedule on and what it costs.
- **S005-HYGIENE**: the token is read-only (`contents: read`), a new push to a pull request
  cancels the run it supersedes, and actions are pinned to major tags like `ci.yml`'s.
- **S006-CI-CONTRACTS**: `ci.yml`'s backend and frontend filters include `contracts/**`;
  `ci-ok` is unchanged.
- **S007-DEPENDABOT**: every ecosystem waits 14 days (`cooldown`); `@playwright/test` has a
  group of its own, first in the npm groups; the existing ignore rules are unchanged.
- **S008-DOCUMENTED**: README badges for CI, E2E and Docs; `CONTRIBUTING.md` and the
  daily-workflow page cover the e2e job, the nightly run and how to enable it, updating
  baselines (including Dependabot's Playwright bumps) and reading a failure's report;
  `AGENTS.md`, the repository tour and the frontend README say what changed (DoD).
- **S009-GREEN-VALIDATION**: `check-yaml` and actionlint pass on the workflows; every make
  target the workflows call exists, and the cheap ones run locally (`make bench`, `make
  test-properties` at the default profile and with `PYTEST_ARGS`, `make e2e-image-tag`);
  the refactored e2e targets expand to the same commands as before; `make check`, `make
  docs`, `make validate-context` and `pre-commit` on every changed file pass.
- **S010-FIRST-RUNS** (the owner's, after pushing): the pull request's own e2e run is green,
  which also settles BG-17 Q011 (baselines rendered under emulation match a real x86-64
  runner); one manual nightly run is green (AC 4, DoD). The plan lists what to check in
  each.

## Requirements Analysis

**Functional Requirements**

- **F001-PR-TRIGGER**: `on.pull_request.paths`: `frontend/**`, then `!frontend/**/*.md`,
  `contracts/fixtures/**`, `Makefile` and `.github/workflows/e2e.yml` (Q001).
- **F002-IMAGE-ONCE-WITH-CACHE**: one build per run with `docker/setup-buildx-action` and
  `docker/build-push-action`: the repository root as a path context,
  `frontend/e2e/Dockerfile`, `linux/amd64`, the `PLAYWRIGHT_VERSION` build argument and
  the tag read from the Makefile, `load: true`, and the GitHub Actions cache, scope
  `e2e-image` (Q002).
- **F003-RUN-IN-THE-IMAGE**: the suite runs with `make e2e-docker-run`: the same `docker run`
  command and tar round trip as `make e2e-docker`, without the build (Q003).
- **F004-FAILURE-UPLOAD**: on failure, `actions/upload-artifact` uploads
  `frontend/playwright-report` and `frontend/test-results` as `playwright-report`, 7 days,
  replacing the artefact of an earlier attempt, silent when nothing was produced (Q004).
- **F005-NIGHTLY-TRIGGERS**: `schedule` (`37 2 * * *`, 02:37 UTC) and `workflow_dispatch`
  with one input, `task`: `nightly` (the default) or `baselines` (Q005, Q008).
- **F006-NIGHTLY-GATE**: every job skips a scheduled run unless `vars.NIGHTLY_ENABLED ==
  'true'`; dispatch and pull requests are not gated (Q005).
- **F007-PROPERTIES-MATRIX**: one job per backend package (`engine`, `ai`, `protocol`,
  `server`, the Makefile's `PY_PACKAGES`), `fail-fast: false`, each running
  `HYPOTHESIS_PROFILE=nightly make test-properties PYTEST_ARGS="backend/<package>
  --durations=20"` with its own timeout (Q006).
- **F008-BENCHMARK-ARTEFACT**: `make --silent bench` through `tee` (with `pipefail`) into
  `movegen-benchmark.txt`, copied into the job summary and uploaded as `movegen-benchmark`,
  90 days (Q007).
- **F009-BASELINES-ON-DEMAND**: a manual run with `task: baselines` builds the image, runs
  `make e2e-update-run` and uploads `frontend/e2e/__screenshots__` as `visual-baselines`
  (7 days); it runs neither the suite, nor the properties, nor the benchmark (Q008).
- **F010-HYGIENE**: `permissions: contents: read` for the whole workflow; `concurrency`
  group `e2e-<ref>`, cancelling in progress only for pull requests; checkouts without
  persisted credentials; actions at major tags (Q009).
- **F011-MAKE-TARGETS**: `e2e-docker-run`, `e2e-update-run` and `e2e-image-tag`;
  `e2e-docker` and `e2e-update` keep their behaviour; `test-properties` passes
  `PYTEST_ARGS` to pytest (Q003).
- **F012-CI-CONTRACTS-PATHS**: `'contracts/**'` in the `backend` and `frontend` filters of
  `ci.yml` (Q011).
- **F013-DEPENDABOT-COOLDOWN**: `cooldown: default-days: 14` on `uv`, `npm` and
  `github-actions` (Q012).
- **F014-DEPENDABOT-PLAYWRIGHT-GROUP**: an npm group `playwright` (`@playwright/test`,
  `playwright`, `playwright-core`) before `npm-minor-and-patch` (Q013).
- **F015-DOCUMENTATION**: README badges and engineering-practices line; `CONTRIBUTING.md`;
  `.knowledge/00-getting-started/03-daily-workflow.md` and its index line;
  `02-repository-tour.md`; `AGENTS.md`; `frontend/README.md` (Q014).

**Non-Functional Requirements**

- **N001-NO-COST-FOR-OTHER-PRS**: a pull request outside F001's paths starts no job, so it
  costs no minute; a scheduled run while the gate is off starts no runner (Z305).
- **N002-BOUNDED-COST**: every job has a timeout sized from measurements (Q006, Q010); the
  expensive runs are off the pull-request path (Y411, Z305).
- **N003-LEAST-PRIVILEGE**: a read-only token, no secrets, no write permission, no
  credentials left in the checkout.
- **N004-SMALL-STORAGE**: artefacts are short-lived or tiny: reports 7 days, baselines 7
  days, the benchmark (a few kilobytes) 90 days; no Docker build record artefact; the free
  plan includes 500 MB of artefact storage.
- **N005-SINGLE-ENTRY-POINT**: every command the workflow runs is a make target (ADR-001);
  the Makefile stays compatible with GNU Make 3.81.
- **N006-SAME-AS-LOCAL**: CI runs the same image, the same `docker run` command and the
  same configuration (`CI=1`: four workers, one retry) as `make e2e-docker`.
- **N007-NO-NEW-PACKAGES**: no npm or Python package is added; actions come from GitHub
  (`actions/*`), Astral (already used) and Docker (official), each at a major released at
  least 14 days ago.
- **N008-READABLE**: comments say why, not what (Y304); job and step names say what each
  does (Y300); no unexplained number (Z400).

**Dependencies**

- **D001-BG-17-SUITE**: `frontend/e2e/Dockerfile` (the official Playwright image at the exact
  `@playwright/test` version; `CI=1 E2E_VISUAL=1`), its Dockerfile-specific ignore file, the
  make targets, `playwright.config.ts` (four workers and one retry when `CI` is set), the
  186 baselines. BG-17 measured the suite in the image on this Mac, under amd64 emulation:
  249 tests in 8.5 to 8.7 minutes, a 6.2 GB peak with four workers.
- **D002-BG-7-PROFILES**: `HYPOTHESIS_PROFILE` (`dev`, `ci`, `nightly`) in
  `backend/conftest.py`, which pytest loads for any test under `backend/`, also when one
  package runs alone.
- **D003-BG-9-BENCHMARK**: `make bench` prints a table and the platform on standard output
  (about 9 seconds here).
- **D004-CI-YML**: BG-6's `ci.yml`: its style, `dorny/paths-filter`, `ci-ok`, and its action
  versions (`actions/checkout@v7`, `astral-sh/setup-uv@v7`).
- **D005-NEW-ACTIONS**: `docker/setup-buildx-action@v4` (v4.0.0 published 2026-03-05),
  `docker/build-push-action@v7` (v7.0.0, 2026-03-05) and `actions/upload-artifact@v7`
  (v7.0.0, 2026-02-26); the READMEs' current majors, checked against the release dates.
- **D006-GITHUB-PLAN** (docs.github.com, read 2026-12-24): private-repository runners have
  2 CPUs, 8 GB of RAM and 14 GB of SSD (public: 4 CPUs, 16 GB); GitHub Free includes $12 of
  compute (2,000 minutes of Linux 2-core at $0.006), 500 MB of artefact storage and a 10 GB
  Actions cache per repository; standard runners are free for public repositories;
  without a payment method, usage is blocked once the included compute is used.
- **D007-GITHUB-EVENTS**: scheduled runs use the default branch's latest commit, in UTC, can
  be delayed at busy times (the start of every hour), and are disabled after 60 days
  without activity in a public repository; notifications go to whoever last changed the
  cron. `workflow_dispatch` needs the file on the default branch, but a workflow that has
  run once can be dispatched against any branch with the API or `gh`.
- **D008-BG-30**: adds the playable slice's browser tests to this workflow, against
  `compose.e2e.yaml`; it will widen F001's paths to the backend and start the stack
  before the suite.
- **D009-OWNER-SETTINGS**: the repository variable `NIGHTLY_ENABLED` (owner only).

**Edge Cases**

- **E001-BACKEND-ONLY-PR**: no path matches; no run, no check, no minute.
- **E002-FRONTEND-DOCS-ONLY-PR**: only `frontend/**/*.md` changes; no run.
- **E003-SUPERSEDED-PUSH**: a new push to the pull request cancels the running job.
- **E004-SCHEDULE-OFF**: every job is skipped; the run shows as skipped and costs nothing.
- **E005-DISPATCH-ON-ANOTHER-BRANCH**: the run uses that branch's workflow file and code;
  the cache is that branch's, or `main`'s.
- **E006-COLD-OR-FAILED-CACHE**: no cache: a full build; a cache export error is ignored
  (`ignore-error=true`), since the cache only saves time.
- **E007-BUILD-FAILS**: the job fails before the suite; the upload step finds nothing and
  says nothing.
- **E008-RE-RUN**: a re-run uploads under the same name and replaces the earlier attempt's
  artefact (`overwrite: true`) instead of failing on a name conflict.
- **E009-FLAKY-TEST**: a test that passes on its retry leaves the run green; the log's
  summary lists it as flaky (BG-17 Q019).
- **E010-PLAYWRIGHT-BUMP**: a new `@playwright/test` changes the image's tag and browsers;
  visual tests may fail until the baselines are re-rendered (Q013).
- **E011-TIMEOUT**: a job that reaches its timeout is cancelled; nothing is uploaded.
- **E012-ONE-PACKAGE-FAILS**: the other property jobs run to the end (`fail-fast: false`).
- **E013-MANUAL-RUN-BEFORE-MERGE**: the workflow is not yet on `main`; after the pull
  request's first run, `gh workflow run e2e.yml --ref conf/BG-18-e2e-nightly-workflow`
  can start it (Q016).

**Out of Scope**

- Making `e2e.yml` a required check (Q010).
- The playable slice's browser tests and `compose.e2e.yaml` (BG-30).
- Changing the suite, its configuration or its baselines (BG-17's), unless the first run
  shows that they must change (then a follow-up, with the evidence).
- Running the browser suite on pushes to `main`; a draft-pull-request skip; dispatch inputs
  for other profiles (Q005 lists them as possible savings).
- Storing benchmark history or comparing it between nights (each run keeps its own table).

## Technical Approach

- **A workflow of its own, beside the required check.** `ci.yml` stays the single required
  check (`ci-ok`); `e2e.yml` holds the browser suite and the nightly run, with a
  workflow-level path filter so that unrelated pull requests do not even start it (Q001,
  Q010).
- **Build once, run through make.** The image is built by Docker's official actions, which
  can use the GitHub Actions cache; everything else goes through make targets, so CI runs
  exactly what a developer runs (ADR-001). The Makefile gains run-only twins of
  `e2e-docker` and `e2e-update`, and a target that prints the version and tag the build
  needs, so the tag has one source (Q002, Q003).
- **Gated nightly, split per package.** One `if` per job encodes the gate; the properties
  run in a matrix over the backend packages, with timeouts sized from the `ci` profile's
  measured cost times 50 (Q005, Q006).
- **Small, explicit artefacts** with retention that matches their use (Q004, Q007, Q008).
- **Dependabot waits 14 days and isolates Playwright** (Q012, Q013).

### Related ADRs

- `ADR-001-toolchain-and-workspace.md`: the Makefile as the single entry point (CI calls the
  same targets) and GNU Make 3.81 compatibility.
- `ADR-007-svg-board-html-overlay.md`: the board whose baselines and axe scans the suite
  checks.
- No new ADR: the decisions below concern the CI configuration of one test suite.

### Code Quality Considerations (Coding Standards IDs)

- **Workflow** (`e2e.yml`, `ci.yml`): Y102 (the required check and the expensive suites in
  separate workflows), Y300 (job and step names), Y304 (comments say why), Z400 and Y314
  (every timeout, retention and cron time explained), Z109 (the image tag has one source,
  the Makefile), Z309 (no `continue-on-error` on a test step; only the cache export may
  fail quietly).
- **Test strategy**: Y406 (the browser suite and whole-match properties are integration
  checks), Y411 and Z305 (heavy runs stay off the pull-request path), Y414 (properties at
  the nightly profile), Z301 (flaky tests are reported, not hidden).
- **Makefile**: Y108 (the workflow depends on targets, not on their commands), Z113 (only
  the variables and targets the workflow needs).

## Detailed Component Design

- **C001-E2E-WORKFLOW** (`.github/workflows/e2e.yml`): name `E2E`; triggers F001 and F005;
  `permissions` and `concurrency` of F010; three jobs, C002 to C004; the event table L001.
- **C002-BROWSER-SUITE-JOB** (`browser-suite`, "Browser suite (Playwright in the Linux
  image)"): `if` F006; `ubuntu-latest`; 45 minutes; steps: checkout; read the version and
  tag (A003) into step outputs; set up Buildx; build and load (F002, M004); then either the
  suite (A001) and, on failure, the report upload (M003), or, for `task: baselines`, the
  update (A002) and the baselines upload.
- **C003-PROPERTIES-JOB** (`properties`, "Properties at 100,000 examples (<package>)"): `if`
  dispatch with `task: nightly`, or schedule with the gate; matrix M005; checkout, uv
  (cache on), `uv sync --locked`, then A004 with `HYPOTHESIS_PROFILE=nightly`.
- **C004-BENCHMARK-JOB** (`benchmark`, "Move-generation benchmark"): same `if` as C003; 15
  minutes; checkout, uv, `uv sync --locked`, the benchmark through `tee` (bash with
  `pipefail`), the job summary, the upload (M003).
- **C005-MAKEFILE** (`Makefile`):
  - `E2E_SUITE` and `E2E_BASELINES`: the two `docker run` pipelines of BG-17, moved
    unchanged into variables; `e2e-docker` (after `e2e-image`) and `e2e-docker-run` run
    `E2E_SUITE`; `e2e-update` (after `e2e-image`) and `e2e-update-run` run
    `E2E_BASELINES`.
  - `e2e-image-tag` prints A003.
  - `test-properties` appends `$(PYTEST_ARGS)` to its pytest command.
- **C006-CI-PATHS** (`.github/workflows/ci.yml`): F012, with a comment on why.
- **C007-DEPENDABOT** (`.github/dependabot.yml`): F013, F014.
- **C008-DOCUMENTS**: F015.

**A001-E2E-DOCKER-RUN**: `make e2e-docker-run`: runs `npx playwright test` in the image
`$(E2E_IMAGE)`, which must already exist, and unpacks `playwright-report/` and
`test-results/` into `frontend/`; exits with the suite's status.

**A002-E2E-UPDATE-RUN**: `make e2e-update-run`: runs the visual specs with
`--update-snapshots` in the existing image and unpacks `e2e/__screenshots__/` into
`frontend/e2e/`; never deletes a file.

**A003-E2E-IMAGE-TAG**: `make --silent e2e-image-tag` prints two `name=value` lines, ready
for `$GITHUB_OUTPUT`:

```text
version=1.65.2
tag=backgammon-ai-e2e:1.65.2
```

**A004-TEST-PROPERTIES-ARGS**: `make test-properties PYTEST_ARGS="<args>"` runs
`HYPOTHESIS_PROFILE=${HYPOTHESIS_PROFILE:-ci} uv run pytest -q <args>`; empty by default,
so the target is unchanged for everyone else.

**L001-EVENTS-TO-JOBS**:

| Event | `browser-suite` | `properties` (4 jobs) | `benchmark` |
|---|---|---|---|
| `pull_request`, a path of F001 changed | the suite | skipped | skipped |
| `pull_request`, no such path | no run at all | | |
| `schedule`, `NIGHTLY_ENABLED` not `true` | skipped | skipped | skipped |
| `schedule`, `NIGHTLY_ENABLED` = `true` | the suite | nightly profile | `make bench` |
| `workflow_dispatch`, `task: nightly` | the suite | nightly profile | `make bench` |
| `workflow_dispatch`, `task: baselines` | the baseline update | skipped | skipped |

**L002-BUILD-THEN-RUN**: (1) `make --silent e2e-image-tag >> "$GITHUB_OUTPUT"`; (2) Buildx
builds `frontend/e2e/Dockerfile` from the repository root with `PLAYWRIGHT_VERSION=<version>`,
reads the cache, loads the image into the runner's Docker as `<tag>` and writes the cache
back; (3) `make e2e-docker-run` (or `make e2e-update-run`) finds `<tag>` locally, as the
Makefile computes the same tag. A mismatch fails loudly: Docker cannot find the image.

**L003-COST-ESTIMATE** (Q006): a property's cost grows with its examples, and every
property's example count is the profile's or a fixed fraction of it, so the `nightly` run
costs about 50 times the `ci` run's properties. Measured on 2026-12-24:

| Where | Engine | AI | Protocol | Server |
|---|---|---|---|---|
| This Mac, `ci` profile, whole package | 66.3 s | 13.6 s | 5.7 s | 1.0 s |
| This Mac, `dev` profile, whole package | 4.8 s | 14.6 s for the three | | |
| Properties at `ci`, derived | about 65 s | about 6 s for the three | | |

On CI's private runners, the `ci`-profile property step of the backend job took 146 s and
197 s on `main` the same day (two runs), 1.7 to 2.3 times this Mac. At 100,000 examples:
the engine about 95 to 135 minutes, the other three about 10 minutes together.

## Data Model

- **M001-DISPATCH-INPUT**: `task`, a `choice` of `nightly` (default) and `baselines`.
  **V001-ONLY-KNOWN-TASKS**: GitHub rejects other values; on `schedule` and
  `pull_request` the input is empty and every condition treats it as not `baselines`.
- **M002-REPOSITORY-VARIABLE**: `NIGHTLY_ENABLED`; only the exact text `true` turns the
  schedule on; unset reads as an empty string.
- **M003-ARTEFACTS**:

  | Name | Contents | When | Kept |
  |---|---|---|---|
  | `playwright-report` | `playwright-report/` (HTML report, screenshots, diffs, traces) and `test-results/` | the browser job failed | 7 days |
  | `visual-baselines` | `__screenshots__/` (the 186 PNGs, about 4 MB) | `task: baselines` | 7 days |
  | `movegen-benchmark` | `movegen-benchmark.txt` (the table and the platform) | every nightly run | 90 days |

  **V002-UNIQUE-NAMES**: one artefact per name per run; `overwrite: true` lets a re-run
  replace it.
- **M004-IMAGE-CACHE**: GitHub Actions cache, scope `e2e-image`, `mode=max`; written by every
  run, readable by later runs of the same branch and by pull requests from `main`'s
  entries (written by nightly and manual runs on `main`).
- **M005-PROPERTIES-MATRIX**: `{package, timeout}`: `engine` 240 minutes, `ai`, `protocol` and
  `server` 30 minutes each. **V003-PACKAGES-MATCH**: the packages are the Makefile's
  `PY_PACKAGES` (a new package joins both lists).
- **M006-PR-PATHS**: F001's list. **V004-ORDERED-NEGATION**: `!frontend/**/*.md` follows
  `frontend/**`, since a negative pattern only removes what an earlier pattern matched.

## Testing Strategy

Workflows cannot run locally. They are checked statically, their make targets are run
locally where that is cheap, and the first runs on GitHub (S010) are the integration
tests.

**Unit Test Scenarios** (static checks)

- **U001-YAML**: `check-yaml` (pre-commit) parses `e2e.yml`, `ci.yml` and
  `dependabot.yml` (S009).
- **U002-ACTIONLINT**: actionlint, run once with `uvx` at a release at least 14 days old,
  reports nothing on the workflows: expressions, contexts per key, `needs`, matrix
  references, action inputs, and shell scripts (S009).
- **U003-WORKFLOW-RULES**: a throwaway script in the session's scratch directory (not in
  the repository) loads the files and asserts: the triggers and paths of F001 and F005,
  the negation after its positive pattern (V004); `permissions` of F010 and no job-level
  permission; every job has `timeout-minutes`; each job's `if`, evaluated for every row
  of L001, runs or skips the job as the table says (F006); every `uses:` is `owner/name@vN`;
  `checkout` and `setup-uv` at `ci.yml`'s majors; the matrix equals `PY_PACKAGES`
  (V003); the artefacts of M003; `ci.yml`'s filters (F012) and an unchanged `ci-ok`;
  Dependabot's cooldowns, group order and ignore rules (F013, F014).
- **U004-MAKE-TARGETS-EXIST**: every `make <target>` in the workflows is a target with a
  help line (`make help`).
- **U005-SAME-COMMANDS**: `make -n e2e-docker` and `make -n e2e-update` print the same
  build and the same `docker run` pipeline as before the change (modulo line breaks);
  `make -n e2e-docker-run` and `make -n e2e-update-run` print the pipeline without the
  build (F011).

**Integration Test Scenarios**

- **I001-IMAGE-TAG**: `make --silent e2e-image-tag` prints A003's two lines for the pinned
  version.
- **I002-PROPERTIES-ONE-PACKAGE**: `make test-properties PYTEST_ARGS="backend/server
  --durations=5"` runs only the server's tests at the `ci` profile and prints durations.
- **I003-PROPERTIES-DEFAULT**: `make test-properties` (all packages, `ci` profile) passes.
- **I004-BENCH**: `make --silent bench | tee <scratch file>` passes, and the file holds the
  table (F008).
- **I005-SUITE-IN-THE-EXISTING-IMAGE**: `make e2e-docker-run` with BG-17's local image runs
  the whole suite and brings the report back (if the machine's load allows; recorded in
  the plan either way).
- **I006-FIRST-PR-RUN** (owner): the pull request's `Browser suite` job is green: 249 tests,
  the build summary shows the cache export, the log's last lines list no flaky test, the
  duration and the build step's duration are recorded (S001, S010, R001, R002).
- **I007-FIRST-NIGHTLY** (owner): a manual `task: nightly` run is green: six jobs, the
  benchmark artefact and summary, each package's slowest tests; the durations are
  recorded to tune M005 (S003, S010).
- **I008-BASELINES-DISPATCH** (owner, only if I006 shows visual differences): `task:
  baselines` uploads 186 PNGs that, committed, make the suite green on the next run
  (F009, R001).

**Test Data Requirements**

- **T001-BASELINES**: BG-17's 186 PNGs in `frontend/e2e/__screenshots__/`.
- **T002-TIMINGS**: L003's measurements, and CI's backend-job durations of 2026-12-24.

## Risk Assessment

- **R001-EMULATED-BASELINES** (BG-17 R001, Q011): the baselines were rendered under amd64
  emulation on an Apple Silicon Mac; a real x86-64 runner may anti-alias differently.
  Impact: every visual test fails on the first run. Probability: low to medium.
  Mitigation: the 0.05 threshold; I006 checks it; if it fails, `task: baselines` (F009)
  renders them on a runner, and the procedure is documented.
- **R002-SMALLER-PRIVATE-RUNNER**: BG-17 Q017 chose four workers for "GitHub's runners have
  four cores", which holds for public repositories only: private runners have 2 CPUs and
  8 GB, and the suite peaked at 6.2 GB under emulation. Impact: slower runs, crashed
  pages or timeouts. Probability: medium: in I005, on this Mac under a load average of
  20 from other work, the Chromium axe scan of the 66-board page in Midnight crashed its
  page once ("Target crashed") and passed on its retry. Mitigation: the retry; I006
  watches the duration, crashes and flaky tests; if needed, lower the workers in
  `playwright.config.ts` (Q015).
- **R003-MINUTES**: one nightly run costs about 2 to 3 hours of runner time; nightly runs
  would need about twice the free allowance. Mitigation: the gate (F006), the timeouts,
  the documents; public repositories run them for free.
- **R004-CACHE-SIZE**: the image's layers (the Playwright image is several gigabytes
  unpacked) share the 10 GB cache with `uv` and `npm`; GitHub evicts the least recently
  used entries. Mitigation: one scope; check Actions > Caches after the first runs; if the
  image crowds the others out, write the cache from `main` only (Q002).
- **R005-LOAD-COST**: `load: true` copies the image from BuildKit into Docker, which may
  cost as much as the cache saves. Mitigation: I006 records the build step's duration,
  cold and warm (Q002).
- **R006-DISK**: BuildKit's copy and Docker's copy of a 4 GB image on a 14 GB disk.
  Mitigation: I006; free disk space or build with Docker's own driver if it fails.
- **R007-ESTIMATE-ERROR**: L003 assumes linear cost and today's runners. Mitigation: 240
  minutes for the engine, about twice the high estimate; `--durations=20` shows what to
  tune; GitHub's own limit is 6 hours per job.
- **R008-STORAGE**: a run where every visual test fails uploads screenshots, diffs and
  traces for each, possibly hundreds of megabytes, against 500 MB included. Mitigation:
  7 days; storage is billed by the hour, so a week-long upload costs a quarter of it.
- **R009-SCHEDULE-DELAYS**: GitHub delays or drops scheduled runs at busy times.
  Mitigation: 02:37 UTC, away from the top of the hour; nothing depends on the exact time.
- **R010-HETEROGENEOUS-RUNNERS**: runners use different CPU models, and Chromium's
  rasteriser picks code paths by CPU. Impact: rare one-level pixel differences.
  Mitigation: the 0.05 threshold; flaky visual failures would show in the reports.

## Open Questions

All questions were decided while writing this spec (non-interactive run). Q003, Q006,
Q007, Q009 and Q016 need the owner's confirmation.

### Q001-PULL-REQUEST-PATHS

**Question:** When does a pull request run the browser suite, and how is the filter done?

**Decision:** a workflow-level `on.pull_request.paths` filter: `frontend/**`,
`!frontend/**/*.md`, `contracts/fixtures/**`, `Makefile` and `.github/workflows/e2e.yml`.

**Rationale:** these are everything the image or the suite reads (the image copies the
frontend and the fixtures; the Makefile runs it). A workflow-level filter starts no
runner at all, while `ci.yml`'s pattern (a `dorny/paths-filter` job) bills a minute on
every pull request; it is only needed for required checks, which `e2e.yml` is not
(Q010). Markdown in `frontend/` is documentation, which the suite never reads.

**Impact:** backend-only pull requests show no E2E check. BG-30 widens the list to the
backend and `compose.e2e.yaml`.

### Q002-ONE-BUILD-WITH-THE-ACTIONS-CACHE

**Question:** How is the image built once per run, with layer caching, and then run?

**Decision:** `docker/setup-buildx-action@v4` and `docker/build-push-action@v7` with a path
context (`.`), `file: frontend/e2e/Dockerfile`, `platforms: linux/amd64`, `build-args:
PLAYWRIGHT_VERSION=<version>`, `tags: <tag>` (both from A003), `load: true`, `cache-from:
type=gha,scope=e2e-image` and `cache-to: type=gha,scope=e2e-image,mode=max,ignore-error=true`;
`DOCKER_BUILD_RECORD_UPLOAD: "false"`. No build secret: BG-17's `npm-ca` secret is
optional and empty on GitHub (its Q016).

**Rationale:** GitHub's cache is the only free layer cache (an image in a registry would
count against the free plan's 500 MB of storage). A path context uses the checked-out
tree and the Dockerfile's own ignore file, exactly as `make e2e-image` does; the default
Git context would ignore it. `load: true` puts the image where `docker run` finds it. A cache error
must not fail a test run. The build record would add an artefact to every run, while the
job summary already shows the build.

**Impact:** a warm build skips `npm ci`; the base image and the copy into Docker remain
(R004, R005). If the cache proves not worth it, the job can call `make e2e-image` and
drop the Docker actions.

### Q003-MAKE-INTERFACE

**Question:** What does the Makefile need so that CI builds with its own cache and still
runs everything through make?

**Decision:** `e2e-docker-run` and `e2e-update-run`, the run halves of `e2e-docker` and
`e2e-update`, which now share their pipelines through two variables; `e2e-image-tag`,
which prints the version and the tag as `name=value` lines; `PYTEST_ARGS` for
`test-properties`.

**Rationale:** the tag and the version keep one source, the Makefile (Z109); the
pipelines stay BG-17's, character for character (U005); one variable lets the nightly
run one package per job and print durations, without a second properties target.

**Impact:** `make help` lists three more targets; `make e2e-docker` and `make e2e-update`
behave as before.

### Q004-FAILURE-ARTEFACTS

**Question:** What is kept when the browser suite fails, and for how long?

**Decision:** one artefact, `playwright-report`, with `frontend/playwright-report` and
`frontend/test-results`, on failure only, 7 days, `overwrite: true`,
`if-no-files-found: ignore`.

**Rationale:** the HTML report shows each failure with its screenshots, diff and trace;
`test-results` adds the raw files. A week is enough to look at a failure, and storage is
billed by the hour against 500 MB. Uploading on success would spend storage on nothing:
flaky tests are listed in the log.

**Impact:** the documents say how to download and open it.

### Q005-NIGHTLY-SCHEDULE-AND-GATE

**Question:** When does the nightly run happen, and how is it kept from spending the
month's minutes?

**Decision:** `cron: '37 2 * * *'`; every job's `if` lets a scheduled run through only when
`vars.NIGHTLY_ENABLED == 'true'`, like `docs.yml`'s `PAGES_ENABLED`; manual runs always
run. The documents say how to set the variable, what a run costs, and that public
repositories run it for free.

**Rationale:** about 2 to 3 hours of runner time a night is twice the free allowance in a
month, and running out blocks `ci.yml` too. A schedule cannot be turned off by a
condition, so each job checks the gate, and a disabled night starts no runner. 02:37 UTC
avoids the busy top of the hour.

**Impact:** until the variable is set, a skipped run appears every night. Possible later
savings, not built now: skip draft pull requests; a dispatch input to run the properties
at the `ci` profile as a rehearsal.

### Q006-PROPERTIES-SPLIT-AND-TIMEOUTS

**Question:** How are the 100,000-example properties split, and how long may each job run?

**Decision:** a matrix over the backend packages (`engine`, `ai`, `protocol`, `server`),
`fail-fast: false`, each `HYPOTHESIS_PROFILE=nightly make test-properties
PYTEST_ARGS="backend/<package> --durations=20"`; timeouts: engine 240 minutes, the
others 30.

**Rationale:** packages are the natural unit (`PY_PACKAGES`), one failure does not hide
another, and the durations show what to tune. L003 estimates the engine at 95 to 135
minutes and the others at a few minutes each; the timeouts are about twice the high
estimates, so a hang is cut off without killing a slow but healthy run.

**Impact:** a new backend package must join the matrix (V003; the Makefile's comment says
so). After the first run, the timeouts can come down to about 1.5 times the measured
durations. If the engine nears 3 hours, split it by test file.

### Q007-BENCHMARK-OUTPUT

**Question:** How is the benchmark's result kept?

**Decision:** `make --silent bench | tee "$RUNNER_TEMP/movegen-benchmark.txt"` in bash with
`pipefail`, the file copied into the job summary in a text block, and uploaded as
`movegen-benchmark` for 90 days.

**Rationale:** the summary shows the table without a download; the artefact keeps it for
comparisons over three months (the maximum, and the file is a few kilobytes). Shared
runners are too noisy to assert on, so nothing fails on a slower number (BG-9 Q012).

**Impact:** each table names its platform, so a change of runner model is visible.

### Q008-BASELINES-ON-A-RUNNER

**Question:** If CI's x86-64 runners render differently from the emulated image (BG-17
R001), or after a Playwright upgrade, how are baselines made where CI compares them?

**Decision:** a manual run with `task: baselines` builds the image as usual, runs `make
e2e-update-run`, and uploads `frontend/e2e/__screenshots__` as `visual-baselines` for 7
days; the developer downloads it over `frontend/e2e/__screenshots__/`, reviews the
changed PNGs and commits them.

**Rationale:** BG-17 R001 leaves this to BG-18; without it, a mismatch on the first run
could only be fixed by another workflow change. It reuses the same job, image and target,
and costs a few minutes.

**Impact:** `make e2e-update` on a Mac stays the normal way; the runner path is the
fallback, documented with the reading of failures.

### Q009-PERMISSIONS-CONCURRENCY-AND-PINS

**Question:** Which permissions, concurrency and action versions?

**Decision:** `permissions: contents: read` for the workflow and nothing per job;
`concurrency: group: e2e-${{ github.ref }}`, `cancel-in-progress` only for
`pull_request`; `persist-credentials: false` on every checkout; major tags:
`actions/checkout@v7` and `astral-sh/setup-uv@v7` (as `ci.yml`),
`docker/setup-buildx-action@v4`, `docker/build-push-action@v7` and
`actions/upload-artifact@v7` (D005).

**Rationale:** nothing in the workflow writes to the repository: artefacts and the cache
use the runner's own token. A pull request's runs share `refs/pull/<n>/merge`, so a push
cancels the superseded run; nightly and manual runs share their branch's ref, so a manual
run waits for a scheduled one instead of running twice. No later step needs git
credentials. Major tags follow `ci.yml`, and Dependabot updates them after its cooldown.

**Impact:** none on the developer; Dependabot's github-actions updates cover the new
actions.

### Q010-NOT-REQUIRED-YET

**Question:** Is `e2e.yml` part of the required checks? Should it become required?

**Decision:** not now. It should become required once BG-30's game tests run in it and the
suite has a clean record on GitHub's runners (about ten pull-request runs without an
infrastructure failure or a test that only passed on retry). Then the pull-request job
moves into `ci.yml`, behind the `changes` job's `frontend` filter (plus the backend
filter for BG-30's game tests), and joins `ci-ok`'s `needs`, so `ci-ok` stays the only
required check and unrelated pull requests still skip it.

**Rationale:** a required check that is not yet proven on the private runners (R001,
R002) would block merges for infrastructure reasons. A workflow skipped by a path filter
leaves a required check pending forever, so a required version must use a job-level
filter, which `ci.yml` already has.

**Impact:** until then a red E2E run blocks merging by convention (the daily workflow's
checklist).

### Q011-CI-RUNS-ON-CONTRACTS

**Question:** Which `ci.yml` jobs run when only `contracts/` changes?

**Decision:** backend and frontend: `'contracts/**'` joins both filters, not the shared
anchor, which also triggers the context job.

**Rationale:** pytest (engine and protocol) and Vitest read the shared fixtures; the
context packs do not. Today a fixture-only change runs no test (BG-19).

**Impact:** a fixture change costs both test jobs, as it should; `contracts/openapi.json`
(M2) is covered too.

### Q012-DEPENDABOT-COOLDOWN

**Question:** How does Dependabot respect the rule that dependencies are at least 14 days
old?

**Decision:** `cooldown: default-days: 14` on `uv`, `npm` and `github-actions`; the
semantic-version variants are not used (`github-actions` supports only `default-days`).

**Rationale:** the same rule as `npm install --min-release-age=14` and the specs' checks;
Dependabot's own default is 3 days. Security updates are not delayed by a cooldown.

**Impact:** version-update pull requests arrive two weeks after a release; `AGENTS.md`
states the rule.

### Q013-PLAYWRIGHT-ALONE

**Question:** (Input from the orchestrator: Dependabot's grouped npm pull request #33 bumps
`@playwright/test` 1.65.2 to 1.66.1, released 2026-12-17, with `@types/node`.) How are
Playwright bumps kept apart from routine updates, and what does such a pull request need?

**Decision:** an npm group `playwright` with the patterns `@playwright/test`, `playwright` and
`playwright-core`, listed before `npm-minor-and-patch` (Dependabot puts a dependency in
the first group it matches), all update types. The procedure, in `CONTRIBUTING.md` and the
daily workflow: check out the Dependabot branch, run `make e2e-update` (the new image and
browsers), review and commit the changed baselines, push, and let the E2E job confirm.

**Rationale:** the image's tag and browsers follow `@playwright/test`, so its bump can move
pixels; on its own pull request, the new baselines are reviewed with it, and a routine
bump never fails for a browser change. `@axe-core/playwright` stays in the routine group:
it changes rules, not pixels, and the suite reports any new violation.

**Impact:** #33 would have been held back by the cooldown and split in two.

### Q014-BADGES-AND-DOCUMENTS

**Question:** Which badges, and where does the CI documentation go?

**Decision:** three badges, CI, E2E and Docs, each the workflow's default badge (its
latest run on `main`). `CONTRIBUTING.md` gets a short "Continuous integration" section;
the daily-workflow page gets the full one (the jobs, reading a failure, the nightly run
and its gate, the baselines); the repository tour, `AGENTS.md` and the frontend README
get one or two lines each.

**Rationale:** `main` only sees nightly and manual runs of `e2e.yml`, so its badge shows the
latest of those; badges of a private repository are only visible to its members anyway.

**Impact:** while the schedule is off, the E2E badge shows the latest manual run on `main`
or a skipped night.

### Q015-WORKERS-ON-PRIVATE-RUNNERS

**Question:** BG-17 runs four workers when `CI` is set, sized for four cores. Should CI
change it for private runners (2 CPUs, 8 GB)?

**Decision:** no change now; the first pull-request run decides (I006).

**Rationale:** the browsers wait on the dev server and on rendering as much as on the CPU,
and the 6.2 GB peak was measured under emulation, which adds memory. Changing the suite
without evidence would trade a measured configuration for a guess. The one crash seen
while implementing (R002) happened on a heavily loaded laptop and was absorbed by the
retry, as BG-17 Q019 intends.

**Impact:** if the run is slow, crashes pages or reports flaky tests (the 66-board axe
scans first), a follow-up lowers `workers` in `playwright.config.ts` (BG-17's file) with
the evidence.

### Q016-THE-FIRST-MANUAL-RUN

**Question:** `workflow_dispatch` needs the workflow on `main`. When can the first
nightly run happen?

**Decision:** after the pull request's first E2E run, GitHub's documentation says a
workflow that has run once can be dispatched against any branch through the API or the
CLI: `gh workflow run e2e.yml --ref conf/BG-18-e2e-nightly-workflow`. If GitHub refuses,
the first nightly runs from `main` after the merge (Actions > E2E > Run workflow).

**Rationale:** the ticket asks for one green nightly run; trying it on the branch finds a
problem before the merge.

**Impact:** a manual run on the branch writes that branch's cache only.
