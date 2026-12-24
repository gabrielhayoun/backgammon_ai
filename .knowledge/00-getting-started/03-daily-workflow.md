# Daily Workflow

How work moves from an idea to a merged pull request: the `make` targets you use every day, the branch and commit conventions, the documentation-first process, and the checklist before opening a pull request.

## Make targets

The Makefile is the single entry point: CI and the git hooks call the same targets you do. `make help` lists them with a one-line description each.

| Target | What it does |
|---|---|
| `make help` | Lists the targets |
| `make setup` | Installs everything: `uv sync`, `npm ci` and the git hooks |
| `make dev` | Starts the frontend dev server on `http://localhost:3000` (the backend server arrives in M2) |
| `make api` | Runs the backend API on `http://localhost:8000`, with reload and the development settings (`BG_ENV=development`, `BG_COOKIE_SECURE=false`); its browsable documentation is at `/api/v1/docs` |
| `make test` | Runs all the unit tests, backend and frontend |
| `make test-backend` | Runs pytest with branch coverage, and fails under 90% overall or under 100% for the engine |
| `make test-properties` | Runs pytest at the `ci` Hypothesis profile (2,000 examples per property) without coverage; CI runs it after `make test-backend` |
| `make test-frontend` | Runs Vitest with the coverage gates (`src/domain` at least 95%, `src/shared` at least 90% of lines and functions) |
| `make e2e` | Runs the Playwright browser suite on this machine, on Chromium, Firefox, WebKit and an iPhone profile; the visual comparisons are skipped there, with a message |
| `make e2e-docker` | Builds the Linux image and runs the whole browser suite in it, visual comparisons included, then copies the report into `frontend/` |
| `make e2e-update` | Regenerates the changed and missing visual baselines in the Linux image and copies them into `frontend/e2e/__screenshots__/` |
| `make e2e-image` | Builds the Linux image alone: the official Playwright image at the exact `@playwright/test` version, with the frontend in it |
| `make lint` | Runs the linters and format checks: ruff, import-linter, deptry, ESLint and Prettier |
| `make format` | Formats and auto-fixes the Python and TypeScript code |
| `make typecheck` | Runs mypy in strict mode and the TypeScript compiler |
| `make check` | Lint, type checks, tests and context validation; CI runs the same plus `make test-properties` |
| `make bench` | Times the reference and the fast move generators on a fixed, seeded workload of random games and prints a table; never part of `make check` |
| `make docs` | Builds the Sphinx site, with warnings treated as errors |
| `make docs-serve` | Builds the site and serves it on `http://localhost:8001` |
| `make validate-context` | Validates the coding-standards packs in `.claude/context` (needs xmllint) |
| `make format-context` | Rewrites the `.claude/context` XML files in canonical form |
| `make clean` | Deletes caches and build outputs, never source files |

The engine's Hypothesis properties run 100 examples each by default, which is enough for the coverage gates. `make test-properties` runs the 2,000 examples CI uses, without coverage tracing, which would roughly double their cost. Set `HYPOTHESIS_PROFILE=nightly` for 100,000, for example `HYPOTHESIS_PROFILE=nightly make test-properties`.

Targets that arrive later:

| Target | Arrives in | What it will do |
|---|---|---|
| `make gen-types` | M2 | Exports `contracts/openapi.json` and regenerates the TypeScript client |
| `make docker-up` | M2 | Starts the stack with Docker Compose |
| `make db-migrate` | M3 | Applies the Alembic database migrations |

### Browser tests and visual baselines

`make check` never starts a browser. The browser suite in `frontend/e2e/` runs against the dev server: in M1 it checks the dev-only board playground, which `make dev` serves at `http://localhost:3000/dev/playground` and which production builds leave out. The playground shows any board fixture in any theme preset, chosen in its URL (`?fixture=all&preset=midnight`, for example).

