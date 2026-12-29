# Agent Context File

This file gives AI agents (and humans) the context, defaults and standards for this repository. Workflow skills and commands read their project configuration from here, and `CLAUDE.md` imports it. Path-scoped rules for the backend, frontend, contracts and docs live in `.claude/rules/`.

---

## Role & Boundaries

**Software development expert** across the whole lifecycle: requirements, design, implementation, testing and maintenance.

### Working approach
- **Documentation first:** decisions go into ADRs, features into specs and plans (see *Workflow* below).
- **Test first:** TDD (Y415). No change lands without tests and a green `make check`.
- **Respect the architecture:** package and layer boundaries are enforced in CI. Don't work around a failing contract; raise it.
- **Be pragmatic:** prefer the simplest design that keeps the boundaries clean.

### Permissions
**Autonomous actions allowed:**
- editing repository files;
- package-manager commands from the public registries (`uv add`, `uv sync`, `npm install` in `frontend/`);
- running tests, linters and builds (`make …`);
- writing markdown plans, specs and ADR drafts.

**Approval required:**
- installing global tools;
- changing CI/CD workflows or build pipelines;
- turning GitHub Actions back on (they are switched off), starting a workflow by hand (such as `e2e.yml`'s nightly run) or setting a repository variable (such as `NIGHTLY_ENABLED`);
- deleting data sources or untracked files;
- committing, pushing or opening PRs (unless asked).

**Escalate if:**
- the architectural scope changes;
- an external integration is needed (Anthropic API, OAuth apps, hosting, registering an MCP server);
- validation fails in a non-obvious way.

---

## Project Overview

**Project name:** backgammon_ai

**Description:** A web backgammon platform with a pure rules engine, a FastAPI backend, a React frontend, and AI players:
- built-in bots, up to a TD-Gammon network that learns by self-play;
- external AIs that join through a Bot API and an MCP server, with bot tokens that the operator issues.

People play as guests, against the AIs or hot-seat on one device: there are no accounts and no online play between people (ADR-010, scope change of 2026-12-24). A guest can also make two AIs play each other in the arena, Claude against Claude or against TD-Gammon included, and anyone watches the match live and replays it afterwards (ADR-017).

**Purpose:** a complete, polished game that is also a portfolio showcase of clean architecture, typing, tests and documentation.

**Team:** Solo

**Architecture:** ports and adapters around a dependency-free engine; the server decides what is legal and sends a legal-move graph to clients; matches are event-sourced. See `.knowledge/artifacts/architecture/architecture.md` and the ADRs next to it.

**Primary technologies**

| Area | Stack |
|---|---|
| Backend | Python 3.13, uv workspace; FastAPI, Pydantic v2; SQLAlchemy 2 (async) + Alembic over psycopg 3 (M3, ADR-009) |
| Frontend | React 19 + TypeScript (strict), Vite, React Compiler, Tailwind CSS 4, Zod 4 |
| Database | PostgreSQL 17 (from M3; tests run on a server that `BG_TEST_DATABASE_URL` names, or `postgres:17.11` with testcontainers; a development database with `make db-local-up`, no Docker) |
| AI | numpy (built-in bots, TD training), Anthropic SDK (Claude opponent), MCP Python SDK |
| Testing | pytest + Hypothesis, Vitest + Testing Library; Playwright + axe from M1 (Chromium, Firefox, WebKit, iPhone 13) |
| Code quality | ruff (lint + format, 88 cols), mypy `--strict`, import-linter, deptry; ESLint + Prettier (88 cols) |
| Observability | JSON logs (standard library), Prometheus metrics (`prometheus-client`); an optional Compose profile with Prometheus and Grafana (BG-73, BG-74, ADR-018) |
| Docs | Sphinx + MyST + sphinx-autoapi + Furo + Mermaid |
| Version control | Git, GitHub, GitHub Actions |

**Key ports:**
- `8000`: backend API (`make api`; the Compose app, which also serves the built frontend);
- `3000`: frontend dev server (`make dev`, or Vite in the Compose development stack);
- `3100`: the dev server of the browser suite (`make e2e`);
- `8001`: docs preview;
- `55440`: the development database of `make db-local-up` (no Docker), on `127.0.0.1` only; the Compose database's `55432` is Docker's. `make e2e-native` takes free ports from the operating system, so it clashes with none;
- `8175`: the server of the performance benchmark (`make bench-server`), on loopback only;
- `9090` and `3300`: Prometheus and Grafana of the optional observability profile (`make observability-up`), on `127.0.0.1` only.

---

## Default Variables

### Git configuration
- **Default branch:** `main`.
- **Branch naming:** `<prefix>/BG-<n>-<slug>`, with a prefix from `ft/`, `fix/`, `rf/`, `doc/`, `test/` or `conf/`. Example: `ft/BG-12-move-generator`.

### Ticket configuration
- **PROJECT_KEY:** `BG`. Tickets are `BG-<n>`, defined in the blueprint's ticket files under `.knowledge/artifacts/blueprints/`.
- **Ticket artifacts:** `.knowledge/artifacts/tickets/BG-<n>[-slug]/spec.md` and `plan.md`.
- **Tracker:** GitHub Issues, once enabled.

### Author configuration
- **Default author name:** `Hayoun-Gabriel`.

---

## Environment Setup

**Required tools:**
- Python 3.13 (uv can install it);
- uv;
- Node.js 24 LTS with npm;
- GNU make, git;
- xmllint (preinstalled on macOS; `libxml2-utils` on Debian/Ubuntu);
- PostgreSQL's programs (`initdb`, `pg_ctl`; `brew install postgresql@17`, or `sudo apt install postgresql`, with `BG_PG_BIN` naming their folder when it is off the `PATH`), optional: for the PostgreSQL tests (`BG_TEST_DATABASE_URL`) and the development database (`make db-local-up`) with no Docker, from M3;
- Playwright's browsers, for `make e2e` and `make e2e-native`: `npx --prefix frontend playwright install chromium firefox webkit` (into the user cache);
- **Docker is optional, and nothing needs it** (the owner's request of 2026-12-26, BG-85): the PostgreSQL tests run on a server that `BG_TEST_DATABASE_URL` names, the development database is `make db-local-up`, and the browser stack suite is `make e2e-native`. Docker stays for whoever has it, and CI uses it: the browser suite's visual baselines, compared only in a Linux image (`make e2e-docker`, `make e2e-update`), the PostgreSQL tests' container when the variable is unset, the Compose stack (`make docker-up`, BG-29), the Compose database (`make db-up`) and the containerised stack suite (`make e2e-stack`, BG-30, which needs Docker Compose 2.24.4 or later).

```bash
make setup   # uv sync + npm ci + pre-commit hooks
make check   # lint + type checks + tests + context validation
make dev     # frontend on http://localhost:3000; run make api beside it to play
make api     # backend API on http://localhost:8000, with reload and development settings
```

**Environment variables:** the server reads its settings from variables with the `BG_` prefix; none is required, and an unset or empty one takes its default:
- `BG_ENV`: `production` (the default) or `development`;
- `BG_LOG_FORMAT`: how the server writes a log line, `json` (one JSON object per line, the default in production) or `text` (one readable line, the default in development); `BG_LOG_LEVEL`: the least severe level logged, `DEBUG`, `INFO` (the default), `WARNING`, `ERROR` or `CRITICAL`. Every line has a stable `event` and the request, connection, match and command ids that apply, and never a secret; read them as `.knowledge/05-operations/04-reading-the-logs.md` says (BG-73, ADR-018);
- `BG_METRICS_ENABLED`: whether `GET /metrics` serves the Prometheus metrics (requests, sockets, commands, bots, the pool, the database, the arena, paid calls and the day's budget); `true` in development and `false` in production by default; off, the route does not exist (404);
- `BG_METRICS_TOKEN`: the Bearer token that `/metrics` asks for, a secret of at least 16 characters, never logged and hidden from every `repr`; a token that is set is always required, in development without one the endpoint is open, and production with the metrics on and no token refuses to start. Do not expose the endpoint publicly. Read the metrics as `.knowledge/05-operations/05-reading-the-metrics.md` says (BG-74, ADR-018);
- `BG_COOKIE_SECURE`: whether the session cookie is `Secure`; `true` by default, and `false` is refused unless `BG_ENV` is `development` (`make api` sets both for local development);
- `BG_ALLOWED_ORIGINS`: the origins whose pages may open a match's WebSocket and change something with a guest's cookie (a `POST`, `PUT`, `PATCH` or `DELETE` of the REST API), separated by commas; by default the frontend's development server in development, and none in production, which must name its own;
- `BG_DATABASE_URL`: the PostgreSQL database, a secret never logged. The server keeps its data there. Without it, development keeps everything in memory and warns at startup that nothing survives a restart, and production (`BG_ENV` unset or `production`) refuses to start (BG-37). `make db-migrate` (`backgammon-db`) migrates it, and `make db-up` starts the Compose database and prints its URL;
- `BG_STATIC_DIR`: the folder of the built frontend, which the server then serves beside the API, with `index.html` for the app's routes (the Docker image sets it to `/app/static`); unset by default, and the server refuses to start if the folder holds no `index.html`;
- `BG_ANTHROPIC_API_KEY` (optional; it enables the Claude opponent: in the server, the three Claude bots of the catalogue, one per model, BG-65); a secret, never logged, read only by the code that builds the client;
- `BG_OPENAI_API_KEY` (optional; it enables the ChatGPT opponent: in the server, the two ChatGPT bots of the catalogue after Claude's, one per model of the price table, BG-84, BG-82); a secret, never logged, read only by the code that builds the client;
- `BG_CLAUDE_KILL_SWITCH`: `true` turns every paid model off, even with a key; `false` by default. In the server it is the initial value of the live switch that `backgammon-bots llm off|on` sets in the database (read within five seconds; with the in-memory store, the environment is the only source);
- `BG_CLAUDE_MODEL` and `BG_CLAUDE_DIFFICULTY`: the arena's Claude model, `claude-opus-5-5` by default (the server seats one bot per model and ignores it), and the difficulty, `easy`, `medium` (the default) or `hard`, which sets the effort of its calls; in the server, the difficulty of a Claude match that chooses none;
- `BG_OPENAI_KILL_SWITCH` and `BG_OPENAI_DIFFICULTY` (BG-84): in the server, `true` turns the ChatGPT bots off and them alone (hidden, and a running ChatGPT match falls back to the heuristic bot; fixed at start-up, while the live switch above stops every paid model), `false` by default; and the difficulty of a ChatGPT match that chooses none, as Claude's (`medium` by default);
- `BG_LLM_DAILY_BUDGET_USD`: the most the paid model calls of a UTC day may cost, in US dollars, shared by every provider, Claude's and ChatGPT's alike; `100` by default (the owner's €100 a day), and `0` turns the paid models off. Once a call would pass it, the paid bots are hidden, no match against one starts and running ones fall back to the heuristic bot until the next UTC day (BG-65, BG-84);
- `BG_LLM_DEADLINE`: the seconds a paid model's call may take in the server before the heuristic bot plays instead, `45` by default;
- `BG_LLM_USAGE_RETENTION_DAYS`: how long the record of a paid call is kept before `uv run backgammon-bots llm clean-up` removes it, `90` by default;
- `BG_OPENAI_API_KEY`, `BG_OPENAI_MODEL` (`gpt-6.3-astra` by default, the arena's; the server ignores it), `BG_OPENAI_DIFFICULTY` and `BG_OPENAI_KILL_SWITCH`: the arena's LLM bots read them too (BG-82), and the arena's `--env-file PATH` loads the `BG_*` variables of a git-ignored dotenv file (the keys) into a run without showing them;
- `BG_ARENA_MATCHES`: how many exhibitions between two bots the arena holds in progress at once (BG-67), `2` by default; `0` turns the arena off;
- `BG_ARENA_PACE`: the seconds each decision of an exhibition takes at least, so that a person can follow, `1.5` by default; `0` for no pacing;
- `BG_ARENA_PAID_MATCHES`: how many exhibitions have a paid model playing in them at once, `1` by default; with the shared money cap it bounds the cost of the show; `0` refuses every paid exhibition;
- `BG_ARENA_WORKERS`: the worker processes of the arena's own pool, `2` by default (they start on first use), so that a guest's bot never waits behind an exhibition;
- `BG_SESSION_LIFETIME_DAYS`: how long a guest's session lasts from its creation or last extension, `30` by default; it is also the cookie's `Max-Age`;
- `BG_SESSION_RENEWAL_HOURS`: how soon after its last extension a session in use is extended again, `24` by default, at least 1 and shorter than the lifetime;
- `BG_GUEST_RETENTION_DAYS`: how long after its last session expired a guest that never started a match is removed by `uv run backgammon-guests clean-up` (the operator's command, on `BG_DATABASE_URL`), `30` by default; a guest with a match is never removed;
- `BG_BOT_DEADLINE`, `BG_BOT_BUDGET` and `BG_POOL_WORKERS`: how the built-in bots think in the process pool (BG-63): the seconds a decision may take before the heuristic bot decides instead, `5` by default; the seconds the TD 2-ply bot's search may take, `4` by default and under the deadline; and the worker processes, one for each processor by default (`2` on a one-core host);
- `BG_GUEST_SESSIONS_PER_HOUR`: how many guests one client address may create an hour, `120` by default; behind a reverse proxy, uvicorn's own `FORWARDED_ALLOW_IPS` makes the address the visitor's.

The server benchmark (`make bench-server`, BG-75) is a client of the server too, not of its settings: it starts the server itself, on port 8175, and reads `BG_BENCH_DATABASE_URL` (optional: a PostgreSQL URL of a database made for it, where it creates guests and matches; without it the PostgreSQL rows are not made). The numbers and the targets it sets are in `.knowledge/05-operations/07-performance.md`.

The bot SDK's example and the MCP server (`backgammon-mcp`, BG-61) are clients of the Bot API, not of the server's settings: they read `BG_BOT_TOKEN` (required: the token the operator issued with `backgammon-bots issue`) and `BG_SERVER_URL` (`http://localhost:8000` by default).

**Variables of the native tooling, with no Docker** (BG-85); none is required:
- `BG_TEST_DATABASE_URL`: the URL of the maintenance database of a PostgreSQL server that runs already, on which the PostgreSQL tests create and drop their own `bg_test_<process id>_*` databases instead of starting a container (see Testing); a secret, never printed;
- `E2E_DATABASE_URL`: the same kind of URL for `make e2e-native`, which makes a `bg_e2e_*` database of its own on that server, runs the stack suite and the operator project on it, and drops it; unset, the run keeps everything in memory; `E2E_PROJECTS` names the Playwright projects instead of Chromium (`chromium,webkit`, or `all`; WebKit and Firefox play sound aloud);
- `BG_LOCAL_DB_PORT` (`55440`) and `BG_PG_BIN`: the port of `make db-local-up`'s database, and the folder of the PostgreSQL programs when they are off the `PATH`.

Keep secrets out of committed files: the server reads only its process environment, and a git-ignored `.env` is for Docker Compose. To give `make api` the Anthropic key that lives there, export the file for the command: `set -a; . ./.env; set +a; make api` (BG-65).

**Compose variables** (BG-29): `compose.yaml` reads these from the environment, or from a git-ignored `.env` beside it, and each has a safe default for a developer's machine; none is baked into an image:
- `BG_PORT`: the port the app is published on, on `127.0.0.1` only; `8000` by default;
- `BG_LOG_FORMAT` and `BG_LOG_LEVEL`: passed to the app; the format is `json` by default here, so that `docker compose logs --no-log-prefix app | jq` reads the logs (BG-73);
- `BG_METRICS_ENABLED` and `BG_METRICS_TOKEN`: passed to the app as they are, empty (so the server's defaults: on under `BG_ENV=development`) when unset (BG-74);
- `BG_PROMETHEUS_PORT`, `BG_GRAFANA_PORT` and `BG_GRAFANA_ADMIN_PASSWORD`: for the `observability` profile only (`make observability-up`): the ports on which Prometheus and Grafana are published, on `127.0.0.1` only, `9090` and `3300` by default, and Grafana's admin password, `admin`, for development only; the default stack (`make docker-up`) starts none of it (BG-74);
- `BG_ENV` and `BG_COOKIE_SECURE`: `development` and `false` by default, because the stack speaks plain HTTP on a developer's machine (the image itself defaults to `production` with secure cookies); behind TLS set `BG_ENV=production BG_COOKIE_SECURE=true`;
- `BG_ALLOWED_ORIGINS`: the pages that may open a socket; by default the published port's page on `localhost` and `127.0.0.1`, and the development override adds port 3000;
- `BG_DATABASE_PASSWORD`: the database's password, `backgammon` by default, for development only; the data volume keeps the password it was created with;
- `BG_DB_PORT`: the port on which the development override publishes the database, on `127.0.0.1` only, `55432` by default (`make db-up`, `make docker-up`);
- `BG_BUILD_CA_FILE`: the root certificate of a network that intercepts TLS, for the image's downloads only; the Makefile sets it from `NODE_EXTRA_CA_CERTS`;
- `BG_ARENA_MATCHES`, `BG_ARENA_PACE`, `BG_ARENA_PAID_MATCHES` and `BG_ARENA_WORKERS`: passed to the app as they are, empty (so the server's defaults) when unset (BG-67);
- `BG_ANTHROPIC_API_KEY`, `BG_CLAUDE_KILL_SWITCH`, `BG_CLAUDE_DIFFICULTY`, `BG_OPENAI_API_KEY`, `BG_OPENAI_KILL_SWITCH`, `BG_OPENAI_DIFFICULTY`, `BG_LLM_DAILY_BUDGET_USD`, `BG_LLM_DEADLINE` and `BG_LLM_USAGE_RETENTION_DAYS`: passed to the app as they are, empty (so the server's defaults) when unset (BG-65, BG-84); the image installs the server's `llm` extra, which holds both providers' SDKs, so a key is all a provider's bots need.

Compose never reads `BG_DATABASE_URL` from the host (it builds the container's URL from the password), so a URL exported for `make api` cannot leak into the stack.

---

## Development Standards

### Package management
- **Python (uv workspace):**
  - `uv add --package <member> <dep>` adds a runtime dependency to one package;
  - `uv add --dev <tool>` adds a shared dev tool;
  - `uv sync` installs everything.
- **Frontend:** `npm --prefix frontend install --save-exact <pkg>`.
- **Age:** add or upgrade a dependency only to a release at least 14 days old (for npm, `--min-release-age=14`); Dependabot waits as long (its `cooldown`).

### Code quality
- **Python:**
  - `ruff check` and `ruff format` at 88 columns (PY406);
  - `mypy --strict` (PY118);
  - `lint-imports` for the layer and purity contracts;
  - `deptry` for declared versus used dependencies.
- **TypeScript:**
  - ESLint with `--max-warnings=0`; Prettier at 88 columns;
  - `tsc` in strict mode with `noUncheckedIndexedAccess` and `exactOptionalPropertyTypes`.
- **Docstrings:** reStructuredText (PY400) on every public module, class and function (PY401).
- **Standards:** specs, plans and reviews cite rules by ID: general Y/Z, Python PY/PZ, TypeScript TY/TZ. The IDs come from the author's coding-standards catalogue, which is not published with the repository; a checkout that has it keeps it in `.claude/context/`, where `make validate-context` checks it.

### Architecture rules
- **`backgammon_engine` has zero runtime dependencies and does no I/O.** Dependencies flow api → application → engine, and infrastructure implements the application's ports (ADR-002).
- **The frontend never implements game rules.** It walks the server's legal-move graph (ADR-003). Its imports flow `app` → `features` → `shared` → `domain`.
- **Generated contract code is never edited by hand** (ADR-006): `contracts/openapi.json` and `frontend/src/shared/api/generated/`.

### Testing
- **Frameworks:**
  - Python: pytest and Hypothesis.
  - Frontend: Vitest and Testing Library.
  - End-to-end: Playwright, from M1 (visual baselines and axe checks of the board playground), in `frontend/e2e/`. `make e2e` runs it on this machine; screenshots are compared only in the Linux image (`make e2e-docker`), and `make e2e-update` regenerates the baselines there. `make check` starts no browser. CI runs it in the image (`e2e.yml`) on pull requests that touch `frontend/`, `contracts/fixtures/`, the backend's sources, the image's and the stack's files or the `Makefile`; that check is not part of the required `ci-ok` yet.
  - Stack suite (BG-30): `frontend/e2e/stack/` plays real games on the same four profiles against the production image with PostgreSQL, laid out in `compose.e2e.yaml`. **`make e2e-native` (BG-85) runs it with no Docker**: it builds the frontend, serves it from the app, starts the app in memory, or on a scratch database of the server `E2E_DATABASE_URL` names (with the fake Anthropic API and the operator's bridge, as `compose.e2e.yaml` sets them), runs Chromium (and the operator project with a database) on free ports, and stops everything it started. Chromium alone, because Playwright mutes only Chromium and headless WebKit and Firefox play the game's Web Audio sounds aloud: `E2E_PROJECTS=chromium,webkit` or `all` opts in. Every Playwright context also starts with the stored sound preference off (`use.storageState` of both configs, `frontend/e2e/support/sound.ts`; a spec of the sound opts back in with `soundOn`), verified in Chromium only. The suite (a guest against the Random bot, a reconnect mid-turn, a duplicated command, a keyboard-only turn, hot-seat, axe on the game room; since M3, a guest's history and theme across a reload, a second browser as a new guest, a replay to its final position, axe on the settings, theme editor, history and replay; a restart of the app is a recorded manual run, not a spec). `make e2e-stack` runs it in the Linux image (`E2E_STACK_PROJECT`, `E2E_APP_IMAGE` and `E2E_IMAGE` name the project and the images), `E2E_BASE_URL=http://localhost:3000 npm --prefix frontend run e2e:stack` runs it against a stack already up, and `e2e.yml` runs it after the playground suite. The dice are random: specs read the legal moves the page offers and never assume a roll. Since BG-72 the stack also has a fake Anthropic API (`frontend/e2e/fake-anthropic/`, behind the SDK's own `ANTHROPIC_BASE_URL`; nothing is billed and no real key is used) and an operator's bridge that runs `backgammon-bots` (`backend/server/scripts/e2e_operator.py`), so the specs cover Claude's comments, the kill switch, the budget and UAT-24; the specs that change what every guest sees are the one serial `operator` project.
- **Nightly:** `e2e.yml`'s nightly run (by hand, or every night once the repository variable `NIGHTLY_ENABLED` is `true`) runs the browser suites, the properties at 100,000 examples (`HYPOTHESIS_PROFILE=nightly`, one job per backend package) and `make bench`.
- **Approach:** TDD (Y415). Use in-memory fakes rather than mocks (Z303), and test behaviour, not implementation (Z300).
- **PostgreSQL:** the repository contract suite runs against the in-memory store and against PostgreSQL (ADR-009): a template database migrated once per test session, a fresh copy per test. The server is found in this order (BG-85):
  1. **`BG_TEST_DATABASE_URL`**, no Docker: the URL of the maintenance database of a server that runs already (`make db-local-up` prints one: `postgresql://backgammon@127.0.0.1:55440/postgres`). The tests create `bg_test_<process id>_template` and `bg_test_<process id>_<n>` on it, drop each after its test and the template, and any leftover, when the session ends, and never touch another database. A URL that cannot be used fails the test, in or out of CI. The URL is a secret and is never printed.
  2. **A container**, when it is unset: PostgreSQL 17 (`postgres:17.11`) in a testcontainer, one per session. The reaper container (Ryuk) stays off (`TESTCONTAINERS_RYUK_DISABLED=true`, exported by the Makefile). CI uses this.
  3. **Neither:** a local run skips those tests and says how to run them; with `CI` set it fails them.

  The MCP server's acceptance test (`sdk/mcp/tests/test_acceptance.py`, BG-62) uses the same helper: it starts the real server as a separate process over the database, issues a token with `backgammon-bots`, and plays whole matches through `backgammon-mcp` over stdio, so `make test-backend` runs it on the same server.
- **Coverage:**
  - backend ≥ 90%, with the engine at 100% branch coverage from M1;
  - frontend: domain ≥ 95%, shared ≥ 90%, features ≥ 80%.
- **Location:** each Python package has its own `tests/` folder; frontend tests sit next to the code (`*.test.ts[x]`).

### Version control
- **Commits:** Conventional Commits (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`, `ci:`, `build:`), checked by the commit-msg hook.
- **Branches:** always branch from an up-to-date `main`.

### Workflow
`/prd` → `/blueprint` → `/blueprint-to-tickets` → `/spec` → `/plan` → `/implement`, with `/adr` for any cross-cutting decision. The steps are agent skills that are not published with the repository (a checkout that has them keeps them in `.claude/skills/`); everything they produce is in `.knowledge/artifacts/`.

---

## Project Structure

```
.
├── .claude/              # Claude configuration
│   └── rules/            # Path-scoped rules (backend, frontend, contracts, docs); the workflow skills and the standards packs are not published (BG-94)
├── .github/              # CI workflows (switched off since 2026-12-25: `make check` is the gate), Dependabot, PR and issue templates
├── .knowledge/           # Knowledge base: chapters, PRD, blueprint, ADRs, ticket specs/plans
├── backend/              # Python packages (uv workspace members)
│   ├── ai/               # backgammon_ai: Policy and Agent contracts, bots, process-pool agents (M2), the TD network, the LLM players and the arena; models/ holds the committed champion (champion/, M4), the promoted variants (td-raw-160/, td-expert-80/, td-expert-160/, td-expert-deep/, BG-87, BG-88; td-expert-deep-1m/, the same network trained to a million games, BG-93) and the bots' ratings report (ratings.json); benchmarks/ (search, TD models' speed) and scripts/ (the clips' data and layout, BG-89)
│   ├── engine/           # backgammon_engine: pure rules (M1)
│   ├── protocol/         # backgammon_protocol: the wire contract (Pydantic models, mappers)
│   ├── server/           # backgammon_server: use cases, ports, in-memory adapters, main.py (M2); its performance benchmark in benchmarks/ (BG-75)
│   └── training/         # backgammon_training: offline TD(λ) self-play, the gate and the promotion of a champion: the backgammon-train, backgammon-gate and backgammon-promote commands (M4; never in the server image)
├── contracts/            # Golden fixtures (fixtures/) and the generated wire contract (openapi.json)
├── docs/                 # Sphinx site (conf.py mirrors .knowledge pages at build time)
├── documents/            # The owner's own books as PDFs, and what is derived from them (git-ignored, never committed: copyrighted; BG-90)
├── observability/        # The optional Compose profile's files: Prometheus's configuration and alert rules, Grafana's provisioning and its one dashboard (BG-74)
├── frontend/             # React + TypeScript app (Vite): src/ (the layers and the dev-only pages, the clips' board among them), e2e/ (the playground suite, stack/ real games, readme/ and clip/ for the README's images and the shareable clips), scripts/ (the native stack suite, Lighthouse, the size budget, clips)
├── sdk/                  # Client SDKs: outside AIs reach the server only over the network
│   ├── mcp/              # backgammon_mcp: the MCP server over stdio, whose tools start, find and play a match through the Bot API; the backgammon-mcp command (BG-61, BG-62)
│   └── python/           # backgammon_bot: BotClient, the Bot protocol, BotRunner and an example bot (BG-51)
├── .dockerignore         # What the image's build context leaves out (an allowlist)
├── AGENTS.md             # This file
├── CHANGELOG.md          # The releases' entries (the first, 0.1.0, is drafted for the owner to tag: BG-81)
├── CLAUDE.md             # Imports AGENTS.md for Claude Code
├── CONTRIBUTING.md, SECURITY.md, README.md, LICENSE   # The project's front matter
├── Dockerfile            # Multi-stage image: the SPA, the server's dependency closure, a non-root runtime
├── Makefile              # Single entry point for every task
├── compose.yaml          # The local stack: PostgreSQL, the migration job and the app (BG-29)
├── compose.override.yaml # Development: reload, Vite on :3000 proxying /api and /ws, the database on 127.0.0.1:55432
├── compose.e2e.yaml      # The stack of the browser tests: the production image, PostgreSQL, a runner (BG-30)
└── pyproject.toml        # uv workspace root + shared ruff/mypy/pytest/import-linter config
```

Nothing is planned in the tree. What remains is the owner's (the acceptance report, `.knowledge/artifacts/tickets/BG-81/acceptance-report.md`, lists it):
- the Claude Code acceptance run of the MCP server (UAT-22): pending IT and Security approval; the runbook is `.knowledge/03-ai/13-mcp-server.md`;
- the first live ChatGPT game (BG-84), once the OpenAI account has credit, and a live Claude game in the browser (UAT-25);
- a screen-reader pass (VoiceOver) over the game room, and tagging release 0.1.0 (`CHANGELOG.md`).

---

## Project Navigation

### Knowledge base structure

`.knowledge/` is the primary knowledge base and must stay in sync with the codebase.

```
.knowledge/
├── index.md                    # Master index listing all chapters with descriptions
├── 00-getting-started/         # Chapter folders (numbered sequentially)
│   ├── index.md                # Chapter index listing all pages with descriptions
│   ├── 01-setup.md             # Individual pages (one topic per page)
│   └── extras/                 # Supporting assets (PDFs, images, etc.)
└── artifacts/                  # Workflow outputs: PRDs, blueprints, ADRs, tickets
```

**Key principles:**
- Each page covers a single topic.
- Chapters and pages use sequential `NN-` numbering.
- Indexes stay in sync with the filesystem. Update the index whenever you add or remove a page.
- Every index entry has a one- or two-sentence description line under its heading.
- Pages that the docs site mirrors (getting started, architecture and ADRs, game domain, protocol, AI, frontend and operations) follow the rules in `.claude/rules/knowledge-docs.md`.

**Index format example:**

*Master index (`.knowledge/index.md`):*
```markdown
# Knowledge Base Index

## 00-getting-started - Getting Started
Project onboarding, setup instructions, and quick-start guides
```

*Chapter index (`.knowledge/00-getting-started/index.md`):*
```markdown
# Getting Started

## 01-setup.md - Setup
Prerequisites and the commands that get a working environment
```

---

## Quick Reference

```bash
make help              # list every target
make setup             # install dependencies and git hooks
make dev               # frontend dev server (http://localhost:3000)
make api               # backend API with reload (http://localhost:8000, docs at /api/v1/docs); BG_LOG_FORMAT=json make api 2>&1 | jq -R 'fromjson?' reads its logs
set -a; . ./.env; set +a; make api   # the same, with the git-ignored .env's BG_ANTHROPIC_API_KEY: the Claude bots play (BG-65)
make check             # lint, types, tests, size budget, context, contract drift (CI also runs make test-properties)
make test              # all unit tests (make test-backend / make test-frontend)
make test-properties   # Python tests at 2,000 Hypothesis examples each, no coverage
make lint              # linters and format checks (make lint-backend / make lint-frontend)
make format            # auto-format Python and TypeScript
make typecheck         # mypy --strict and tsc
make gen-types         # export contracts/openapi.json and regenerate the TypeScript client
make check-types       # fail if regenerating would change them (CI's contract-drift job)
make size-frontend     # build the frontend, fail if its gzipped JavaScript or CSS is over frontend/budgets.json (part of make check, BG-77)
make lighthouse        # Lighthouse on the ten main pages, mobile and desktop, median of 3; fails under 90 performance or 95 accessibility; about 25 minutes (BG-77)
make e2e-prod ARGS="accessibility-sweep keyboard --project=chromium"  # stack specs against the production build that the app serves, no Docker (BG-77)
make readme-assets     # the README's animated demo (docs/assets/readme-demo.webp) and strip of the themes, made by Playwright and Pillow natively, about a minute, never part of check (BG-79)
make clip RECORD=... GAME=2 [MOVES=39-48]  # a shareable vertical clip of a recorded game (WebP and WebM in frontend/clips/, git-ignored), made natively with the real board, Chromium and Pillow; ID=double-hit for a candidate, make clips for all (BG-89)
make docs              # build the docs site (make docs-serve to preview on :8001)
make db-local-up       # a PostgreSQL with no Docker: .local/postgres on 127.0.0.1:55440 (initdb and pg_ctl on the PATH); prints its BG_DATABASE_URL and BG_TEST_DATABASE_URL (BG-85)
make db-local-url      # print that BG_DATABASE_URL and nothing else: export BG_DATABASE_URL="$(make -s db-local-url)"
make db-local-down     # stop it; its data stays
BG_TEST_DATABASE_URL=postgresql://backgammon@127.0.0.1:55440/postgres make test-backend  # the PostgreSQL tests on that server, no container
make db-up             # with Docker: the Compose database alone, on 127.0.0.1:55432; prints its BG_DATABASE_URL
make db-migrate        # apply the migrations to BG_DATABASE_URL (refuses when it is unset)
make db-down           # stop it; the data volume stays
uv run backgammon-bots create NAME    # register an outside bot (needs BG_DATABASE_URL, e.g. make db-up); prints its id
uv run backgammon-bots issue BOT      # issue its Bearer token: printed once, only a SHA-256 hash is stored
uv run backgammon-bots list           # the bots and their tokens by prefix
uv run backgammon-bots revoke PREFIX  # revoke a token: the server refuses it at once
uv run backgammon-bots match WHITE BLACK [--length N | --money | --jacoby]  # set up a match between two bots (BG-60)
uv run backgammon-bots llm off|on|status|clean-up   # the paid models' live kill switch, the UTC day's spend per model, the old records' removal (BG-65)
make docker-up         # build and start the Compose stack (dev override: Vite on :3000, API on :8000)
make docker-down       # stop it; the database volume stays (docker compose down --volumes deletes it)
make docker-logs       # follow its logs
make observability-up  # the stack with Prometheus (:9090, alert rules at /alerts) and Grafana (:3300, one dashboard), on 127.0.0.1 only; make observability-down stops the two (BG-74)
make bench             # move-generation benchmark: reference vs fast generator
make bench-server      # the real server over loopback: commands' round trip, throughput, memory, a 200-event catch-up and the ladder against its deadlines, on the in-memory store and, with BG_BENCH_DATABASE_URL, PostgreSQL; a few minutes, never part of check; ARGS passes options (BG-75)
make bench-server-check  # a short run against backend/server/benchmarks/targets.json with a tolerance, a verdict per target, exit 1 if one fails; local only (BG-75)
make record-landing    # record the landing page's hero match again (TD 2-ply against TD 0-ply, seed 2, about half a minute, no paid model); ARGS="--check" only compares with the committed file (BG-76)
make e2e               # Playwright browser suite here (screenshots compare only in the image)
make e2e-docker        # the whole browser suite in the Linux image, screenshots included
make e2e-update        # regenerate the visual baselines in the Linux image
make e2e-native        # the whole stack suite with no Docker: builds, serves the production build from the app, runs Chromium (E2E_PROJECTS=all adds the browsers that play sound aloud); E2E_DATABASE_URL=... adds PostgreSQL, the fake Anthropic API and the operator project (BG-85)
make e2e-stack         # with Docker: real games in four browser profiles against the production image with PostgreSQL (compose.e2e.yaml)
make validate-context  # validate the coding-standards packs in .claude/context where a checkout has them (they are not published; the target skips without them)
make clean             # delete caches and build outputs
uv run backgammon-arena random random --seed 1  # two bots, 100 games; human plays one
uv run backgammon-arena claude-haiku-5-5 random --games 1 --env-file .env --record runs/ --max-spend-usd 2  # an LLM bot (claude-opus-5-5, claude-sonnet-5-5, claude-haiku-5-5, claude-fable-5-2, chatgpt, gpt-6-3-astra, gpt-6-luna): every game recorded as gzipped JSON Lines, and a spend cap in US dollars (100 by default, for 100 euros a day) that counts the day's other runs; exit status 3 when it stops a run (BG-82)
uv run backgammon-arena roundrobin claude-haiku-5-5 td-1ply --money --duplicate --games 20 --workers 8 --env-file .env --record runs/ --max-spend-usd 5  # single money games for each pair, an LLM field on threads (BG-83)
uv run backgammon-arena roundrobin claude-haiku-5-5 td-1ply --money --duplicate --games 20 --env-file .env --record runs/ --max-spend-usd 5 --strategy rag  # the same, with the LLM bot reading strategy notes: `rag` (the notes that fit each position), `primer` (the whole corpus) or `none`, the default (BG-86)
make book-corpus                                # OCR and cut every PDF in documents/ (the owner's own books, git-ignored, never committed) into a local corpus in documents/derived/<book>/ (macOS; a pinned one-off OCR tool; BG-90)
uv run backgammon-arena roundrobin claude-haiku-5-5 td-1ply --money --duplicate --games 20 --env-file .env --record runs/ --max-spend-usd 5 --strategy rag --strategy-corpus documents/derived/magriel-backgammon-1976  # `rag` over a local corpus instead of the packaged notes; the records name it by a label and a hash, never its text (BG-90)
uv run python backend/ai/scripts/book_corpus.py audit documents/derived/<book> runs/  # count the models' comments that share six words in a row with a book (it never prints them); `redact CORPUS RAW COMMITTED` writes the records that may be committed, those comments replaced by a marker (BG-90)
uv run backgammon-arena roundrobin claude-haiku-5-5 td-expert-deep-1ply --money --duplicate --games 20 --env-file .env --record runs/ --max-spend-usd 5 --strategy advice --advisor td-expert-deep-1ply  # the LLM bot shown an engine's top three plays (BG-91); `--strategy explain` plays the engine's play and the model explains it; `--strategy examples --examples-bank PATH` shows solved positions like the decision's
uv run python backend/ai/scripts/example_bank.py runs/bank-games --advisor td-expert-deep-1ply --out bank.jsonl.gz  # rank every decision of recorded games into a bank of solved positions for `--strategy examples` (BG-91)
uv run --with gnubg-nn==1.1.0a11 python backend/ai/scripts/gnubg_judge.py judgements.jsonl.gz RECORDS... --workers 5  # grade every recorded decision with GNU Backgammon, two rolls deep; GPL, so it runs beside the project and is never a dependency (BG-92)
uv run backgammon-arena llm-report runs/ --judgments judgements.jsonl.gz --results results.json --ratings-log log.json  # report recorded LLM games from their records alone: points per game, cost, latency, and the equity each play gave away against the TD champion (BG-83)
uv run backgammon-arena ratings LOG.json --out ratings.json  # FIBS ratings of a round-robin's --json log, with each bot's points per game against PubEval (BG-59); add `--pubeval-games 0` for a log with LLM bots
uv run backgammon-train runs/first --games 10000 --seed 1  # train the TD network (resumes if the folder holds a run); a variant: --encoding expert-v1 --hidden-layers 128,64 (BG-87, ADR-019)
uv run backgammon-gate runs/first --seed 0      # 10,000 duplicate-dice games against the champion (PubEval if none); writes a gating report, exits 1 if not passed
uv run backgammon-promote runs/first            # copy the candidate into models/champion/ only on a passing, matching, newest report; --name td-expert-80 writes models/td-expert-80/ instead and never the champion
uv run backgammon-guests clean-up   # the operator's removal of guests that never played (BG_DATABASE_URL)
BG_BOT_TOKEN=bgb_... uv run python sdk/python/examples/random_bot.py --length 3  # the SDK's example bot plays a match on the server at :8000
BG_BOT_TOKEN=bgb_... uv run backgammon-mcp      # the MCP server over stdio (an MCP client starts it: claude mcp add --env BG_BOT_TOKEN=... backgammon -- uv run backgammon-mcp; the owner's step)
uv run backgammon-bots snippets                 # copy-ready snippets for the SDK and the MCP server, with a placeholder for the token (no database needed)
```

---

**Last updated:** 2026-12-29
**Maintained by:** Solo
**Project status:** Delivered: milestones M0 to M6 are done and the final acceptance (BG-81, 2026-12-28) is recorded, with three owner-dependent items (UAT-22, the first live ChatGPT game, the tag). The platform runs locally, natively, and is not deployed (ADR-016, accepted as the local-only decision). The repository is public since 2026-12-29, with a history that starts at the workspace's set-up (BG-94)
