# Repository Tour

The repository is a monorepo: a uv workspace of Python packages under `backend/` and `sdk/` (the bot SDK and the MCP server), a React application under `frontend/`, and the documentation and knowledge base that describe them. This page shows the layout of the finished project (BG-81), where new code goes, and what each milestone added.

## Layout

```text
backgammon_ai/
├── backend/
│   ├── engine/              # backgammon_engine: the pure rules, no dependencies, no I/O
│   ├── protocol/            # backgammon_protocol: the wire contract (Pydantic models)
│   ├── ai/                  # backgammon_ai: bots, search, the TD network, the LLM players, the arena
│   │   └── src/backgammon_ai/models/   # the champion and the promoted TD variants (weights, manifests,
│   │                                   # gating reports) and the bots' ratings report (ratings.json)
│   ├── server/              # backgammon_server: use cases, ports, adapters, the FastAPI app
│   └── training/            # backgammon_training: offline TD(lambda) self-play, gate, promotion
├── sdk/
│   ├── python/              # backgammon_bot: the Python bot SDK and an example bot
│   └── mcp/                 # backgammon_mcp: the MCP server over stdio
├── frontend/                # React + TypeScript (Vite): the app, its unit tests and its browser suites
│   ├── src/                 # app, features, shared and domain layers; dev-only pages (src/dev)
│   ├── e2e/                 # Playwright: the playground suite, e2e/stack (real games), the clips and the README's assets
│   └── scripts/             # the native stack suite, Lighthouse, the size budget, clips
├── contracts/               # the generated openapi.json and the golden fixtures
├── docs/                    # Sphinx site; .knowledge pages are copied in at build time
├── observability/           # Prometheus rules and the Grafana dashboard (optional Compose profile)
├── .knowledge/              # knowledge base: its chapters, PRD, blueprint, ADRs, tickets
├── .claude/                 # agent commands, skills, coding standards, rules, context tools
├── .agents/                 # symlink to .claude/skills for other coding agents
├── .github/                 # CI, e2e and docs workflows (switched off for now), Dependabot, templates
├── Dockerfile, compose.yaml, compose.override.yaml, compose.e2e.yaml   # the image and the Compose stacks
├── pyproject.toml           # uv workspace root and the shared tool configuration
├── uv.lock                  # one lockfile for the whole Python workspace
├── .python-version          # 3.13
├── .node-version            # 24
├── Makefile                 # the single entry point: run `make help`
├── .pre-commit-config.yaml  # git hooks, all local
├── .editorconfig, .gitattributes, .gitignore
├── AGENTS.md, CLAUDE.md     # instructions for coding agents; CLAUDE.md imports AGENTS.md
└── README.md, CONTRIBUTING.md, SECURITY.md, CHANGELOG.md, LICENSE
```

Git ignores what a run makes: `.venv`, `frontend/node_modules`, `.local/` (the development database), `runs/` (training runs and recordings), `.env` and the build and report folders.

## Where things live

