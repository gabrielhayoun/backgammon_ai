# Backgammon AI

[![CI](https://github.com/gabrielhayoun/backgammon_ai/actions/workflows/ci.yml/badge.svg)](https://github.com/gabrielhayoun/backgammon_ai/actions/workflows/ci.yml)
[![E2E](https://github.com/gabrielhayoun/backgammon_ai/actions/workflows/e2e.yml/badge.svg)](https://github.com/gabrielhayoun/backgammon_ai/actions/workflows/e2e.yml)
[![Docs](https://github.com/gabrielhayoun/backgammon_ai/actions/workflows/docs.yml/badge.svg)](https://github.com/gabrielhayoun/backgammon_ai/actions/workflows/docs.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A backgammon platform in the browser where people play AIs, and AIs play each other. The AIs range from a heuristic bot to a neural network that teaches itself by self-play, and external AIs such as Claude can join through a Bot API or an MCP server.

It is also a portfolio project: the code is meant to be read. The rules engine is pure and dependency-free, the layers are enforced in CI, every decision has an ADR, and everything is tested first.

> **Status:** milestone **M0 (foundations)** is in progress: tooling, CI, docs and the design records. The rules engine and the board come in M1. See the roadmap below.

## Features (planned)

- **Full match play.** Doubling cube, gammons and backgammons, matches to N points with the Crawford rule, and money games with the Jacoby rule.
- **Play at once, no sign-up.** Everyone plays as a guest: your match history and replays are tied to your browser, which also keeps your themes. Play the bots, or a friend on the same device.
- **A board that feels good.** SVG board, animated moves, click or drag, keyboard play, and sounds. Six themes, including colour-blind-safe and high-contrast ones, plus a theme editor for colours and backgrounds, with contrast warnings and a colour-blind preview. Your choices stay in your browser, and a theme travels as a file or a link.
- **A landing page** with a hero board that replays a real bot match, and three ways in: play a bot, watch the arena, or play on one device.
- **AI players:**
  - **a bot picker** with the whole ladder in order: random → heuristic → PubEval → n-ply search → a TD-Gammon network trained by self-play, each with its measured rating;
  - **Claude opponents** (Haiku, Sonnet and Opus) that choose each play and say a line about it. They are guarded by the operator: a daily budget, a kill switch on the command line (`backgammon-bots llm off`) and a record of every paid call. When one is switched off or the budget is spent, Claude leaves the picker and a running game goes on with the heuristic bot, with a notice;
  - **a Commentary panel** in the game room, the arena and the replay: what a bot says, line by line, announced politely to screen readers; the TD network gives its win and gammon chances after each play;
  - **replays with a win-probability chart** of the network's estimate, linked to the event you step to;
  - **an AI arena**: pick any two bots, Claude against Claude or against the TD network included, and watch the match live from any browser (watchers can only watch), then replay it;
  - **a bot leaderboard** with each bot's rating and its points per game against PubEval, with confidence intervals;
  - external: a Python bot SDK and an MCP server so Claude Code or Claude Desktop can play, with bot tokens that the operator issues and revokes on the command line.

## Architecture at a glance

```mermaid
flowchart LR
  subgraph Clients
    web[React app]
    sdk[Python bot SDK]
    mcp[MCP server]
  end
  subgraph Server[backgammon_server]
    api[REST + WebSocket API] --> app[Use cases + MatchSession]
  end
  web -- legal-move graph / commands --> api
  sdk --> api
  mcp --> sdk
  app --> engine[backgammon_engine<br/>pure rules]
  app --> ai[backgammon_ai<br/>bots + Claude]
  ai --> engine
  app --> db[(PostgreSQL<br/>event log)]
```

- **The server decides what is legal.** After each roll it sends a graph of legal moves, and the client only walks that graph. No game rules live in TypeScript.
- **Matches are event-sourced.** Replays, reconnects and training data all come from the same log.
- **One seat contract.** Browsers, built-in bots, external bots and LLMs all play through the same commands.

The full design is in `.knowledge/artifacts/architecture/`, which holds the architecture overview and the ADRs, and in the documentation site (see [Documentation](#documentation)).

## Quickstart

Prerequisites: [uv](https://docs.astral.sh/uv/), Node.js 24 LTS, GNU make. uv installs Python 3.13 if needed.

```bash
make setup   # Python + Node dependencies and git hooks
make check   # lint, type checks, tests, context validation
make dev     # frontend on http://localhost:3000 (run make api beside it to play)
make docs    # documentation site in docs/_build/html
```

With Docker, `make docker-up` starts everything instead, PostgreSQL and the migrations included, and serves the app on <http://localhost:3000>; `make docker-down` stops it, and your matches stay in the database's volume. `make db-up` starts only the database, for `make api`.

## Documentation

The documentation site is built from the knowledge base in `.knowledge/` and the docstrings of every Python package: the architecture overview and the decision records, the game domain, the AI players, the frontend, the wire protocol with the REST reference and the Bot API, operations, and an API reference. It is not published on a public address: GitHub Pages from a private repository needs a paid plan, and [ADR-015](.knowledge/artifacts/architecture/ADR-015-docs-stack.md) records that decision and how to publish it later. Build and read it locally:

```bash
make docs        # build it into docs/_build/html; any warning fails the build
make docs-serve  # build it, then serve it on http://localhost:8001
```

The same pages are readable on GitHub, starting at [`.knowledge/index.md`](.knowledge/index.md).

## Repository layout

| Path             | What lives there                                                 |
| ---------------- | ---------------------------------------------------------------- |
| `backend/engine` | `backgammon_engine`: the pure rules engine (zero dependencies)   |
| `backend/…`      | protocol, AI, training and server packages (from M2)             |
| `sdk/python`     | `backgammon_bot`: the Python bot SDK                             |
| `sdk/mcp`        | `backgammon_mcp`: the MCP server, so an LLM client can play      |
| `frontend/`      | React + TypeScript app                                           |
| `docs/`          | Sphinx site, built from the docstrings and the knowledge base    |
| `.knowledge/`    | PRD, blueprint, ADRs, ticket specs and plans, onboarding chapter |
| `.claude/`       | Agent workflow skills, coding-standards packs, path-scoped rules |

## Roadmap

| Milestone                           | Scope                                                                                                                   |
| ----------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| **M0 Foundations**                  | Repo reset, uv workspace, frontend skeleton, CI, docs, PRD, blueprint, ADRs                                             |
| **M1 Engine & board**               | Rules engine with property tests; the themed SVG board                                                                  |
| **M2 Playable slice**               | REST/WebSocket server, play vs a bot in the browser; heuristic and Claude bots                                          |
| **M3 Persistence & AI connections** | PostgreSQL, durable matches, history and replays; theme editor; n-ply search; Bot API + SDK with operator-issued tokens |
| **M4 TD-Gammon & MCP**              | TD-Gammon training; MCP server; bot ratings                                                                             |
| **M5 AI in the product**            | Difficulty ladder, Claude commentary, live AI arena, bot leaderboard, bot management                                    |
| **M6 Ship**                         | Observability, performance and accessibility budgets, docs site, deployment (only if a free host exists)                |

## Engineering practices

- **Test-first.** Hypothesis property tests for the rules (2,000 examples each in CI, 100,000 in the nightly run); a Playwright browser suite with visual baselines and axe scans on every pull request that touches the frontend, and a stack suite that plays whole journeys (a match against a bot, a reconnect, the history, the theme, the replay) in four browser profiles against the production image with PostgreSQL; CI coverage gates.
- **Strict typing and docstrings.** `mypy --strict`, strict TypeScript, reStructuredText docstrings.
- **Architecture as code.** import-linter and eslint-plugin-boundaries contracts.
- **Documentation-first workflow.** PRD → blueprint → ADR → spec → plan → implement.
- **Conventional Commits,** checked by the git hooks; one `make check` locally and in CI.

## Credits

- **PubEval**, by Gerald Tesauro: the benchmark evaluation function he published on the rec.games.backgammon newsgroup in 1993, "as a public service to the backgammon programming community". Its race and contact weights ship verbatim, in the public domain, in `backend/ai/src/backgammon_ai/policies/pubeval_weights.py`, and the PubEval bot plays by them.
- **GNU Backgammon**: the engine's board layout and its Position ID and Match ID formats follow GNU Backgammon's.

## Contributing and security

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)
