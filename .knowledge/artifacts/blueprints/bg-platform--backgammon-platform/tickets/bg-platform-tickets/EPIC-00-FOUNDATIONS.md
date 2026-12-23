# EPIC-00-FOUNDATIONS: M0 Foundations

**Epic Details:**
Turn the repository from an unrelated ML-forecasting template into a clean, documented
monorepo: one toolchain per language, one Makefile, a CI pipeline with a single required
check, a docs site that fails on warnings, and the process documents (PRD, blueprint,
ADR-001 to ADR-006, tickets). Everything in M0 lands on `conf/BG-1-foundations`: BG-1 is the
umbrella and BG-2 to BG-6 are its subtasks.

- **Scope:** documents (BG-2); repository reset, agent configuration and hygiene (BG-3);
  Python workspace (BG-4); frontend skeleton (BG-5); Makefile, CI, docs and README (BG-6).
- **Done when:** on a fresh clone, `make setup check docs validate-context` passes, and CI is
  green.

| Key | Title | Type | Effort | Branch |
|---|---|---|---|---|
| BG-1 | M0 foundations umbrella: clean monorepo baseline | Task | Low | `conf/BG-1-foundations` |
| BG-2 | Product and architecture documents for M0 | Subtask | Medium | `conf/BG-1-foundations` |
| BG-3 | Repository reset, agent configuration and hygiene files | Subtask | Medium | `conf/BG-1-foundations` |
| BG-4 | Python uv workspace and engine skeleton | Subtask | Medium | `conf/BG-1-foundations` |
| BG-5 | Frontend skeleton with strict TypeScript | Subtask | Medium | `conf/BG-1-foundations` |
| BG-6 | Makefile, CI workflows, docs skeleton and README | Subtask | High | `conf/BG-1-foundations` |

- [ ] **BG-1: M0 foundations umbrella: clean monorepo baseline**

**Issue Type:** Task

**Summary:** M0 foundations umbrella: clean monorepo baseline

**Effort Estimate:** Low (for reference only; the work sits in the subtasks)

**Labels:** m0, platform, infrastructure

**Parent Epic:** EPIC-00-FOUNDATIONS (M0 Foundations)

**Milestone / Lane:** M0 Foundations / Platform lane

**Branch:** `conf/BG-1-foundations` (in progress; shared by BG-2 to BG-6)

**Description:**
Umbrella ticket for milestone M0. It owns the branch, the pull request that lands M0 and the
final verification on a fresh clone; the work itself is split into the subtasks BG-2 to
BG-6, all delivered on the same branch. Closing it means the repository is a clean,
documented monorepo that every later milestone can build on.

**Acceptance Criteria:**
- [ ] BG-2, BG-3, BG-4, BG-5 and BG-6 are done
- [ ] On a fresh clone, `make setup check docs validate-context` passes
- [ ] The pull request from `conf/BG-1-foundations` shows a green `ci-ok` check
- [ ] No ML-template code or configuration remains in the tree
- [ ] `AGENTS.md` records `PROJECT_KEY: BG`; once the owner approves, GitHub Issues is
  enabled and these tickets are created there, with their `BG-<n>` keys in the titles
