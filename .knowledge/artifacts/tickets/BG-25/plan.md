# Implementation Plan: Contract export and TypeScript client generation

**File:** `.knowledge/artifacts/tickets/BG-25/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-25/spec.md`
**Task ID:** BG-25
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `conf/BG-25-contract-codegen` for the owner's
review

---

## Progress Summary

**Status:** Every P### step and K### checkpoint is done; the commit points wait for the
review, and will be squashed into a single BG-25 commit
**Last Updated:** 2026-12-24
**Completed Steps:** 17 / 17

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `conf/BG-25-contract-codegen`, created from `main` at `13d8cbd`
  ("feat(server): merge the REST API v1 and guest sessions (BG-23) (#34)").
- `uv sync` and `npm ci --prefix frontend`.
- New npm packages come from the public registry, released at least 14 days before
  2026-12-24 (spec Q006); no new Python package.
- BG-18 (#35: `ci.yml`, `dependabot.yml`, the `Makefile`, the daily workflow,
  `AGENTS.md`, `frontend/README.md`), BG-22 (#36: `main.py`, `api/app.py`, both
  `pyproject.toml` files, the server's README) and BG-31 (#37: `backend/ai`) are open:
  this ticket does not touch `main.py`, `api/` or `backend/ai/`, and places every shared
  edit away from their hunks (spec D004, R005).
- Experiments run in the session's scratchpad, never in the repository.

**Open questions (from spec Q###)**
- All decided in the spec. Q005 (response validation in the SDK; the drift check's
  paths through `GEN_API_INPUT` and `GEN_API_OUTPUT`), Q006 (the npm `overrides`), Q007
  (a TypeScript project of its own for the generated code), Q008 (only the ids are
  branded here) and Q011 (tolerant Zod objects) deserve the owner's confirmation.

**Risks (from spec R###)**
- **R001-GENERATOR-UPGRADES**: the exact pin (P007); the daily workflow says how to
  regenerate on a Dependabot branch (P016).
- **R002-EXACT-OPTIONAL-PROPERTY-TYPES**: the generated project (P009).
- **R003-TOLERANT-ZOD-OBJECTS**: the fixture test compares parsed values (P012).
- **R004-THE-APP-BEHIND-THE-EXPORT**: the no-child-process and warnings-as-errors tests
  (P004, P005).
- **R005-PARALLEL-SHARED-FILES**: the placements listed in P005, P008, P009, P013, P015
  and P016.
- **R006-FRAMEWORK-UPGRADES**: `uv.lock` in the contract filter (P015), the pytest drift
  test (P006).
- **R007-TRANSITIVE-ADVISORIES**: the overrides (P007).
- **R008-PLATFORM-DIFFERENCES**: output folder independence (P008); CI on Linux.

## 1. Implementation Strategy

- **Backend first, then the frontend, test first (Y415).** The export's pure parts, the
  command and its packaging, the committed contract; then the packages, the generator
  and the TypeScript project that checks its output; then the wire parser, the brands
  and the fixture test; then `make`, the drift evidence and CI; then the documents and
  the full validation.
- **Constraints.** ADR-006 (one source, one document, committed outputs, validation at
  the boundary, a drift check), ADR-002 (the export on top of the composition root;
  generated DTOs mapped in `src/shared`), ADR-005 (the messages).
- **No commits.** Everything stays uncommitted on `conf/BG-25-contract-codegen` for the
  owner's review; the commit points below are squashed into a single BG-25 commit after
  review.

## 1b. Related Documentation (Optional)

- Spec: `.knowledge/artifacts/tickets/BG-25/spec.md`
- Ticket: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-02-PLAYABLE-SLICE.md`
  (BG-25; BG-24 and BG-26 for the consumers)
- ADRs: `ADR-006-contract-codegen.md`, `ADR-005-real-time-protocol.md`,
  `ADR-002-layering-and-package-boundaries.md`
- BG-19's spec (Q014, R001) and BG-23's spec (Q011, M006, R007, I007); BG-14's spec (D005,
  Q009)
- Similar code: `backend/protocol/tests/test_schema.py` (fresh-process determinism),
  `backend/protocol/tests/test_protocol_fixtures.py` (a drift test),
  `frontend/src/fixtures/golden-fixtures.ts` (a fixture loader),
  `frontend/src/domain/theme/theme-schema.ts` (Zod issues to readable paths),
  `frontend/src/domain/board/checker-id.ts` (a branded id)

## 2. Requirements Traceability

- **F001-EXPORT-COMMAND**, **F003-CANONICAL-TEXT**: P003, P004
- **F002-CONTRACT-DOCUMENT**: P003 (the merge), P004 (the real document)
- **F016-IMPORT-CONTRACT**: P005
- **F015-PYTEST-DRIFT-TEST**: P006
- **F004-GENERATOR**, **F005-RUNTIME-DEPENDENCY**, **F006-RESPONSE-VALIDATION**: P007,
  P008
- **F010-TYPE-CHECKED-OUTPUT**, **F011-LINTERS-AND-COVERAGE**: P009
- **F012-WIRE-PARSER**: P010
- **F013-BRANDED-IDS**: P011, P012 (the fixtures' ids)
- **F014-FIXTURE-VALIDATION**: P012
- **F007-GEN-TYPES**, **F008-CHECK-TYPES**: P013, P014
- **F009-CI-JOB**: P015
- **F017-DOCS**: P016
- **N001** to **N008**: P004 and P005 (determinism, no side effects), P007 (supply
  chain), every step (types, layering, docstrings), P017 (coverage, CI cost, the full
  check)
- **E001** to **E011**: the U- and I-tests named in each step; E002, E004 to E006 also
  in P014
- **Deferred** (spec Out of Scope): the socket (BG-24), `WsClient`, `GameSession` and the
  domain message types (BG-26), `MoveGraph` (BG-27), board fixture schemas (Q014), the
  bot SDK (M3)

## 2b. Testing Strategy (High-Level)

- Every step starts with failing tests (Y415). The backend tests run the real app and the
  real protocol (Z303); the fresh-process test runs the installed command.
- The frontend tests parse the real golden fixtures with the generated schemas; broken
  copies are built in the test (Z300: they assert parse results, never internals).
- The drift check is proven by running it: green on the tree, red in a scratch copy with
  a changed model, a hand edit and an extra file (I008).
- Checkpoints: K001 after the backend, K002 after the generation, K003 after the wire
  layer, K004 at the end.

## 3. Implementation Steps (P###)

### Work Package: Set-up

- [x] **P001-BRANCH-AND-INSTALL**: create the branch and install the workspace
  - **Purpose**: a clean branch from `main` with every tool installed
  - **What to do**: `git switch -c conf/BG-25-contract-codegen`;
    `git log --oneline -2`; `uv sync`; `npm ci --prefix frontend`
  - **Implements**: D004
  - **Files affected**: none
  - **Code quality**: n/a
  - **Dependencies**: none
  - **Validation**: the top commit is `13d8cbd`; both installs succeed

- [x] **P002-SPEC-AND-PLAN**: write the spec and this plan
  - **Purpose**: decide every open point before the code (Q001 to Q015)
  - **What to do**: read the ticket, ADR-005, ADR-006, the contract and frontend rules,
    BG-19's and BG-23's specs; spike the generator in the scratchpad (outputs, options,
    the strict type check); write both documents
  - **Implements**: S001 to S007 (planning)
  - **Files affected**:
    - **W001**: `.knowledge/artifacts/tickets/BG-25/spec.md` (create)
    - **W002**: `.knowledge/artifacts/tickets/BG-25/plan.md` (create)
  - **Code quality**: n/a
  - **Dependencies**: P001
  - **Validation**: every Q### decided; every F### traced to a step

### Work Package: The export

- [x] **P003-EXPORT-PURE-PARTS**: the merge and the canonical text
  - **Purpose**: the two pure functions the command is made of
  - **What to do**: write U001 to U005 in `test_contracts.py`; see them fail (no module);
    write `contracts.py` with `SCHEMA_REF_TEMPLATE`, `DEFAULT_CONTRACT_PATH`,
    `ContractError`, `contract_document` (L001) and `render_document`
  - **Interface/contract notes**: A001, A003; `ContractError(ValueError)` names the
    schema or the field
  - **Implements**: F002 (merge), F003, C001, E002, E003
  - **Files affected**:
    - **W003**: `backend/server/src/backgammon_server/contracts.py` (create)
    - **W004**: `backend/server/tests/test_contracts.py` (create)
  - **Code quality**:
    - **Follows**: Y102, PY109 (`JsonValue`), PY111, PY302, PY400 to PY405, PY501, PY513
    - **Avoids**: Z113, PZ201
  - **Dependencies**: P002
  - **Validation**: U001 to U005;
    `uv run pytest backend/server/tests/test_contracts.py -q` (12 passed, the module's
    doctest included)

- [x] **P004-EXPORT-COMMAND**: the real document and the command
  - **Purpose**: `export-contracts` as a function first
  - **What to do**: write I001 and I002; see them fail; add `openapi_document` (A002) and
    `main` (A004): `argparse` with `prog="export-contracts"` and `[PATH]`, the folder
    check, the write, the summary line
  - **Interface/contract notes**: `main(argv=None) -> int`; exit 2 through
    `parser.error`; `Wrote <path>: <n> paths, <m> schemas.`
  - **Implements**: F001, F002, F003, E001, E007, N001, N002
  - **Files affected**: W003, W004 (modify)
  - **Code quality**:
    - **Follows**: Y100, Y406, PY101, PY513
    - **Avoids**: Z303 (the real app), Z300
  - **Dependencies**: P003
  - **Validation**: I001, I002; the module at 100% line and branch coverage

- [x] **P005-CONSOLE-SCRIPT-AND-LAYERS**: the installed command and its layer
  - **Purpose**: `uv run export-contracts`, and the export on top of the composition root
  - **What to do**: write I003 (fresh processes, two hash seeds, warnings as errors); see
    it fail (no script); add `[project.scripts]` to the server's `pyproject.toml`, after
    the deptry table (away from BG-22's edits); `uv sync`; change the layers contract to
    `contracts`, `main`, `api | infrastructure`, `application`; check `uv.lock`
  - **Implements**: F001, F016, N001, N002, C002
  - **Files affected**:
    - **W005**: `backend/server/pyproject.toml` (modify)
    - **W006**: `pyproject.toml` (modify: the layers contract only)
    - W004 (modify)
  - **Code quality**:
    - **Follows**: Y415, PY201
    - **Avoids**: Z200
  - **Dependencies**: P004
  - **Validation**: I003; `uv run lint-imports` (13 kept); the probe of P014 breaks the
    layers contract; `uv lock --check` (no change to `uv.lock`)

- [x] **P006-COMMITTED-CONTRACT**: `contracts/openapi.json`
  - **Purpose**: the committed document and its pytest drift test
  - **What to do**: write I004; see it fail (no file); run
    `uv run export-contracts contracts/openapi.json`; see it pass
  - **Implements**: F015, S001, M001, M002
  - **Files affected**:
    - **W007**: `contracts/openapi.json` (create, generated)
    - W004 (modify)
  - **Code quality**:
    - **Follows**: Y415
    - **Avoids**: Z303
  - **Dependencies**: P005
  - **Validation**: I004; `uv run pytest backend/server -q`

### Work Package: The generated client

- [x] **P007-PACKAGES**: the generator and TanStack Query
  - **Purpose**: the two packages, pinned, old enough, without advisories
  - **What to do**: `npm install --prefix frontend --save-exact --save-dev
    --min-release-age=14 @hey-api/openapi-ts`; `npm install --prefix frontend
    --save-exact --min-release-age=14 @tanstack/react-query`; check every added
    package's release date (`npm view <pkg> time --json`); add the scoped `overrides`;
    reinstall from the original lockfile so that npm applies them; `npm audit`
  - **Implements**: F004, F005, N003, D003
  - **Files affected**:
    - **W008**: `frontend/package.json` (modify)
    - **W009**: `frontend/package-lock.json` (modify)
  - **Code quality**:
    - **Follows**: the project's 14-day rule; exact pins
    - **Avoids**: Z113 (no other package)
  - **Dependencies**: P002
  - **Validation**: the lockfile diff adds only these packages and their dependencies;
    `npm audit` finds nothing; `npm ls cross-spawn js-yaml semver` is valid

- [x] **P008-GENERATOR-CONFIG**: the configuration and the first output
  - **Purpose**: the SDK, the Zod schemas and the Query options in the repository
  - **What to do**: write `openapi-ts.config.ts` (Q005); add `"gen:api": "openapi-ts
    --no-log-file"`; include the config in `tsconfig.node.json`; run `npm --prefix
    frontend run gen:api`; check that `GEN_API_INPUT` and `GEN_API_OUTPUT` redirect the
    generator and that the output does not depend on its folder
  - **Interface/contract notes**: C003, C004
  - **Implements**: F004, F005, F006, S002
  - **Files affected**:
    - **W010**: `frontend/openapi-ts.config.ts` (create)
    - **W011**: `frontend/tsconfig.node.json` (modify)
    - **W012**: `frontend/src/shared/api/generated/**` (create, generated)
    - W008 (modify)
  - **Code quality**:
    - **Follows**: TY106, TY109, TY405 (response validators)
    - **Avoids**: hand edits of the output
  - **Dependencies**: P006, P007
  - **Validation**: 18 files; no trailing whitespace and one final newline in each;
    `npm --prefix frontend run lint` (the config is linted, the output ignored)

- [x] **P009-TYPE-CHECK-PROJECT**: `tsc` checks the generated code; coverage skips it
  - **Purpose**: S006 without loosening the app
  - **What to do**: see `npm --prefix frontend run typecheck` fail on the output (the 12
    `exactOptionalPropertyTypes` errors); add `tsconfig.generated.json`; exclude the
    folder from `tsconfig.app.json` and reference the project there and in
    `tsconfig.json`; exclude the folder from Vitest's coverage
  - **Implements**: F010, F011, S006, C005
  - **Files affected**:
    - **W013**: `frontend/tsconfig.generated.json` (create)
    - **W014**: `frontend/tsconfig.app.json` (modify)
    - **W015**: `frontend/tsconfig.json` (modify)
    - **W016**: `frontend/vite.config.ts` (modify: the coverage exclusion)
  - **Code quality**:
    - **Follows**: TY100 (the app keeps every flag)
    - **Avoids**: `@ts-nocheck`, global loosening
  - **Dependencies**: P008
  - **Validation**: `npm --prefix frontend run typecheck` and `run build` pass; a misuse
    of a generated type in app code fails `tsc` (shown in a scratch copy, I009)

### Work Package: The wire layer and the fixtures

- [x] **P010-WIRE-PARSER**: `parseWire` and its issues
  - **Purpose**: the small typed wrapper BG-26 uses for every frame (Q012)
  - **What to do**: write `wire.test.ts` (U006); see it fail; write `wire.ts`
  - **Interface/contract notes**: A005, A006, M003, M004
  - **Implements**: F012, C006
  - **Files affected**:
    - **W017**: `frontend/src/shared/api/wire.ts` (create)
    - **W018**: `frontend/src/shared/api/wire.test.ts` (create)
  - **Code quality**:
    - **Follows**: TY101, TY300, TY403, TY405, TY605
    - **Avoids**: TZ100, TZ103
  - **Dependencies**: P009
  - **Validation**: U006; `npm --prefix frontend run test -- src/shared/api` (9 passed)

- [x] **P011-BRANDED-IDS**: the five brands
  - **Purpose**: TY107 for the ids every later mapping needs (Q008)
  - **What to do**: write `wire-ids.test.ts` (U007); see it fail; write `wire-ids.ts`
    and the barrel `index.ts`
  - **Interface/contract notes**: A007, A008, M005, V003
  - **Implements**: F013, C007, C008, E011
  - **Files affected**:
    - **W019**: `frontend/src/shared/api/wire-ids.ts` (create)
    - **W020**: `frontend/src/shared/api/wire-ids.test.ts` (create)
    - **W021**: `frontend/src/shared/api/index.ts` (create)
  - **Code quality**:
    - **Follows**: TY107, TY201, TY404
    - **Avoids**: TZ103
  - **Dependencies**: P010
  - **Validation**: U007 (52 passed)

- [x] **P012-FIXTURE-TEST**: the golden fixtures in Vitest
  - **Purpose**: AC 5
  - **What to do**: write `protocol-fixtures.test.ts` (I005 to I007); see it fail (no
    loader); write `src/fixtures/protocol-fixtures.ts`
  - **Interface/contract notes**: C009, M006
  - **Implements**: F013 (the fixtures' ids), F014, S005, E008 to E011
  - **Files affected**:
    - **W022**: `frontend/src/fixtures/protocol-fixtures.ts` (create)
    - **W023**: `frontend/src/shared/api/protocol-fixtures.test.ts` (create)
  - **Code quality**:
    - **Follows**: TY405, TY605, Y404
    - **Avoids**: Z300, Z303
  - **Dependencies**: P011
  - **Validation**: I005 to I007 (71 passed);
    `make lint-frontend typecheck-frontend test-frontend`

### Work Package: Make and CI

- [x] **P013-MAKE-TARGETS**: `make gen-types`, `make check-types`, `make check`
  - **Purpose**: one command to regenerate, one to check (Q009)
  - **What to do**: add the block after `typecheck-frontend` with its own `.PHONY` line
    (BG-18 rewrites the main one); add `check-types` to `check`; run `make gen-types`
    twice and `make check-types`
  - **Implements**: F007, F008, S003, C010
  - **Files affected**:
    - **W024**: `Makefile` (modify)
  - **Code quality**:
    - **Follows**: Y100 (export, generate, compare)
    - **Avoids**: writing in the tree from a check
  - **Dependencies**: P012
  - **Validation**: the SHA-256 of the 19 generated files is the same after a second
    `make gen-types`; `make check-types` prints that both are up to date and removes its
    temporary folder; `make help` lists both

- [x] **P014-DRIFT-EVIDENCE**: the drift check fails when it should
  - **Purpose**: I008, the evidence the ticket asks for
  - **What to do**: copy the worktree into the scratchpad (without `.venv`,
    `node_modules`, `.git` or caches); `uv sync` and `npm ci` there; add a field to a
    protocol model; run `make check-types` and the pytest drift test (both fail);
    restore, then hand-edit a generated file and add an extra one (both fail); probe the
    layers contract and the app's type check; record the outputs in the log
  - **Implements**: F008, F015, E002, E004 to E006
  - **Files affected**: none in the repository
  - **Code quality**: n/a
  - **Dependencies**: P013
  - **Validation**: the failing outputs, recorded below

- [x] **P015-CI-JOB**: the contract-drift job
  - **Purpose**: AC 4 (approved with the build plan)
  - **What to do**: add the `contracts` output and filter after `context`, the job after
    the `context` job, and `contracts` to `ci-ok`'s `needs`
  - **Implements**: F009, S004, C011
  - **Files affected**:
    - **W025**: `.github/workflows/ci.yml` (modify)
  - **Code quality**:
    - **Follows**: the workflow's style (same actions and versions as the other jobs);
      read-only token
    - **Avoids**: a second copy of the check's logic (the job runs `make check-types`)
  - **Dependencies**: P013
  - **Validation**: `uv run check-yaml .github/workflows/ci.yml`; the filter's inner
    YAML parses; the job's commands (`uv sync --locked`, `npm ci --prefix frontend`,
    `make check-types`) pass locally in order

### Work Package: Documents and validation

- [x] **P016-DOCS**: how to regenerate, and where everything is
  - **Purpose**: F017, the DoD
  - **What to do**: the daily workflow (two table rows, the "arrive later" row removed,
    a section); `frontend/README.md`; `AGENTS.md`; the Wire protocol overview, its index
    entry and the REST page; `contracts/README.md`; `.claude/rules/contracts.md`; the
    server's README
  - **Implements**: F017, S007, Q015
  - **Files affected**:
    - **W026**: `.knowledge/00-getting-started/03-daily-workflow.md` (modify)
    - **W027**: `frontend/README.md` (modify)
    - **W028**: `AGENTS.md` (modify)
    - **W029**: `.knowledge/02-protocol/01-overview.md` (modify)
    - **W030**: `.knowledge/02-protocol/04-rest-api.md` (modify)
    - **W031**: `contracts/README.md` (modify)
    - **W032**: `.claude/rules/contracts.md` (modify)
    - **W033**: `backend/server/README.md` (modify)
    - **W034**: `.knowledge/02-protocol/index.md` (modify: the overview's description)
  - **Code quality**:
    - **Follows**: the knowledge-docs rules (one H1, links within the folder only, the
      index entry kept in step)
    - **Avoids**: editing near BG-18's and BG-22's hunks
  - **Dependencies**: P015
  - **Validation**: `make docs`

- [x] **P017-FULL-VALIDATION**: everything green
  - **Purpose**: I010 and the DoD
  - **What to do**: `make check`; `make gen-types` twice and compare checksums;
    `make check-types`; `make docs`; `uv run lint-imports`;
    `uv run pre-commit run --files <W001 to W034>`; `make test-properties`; fill in the
    log
  - **Implements**: S007, N006, N007
  - **Files affected**: W002 (the log)
  - **Code quality**: n/a
  - **Dependencies**: P016
  - **Validation**: every command passes; results below

## 4. File Change Summary (W###)

- [x] **W001**: `.knowledge/artifacts/tickets/BG-25/spec.md` — Create — the spec — P002
- [x] **W002**: `.knowledge/artifacts/tickets/BG-25/plan.md` — Create — this plan — P002,
  P017
- [x] **W003**: `backend/server/src/backgammon_server/contracts.py` — Create — the export
  (C001) — P003, P004
- [x] **W004**: `backend/server/tests/test_contracts.py` — Create — U001 to U005, I001 to
  I004 (27 tests) — P003 to P006
- [x] **W005**: `backend/server/pyproject.toml` — Modify — the console script (C002) —
  P005
- [x] **W006**: `pyproject.toml` — Modify — the layers contract (F016) — P005
- [x] **W007**: `contracts/openapi.json` — Create, generated — the contract (M001), 63,681
  bytes — P006
- [x] **W008**: `frontend/package.json` — Modify — the packages, the overrides, `gen:api`
  — P007, P008
- [x] **W009**: `frontend/package-lock.json` — Modify — 42 packages added — P007
- [x] **W010**: `frontend/openapi-ts.config.ts` — Create — the generator's configuration
  (C003) — P008
- [x] **W011**: `frontend/tsconfig.node.json` — Modify — includes the configuration — P008
- [x] **W012**: `frontend/src/shared/api/generated/**` — Create, generated — the client
  (C004), 18 files, 111,144 bytes — P008
- [x] **W013**: `frontend/tsconfig.generated.json` — Create — the generated project (C005)
  — P009
- [x] **W014**: `frontend/tsconfig.app.json` — Modify — exclude and reference — P009
- [x] **W015**: `frontend/tsconfig.json` — Modify — one more reference — P009
- [x] **W016**: `frontend/vite.config.ts` — Modify — the coverage exclusion — P009
- [x] **W017**: `frontend/src/shared/api/wire.ts` — Create — `parseWire` (C006) — P010
- [x] **W018**: `frontend/src/shared/api/wire.test.ts` — Create — U006 — P010
- [x] **W019**: `frontend/src/shared/api/wire-ids.ts` — Create — the brands (C007) — P011
- [x] **W020**: `frontend/src/shared/api/wire-ids.test.ts` — Create — U007 — P011
- [x] **W021**: `frontend/src/shared/api/index.ts` — Create — the barrel (C008) — P011
- [x] **W022**: `frontend/src/fixtures/protocol-fixtures.ts` — Create — the loader (C009)
  — P012
- [x] **W023**: `frontend/src/shared/api/protocol-fixtures.test.ts` — Create — I005 to
  I007 — P012
- [x] **W024**: `Makefile` — Modify — `gen-types`, `check-types`, `check` (C010) — P013
- [x] **W025**: `.github/workflows/ci.yml` — Modify — the contract job (C011) — P015
- [x] **W026** to **W034**: the documents of P016 — Modify — P016

## 5. Integration Points (G###) (Optional)

- **G001-BG-24-MESSAGES**: a new message of an existing union reaches the document and
  the client with `make gen-types`; a new top-level type joins
  `backgammon_protocol.schema._ROOTS` first; a REST body never gets a default (spec
  Q002).
- **G002-BG-26-CLIENT**: `WsClient` parses frames with `parseWire(zServerMessage, …)`
  and brands ids with `wire-ids.ts`; REST goes through the generated SDK or Query
  options, whose responses are already validated; the cookie needs no `auth` (spec
  Q005, Q008, Q012).
- **G003-BG-27-GRAPHS**: `zPlayGraphView` parses the graphs of `play-graphs.json` and of
  `decision_required` (spec Q014).

## 6. Testing Checkpoints (K###)

- [x] **K001-BACKEND**: after P006 — `uv run pytest backend/server -q`,
  `make typecheck-backend`, `make lint-backend` — U001 to U005, I001 to I004
- [x] **K002-GENERATION**: after P009 — `make typecheck-frontend lint-frontend`,
  `npm --prefix frontend run build` — S002, S006
- [x] **K003-WIRE-LAYER**: after P012 — `make lint-frontend typecheck-frontend
  test-frontend` — U006, U007, I005 to I007
- [x] **K004-FULL**: after P017 — every command of I010 — S001 to S007

## 7. Commit Points (X###)

Commits wait for the owner: this run leaves every change uncommitted on
`conf/BG-25-contract-codegen`, and the owner commits one commit per ticket after
review.

- [ ] **X001-SPEC-AND-PLAN**: the spec and the plan (squashed into a single BG-25 commit
  after review)
  - **After step**: P002
  - **Includes files**: W001, W002
  - **Message template**: `docs: add the BG-25 spec and plan (BG-25)`
- [ ] **X002-EXPORT**: the export, its command, its layer and the committed contract
  (squashed into a single BG-25 commit after review)
  - **After step**: P006
  - **Includes files**: W003 to W007
  - **Message template**: `feat(server): export the wire contract to contracts/openapi.json (BG-25)`
- [ ] **X003-CLIENT**: the packages, the generator, the generated client and its type
  check, the wire layer and the fixture test (squashed into a single BG-25 commit after
  review)
  - **After step**: P012
  - **Includes files**: W008 to W023
  - **Message template**: `feat(frontend): generate the TypeScript client from the contract (BG-25)`
- [ ] **X004-MAKE-CI-DOCS**: the targets, the CI job and the documents (squashed into a
  single BG-25 commit after review)
  - **After step**: P016
  - **Includes files**: W024 to W034
  - **Message template**: `ci: check the contract and the generated client for drift (BG-25)`

Suggested message for the single commit:
`build(contracts): export the contract and generate the TypeScript client (BG-25)`.

## 8. Final Validation & Acceptance

- Functional validation: F001 to F017 (P003 to P016)
- Non-functional validation: N001 to N008 (P004, P005, P007, P017)
- Edge cases: E001 to E011 (the tests named in each step; E002, E004 to E006 in P014)
- Manual testing steps: regenerate twice and confirm there is no difference (P013); the
  drift check failing in a scratch copy (P014)
- Acceptance criteria: S001 to S007

## 9. Rollback Plan

- Safe stop points: X002 (the export alone is harmless), X003, X004
- Revert procedure: the changes are uncommitted; discarding the branch's working tree
  restores `main`. After a merge, reverting the single commit removes the export, the
  generated files, the targets and the job together; nothing else depends on them until
  BG-26.

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- None left open: the spec was updated where the implementation taught something (the
  summary line counts paths; the drift check's environment variables; no deeply
  read-only output type; the REST-default finding under E002 and Q002).

## Lessons Learned

- **The generator's `--input` and `--output` flags replace the whole `output` object.**
  With them, the header line and `tsConfigPath: null` were lost, so a check built on
  them would always fail. The configuration reads `GEN_API_INPUT` and `GEN_API_OUTPUT`
  instead, and the output was compared byte for byte across folders: identical.
- **The bundled client does not compile with `exactOptionalPropertyTypes`** (12 errors,
  TS2379 and TS2375, in `client/` and `core/`), whatever tsconfig the generator reads.
  A referenced project with declarations only keeps the app's flag (P009).
- **FastAPI leaves `"default": null` out of its schema copies.** A REST body's field
  with a default makes the served document and the protocol's export differ; the export
  refuses it (E002). The protocol's no-default rule keeps them identical.
- **npm applies new `overrides` to nested packages only when it resolves them anew.**
  After the first install, `npm install` left the old nested `cross-spawn` and `js-yaml`
  in place ("invalid" in `npm ls`); reinstalling from the original lockfile, with the
  overrides already in `package.json`, applied them and deduplicated the tree.
- **uv finds a workspace member in `backend/__pycache__` outside a git checkout.** In a
  scratch copy without `.git`, a `__pycache__` folder left by pytest broke `uv run`; the
  copy for the evidence excluded caches and set `PYTHONDONTWRITEBYTECODE=1`.

## Key Decisions and Deviations From Plan

- **P007 ran during the spike**, before P003, to have the generator to experiment with;
  its validation is unchanged.
- **P008: environment variables, not CLI flags**, for the drift check (lesson above;
  spec Q005, C003, L002).
- **P010: `WireData<T>` was dropped.** A generic `T` is not assignable to a conditional,
  deeply read-only mapped type without a cast, which TZ103 rules out; the value keeps the
  generated type, and BG-26's domain types carry TY300 (spec Q012).
- **P011: the brand tests use literal ids in the fixtures' formats**, and the fixture
  test (P012) maps the ids of real fixtures, so `wire-ids.test.ts` does not depend on the
  loader.
- **The summary line counts paths, not operations**: the count needs no narrowing of the
  path items, and BG-23's five paths have one operation each.
- **The npm `overrides`** (spec Q006) were not in the task's expectations: they keep
  `npm audit` at zero, as it was before the generator arrived.

## Validation Results

All commands ran on 2026-12-24 from the worktree, on `conf/BG-25-contract-codegen`.

| Command | Result |
|---|---|
| `make check` | Pass: ruff, formatting (272 files), 13 import contracts kept, deptry (4 packages), mypy strict (engine 59 files, ai 21, protocol 31, server 69, the shared conftest), 2,725 backend tests at 100% line and branch coverage (3,749 statements, 700 branches; the engine at 100%), 1,316 frontend tests in 48 files, 170 context files, and `make check-types` up to date |
| `make gen-types` twice | The SHA-256 of `contracts/openapi.json` and the 18 generated files is identical after the second run |
| `make check-types` | "The contract and the generated client are up to date."; its temporary folder is gone afterwards |
| `make docs` | Pass with warnings as errors; the overview's new section and `backgammon_server.contracts` in the API reference build |
| `uv run lint-imports` | 13 kept, 0 broken |
| `uv run pre-commit run --files <W001 to W034>` | Every hook passes on the 51 files (the 18 generated ones included: no trailing whitespace, one final newline each); the context hook has no file to check |
| `make test-properties` | Pass: 2,725 tests at 2,000 examples per property, 309 s on a loaded machine |
| `npm --prefix frontend run build` | Pass; the bundle does not change (nothing imports the client yet) |
| `npm audit --prefix frontend` | 0 vulnerabilities |
| `uv lock --check`, `uv sync --locked` | The lock matches; `[project.scripts]` changes nothing in `uv.lock` |

- **New tests**: 27 in `test_contracts.py` (12 pure, 7 on the real document, 6 on the
  command, 2 in fresh processes, and the committed contract), 132 in Vitest (9 for
  `parseWire`, 52 for the brands, 71 for the fixtures: 48 fixtures, 6 checks of the file
  and the unions, 14 broken copies, 3 variants that still parse).
- **Coverage**: `backgammon_server.contracts` 100% line and branch; `wire.ts`,
  `wire-ids.ts` and `index.ts` 100% of lines, branches, functions and statements; the
  generated folder is excluded.
- **Packages** (spec Q006): `@hey-api/openapi-ts` 0.99.0 (2026-06-22, dev),
  `@tanstack/react-query` 5.108.7 (2026-12-08) with `@tanstack/query-core` 5.108.7
  (2026-12-08); 42 packages added in all, every one released by 2026-12-08; the only
  other lockfile change is `@types/react` and `csstype` moving from `dev` to
  `devOptional`.

### The drift check, failing (P014)

In a scratch copy of the worktree (`rsync` without `.git`, `.venv`, `node_modules` and
caches, then `uv sync` and `npm ci` there), with a baseline `make check-types` green:

1. **A field added to a protocol model.** `PresenceMessage` gained `spectators: int |
   None`. `make check-types` exited 2 (the recipe 1) and printed:

   ```text
   --- contracts/openapi.json
   +++ $TMP/openapi.json
   @@ -1302,6 +1302,18 @@
   +          "spectators": {
   +            "anyOf": [ { "type": "integer" }, { "type": "null" } ],
   +            "description": "How many spectators watch (a deliberate drift, in a scratch copy).",
   +            "title": "Spectators"
   +          },
   @@ -1315,7 +1327,8 @@
   -          "black"
   +          "black",
   +          "spectators"
   diff -ru frontend/src/shared/api/generated/types.gen.ts $TMP/generated/types.gen.ts
   +    spectators: number | null;
   diff -ru frontend/src/shared/api/generated/zod.gen.ts $TMP/generated/zod.gen.ts
   +    spectators: z.int().nullable(),
   Contract drift: contracts/openapi.json or frontend/src/shared/api/generated is not what the sources generate (diff above: - committed, + regenerated). Run make gen-types and commit the result; never edit these files by hand (ADR-006).
   make: *** [check-types] Error 1
   ```

   (abridged: the JSON lines of the `anyOf` are on separate lines in the output). The
   pytest drift test failed too: `AssertionError: contracts/openapi.json is out of date:
   run make gen-types and commit the contract with the regenerated client`.
2. **A hand edit and a stale file** (in a second clean copy): a comment appended to
   `zod.gen.ts` and a new `stale.gen.ts` made `make check-types` fail with `Only in
   frontend/src/shared/api/generated: stale.gen.ts`, the diff `-// a hand edit`, and the
   same message.
3. **A REST field with a default**: `HealthResponse` gained `uptime_seconds: int | None
   = None`; the export stopped with `ContractError: the REST document and the protocol
   define the schema HealthResponse differently` (FastAPI's copy has no `"default":
   null`).
4. **The layers contract**: `main.py` importing `backgammon_server.contracts` broke it:
   `backgammon_server.main is not allowed to import backgammon_server.contracts`.
5. **The app's type check**: a file in `src/shared/api` calling `loadMatch({ path: {
   matchId: "m-1" } })` and giving `CreateGuestSessionData` an explicit `body:
   undefined` failed `tsc` with TS2561 and TS2375 (`exactOptionalPropertyTypes: true`),
   so the app reads the generated declarations with its own options.

No file of the repository was changed by these probes.