| Path | What lives there | Rule of thumb |
|---|---|---|
| `backend/<package>/` | One Python package each: a `pyproject.toml`, the code under `src/`, and its own `tests/` | A package declares every dependency it imports, and only those that ADR-002 allows |
| `backend/engine/` | `backgammon_engine`, the pure rules engine | Zero runtime dependencies and no I/O |
| `sdk/<package>/` | The clients of the Bot API: `backgammon_bot` (the SDK) and `backgammon_mcp` (the MCP server) | They reach the server only over the network, never through its code |
| `frontend/src/` | The React app, organised in four layers: `app`, `features`, `shared`, `domain` | Imports flow from `app` down to `domain`, never back up, and no game rules live in TypeScript |
| `docs/` | The Sphinx site: `conf.py`, the home page and the API reference page | `docs/knowledge/` is generated at build time and git-ignored; edit the originals in `.knowledge/` |
| `.knowledge/00-…` to `05-…` | The chapters of the knowledge base: getting started, game domain, wire protocol, AI players, frontend and operations, each with an `index.md` | The site mirrors them; each page follows `.claude/rules/knowledge-docs.md` |
| `.knowledge/artifacts/` | The PRD (`requirements/`), the blueprint and its tickets (`blueprints/`), the architecture overview and ADRs (`architecture/`), ticket specs and plans (`tickets/`) | Written by the workflow skills described in the [daily workflow](03-daily-workflow.md) |
| `.claude/context/` | The coding-standards packs: general (Y/Z), Python (PY/PZ) and TypeScript (TY/TZ) | Cite rules by ID; `make validate-context` checks the packs |
| `.claude/rules/` | Path-scoped rules for the backend, the frontend, the contracts and the docs | Read the rule for the area you change |
| `.claude/skills/` | The workflow skills: `/prd`, `/blueprint`, `/spec`, `/plan`, `/implement`, `/adr` and more | `.claude/skills/SKILLS.md` lists them all |
| `observability/` | The optional Compose profile's files: Prometheus's configuration and alert rules, Grafana's provisioning and its one dashboard (BG-74) | `make observability-up`; "Reading the Metrics" explains them |
| `Dockerfile`, `compose.yaml`, `compose.override.yaml`, `compose.e2e.yaml` | The multi-stage image (the frontend's build, the server's dependency closure, a non-root runtime) and the Compose stack: PostgreSQL, the migration job and the app, with Vite and reload in the development override, and the browser tests' stack, which adds a runner in the Playwright image | `make docker-up`, `make e2e-stack`; the daily workflow's "Running the stack in Docker" and "The stack suite" explain them |
| `.github/workflows/` | `ci.yml` (path-filtered jobs rolled up into the `ci-ok` check), `e2e.yml` (the playground and the stack browser suites on pull requests that touch the frontend or the app image's inputs, and the nightly run with the 100,000-example properties and the benchmark), `docs.yml` and `pr-summary.yml` | Changes to CI need the maintainer's approval |

## What each milestone added

| Milestone | What it added |
|---|---|
| M1 Engine & board | The complete engine (`board`, `dice`, `cube`, `play`, `movegen/`, `match/`, `variants`, `codecs`) with property tests (among them a stateful test that plays whole matches through the match decider), about 60 golden positions and the legal-move graphs of some of them (shared with the frontend in `contracts/fixtures/`) and a move-generation benchmark in `backend/engine/benchmarks/`; the SVG board, six theme presets and a dev-only playground page in `frontend/`, with Playwright visual baselines and axe scans in `frontend/e2e/`; `.github/workflows/e2e.yml`, which runs that suite on pull requests and adds the 100,000-example properties and the benchmark at night |
| M2 Playable slice | `backend/protocol`, `backend/server` (in-memory repositories, REST and WebSocket) and `backend/ai` (random, heuristic and PubEval bots, the process-pool agents, the arena CLI, the Claude agent); the generated OpenAPI document in `contracts/`; the generated client in `frontend/src/shared/api/generated/`; the `Dockerfile` and the `compose*.yaml` files; end-to-end games in `frontend/e2e/stack/` (a guest against a bot, reconnects, duplicate commands, a keyboard-only turn, hot-seat), played in four browser profiles against `compose.e2e.yaml` |
| M3 Persistence and AI connections | PostgreSQL with Alembic migrations in the server's infrastructure layer; the history and replay endpoints, with the history page and the replay viewer in `frontend/src/features/history` and `frontend/src/features/replay`; operator-issued bot tokens; `sdk/python` (`backgammon_bot`) with an example bot; the browser journeys of a guest's history, theme and replay in `frontend/e2e/stack/`, and the milestone's acceptance evidence in `.knowledge/artifacts/tickets/BG-46/spec.md` |
| M4 TD-Gammon and the MCP server | `backend/training` (TD-Gammon training and gating, with the champion network committed) and `sdk/mcp` (`backgammon_mcp`) |
| M5 AI in the product | No new top-level folders: the bot picker, the commentary panel, the live AI arena and the bot leaderboard are features in `frontend/src/features/` |
| M6 Ship | Structured logs, metrics and an optional dashboard (ADR-018), performance and accessibility budgets, the landing page, the docs site (built locally, not published: ADR-015), the README's demo, the free-host check and the local-only decision (ADR-016), and this final acceptance (BG-81) |
| After M6 | Docker-free development (BG-85), the LLM tournament, strategy notes for the models and the TD variants with their promoted models (BG-83, BG-86 to BG-88), ChatGPT beside Claude (BG-82, BG-84), shareable clips of recorded games (BG-89), the owner's own books as strategy notes, kept local (BG-90), and the models with the engine's advice, solved examples or its play to explain, after a tournament of the trained networks (BG-91) |

The `make` targets came with them: `make bench` and `make e2e` in M1, `make gen-types` and `make docker-up` in M2, `make db-migrate` in M3, `make lighthouse` and `make bench-server` in M6, and `make db-local-up`, `make e2e-native`, `make clip` and `make book-corpus` after it; `make help` lists them all.