- [ ] `ci-ok` is set as the required check on `main` (a repository setting that needs the
  owner's OK)

**Technical Details:**

**Packages and Paths:**
- The whole repository; see the subtasks for the files each one owns.

**Dependencies:**
- Blocks: EPIC-01-ENGINE-BOARD as a whole; directly BG-13 (the other M1 tickets list the
  subtask they need)
- Is Blocked By: BG-2, BG-3, BG-4, BG-5, BG-6 (its subtasks; the umbrella closes when they
  are done)
- Related To: the build plan approved on 2026-12-23

**Testing Requirements:**
- Unit Tests: the smoke tests from BG-4 and BG-5
- Integration Tests: `make check` (lint, type checks, tests, context validation) and
  `make docs`
- E2E Tests: none; Playwright arrives in M1 (BG-17)
- Manual Testing: clone into an empty directory, run `make setup check docs validate-context`,
  and check the CI run on the pull request

**Related Sections from Blueprint:**
- Implementation Phases > Phase 1: M0 Foundations
- Major Components > Component 11: Tooling, CI, Containers and Docs
- PRD: FR-501, FR-502, FR-503, SM-01, US-29

**Implementation Notes:**
- M0 is executed straight from the approved build plan, so its subtasks have no separate
  `/spec` and `/plan`; from M1 on, every ticket goes through `/spec`, `/plan` and
  `/implement`.
- The CI and workflow changes in the build plan are approved with it (`AGENTS.md` otherwise
  requires approval for pipeline changes).
- Commits follow Conventional Commits; the commit-msg hook checks them.

**Definition of Done:**
- [ ] All subtasks done and checked off
- [ ] Pull request reviewed and merged, with Conventional Commits
- [ ] `make setup check docs validate-context` passes on a fresh clone
- [ ] `ci-ok` is green
- [ ] Documentation updated (README, `AGENTS.md`, `.knowledge/index.md`)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-2: Product and architecture documents for M0**

**Issue Type:** Subtask

**Summary:** Product and architecture documents for M0

**Effort Estimate:** Medium (for reference only)

**Labels:** m0, platform, docs, architecture

**Parent Epic:** EPIC-00-FOUNDATIONS (M0 Foundations)

**Parent Task:** BG-1

**Milestone / Lane:** M0 Foundations / Platform lane

**Branch:** `conf/BG-1-foundations` (shared with BG-1)

**Description:**
Write the documents the rest of the project hangs on: the PRD, the blueprint, ADR-001 to
ADR-006, the architecture overview, the getting-started chapter, and the tickets for M0 to
M2. Add the PRD template the prd skill expects and point the skill at it. These documents
turn the approved build plan into the repository's own source of truth.

**Acceptance Criteria:**
- [ ] `.claude/skills/prd/PRD-TEMPLATE.md` exists and the prd skill refers to it
- [ ] The PRD at `.knowledge/artifacts/requirements/backgammon-platform-prd.md` fills every
  template section
- [ ] The blueprint at `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md`
  has `status: approved`
- [ ] ADR-001 to ADR-006 exist in `.knowledge/artifacts/architecture/` and follow the ADR
  template
- [ ] `.knowledge/artifacts/architecture/architecture.md` is filled in: system context,
  components, data flows, runtime view, non-functional requirements and links to the ADRs
- [ ] The `.knowledge/00-getting-started/` chapter exists with its `index.md` and is listed
  in `.knowledge/index.md`
- [ ] The M0 to M2 tickets exist under the blueprint's `tickets/` folder, in the
  blueprint-to-tickets layout
- [ ] Every page the docs site mirrors builds with `make docs`: one H1, no skipped heading
  levels, Markdown links only within the same folder, Mermaid in fenced blocks

**Technical Details:**

**Packages and Paths:**
- `.knowledge/artifacts/requirements/`, `.knowledge/artifacts/blueprints/`,
  `.knowledge/artifacts/architecture/`
- `.knowledge/00-getting-started/`, `.knowledge/index.md`
- `.claude/skills/prd/`

**Dependencies:**
- Blocks: BG-1
- Is Blocked By: none
- Related To: BG-3 (`AGENTS.md` points to these documents), BG-6 (the docs build mirrors the
  architecture and getting-started pages)

**Testing Requirements:**
- Unit Tests: none
- Integration Tests: `make docs` and `make validate-context` pass
- E2E Tests: none
- Manual Testing: read-through; every ADR the blueprint and the tickets mention exists or is
  listed as planned

**Related Sections from Blueprint:**
- Business Context Reference
- Technical Decisions > Decisions 1 to 6
- Related Documentation

**Implementation Notes:**
- Follow the prd, blueprint, adr and blueprint-to-tickets skills, and
  `.claude/rules/knowledge-docs.md`.
- The rationale cites the build plan and the ADRs; decisions that are not settled are listed
  as open questions rather than invented.
- Write ADRs one decision each; an accepted ADR is superseded, never rewritten.

**Definition of Done:**
- [ ] Delivered in the BG-1 pull request, with Conventional Commits
- [ ] `make docs` and `make validate-context` pass
- [ ] Indexes updated (`.knowledge/index.md`, chapter index)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-3: Repository reset, agent configuration and hygiene files**

**Issue Type:** Subtask

**Summary:** Repository reset, agent configuration and hygiene files

**Effort Estimate:** Medium (for reference only)

**Labels:** m0, platform, infrastructure, tooling, security

**Parent Epic:** EPIC-00-FOUNDATIONS (M0 Foundations)

**Parent Task:** BG-1

**Milestone / Lane:** M0 Foundations / Platform lane

**Branch:** `conf/BG-1-foundations` (shared with BG-1)

**Description:**
Remove the forecasting template, which nothing in the platform reuses, and reset the agent
configuration so it describes the new stack instead of contradicting it. Add the hygiene
files a public repository needs: ignore rules, editor settings, attributes, pre-commit hooks,
an environment template, a license and the contribution and security policies.

**Acceptance Criteria:**
- [ ] Deleted: `workflows/`, `schema/`, `config/`, `config_workflow/`, `core_modules/`,
  `app/`, the template `pyproject.toml`, `poetry.lock` and `poetry.toml`; locally also the
  untracked `artefacts/`, `tests/`, `.venv` and `.pytest_cache` (clean-up approved with the
  build plan)
- [ ] `Claude.md` renamed to `CLAUDE.md` with a case-only `git mv`, importing `AGENTS.md`
- [ ] The stale `.claude/rules` file replaced by a `.claude/rules/` directory of short,
  path-scoped rules: backend, frontend, contracts, knowledge-docs
- [ ] `AGENTS.md` rewritten: stack, tree, `make` commands, ruff and mypy, Node 24 LTS,
  PostgreSQL, coverage per area, `PROJECT_KEY`, contract and boundary rules, reST
  docstrings
- [ ] The stale `docs/src/content/...` links fixed in `.knowledge/artifacts/README.md` and
  in the context tools
- [ ] `.gitignore` split into root, backend and frontend files, without the root `lib/` rule
  that would hide frontend code
- [ ] `.editorconfig`, `.gitattributes`, `.pre-commit-config.yaml` (local hooks only,
  including private-key detection and a Conventional Commits check), `.env.example`,
  `LICENSE` (MIT unless the owner prefers another), `CONTRIBUTING.md` and `SECURITY.md`
  exist

**Technical Details:**

**Packages and Paths:**
- Repository root, `.claude/rules/`, `.claude/tools/context/`, `.knowledge/artifacts/README.md`

**Dependencies:**
- Blocks: BG-1, BG-4, BG-5 (the new root `pyproject.toml` replaces the template one)
- Is Blocked By: none
- Related To: BG-2, BG-6

**Testing Requirements:**
- Unit Tests: none
- Integration Tests: the pre-commit hooks pass on all files
- E2E Tests: none
- Manual Testing: `git ls-files` lists no template paths; a search for `docs/src/content`
  finds nothing; `CLAUDE.md` loads `AGENTS.md` in Claude Code

**Related Sections from Blueprint:**
- Major Components > Component 11: Tooling, CI, Containers and Docs
- Technical Decisions > Decision 1: Toolchain and Workspace
- PRD: FR-602, OQ-02 (license)

**Implementation Notes:**
- Y310-REMOVE-DEAD-CODE: the template goes entirely; git history keeps it.
- Pre-commit runs only tools pinned by `uv.lock` or `frontend/package-lock.json` (ADR-001).
- The license is MIT unless the owner says otherwise (PRD OQ-02).

**Definition of Done:**
- [ ] Delivered in the BG-1 pull request, with Conventional Commits
- [ ] Pre-commit hooks and `make validate-context` pass
- [ ] Documentation updated (`AGENTS.md`, `CONTRIBUTING.md`)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-4: Python uv workspace and engine skeleton**

**Issue Type:** Subtask

**Summary:** Python uv workspace and engine skeleton

**Effort Estimate:** Medium (for reference only)

**Labels:** m0, platform, backend, tooling

**Parent Epic:** EPIC-00-FOUNDATIONS (M0 Foundations)

**Parent Task:** BG-1

**Milestone / Lane:** M0 Foundations / Platform lane

**Branch:** `conf/BG-1-foundations` (shared with BG-1)

**Description:**
Create the uv workspace root and its first member, `backgammon_engine`, as a skeleton with a
smoke test (ADR-001, ADR-002). Every later Python package plugs into the same shared
configuration, so the quality gates exist before any rules code is written.

**Acceptance Criteria:**
- [ ] The root `pyproject.toml` is a virtual workspace root: members `backend/*` (and `sdk/*`
  once the SDKs exist), shared configuration for ruff (88 columns, Python 3.13), mypy strict,
  pytest with branch coverage, import-linter and deptry, and a `dev` dependency group, so a
  plain `uv sync` installs every tool
- [ ] `.python-version` pins 3.13 and `uv.lock` is committed
- [ ] `backend/engine` has its own `pyproject.toml` with zero runtime dependencies, a
  `src/backgammon_engine/` package with a module docstring and `py.typed`, and a smoke test
  in `tests/`
- [ ] An import-linter contract forbids the engine from importing frameworks and third-party
  libraries (FastAPI, Starlette, Pydantic, SQLAlchemy, httpx, numpy, Anthropic)
- [ ] `make lint-backend`, `make typecheck-backend` and `make test-backend` pass, with the
  90% backend coverage gate

**Technical Details:**

**Packages and Paths:**
- `pyproject.toml`, `.python-version`, `uv.lock`
- `backend/engine/` (`pyproject.toml`, `src/backgammon_engine/`, `tests/`)

**Dependencies:**
- Blocks: BG-1, BG-6, BG-7
- Is Blocked By: BG-3
- Related To: BG-5

**Testing Requirements:**
- Unit Tests: the smoke test imports the package and checks its metadata
- Integration Tests: `uv sync --locked` on a clean machine; `uv run lint-imports`
- E2E Tests: none
- Manual Testing: none

**Related Sections from Blueprint:**
- Architecture Overview > Package Boundaries
- Technical Decisions > Decision 1 and Decision 2
- PRD: FR-501, FR-509

**Implementation Notes:**
- PY118-STRICT-MODE, PY406-LINE-LENGTH, PY400-RST-DOCSTRINGS, PY402-MODULE-DOCSTRINGS.
- Y108-COUPLING: each package declares only the dependencies it imports; deptry enforces it.

**Definition of Done:**
- [ ] Delivered in the BG-1 pull request, with Conventional Commits
- [ ] Tests written and passing
- [ ] `make lint-backend`, `make typecheck-backend` and `make test-backend` pass
- [ ] Documentation updated (`backend/engine/README.md`)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-5: Frontend skeleton with strict TypeScript**

**Issue Type:** Subtask

**Summary:** Frontend skeleton with strict TypeScript

**Effort Estimate:** Medium (for reference only)

**Labels:** m0, platform, frontend, tooling

**Parent Epic:** EPIC-00-FOUNDATIONS (M0 Foundations)

**Parent Task:** BG-1

**Milestone / Lane:** M0 Foundations / Platform lane

**Branch:** `conf/BG-1-foundations` (shared with BG-1)

**Description:**
Set up a Vite and React 19 app in `frontend/` with strict TypeScript, ESLint, Prettier and
Vitest, plus a smoke test. The layering rules for `app`, `features`, `shared` and `domain`
are configured from the start, so the M1 board work begins inside the boundaries it must
respect.

**Acceptance Criteria:**
- [ ] `frontend/` builds with Vite, and `make dev` serves it on `http://localhost:3000`
- [ ] TypeScript is strict, with `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes` and
  `erasableSyntaxOnly`; the React Compiler is enabled
- [ ] The ESLint flat config uses typescript-eslint strict type-checked rules, react-hooks,
  jsx-a11y and boundaries, with no warnings allowed; Prettier formats at 88 columns
- [ ] The boundaries rules make imports flow `app` → `features` → `shared` → `domain`, with
  features reachable only through their `index.ts`
- [ ] A Vitest smoke test passes; `make lint-frontend`, `make typecheck-frontend` and
  `make test-frontend` pass
- [ ] `.node-version` pins Node 24 LTS; dependencies use exact versions;
  `frontend/package-lock.json` is committed

**Technical Details:**

**Packages and Paths:**
- `frontend/` (`package.json`, `vite.config.ts`, `tsconfig*.json`, `eslint.config.js`,
  `src/`), `.node-version`

**Frontend Components (if any):**
- Component Name: `App` (placeholder shell)
- Props: none
- State: none
- Styling: global stylesheet; Tailwind v4 and theme tokens arrive in M1 (BG-16)

**Dependencies:**
- Blocks: BG-1, BG-6, BG-14, BG-16
- Is Blocked By: BG-3
- Related To: BG-4

**Testing Requirements:**
- Unit Tests: the smoke test renders the app shell
- Integration Tests: `npm ci --prefix frontend` and the production build succeed
- E2E Tests: none
- Manual Testing: `make dev` and open `http://localhost:3000`

**Related Sections from Blueprint:**
- Major Components > Component 10: Frontend SPA
- Architecture Overview > Package Boundaries (frontend layers)
- PRD: FR-501

**Implementation Notes:**
- TY100-STRICT-MODE, TY204-DEPENDENCY-DIRECTION, TY201-EXPLICIT-EXPORTS (no default exports
  in `src/`).
- Generated code under `src/shared/api/generated/` is ignored by the linters from the start.

**Definition of Done:**
- [ ] Delivered in the BG-1 pull request, with Conventional Commits
- [ ] Tests written and passing
- [ ] `make lint-frontend`, `make typecheck-frontend` and `make test-frontend` pass
- [ ] Documentation updated (`frontend/README.md`)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-6: Makefile, CI workflows, docs skeleton and README**

**Issue Type:** Subtask

**Summary:** Makefile, CI workflows, docs skeleton and README

**Effort Estimate:** High (for reference only)

**Labels:** m0, platform, ci, docs, tooling

**Parent Epic:** EPIC-00-FOUNDATIONS (M0 Foundations)

**Parent Task:** BG-1

**Milestone / Lane:** M0 Foundations / Platform lane

**Branch:** `conf/BG-1-foundations` (shared with BG-1)

**Description:**
Wire everything to one Makefile, one required CI check and a docs site that fails on
warnings, and give the README its skeleton. People, agents, git hooks and CI then all run
the same commands.

**Acceptance Criteria:**
- [ ] The Makefile works with GNU Make 3.81 and provides `make help`, `make setup`,
  `make dev`, `make check`, `make test`, `make test-backend`, `make test-frontend`,
  `make lint`, `make format`, `make typecheck`, `make docs`, `make docs-serve`,
  `make validate-context` (reusing `.claude/tools/context/validate_context.py`) and
  `make clean`
- [ ] `make check` runs lint, type checks, tests and context validation
- [ ] `.github/workflows/ci.yml` has path-filtered backend, frontend and context-validation
  jobs rolled up into one `ci-ok` check; the context job installs `libxml2-utils` for
  `xmllint`; the contract-drift job is added with code generation in BG-25
- [ ] `.github/workflows/docs.yml` builds Sphinx and publishes to GitHub Pages, replacing
  `pages.yml`; `.github/dependabot.yml` exists; `python-tests.yml` and `pages.yml` are
  deleted; `pr-summary.yml` and the pull-request and issue templates are kept
- [ ] `docs/conf.py`, an index and an architecture page with Mermaid exist; `make docs`
  passes with warnings as errors; the architecture overview, the ADRs and the
  getting-started chapter are mirrored from `.knowledge/`
- [ ] The README skeleton covers the pitch, status, quick start, layout and links to the ADRs

**Technical Details:**

**Packages and Paths:**
- `Makefile`, `.github/workflows/ci.yml`, `.github/workflows/docs.yml`,
  `.github/dependabot.yml`, `docs/`, `README.md`

**Dependencies:**
- Blocks: BG-1, BG-25 (adds the contract-drift job to `ci.yml`)
- Is Blocked By: BG-4, BG-5
- Related To: BG-2, BG-18 (adds `e2e.yml` next to `ci.yml`)

**Testing Requirements:**
- Unit Tests: none
- Integration Tests: `make check` and `make docs` pass locally; CI passes on the pull request
- E2E Tests: none
- Manual Testing: `make help` lists every target; a deliberate docs warning fails `make docs`

**Related Sections from Blueprint:**
- Major Components > Component 11: Tooling, CI, Containers and Docs
- Technical Decisions > Decision 1 and Decision 15
- PRD: FR-502, FR-503, FR-505, FR-507

**Implementation Notes:**
- The CI and workflow changes are approved with the build plan; enabling GitHub Pages and
  Dependabot in the repository settings needs the owner's OK.
- Targets that arrive later: `make e2e` (BG-17), `make gen-types` (BG-25), `make docker-up`
  (BG-29), `make db-migrate` (M3).

**Definition of Done:**
- [ ] Delivered in the BG-1 pull request, with Conventional Commits
- [ ] `make check` and `make docs` pass; `ci-ok` is green
- [ ] Documentation updated (README, `AGENTS.md` quick reference)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---