- **The first time**, install the browsers into your user cache: `npx --prefix frontend playwright install chromium firefox webkit`.
- **Day to day**, `make e2e` runs the functional and axe checks on the four profiles. Screenshots differ from one operating system to another, so the visual tests are skipped outside the Linux image.
- **To compare the screenshots**, run `make e2e-docker`. It needs Docker: the image is the official Playwright image at the exact `@playwright/test` version, run as `linux/amd64`, and the report comes back in `frontend/playwright-report/`.
- **After a deliberate change** to the board, a preset or a fixture, run `make e2e-update`, look at the changed PNGs in `frontend/e2e/__screenshots__/`, and commit them with the change. The target never deletes files; when the baseline inventory test lists unexpected files, delete those.

`frontend/README.md` describes the specs, the baseline matrix and the determinism settings.

## Branches

Always branch from an up-to-date `main`, and name the branch `<prefix>/BG-<n>-<slug>`: the prefix says what kind of change it is, `BG-<n>` is the ticket, and the slug is a few lowercase words joined by hyphens.

| Prefix | Use it for |
|---|---|
| `ft/` | A feature |
| `fix/` | A bug fix |
| `rf/` | A refactor that changes no behaviour |
| `doc/` | Documentation only |
| `test/` | Tests only |
| `conf/` | Tooling, configuration and CI |

Examples: `ft/BG-12-move-generator`, `conf/BG-1-foundations`. Tickets are defined in the blueprint's ticket files under `.knowledge/artifacts/blueprints/`, and are tracked as GitHub Issues once those are enabled.

## Commits

Commit messages follow Conventional Commits, and the commit-msg hook checks them. The types in use are `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `ci` and `build`; an optional scope names the area.

```text
feat(engine): generate the legal-move graph
fix(frontend): keep the selected checker after an undo
docs(adr): record the real-time protocol
```

## From idea to code

Work is documented before it is built:

```text
/prd → /blueprint → /blueprint-to-tickets → /spec → /plan → /implement
```

`/adr` can run at any point, whenever a decision affects more than one ticket.

| Step | Produces | Where |
|---|---|---|
| `/prd` | The product requirements: goals, users, scope, success metrics | `.knowledge/artifacts/requirements/` |
| `/blueprint` | The high-level technical design, split into phases | `.knowledge/artifacts/blueprints/{id}--{name}/blueprint.md` |
| `/blueprint-to-tickets` | Epics and `BG-<n>` tickets | A `tickets/` folder next to the blueprint |
| `/spec` | A ticket specification with labelled requirements and a test strategy | `.knowledge/artifacts/tickets/BG-<n>/spec.md` |
| `/plan` | A test-first implementation plan with ordered steps | `.knowledge/artifacts/tickets/BG-<n>/plan.md` |
| `/implement` | The code and its tests, one plan step at a time, tests first | The code base |
| `/adr` | One architecture decision | `.knowledge/artifacts/architecture/ADR-<NNN>-<slug>.md` |

The PRD and the blueprint cover the whole platform, so daily work usually starts at `/spec` for a ticket. Specs, plans and pull requests cite coding standards by ID (Y/Z, PY/PZ, TY/TZ); the entry point is `.claude/context/coding-standards.md`. The skills themselves live in `.claude/skills/`.

## Before opening a pull request

1. `make check` is green. It is the same gate CI runs under the required `ci-ok` check.
2. The tests came first and cover the change; the coverage gates are part of `make test`.
3. If you changed documentation, an ADR or a page under `.knowledge/` that the site copies, `make docs` passes.
4. If you changed the board, a theme preset, a fixture or the playground, `make e2e-docker` passes, with any baselines you updated (`make e2e-update`) in the pull request.
5. From M2: if you changed `backgammon_protocol`, you ran `make gen-types` and committed the regenerated files.
6. A new cross-cutting decision has its ADR, and the knowledge pages and their indexes are up to date.
7. The pull request uses the template, links its ticket, and cites the standard IDs it relies on.
8. Changes to CI workflows or build pipelines have the maintainer's approval.
