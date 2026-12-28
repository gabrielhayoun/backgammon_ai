# Backgammon AI

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.13](https://img.shields.io/badge/python-3.13-blue.svg)
![React 19](https://img.shields.io/badge/react-19-61dafb.svg)
![TypeScript strict](https://img.shields.io/badge/typescript-strict-3178c6.svg)

<p align="center">
  <img src="docs/assets/readme-demo.webp" width="720" alt="A 27-second demo of the app: the landing page; a match against the TD-Gammon bot, where it hits and takes a double; its commentary; a theme change; two bots playing in the arena; and the replay of the match with its win-probability chart.">
</p>

A backgammon platform in the browser where people play AIs, and AIs play each other. The bots climb a ladder from a random mover to a TD-Gammon network that taught itself by self-play, and outside AIs, Claude among them, join through a Bot API, a Python SDK or an MCP server. You play as a guest, with nothing to sign up for, against a bot or with a friend on one device; you can also pick two AIs and watch them play live in the arena, then replay the match with the network's win probability after every move.

It is also a portfolio project, and the code is meant to be read. The rules engine is pure and has no dependencies, the layers are enforced by tools, every cross-cutting decision has an ADR, and everything was written test first.

The demo above is made by the product itself: a Playwright script plays a guest against the real app with seeded dice and takes a screenshot at each step. `make readme-assets` makes it again (see [README assets](frontend/README.md#readme-assets)).

## Quick start

You need [uv](https://docs.astral.sh/uv/), Node.js 24 LTS and GNU make. uv installs Python 3.13 if needed.

```bash
make setup   # uv sync, npm ci and the git hooks
make api     # the server on http://localhost:8000, with reload and development settings
make dev     # in a second terminal: the page on http://localhost:3000
```

Open <http://localhost:3000>. Without a database the server keeps everything in memory and says so when it starts; nothing survives a restart. To keep matches, history and replays, run a local PostgreSQL (its programs `initdb` and `pg_ctl` on your `PATH`, for example from `brew install postgresql@17`; no Docker):

```bash
make db-local-up                                   # PostgreSQL on 127.0.0.1:55440, data in .local/postgres
export BG_DATABASE_URL="$(make -s db-local-url)"   # in the terminal that runs make api
make db-migrate                                    # once
make api
```

`make db-local-down` stops it and keeps the data.

To play Claude, put a key in the git-ignored `.env` and start the server with it:

```bash
echo 'BG_ANTHROPIC_API_KEY=sk-ant-...' >> .env
set -a; . ./.env; set +a; make api
```

The three Claude bots (Haiku, Sonnet and Opus) then join the picker. A paid call is never made without the operator's limits: a daily budget (`BG_LLM_DAILY_BUDGET_USD`, 100 US dollars by default), a kill switch (`uv run backgammon-bots llm off`) and a record of every call. Without a key Claude is not offered, and nothing in the project calls a paid model.

Other commands you will use:

```bash
make check   # lint, type checks, tests and the contract check: what a change must pass
make docs    # the documentation site, in docs/_build/html
make help    # every target
```

Docker is optional, and nothing above needs it. If you prefer containers, `make docker-up` starts PostgreSQL, its migrations and the app in Compose (the development images, with reload: the page on <http://localhost:3000>, the API on <http://localhost:8000>), `COMPOSE_FILE=compose.yaml make docker-up` runs the production image alone on <http://localhost:8000>, and `make docker-down` stops either. These commands were not run while this README was written.

## Feature tour

- **Full match play.** The doubling cube, gammons and backgammons, matches to N points with the Crawford rule, and money games with the Jacoby rule.
- **Play at once, no sign-up.** Everyone is a guest: your match history and replays are tied to your browser, which also keeps your themes. Play a bot, or a friend on the same device.
- **A board that feels good.** An SVG board with animated moves, click, drag or keyboard play, and sounds. Six themes, including a colour-blind-safe and a high-contrast one, and a theme editor with contrast warnings and a colour-blind preview; a theme travels as a file or a link.

![One position drawn in the six themes: Classic Tournament, Walnut and Brass, Midnight, Nordic Minimal, Colour-blind Safe and High Contrast.](docs/assets/readme-themes.png)

- **A landing page** whose hero board replays a real bot match, with three ways in: play a bot, watch the arena, or play on one device.
- **A ladder of bots.** The picker lists them weakest first, each with its measured FIBS rating: Random (559), PubEval (1,382), a hand-written heuristic (1,459), a one-ply search (1,612) and the TD-Gammon network at 0 plies (1,917) and 1 ply (2,068); a TD 2-ply bot, which thinks for a few seconds a move, comes unrated. Ratings are relative, from 1,500 five-point matches played with the cube.
- **Claude opponents** that choose each play and say a line about it, guarded by the operator (see the quick start). When a Claude bot is switched off or the budget is spent, it leaves the picker and a running game goes on with the heuristic bot, with a notice.
- **Commentary** in the game room, the arena and the replay: what a bot says about its play, line by line, announced politely to screen readers; the TD network gives its win and gammon chances after each play.
- **Replays with a win-probability chart** of the network's estimate, linked to the event you step to.
- **An AI arena.** Pick any two bots, Claude against Claude or against the TD network included, and watch the match live from any browser (watchers can only watch), then replay it. A bot leaderboard shows each bot's rating and its points per game against PubEval, with confidence intervals.
- **Outside AIs.** A Python bot SDK (`backgammon_bot`) and an MCP server (`backgammon-mcp`) let your own bot, Claude Code or Claude Desktop play through the Bot API, with bot tokens that the operator issues and revokes on the command line (`uv run backgammon-bots --help`).
- **An operator's view.** Structured JSON logs with request, match and command correlation, Prometheus-format metrics, and an optional Grafana dashboard with alert rules in Compose (`make observability-up`).

## Claude against TD-Gammon

How well do the Claude models play backgammon? A recorded tournament of 472 single money games with a Claude model on one side, played with duplicate dice and judged by the network position by position, answers it: **the TD-Gammon network beats every Claude model**, and so does PubEval, the 1992 linear evaluator, except that the two dearest models, Opus and Fable, cannot be told apart from it. Of the three models played at length, Opus plays best, then Haiku, then Sonnet.

Points per game of the model (a gammon counts 2), with the games played; a negative number is a loss:

| Model | against TD 1-ply | against PubEval |
| --- | ---: | ---: |
| Claude Opus 5.5 | -0.79 (28 games) | -0.36 (28 games) |
| Claude Fable 5.2 | -1.00 (12 games) | -0.33 (12 games) |
| Claude Haiku 5.5 | -1.25 (100 games) | -1.10 (100 games) |
| Claude Sonnet 5.5 | -1.75 (48 games) | -1.23 (48 games) |

The whole tournament cost 84.56 US dollars. The method, the intervals, the quality of each play and three annotated plays are in the [LLM tournament report](.knowledge/03-ai/17-llm-tournament.md); the network itself, which taught itself for 300,000 games of self-play and beats PubEval by +0.39 points a game over 10,000 duplicate-dice games, is described in the [TD champion](.knowledge/03-ai/12-td-champion.md) page.

Knowledge did not close the gap: strategy notes, a real book, notes from expert articles and solved example positions all left the models where they were. The right tool did. Handed the network's own analysis of each position, every model chose the network's play 98% to 99.7% of the time and played at its level, for a quarter to a fifth of what it costs alone; told to let the network play and explain why, a model turns its numbers into reasons a person can follow. The [LLM with the engine](.knowledge/03-ai/23-llm-with-the-engine.md) report has the numbers, and a 90,000-game tournament of the five trained networks (TD Expert Deep at 1 ply is the strongest against the field).

## Architecture

```mermaid
flowchart TB
  subgraph Clients
    web[React app]
    sdk[Python bot SDK]
    mcp[MCP server]
  end
  claude[Claude Code or Desktop] -- MCP tools --> mcp
  subgraph Server[backgammon_server: one process]
    api[REST + WebSocket API] --> app[Use cases + MatchSession]
    infra[Infrastructure: database, bot pool]
  end
  web -- legal-move graph / commands --> api
  sdk --> api
  mcp --> api
  infra -. implements ports .-> app
  app --> engine[backgammon_engine<br/>pure rules]
  infra --> ai[backgammon_ai<br/>bots, search, TD network]
  ai --> engine
  infra --> db[(PostgreSQL<br/>event log)]
  ai -. optional .-> llm[Anthropic API]
  training[backgammon_training<br/>offline self-play] -- trains the champion --> ai
```

- **The server decides what is legal.** After each roll it sends a graph of legal moves, and the client only walks that graph. No game rules live in TypeScript.
- **Matches are event-sourced.** Replays, reconnects and the analysis all come from the same log.
- **One seat contract.** Browsers, built-in bots, outside bots and LLMs all play through the same commands.
- **Bots think off the event loop.** Built-in bots decide in a process pool with a deadline, and the heuristic bot plays if one is missed.

The full design is in `.knowledge/artifacts/architecture/`, which holds the [architecture overview](.knowledge/artifacts/architecture/architecture.md) and the ADRs.

## Repository layout

| Path | What lives there |
| --- | --- |
| `backend/engine` | `backgammon_engine`: the pure rules engine, with zero dependencies |
| `backend/protocol` | `backgammon_protocol`: the wire contract, as Pydantic models |
| `backend/ai` | `backgammon_ai`: the bots, the search, the TD network and its committed champion, the Claude opponent and the arena |
| `backend/server` | `backgammon_server`: the FastAPI app, use cases, ports and adapters (in memory and PostgreSQL) |
| `backend/training` | `backgammon_training`: offline TD(λ) self-play, the gate and the promotion of a champion; never in the server image |
| `sdk/python` | `backgammon_bot`: the Python bot SDK |
| `sdk/mcp` | `backgammon_mcp`: the MCP server, so an LLM client can play |
| `frontend/` | the React + TypeScript app, and its browser suites |
| `contracts/` | the generated wire contract and the golden fixtures that the engine and the board share |
| `docs/` | the Sphinx site, built from the docstrings and the knowledge base, and the README's images |
| `observability/` | Prometheus rules and the Grafana dashboard |
| `.knowledge/` | the knowledge base: chapters, PRD, blueprint, ADRs, ticket specs and plans |
| `.claude/` | agent workflow skills, coding-standards packs and path-scoped rules |
| `Dockerfile`, `compose*.yaml` | the production image and the local Compose stacks |
| `Makefile` | the one entry point for every task |

## Technology choices

Each choice has an architecture decision record. The ADRs are in `.knowledge/artifacts/architecture/`.

| Choice | ADR |
| --- | --- |
| A uv workspace of Python 3.13 packages, ruff and `mypy --strict` | [ADR-001](.knowledge/artifacts/architecture/ADR-001-toolchain-and-workspace.md) |
| Layers and package boundaries, enforced with import-linter | [ADR-002](.knowledge/artifacts/architecture/ADR-002-layering-and-package-boundaries.md) |
| The server sends a legal-move graph, and the client never implements a rule | [ADR-003](.knowledge/artifacts/architecture/ADR-003-legal-move-graph.md) |
| An event-sourced match decider | [ADR-004](.knowledge/artifacts/architecture/ADR-004-event-sourced-match-decider.md) |
| REST and a WebSocket protocol with idempotent commands | [ADR-005](.knowledge/artifacts/architecture/ADR-005-real-time-protocol.md) |
| The OpenAPI contract generates the TypeScript client | [ADR-006](.knowledge/artifacts/architecture/ADR-006-contract-codegen.md) |
| An SVG board under an HTML overlay of native buttons | [ADR-007](.knowledge/artifacts/architecture/ADR-007-svg-board-html-overlay.md) |
| Themes as versioned data, applied with CSS variables | [ADR-008](.knowledge/artifacts/architecture/ADR-008-theme-system.md) |
| PostgreSQL 17 with SQLAlchemy and Alembic, and repository contract tests | [ADR-009](.knowledge/artifacts/architecture/ADR-009-persistence-and-contract-tests.md) |
| Guests only: no accounts | [ADR-010](.knowledge/artifacts/architecture/ADR-010-guest-only-identity.md) |
| The FIBS rating formula for the bots | [ADR-011](.knowledge/artifacts/architecture/ADR-011-fibs-rating-for-bots.md) |
| Policies and agents, and a process pool for the bots | [ADR-012](.knowledge/artifacts/architecture/ADR-012-policy-agent-split-and-process-pool.md) |
| TD training in numpy | [ADR-013](.knowledge/artifacts/architecture/ADR-013-numpy-td-training.md) |
| The Claude opponent and its cost controls | [ADR-014](.knowledge/artifacts/architecture/ADR-014-claude-opponent-and-cost-controls.md) |
| A Sphinx site over the knowledge base, published only when it costs nothing | [ADR-015](.knowledge/artifacts/architecture/ADR-015-docs-stack.md) |
| Deployment: the platform stays local, and no public host is used (accepted 2026-12-28) | [ADR-016](.knowledge/artifacts/architecture/ADR-016-deployment.md) |
| The live arena and watch-only connections | [ADR-017](.knowledge/artifacts/architecture/ADR-017-live-arena-and-watch-only-connections.md) |
| Structured logs, then metrics, nothing hosted | [ADR-018](.knowledge/artifacts/architecture/ADR-018-observability.md) |
| TD model variants: encodings, architectures and how they are compared | [ADR-019](.knowledge/artifacts/architecture/ADR-019-td-model-variants.md) |

The frontend is React 19, TypeScript in strict mode, Vite and Tailwind CSS 4, with Zod 4 at the network edge; the backend is FastAPI over Pydantic v2; the AIs use numpy and the Anthropic SDK; the browser suites use Playwright with axe.

## Engineering practices

- **Test first.** Hypothesis property tests for the rules (`make test-properties` runs 2,000 examples each; the nightly profile 100,000); Vitest and Testing Library for the client; a Playwright browser suite with visual baselines and axe scans in four profiles (Chromium, Firefox, WebKit and an iPhone); and a stack suite that plays whole journeys (a match against a bot, a reconnect, the history, the theme, the replay) against the production image with PostgreSQL. Coverage gates: backend 90% (the engine, the SDK and the MCP server 100% of their branches); frontend domain 95%, shared code 90%, features 80%.
- **Layers enforced by tools.** import-linter and deptry on the Python side, `eslint-plugin-boundaries` on the TypeScript side; `backgammon_engine` has no dependencies and does no I/O, and a contract fails the build if that changes.
- **Strict typing and docstrings.** `mypy --strict`, strict TypeScript with `noUncheckedIndexedAccess`, and reStructuredText docstrings on every public module, class and function.
- **Contracts that cannot drift.** The server exports `contracts/openapi.json`; the TypeScript client and its Zod schemas are generated from it, and `make check-types` fails when a regenerated file differs. Golden positions in `contracts/fixtures/` are read by the engine and by the board.
- **Decisions on record.** PRD, blueprint, ADRs, then a spec and a plan for every ticket, in `.knowledge/`.
- **Performance with numbers.** One server instance holds a p95 command round trip of 21 ms in memory and 78 ms on PostgreSQL with 25 matches that never pause, and about 220 MiB resident; `make bench-server-check` compares a run with the recorded targets (see the performance page in the documentation).
- **Quality budgets.** Lighthouse at least 90 for performance and 95 for accessibility on ten pages (`make lighthouse`), a size budget for the gzipped initial JavaScript that `make check` enforces, axe on every page in all six themes, and a whole turn playable by keyboard alone.
- **Conventional Commits,** checked by a git hook, and one `make check` that runs everything locally. The GitHub Actions workflows are switched off for now, so a green `make check` is the gate.

## Documentation

The documentation site is built from the knowledge base in `.knowledge/` and the docstrings of every Python package: the architecture overview and the decision records, the game domain, the AI players, the frontend, the wire protocol with the REST reference and the Bot API, operations, and an API reference. It is not published on a public address: GitHub Pages from a private repository needs a paid plan, and [ADR-015](.knowledge/artifacts/architecture/ADR-015-docs-stack.md) records that decision and how to publish it later. Build and read it locally:

```bash
make docs        # build it into docs/_build/html; any warning fails the build
make docs-serve  # build it, then serve it on http://localhost:8001
```

The same pages are readable on GitHub, starting at [`.knowledge/index.md`](.knowledge/index.md).

## Running and deploying

The platform runs on your machine, natively: `make setup`, then `make api` and `make dev` in two terminals (see the quick start). It is not deployed anywhere, by the owner's choice: [ADR-016](.knowledge/artifacts/architecture/ADR-016-deployment.md) (2026-12-26) checked the free hosts, found that Railway Free with Neon Free would be fully free, and the owner declined to create the accounts and to expose the app publicly. There is no demo URL, so the animated demo above is the showcase. The documentation site is a local build too, with `make docs-serve`, and the repository is private. What a production run would need is in the deployment page of the documentation (`.knowledge/05-operations/06-deployment.md`).

## Credits

- **TD-Gammon and PubEval**, by Gerald Tesauro. TD-Gammon showed that a small neural network can teach itself backgammon by temporal-difference learning from self-play; the network here takes Tesauro's input encoding (196 inputs, where his had 198) and has 80 hidden units, as TD-Gammon 1.0 had, and it trains with TD(λ) on this project's own engine. PubEval is the benchmark evaluation function he published on the rec.games.backgammon newsgroup in 1993, "as a public service to the backgammon programming community". Its race and contact weights ship verbatim, in the public domain, in `backend/ai/src/backgammon_ai/policies/pubeval_weights.py`, and the PubEval bot plays by them.
- **The FIBS rating formula**, from the First Internet Backgammon Server, rates the bots (ADR-011): the chance of winning an n-point match from the rating difference, the points at stake and the ramp for a newcomer.
- **GNU Backgammon**: the engine's board layout and its Position ID and Match ID formats follow GNU Backgammon's.
- **The match equity table** the TD bots take their cube decisions from is Kazaross-XG2, which Neil Kazaross rolled out with eXtreme Gammon 2; Tom Keith published it on Backgammon Galore (2013), with an introduction by Rick Janowski.
- **Janowski's cube model**: Rick Janowski's 1993 model of a position's cubeful equity, a mix of a dead-cube and a live-cube equity weighted by a cube-life index (0.68 here). The TD bots use it to decide the cube in money games from the network's chances.

## Contributing and security

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)
