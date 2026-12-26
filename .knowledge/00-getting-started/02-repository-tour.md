# Repository Tour

The repository is a monorepo: a uv workspace of Python packages under `backend/` and `sdk/` (the bot SDK and the MCP server), a React application under `frontend/`, and the documentation and knowledge base that describe them. This page shows what exists after M0, where new code goes, and what each later milestone adds.

## Layout after M0

```text
backgammon_ai/
├── backend/
│   └── engine/              # backgammon_engine: package skeleton and a smoke test
├── frontend/                # React + TypeScript (Vite) skeleton: ESLint, Prettier, Vitest
├── docs/                    # Sphinx site; .knowledge pages are copied in at build time
├── .knowledge/              # knowledge base: its chapters, PRD, blueprint, ADRs, tickets
├── .claude/                 # agent commands, skills, coding standards, rules, context tools
├── .agents/                 # symlink to .claude/skills for other coding agents
├── .github/                 # CI, e2e and docs workflows, Dependabot, PR and issue templates
├── pyproject.toml           # uv workspace root and the shared tool configuration
├── uv.lock                  # one lockfile for the whole Python workspace
├── .python-version          # 3.13
├── .node-version            # 24
├── Makefile                 # the single entry point: run `make help`
├── .pre-commit-config.yaml  # git hooks, all local
├── .editorconfig, .gitattributes, .gitignore
├── AGENTS.md, CLAUDE.md     # instructions for coding agents; CLAUDE.md imports AGENTS.md
└── README.md, CONTRIBUTING.md, SECURITY.md, LICENSE
```

## Where things live

| Path | What lives there | Rule of thumb |
|---|---|---|
| `backend/<package>/` | One Python package each: a `pyproject.toml`, the code under `src/`, and its own `tests/` | A package declares every dependency it imports, and only those that ADR-002 allows |
| `backend/engine/` | `backgammon_engine`, the pure rules engine | Zero runtime dependencies and no I/O |
| `frontend/src/` | The React app, organised in four layers as it grows: `app`, `features`, `shared`, `domain` | Imports flow from `app` down to `domain`, never back up, and no game rules live in TypeScript |
| `docs/` | The Sphinx site: `conf.py`, the home page and the API reference page | `docs/knowledge/` is generated at build time and git-ignored; edit the originals in `.knowledge/` |
| `.knowledge/00-…` to `05-…` | The chapters of the knowledge base: getting started, game domain, wire protocol, AI players, frontend and operations, each with an `index.md` | The site mirrors them; each page follows `.claude/rules/knowledge-docs.md` |
| `.knowledge/artifacts/` | The PRD (`requirements/`), the blueprint and its tickets (`blueprints/`), the architecture overview and ADRs (`architecture/`), ticket specs and plans (`tickets/`) | Written by the workflow skills described in the [daily workflow](03-daily-workflow.md) |
| `.claude/context/` | The coding-standards packs: general (Y/Z), Python (PY/PZ) and TypeScript (TY/TZ) | Cite rules by ID; `make validate-context` checks the packs |
| `.claude/rules/` | Path-scoped rules for the backend, the frontend, the contracts and the docs | Read the rule for the area you change |
| `.claude/skills/` | The workflow skills: `/prd`, `/blueprint`, `/spec`, `/plan`, `/implement`, `/adr` and more | `.claude/skills/SKILLS.md` lists them all |
| `observability/` | The optional Compose profile's files: Prometheus's configuration and alert rules, Grafana's provisioning and its one dashboard (BG-74) | `make observability-up`; "Reading the Metrics" explains them |
| `Dockerfile`, `compose.yaml`, `compose.override.yaml`, `compose.e2e.yaml` | The multi-stage image (the frontend's build, the server's dependency closure, a non-root runtime) and the Compose stack: PostgreSQL, the migration job and the app, with Vite and reload in the development override, and the browser tests' stack, which adds a runner in the Playwright image | `make docker-up`, `make e2e-stack`; the daily workflow's "Running the stack in Docker" and "The stack suite" explain them |
| `.github/workflows/` | `ci.yml` (path-filtered jobs rolled up into the `ci-ok` check), `e2e.yml` (the playground and the stack browser suites on pull requests that touch the frontend or the app image's inputs, and the nightly run with the 100,000-example properties and the benchmark), `docs.yml` and `pr-summary.yml` | Changes to CI need the maintainer's approval |

## What later milestones add

| Milestone | What it adds |
|---|---|
| M1 Engine & board | The complete engine (`board`, `dice`, `cube`, `play`, `movegen/`, `match/`, `variants`, `codecs`) with property tests (among them a stateful test that plays whole matches through the match decider), about 60 golden positions and the legal-move graphs of some of them (shared with the frontend in `contracts/fixtures/`) and a move-generation benchmark in `backend/engine/benchmarks/`; the SVG board, six theme presets and a dev-only playground page in `frontend/`, with Playwright visual baselines and axe scans in `frontend/e2e/`; `.github/workflows/e2e.yml`, which runs that suite on pull requests and adds the 100,000-example properties and the benchmark at night |
| M2 Playable slice | `backend/protocol`, `backend/server` (in-memory repositories, REST and WebSocket) and `backend/ai` (random, heuristic and PubEval bots, the process-pool agents, the arena CLI, the Claude agent); the generated OpenAPI document in `contracts/`; the generated client in `frontend/src/shared/api/generated/`; the `Dockerfile` and the `compose*.yaml` files; end-to-end games in `frontend/e2e/stack/` (a guest against a bot, reconnects, duplicate commands, a keyboard-only turn, hot-seat), played in four browser profiles against `compose.e2e.yaml` |
| M3 Persistence and AI connections | PostgreSQL with Alembic migrations in the server's infrastructure layer; the history and replay endpoints, with the history page and the replay viewer in `frontend/src/features/history` and `frontend/src/features/replay`; operator-issued bot tokens; `sdk/python` (`backgammon_bot`) with an example bot; the browser journeys of a guest's history, theme and replay in `frontend/e2e/stack/`, and the milestone's acceptance evidence in `.knowledge/artifacts/tickets/BG-46/spec.md` |
| M4 TD-Gammon and the MCP server | `backend/training` (TD-Gammon training and gating, with the champion network committed) and `sdk/mcp` (`backgammon_mcp`) |
| M5 AI in the product | No new top-level folders: the bot picker, the commentary panel, the live AI arena and the bot leaderboard are features in `frontend/src/features/` |
| M6 Ship | Observability, performance and accessibility budgets, the docs site (built locally, not published: ADR-015), and a deployment if a free host exists |

New `make` targets arrive with them: `make bench` and `make e2e` in M1, `make gen-types` and `make docker-up` in M2, and `make db-migrate` in M3.
