---
generated: 2026-12-23
source_blueprint: .knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md
blueprint_id: bg-platform
total_tickets: 84
dropped_tickets: 4
epics_count: 7
---

# Implementation Tickets: Backgammon Platform

**Source Blueprint:** `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md`

## Summary

This document contains 81 implementation tickets decomposed from the Backgammon Platform
blueprint, organized into 7 epics: one per milestone, M0 to M6. M3 was decomposed on
2026-12-24, while M2 was still in progress; M4 to M6 were decomposed on 2026-12-25, after the
scope change, while M3 was being built.

**Scope change (2026-12-24):** the owner dropped online play between people and user
accounts (PRD, "Scope Change"; ADR-010). M3 is re-planned as "Persistence and AI
connections": BG-38 to BG-41 (accounts) are dropped, eight tickets are re-scoped, and BG-52
(guest-session hardening) is added. The later milestones become M4 "TD-Gammon and the MCP
server", M5 "AI in the product" and M6 "Ship" (blueprint, Implementation Phases). EPIC-04 to
EPIC-06 are written for that scope from the start, so they hold no dropped tickets. They
settle several questions the scope change left open, each recorded in its epic: bot ratings
are computed offline and committed; the MCP server finds a game without a lobby; the operator
has a command line and no page; clocks and an admin console are not built.

**Conventions:**
- **Keys:** one global sequence, `BG-1`, `BG-2` and so on (`PROJECT_KEY: BG` in `AGENTS.md`),
  instead of a per-epic prefix. BG-1 is the M0 work already in progress.
- **Epics are milestones:** `EPIC-00` is M0, `EPIC-01` is M1, `EPIC-02` is M2, `EPIC-03` is
  M3, `EPIC-04` is M4, `EPIC-05` is M5 and `EPIC-06` is M6. From M1 on, each ticket names its
  lane: platform, built-in AI or external AI.
- **Extra fields:** every ticket adds `Milestone / Lane` and `Branch`. Branches follow
  `<prefix>/BG-<n>-<slug>`, with a prefix from `ft/`, `fix/`, `rf/`, `doc/`, `test/` and
  `conf/`. The M0 subtasks BG-2 to BG-6 add `Parent Task: BG-1` and share its branch.
- **Dependencies:** `Blocks` lists the tickets that need this one first; `Is Blocked By` lists
  this ticket's prerequisites.
- **Dropped tickets** keep their key and heading, with a status line that says why, so
  traces stay valid. They are struck through in the index, appear in no dependency list,
  get no branch, and are never implemented.
- **Workflow:** from M1 on, each ticket goes through `/spec`, `/plan` and `/implement`,
  test-first (Y415); its artifacts live in `.knowledge/artifacts/tickets/BG-<n>[-slug]/`. M0
  is executed directly from the approved build plan.
- **Tracker:** GitHub Issues, once the owner enables it. GitHub numbers issues and pull
  requests in one shared sequence, so the `BG-<n>` key goes in the issue title. The layout
  stays Jira-compatible, so `/ticket-to-jira` can still read these files.
- **Commands:** `make setup`, `make dev`, `make check`, `make test`, `make test-backend`,
  `make test-frontend`, `make lint`, `make format`, `make typecheck`, `make docs` and
  `make validate-context` exist from M0. `make e2e` arrives in M1 (BG-17), `make gen-types`
  (BG-25) and `make docker-up` (BG-29) in M2, and `make db-migrate` (BG-35) and `make db-up`
  (BG-37) in M3. M4 to M6 add the targets that their tickets name: `make bench-server`
  (BG-75), `make lighthouse` (BG-77) and the observability and demo targets (BG-74, BG-79).
- **Owner approval:** some steps in M4 to M6 need the owner, and the tickets say so instead of
  assuming it: registering the MCP server in Claude Code (company policy requires IT/Security
  approval), any Anthropic API spend, any hosting account, enabling GitHub Pages, CI changes
  beyond the approved plan and starting nightly runs.

**Quick Stats:**
- Total Tickets: 84 (plus 7 epic tickets), of which 4 were dropped on 2026-12-24 (BG-38 to
  BG-41), leaving 80 live tickets
- Total Epics: 7
- Epic Effort Breakdown: 4 High, 3 Medium, 0 Low
- Ticket Types (live): 74 Tasks, 5 Subtasks
- Ticket Effort Breakdown (live): 27 High, 48 Medium, 4 Low
- Lanes (live): 56 platform, 15 built-in AI, 8 external AI

**Epics Overview:**
- EPIC-00-FOUNDATIONS: M0 Foundations (6 tickets, Effort: Medium)
- EPIC-01-ENGINE-BOARD: M1 Engine and Board (12 tickets, Effort: High)
- EPIC-02-PLAYABLE-SLICE: M2 Playable Slice (16 tickets, Effort: High)
- EPIC-03-ACCOUNTS-PERSISTENCE: M3 Persistence and AI Connections (18 tickets, 4 of them
  dropped, so 14 live; Effort: High)
- EPIC-04-TD-GAMMON-MCP: M4 TD-Gammon and the MCP Server (13 tickets, Effort: High)
- EPIC-05-AI-IN-PRODUCT: M5 AI in the Product (17 tickets, Effort: Medium)
- EPIC-06-SHIP: M6 Ship (12 tickets, Effort: Medium)

**Ticket Index:**

| Key | Title | Type | Milestone / Lane | Effort | Branch |
|---|---|---|---|---|---|
| BG-1 | M0 foundations umbrella: clean monorepo baseline | Task | M0 / Platform | Low | `conf/BG-1-foundations` |
| BG-2 | Product and architecture documents for M0 | Subtask | M0 / Platform | Medium | `conf/BG-1-foundations` |
| BG-3 | Repository reset, agent configuration and hygiene files | Subtask | M0 / Platform | Medium | `conf/BG-1-foundations` |
| BG-4 | Python uv workspace and engine skeleton | Subtask | M0 / Platform | Medium | `conf/BG-1-foundations` |
| BG-5 | Frontend skeleton with strict TypeScript | Subtask | M0 / Platform | Medium | `conf/BG-1-foundations` |
| BG-6 | Makefile, CI workflows, docs skeleton and README | Subtask | M0 / Platform | High | `conf/BG-1-foundations` |
| BG-7 | Engine value objects and invariants | Task | M1 / Platform | Medium | `ft/BG-7-engine-value-objects` |
| BG-8 | Reference move generator and golden positions | Task | M1 / Platform | High | `ft/BG-8-movegen-oracle-goldens` |
| BG-9 | Fast move generator with differential tests and benchmark | Task | M1 / Platform | High | `ft/BG-9-fast-movegen` |
| BG-10 | PlayGraph legal-move graph | Task | M1 / Platform | High | `ft/BG-10-play-graph` |
| BG-11 | GNUBG Position ID and Match ID codecs | Task | M1 / Platform | Medium | `ft/BG-11-gnubg-codecs` |
| BG-12 | MatchDecider with cube, match rules and stateful tests | Task | M1 / Platform | High | `ft/BG-12-match-decider` |
| BG-13 | React rules in the TypeScript standards pack | Task | M1 / Platform | Low | `doc/BG-13-react-standards` |
| BG-14 | BoardGeometry and shared board fixtures | Task | M1 / Platform | Medium | `ft/BG-14-board-geometry` |
| BG-15 | SVG board with an HTML input overlay | Task | M1 / Platform | High | `ft/BG-15-svg-board-overlay` |
| BG-16 | Theme tokens, ThemeV1 schema and six presets | Task | M1 / Platform | Medium | `ft/BG-16-theme-presets` |
| BG-17 | Dev playground with visual baselines and accessibility scans | Task | M1 / Platform | Medium | `test/BG-17-playground-visual-baselines` |
| BG-18 | e2e workflow with nightly properties and benchmark | Task | M1 / Platform | Low | `conf/BG-18-e2e-nightly-workflow` |
| BG-19 | Wire protocol package | Task | M2 / Platform | Medium | `ft/BG-19-wire-protocol` |
| BG-20 | Policy and Agent contracts, RandomPolicy and process-pool agents | Task | M2 / Built-in AI | High | `ft/BG-20-policy-agent-pool` |
| BG-21 | Server application layer with in-memory repositories | Task | M2 / Platform | High | `ft/BG-21-server-application-core` |
| BG-22 | MatchSession actor and seat orchestration | Task | M2 / Platform | High | `ft/BG-22-match-session-actor` |
| BG-23 | REST API v1 and guest sessions | Task | M2 / Platform | Medium | `ft/BG-23-rest-api-guest-sessions` |
| BG-24 | WebSocket match channel with reconnect and idempotent commands | Task | M2 / Platform | High | `ft/BG-24-websocket-match-channel` |
| BG-25 | Contract export and TypeScript client generation | Task | M2 / Platform | Medium | `conf/BG-25-contract-codegen` |
| BG-26 | Frontend app shell, WsClient and GameSession | Task | M2 / Platform | High | `ft/BG-26-frontend-session-layer` |
| BG-27 | Move-graph input and game room UI | Task | M2 / Platform | High | `ft/BG-27-move-input-game-room` |
| BG-28 | Animation queue and sound | Task | M2 / Platform | Medium | `ft/BG-28-animation-sound` |
| BG-29 | Docker image and Compose stack | Task | M2 / Platform | Medium | `conf/BG-29-docker-compose` |
| BG-30 | Playable-slice end-to-end tests | Task | M2 / Platform | Medium | `test/BG-30-playable-slice-e2e` |
| BG-31 | Arena CLI | Task | M2 / Built-in AI | Medium | `ft/BG-31-arena-cli` |
| BG-32 | HeuristicPolicy | Task | M2 / Built-in AI | Medium | `ft/BG-32-heuristic-policy` |
| BG-33 | PubEvalPolicy | Task | M2 / Built-in AI | Medium | `ft/BG-33-pubeval-policy` |
| BG-34 | Claude agent with fake-client tests | Task | M2 / External AI | High | `ft/BG-34-claude-agent` |
| BG-35 | PostgreSQL repositories with SQLAlchemy and Alembic | Task | M3 / Platform | High | `ft/BG-35-postgres-repositories` |
| BG-36 | Durable matches: database wiring, startup sweeper and restart test | Task | M3 / Platform | Medium | `ft/BG-36-durable-matches` |
| BG-37 | PostgreSQL and the migration job in Docker Compose | Task | M3 / Platform | Low | `conf/BG-37-compose-database` |
| BG-38 | ~~Accounts with email and password, guest upgrade, sessions and roles~~ **Dropped** (2026-12-24) | Task | M3 / Platform | High | none |
| BG-39 | ~~GitHub and Google sign-in with OAuth and PKCE~~ **Dropped** (2026-12-24) | Task | M3 / Platform | Medium | none |
| BG-40 | ~~Sign-up, sign-in and account menu in the frontend~~ **Dropped** (2026-12-24) | Task | M3 / Platform | Medium | none |
| BG-41 | ~~Account emails: address verification and password reset~~ **Dropped** (2026-12-24) | Task | M3 / Platform | Medium | none |
| BG-42 | Preset picker and preferences in the browser (re-scoped) | Task | M3 / Platform | Medium | `ft/BG-42-preset-picker` |
| BG-43 | Theme editor with preview, contrast warnings and colour-blind simulation (re-scoped) | Task | M3 / Platform | High | `ft/BG-43-theme-editor` |
| BG-44 | Match history and replay API (re-scoped) | Task | M3 / Platform | Medium | `ft/BG-44-history-replay-api` |
| BG-45 | Match history page and replay viewer (re-scoped) | Task | M3 / Platform | Medium | `ft/BG-45-history-replay-viewer` |
| BG-46 | M3 end-to-end tests and acceptance runs (re-scoped) | Task | M3 / Platform | Medium | `test/BG-46-m3-acceptance-e2e` |
| BG-47 | Evaluator contract and expectiminimax n-ply search | Task | M3 / Built-in AI | High | `ft/BG-47-expectiminimax-search` |
| BG-48 | Fast search: batched evaluation, transposition table and time budget | Task | M3 / Built-in AI | Medium | `ft/BG-48-fast-search` |
| BG-49 | Bot users and hashed bot tokens issued by the operator (re-scoped) | Task | M3 / External AI | Medium | `ft/BG-49-bot-tokens` |
| BG-50 | Bot API: bot WebSocket and REST long-poll (re-scoped) | Task | M3 / External AI | High | `ft/BG-50-bot-api` |
| BG-51 | Python bot SDK with an example bot (re-scoped) | Task | M3 / External AI | High | `ft/BG-51-python-bot-sdk` |
| BG-52 | Guest-session hardening: hashed ids, sliding expiry, Origin checks, rate limits and clean-up (new) | Task | M3 / Platform | Medium | `ft/BG-52-guest-session-hardening` |
| BG-53 | TD network: Tesauro encoding, forward pass, model files and `TDEvaluator` | Task | M4 / Built-in AI | Medium | `ft/BG-53-td-network-evaluator` |
| BG-54 | `backgammon_training`: TD(λ) self-play with a gradient test | Task | M4 / Built-in AI | High | `ft/BG-54-td-training` |
| BG-55 | Gating and the first champion | Task | M4 / Built-in AI | High | `ft/BG-55-gating-champion` |
| BG-56 | TD-Gammon on the ladder: 0-, 1- and 2-ply bots | Task | M4 / Built-in AI | Medium | `ft/BG-56-td-bots-ladder` |
| BG-57 | Arena matches to n points with the cube, and round-robins | Task | M4 / Built-in AI | Medium | `ft/BG-57-arena-matches` |
| BG-58 | CubeStrategy: Janowski for money games, match-equity take points for matches | Task | M4 / Built-in AI | Medium | `ft/BG-58-cube-strategy` |
| BG-59 | FIBS ratings for bots from round-robins | Task | M4 / Built-in AI | Medium | `ft/BG-59-fibs-ratings` |
| BG-60 | Bot API match reads and matches the operator sets up | Task | M4 / External AI | Medium | `ft/BG-60-bot-match-reads` |
| BG-61 | `backgammon_mcp`: the server, its read and act tools and the rules resource | Task | M4 / External AI | High | `ft/BG-61-mcp-server` |
| BG-62 | MCP game finding and the Claude Code acceptance run | Task | M4 / External AI | Medium | `ft/BG-62-mcp-game-finding` |
| BG-63 | Built-in bot catalogue: the ladder as server seats, with ratings | Task | M5 / Platform | High | `ft/BG-63-bot-catalogue` |
| BG-64 | Position analysis: the network's probabilities for replays and commentary | Task | M5 / Platform | Medium | `ft/BG-64-position-analysis` |
| BG-65 | Claude in the product: seat, live kill switch, daily budget and usage | Task | M5 / External AI | High | `ft/BG-65-claude-in-product` |
| BG-66 | Commentary: the wire, storage and replay frames | Task | M5 / Platform | Medium | `ft/BG-66-commentary-backend` |
| BG-67 | Live AI arena: paced bot matches and watch-only connections | Task | M5 / Platform | High | `ft/BG-67-live-arena` |
| BG-68 | Bot picker and new-match setup | Task | M5 / Platform | Medium | `ft/BG-68-bot-picker` |
| BG-69 | Commentary panel in the game room and the replay | Task | M5 / Platform | Medium | `ft/BG-69-commentary-panel` |
| BG-70 | Win-probability chart in the replay viewer | Task | M5 / Platform | Medium | `ft/BG-70-win-probability-chart` |
| BG-71 | Arena and leaderboard pages | Task | M5 / Platform | High | `ft/BG-71-arena-leaderboard-pages` |
| BG-72 | M5 end-to-end tests and acceptance runs | Task | M5 / Platform | Medium | `test/BG-72-m5-acceptance-e2e` |
| BG-73 | Structured logs with request, match and command correlation (ADR-018) | Task | M6 / Platform | Medium | `ft/BG-73-structured-logs` |
| BG-74 | Metrics, and an optional dashboard and alert rules in Compose | Task | M6 / Platform | Medium | `ft/BG-74-metrics-observability` |
| BG-75 | Server performance targets from a benchmark | Task | M6 / Platform | Medium | `test/BG-75-server-performance` |
| BG-76 | Landing page with a hero board that replays an AI match | Task | M6 / Platform | Medium | `ft/BG-76-landing-hero` |
| BG-77 | Frontend quality budgets: Lighthouse, bundle size, accessibility and keyboard play | Task | M6 / Platform | High | `ft/BG-77-quality-budgets` |
| BG-78 | Docs site on GitHub Pages (ADR-015) | Task | M6 / Platform | Medium | `doc/BG-78-docs-site` |
| BG-79 | README hero: a demo video recorded by Playwright, and a strip of the themes | Task | M6 / Platform | Medium | `doc/BG-79-readme-hero` |
| BG-80 | Deployment: the free-host check, ADR-016 and a deployment if one exists | Task | M6 / Platform | Medium | `conf/BG-80-deployment` |
| BG-81 | Final end-to-end acceptance | Task | M6 / Platform | Medium | `test/BG-81-final-acceptance` |
| BG-82 | ChatGPT player, one arena bot per LLM model, recorded games and a spend guard | Task | M5 / Built-in AI | High | `ft/BG-82-llm-players-recorded-arena` |
| BG-83 | Recorded tournament of the LLM models and the TD network, and the comparison report | Task | M5 / Built-in AI | Medium | `test/BG-83-llm-tournament` |
| BG-84 | ChatGPT bots in the server's catalogue, beside Claude | Task | M5 / External AI | Medium | `ft/BG-84-chatgpt-seats` |
| BG-85 | Docker-free development: PostgreSQL tests, a development database and the browser stack suite, natively | Task | M6 / Platform | Medium | `conf/BG-85-docker-free` |
| BG-86 | Strategy knowledge for the LLM players through retrieval, and a recorded experiment against TD-Gammon | Task | M5 / Built-in AI | Medium | `test/BG-86-llm-strategy-rag` |
| BG-87 | TD model variants: expert inputs, larger and deeper networks, named models | Task | M4 / Built-in AI | High | `ft/BG-87-td-variants` |
| BG-88 | Train, compare and promote the TD variants | Task | M4 / Built-in AI | High | `test/BG-88-td-variants-campaign` |
| BG-89 | Shareable clips of the recorded games | Task | M6 / Platform | Medium | `ft/BG-89-shareable-clips` |
| BG-90 | Retrieval from the owner's own books, kept local, and a recorded re-run of BG-86 | Task | M5 / Built-in AI | Medium | `test/BG-90-book-rag` |
| BG-91 | The LLM players with the engine: its advice, solved examples, or its play to explain, and a full tournament of the trained networks | Task | M5 / Built-in AI | Medium | `ft/BG-91-llm-engine-aids` |
| BG-92 | The ladder: Claude's wins against PubEval and the TD networks, judged by GNU Backgammon | Task | M5 / Built-in AI | Medium | `ft/BG-92-ladder-gnubg-judge` |
| BG-93 | Keep training the best networks to a million games, graded by GNU Backgammon | Task | M4 / Built-in AI | Medium | `ft/BG-93-longer-training` |
| BG-94 | Publish the repository with a cleaned history | Task | M6 / Platform | Small | `conf/BG-94-public-release` |

**Recommended Implementation Order:**
1. EPIC-00-FOUNDATIONS - everything else builds on the workspace, the tooling and CI; BG-1 is
   already in progress on `conf/BG-1-foundations`.
2. EPIC-01-ENGINE-BOARD - the engine lane (BG-7 to BG-12) and the board lane (BG-13 to BG-17)
   run in parallel; BG-18 closes the milestone once the benchmark and the browser suite exist.
3. EPIC-02-PLAYABLE-SLICE - the platform lane (BG-19, BG-21 to BG-30) needs the engine's graph
   and decider; BG-20 opens the built-in AI lane (BG-31 to BG-33) and unblocks bot seats;
   the external AI lane (BG-34) follows the arena and the heuristic bot.
4. EPIC-03-ACCOUNTS-PERSISTENCE (M3 Persistence and AI connections, re-planned on
   2026-12-24) - BG-35 needs only BG-21's contract suite, so it can start at once, and the
   durable server (BG-36) and the history API (BG-44) follow it; the database wiring (BG-36)
   then opens the operator's bot tokens (BG-49) and the guest-session hardening (BG-52). The
   frontend tickets (BG-42, BG-43, BG-45) wait for M2's app shell (BG-26), and BG-42 and
   BG-43 need no backend at all. BG-37 and BG-46 wait for M2's Compose stack and end-to-end
   suite (BG-29, BG-30). The built-in AI lane (BG-47, BG-48) needs only M2's AI lane and
   starts when Heuristic (BG-32) lands. The external AI lane (BG-49 to BG-51) follows the
   database wiring and the match socket (BG-24); BG-46 and BG-51 close the milestone. BG-38
   to BG-41 are dropped and never implemented.
5. EPIC-04-TD-GAMMON-MCP (M4 TD-Gammon and the MCP server) - two lanes that meet only at the
   Bot API and the arena. The built-in AI lane is a chain: the network and its files (BG-53),
   the learner (BG-54), the gate and the committed champion (BG-55, the long pole: a training
   campaign of hours on the owner's machine), the champion on the ladder (BG-56), the cube
   strategy (BG-58) and the ratings (BG-59). Arena matches to n points (BG-57) need only M2's
   arena, so they run beside the chain and feed the cube strategy's measurement and the
   ratings. The external AI lane waits for M3's Bot API and SDK: match reads and operator-set
   matches (BG-60), then the MCP server (BG-61) and its game finding with the acceptance run
   (BG-62); registering it in Claude Code needs the owner.
6. EPIC-05-AI-IN-PRODUCT (M5 AI in the product) - backend first: the bot catalogue (BG-63)
   needs the TD bots, the cube strategy and the ratings; position analysis (BG-64) needs the
   network and the replay API; Claude's wiring and guards (BG-65) follow the catalogue;
   commentary (BG-66) needs both; the live arena (BG-67) needs the catalogue and the hardened
   sessions. The screens follow the services they show (BG-68 to BG-71), and BG-72 closes the
   milestone against a fake Anthropic endpoint, so no automated run spends money.
7. EPIC-06-SHIP (M6 Ship) - observability first (BG-73, BG-74) and the server's numbers
   (BG-75), all of which need only M5's backend; then the landing page (BG-76), the frontend's
   budgets over every page (BG-77), the README hero (BG-79), the docs site (BG-78) and the
   deployment decision (BG-80); BG-81 runs the final acceptance. Publishing the docs, any host
   and any CI change need the owner.

**Critical path (M4 to M6):** BG-53 -> BG-54 -> BG-55 -> BG-56 -> BG-58 -> BG-59 -> BG-63 ->
BG-67 -> BG-71 -> BG-76 -> BG-77 -> BG-81. The training campaign inside BG-55 sets its pace.
The rest runs beside it: BG-57, BG-60 to BG-62, and the parts of M5 that do not need the
network (Claude's guards, commentary, the arena with the bots that exist). If the campaign
cannot reach PubEval, the owner decides whether to continue or ship the ladder without a TD
rung (blueprint Risk 3), and the path shortens: BG-56, BG-58, BG-59 and the chart's data go
with it.

**Dependency Graph:**

```text
Epics
  EPIC-00-FOUNDATIONS (M0)
    -> EPIC-01-ENGINE-BOARD (M1)
         -> EPIC-02-PLAYABLE-SLICE (M2)
              -> EPIC-03-ACCOUNTS-PERSISTENCE (M3 Persistence and AI connections)
                   -> EPIC-04-TD-GAMMON-MCP (M4)
                        -> EPIC-05-AI-IN-PRODUCT (M5)
                             -> EPIC-06-SHIP (M6)

EPIC-00 (M0, all on conf/BG-1-foundations)
  BG-2 to BG-6 (subtasks) -> BG-1 (umbrella closes last)
  BG-3 -> BG-4, BG-5 -> BG-6

EPIC-01 (M1)
  Engine:  BG-4 -> BG-7 -> BG-8 -> BG-9 -> BG-10
           BG-7 -> BG-11
           BG-7, BG-9 -> BG-12
  Board:   BG-1 -> BG-13 -> BG-15, BG-16
           BG-5, BG-8 -> BG-14 -> BG-15 -> BG-17
           BG-5 -> BG-16 -> BG-17
  CI:      BG-7, BG-9, BG-17 -> BG-18

EPIC-02 (M2)
  Platform:     BG-10, BG-12 -> BG-19
                BG-12 -> BG-21 -> BG-22
                BG-19, BG-21 -> BG-23
                BG-19, BG-22, BG-23 -> BG-24
                BG-6, BG-19, BG-23 -> BG-25
                BG-23, BG-24, BG-25 -> BG-26 -> BG-27 -> BG-28
                BG-23, BG-24, BG-26 -> BG-29
                BG-18, BG-24, BG-27, BG-29 -> BG-30
  Built-in AI:  BG-9, BG-12 -> BG-20 -> BG-22 (bot seats)
                BG-20 -> BG-31 -> BG-32, BG-33
  External AI:  BG-20, BG-31, BG-32 -> BG-34

EPIC-03 (M3)
  Platform:     BG-21 -> BG-35
                BG-22, BG-35 -> BG-36
                BG-29, BG-35, BG-36 -> BG-37
                BG-16, BG-26 -> BG-42
                BG-16, BG-26, BG-42 -> BG-43
                BG-19, BG-23, BG-35 -> BG-44
                BG-26, BG-27, BG-44 -> BG-45
                BG-30, BG-37, BG-42, BG-45 -> BG-46
                BG-24, BG-35, BG-36 -> BG-52
  Built-in AI:  BG-20, BG-31, BG-32 -> BG-47 -> BG-48
  External AI:  BG-35, BG-36 -> BG-49
                BG-19, BG-22, BG-24, BG-36, BG-49 -> BG-50
                BG-49, BG-50 -> BG-51
  Dropped on 2026-12-24, with no edges: BG-38, BG-39, BG-40, BG-41

EPIC-04 (M4)
  Built-in AI:  BG-47, BG-48 -> BG-53
                BG-31, BG-33, BG-53 -> BG-54 -> BG-55
                BG-20, BG-48, BG-53, BG-55 -> BG-56
                BG-12, BG-31, BG-32, BG-33 -> BG-57
                BG-12, BG-53, BG-56, BG-57 -> BG-58
                BG-56, BG-57, BG-58 -> BG-59
                BG-53, BG-54, BG-55, BG-56 -> BG-87 -> BG-88
  External AI:  BG-49, BG-50 -> BG-60
                BG-51, BG-60 -> BG-61 -> BG-62

EPIC-05 (M5)
  Platform:     BG-23, BG-36, BG-50, BG-56, BG-58, BG-59 -> BG-63
                BG-44, BG-53, BG-55 -> BG-64
                BG-64, BG-65 -> BG-66
                BG-22, BG-24, BG-36, BG-44, BG-52, BG-63 -> BG-67
                BG-27, BG-42, BG-63, BG-65 -> BG-68
                BG-27, BG-45, BG-66 -> BG-69
                BG-45, BG-64 -> BG-70
                BG-27, BG-45, BG-59, BG-63, BG-67 -> BG-71
                BG-30, BG-46, BG-51, BG-65, BG-67, BG-68, BG-69, BG-70, BG-71 -> BG-72
  External AI:  BG-22, BG-34, BG-36, BG-63 -> BG-65
  Built-in AI:  BG-34, BG-57, BG-59 -> BG-82
                BG-55, BG-56, BG-58, BG-59, BG-82 -> BG-83
                BG-82, BG-83 -> BG-86
                BG-83, BG-86 -> BG-90
                BG-83, BG-86, BG-88 -> BG-91
                BG-91 -> BG-92
                BG-88, BG-92 -> BG-93
  External AI:  BG-65, BG-82 -> BG-84 (and credit on the OpenAI account)

EPIC-06 (M6)
  Platform:     BG-65, BG-67 -> BG-73
                BG-65, BG-67, BG-73 -> BG-74
                BG-63, BG-67 -> BG-75
                BG-45, BG-67, BG-71 -> BG-76
                BG-72, BG-76 -> BG-77
                BG-72, BG-74 -> BG-78
                BG-72, BG-76, BG-77 -> BG-79
                BG-73, BG-74, BG-75 -> BG-80
                BG-72 to BG-80 -> BG-81
                BG-30, BG-35, BG-37, BG-72, BG-77 -> BG-85
                BG-79, BG-83 -> BG-89
                BG-81 -> BG-94
```

---

## Epic Tickets

- [ ] **EPIC-00-FOUNDATIONS: M0 Foundations**

**Issue Type:** Epic

**Summary:** M0 Foundations

**Effort Estimate:** Medium (for reference only)

**Labels:** m0, platform, infrastructure, tooling, ci, docs

**Description:**
Turn the repository from an unrelated ML-forecasting template into a clean, documented
monorepo: one toolchain per language, one Makefile, a CI pipeline with a single required
check, a docs site that fails on warnings, and the process documents (PRD, blueprint,
ADR-001 to ADR-006, tickets). Everything in M0 lands on `conf/BG-1-foundations`; BG-1 is
the umbrella and BG-2 to BG-6 are its subtasks.

**Scope:**
- [ ] Product and architecture documents (BG-2)
- [ ] Repository reset, agent configuration and hygiene files (BG-3)
- [ ] Python uv workspace and engine skeleton (BG-4)
- [ ] Frontend skeleton (BG-5)
- [ ] Makefile, CI workflows, docs skeleton and README (BG-6)

**Key Deliverables:**
- The ML template removed; `CLAUDE.md`, `.claude/rules/` and `AGENTS.md` reset for the new
  stack
- The uv workspace with `backend/engine`, and the Vite frontend, each with a smoke test
- The Makefile, pre-commit, `ci.yml`, `docs.yml`, Dependabot, a Sphinx docs skeleton and the
  README skeleton
- The PRD, the blueprint, ADR-001 to ADR-006, the architecture overview, the getting-started
  chapter and the M0 to M2 tickets

**Dependencies:**
- Depends on: the build plan approved on 2026-12-23
- Blocks: EPIC-01-ENGINE-BOARD, EPIC-02-PLAYABLE-SLICE

**Acceptance Criteria:**
- [ ] On a fresh clone, `make setup check docs validate-context` passes
- [ ] CI is green: the pull request from `conf/BG-1-foundations` shows `ci-ok` passing
- [ ] No ML-template code or configuration remains
- [ ] The PRD, the blueprint, ADR-001 to ADR-006 and the M0 to M2 tickets are committed

**Related Blueprint Sections:**
- Implementation Phases > Phase 1: M0 Foundations
- Major Components > Component 11: Tooling, CI, Containers and Docs
- Technical Decisions > Decisions 1 to 6

**Notes:**
CI and workflow changes listed in the build plan are approved with it. Enabling GitHub
Issues, GitHub Pages and Dependabot, and confirming the license (MIT suggested), still need
the owner's OK.

---

- [ ] **EPIC-01-ENGINE-BOARD: M1 Engine and Board**

**Issue Type:** Epic

**Summary:** M1 Engine and Board

**Effort Estimate:** High (for reference only)

**Labels:** m1, platform, backend, engine, frontend, testing

**Description:**
Build the complete rules engine (value objects, move generation, the legal-move graph,
codecs and the event-sourced match decider) and, in parallel, the board: geometry, the SVG
drawing with its input overlay, and the six theme presets, all rendered from shared golden
fixtures. The engine reaches 100% branch coverage and the board is checked visually and for
accessibility in real browsers.

**Scope:**
- [ ] Engine value objects and invariants (BG-7)
- [ ] Reference move generator and golden positions (BG-8)
- [ ] Fast move generator with differential tests and benchmark (BG-9)
- [ ] PlayGraph (BG-10) and GNUBG codecs (BG-11)
- [ ] MatchDecider with cube, match rules and stateful tests (BG-12)
- [ ] React rules in the TypeScript standards pack (BG-13)
- [ ] BoardGeometry, SVG board and overlay, theme presets (BG-14 to BG-16)
- [ ] Dev playground with visual baselines and axe (BG-17); e2e workflow (BG-18)

**Key Deliverables:**
- `backgammon_engine` complete: `legal_plays()`, `play_graph()`, `MatchDecider`, codecs
- About 60 golden positions shared through `contracts/fixtures/`
- The board, `ThemeV1` and six presets, the `/dev/playground` and its visual baselines
- ADR-007 (SVG board with an HTML overlay) and ADR-008 (theme system)
- `make e2e` and `.github/workflows/e2e.yml`, with nightly properties and benchmark

**Dependencies:**
- Depends on: EPIC-00-FOUNDATIONS
- Blocks: EPIC-02-PLAYABLE-SLICE

**Acceptance Criteria:**
- [ ] `uv run pytest backend/engine` reports 100% branch coverage
- [ ] Property tests run at 2,000 examples in CI and 100,000 nightly
- [ ] The golden positions and the movegen benchmark are in place
- [ ] Every fixture renders in all 6 presets, and axe is clean
- [ ] React rules are part of the TypeScript standards pack

**Related Blueprint Sections:**
- Implementation Phases > Phase 2: M1 Engine and Board
- Major Components > Component 1: Game Engine; Component 10: Frontend SPA
- Technical Decisions > Decisions 3, 4, 7 and 8

**Notes:**
The engine lane and the board lane can run in parallel: the board needs only the exported
golden positions from the engine. Playwright is introduced in this milestone, because the
playground's visual baselines need a real browser.

---

- [ ] **EPIC-02-PLAYABLE-SLICE: M2 Playable Slice**

**Issue Type:** Epic

**Summary:** M2 Playable Slice

**Effort Estimate:** High (for reference only)

**Labels:** m2, platform, ai-builtin, ai-external, backend, frontend

**Description:**
Deliver the first playable game. Platform lane: the wire protocol, the server with in-memory
repositories, REST and WebSocket, guest sessions, the move-graph UI, animation and sound, and
Docker Compose, so a guest can play Random or a hot-seat game in the browser. Built-in AI
lane: Heuristic, PubEval, process-pool agents and the arena CLI. External AI lane: the Claude
agent, tested through the arena and a fake client.

**Scope:**
- [ ] Platform: protocol (BG-19), server core, actor, REST and WebSocket (BG-21 to BG-24),
  contract codegen (BG-25), frontend session layer, move input and game room (BG-26, BG-27),
  animation and sound (BG-28), Docker and Compose (BG-29), end-to-end tests (BG-30)
- [ ] Built-in AI: Policy and Agent contracts with process-pool agents (BG-20), arena CLI
  (BG-31), Heuristic (BG-32), PubEval (BG-33)
- [ ] External AI: Claude agent with fake-client tests (BG-34)

**Key Deliverables:**
- `backgammon_protocol`, `backgammon_server` (in-memory adapters) and `backgammon_ai`
- A browser game against Random and in hot-seat, with reconnect, animation and sound
- `make gen-types` and `make docker-up`; the contract-drift job in CI
- `backgammon-arena`, `HeuristicPolicy`, `PubEvalPolicy`, `ClaudeAgent`
- ADR-012 (Policy/Agent split and the process pool) and ADR-014 (Claude opponent and cost
  controls)

**Dependencies:**
- Depends on: EPIC-01-ENGINE-BOARD
- Blocks: EPIC-03-ACCOUNTS-PERSISTENCE

**Acceptance Criteria:**
- [ ] A 5-point match against Random can be played in the browser after `make docker-up`
- [ ] Reconnect and duplicate-command end-to-end tests pass
- [ ] `uv run backgammon-arena heuristic random --games 1000 --seed 1` gives at least 90%
  wins
- [ ] Every Claude fallback branch is covered by fake-client tests, and the Claude agent runs
  in the arena with the fake client

**Related Blueprint Sections:**
- Implementation Phases > Phase 3: M2 Playable Slice
- Major Components > Components 2 to 6 and 10
- Technical Decisions > Decisions 2, 3, 5, 6, 12 and 14
- Data Architecture > Data Flow

**Notes:**
The three lanes meet at BG-20: the platform needs its `Agent` contract and `RandomPolicy`
for bot seats. The Claude agent is not exposed to players until M5, where its cost guards
become product features. Since the scope change of 2026-12-24 they are global, as there are
no accounts: an API key present, a kill-switch and the operator's daily budget.

---

- [ ] **EPIC-03-ACCOUNTS-PERSISTENCE: M3 Persistence and AI Connections**

**Issue Type:** Epic

**Summary:** M3 Persistence and AI Connections (re-planned on 2026-12-24; it was "M3
Accounts and Persistence", and the key keeps that name so links stay valid)

**Effort Estimate:** High (for reference only)

**Labels:** m3, platform, ai-builtin, ai-external, backend, frontend, database, security

**Description:**
Make matches durable and open the platform to outside AIs. Platform lane: PostgreSQL behind
the ports M2 defined, a restart that resumes a match without re-rolling, hardened guest
sessions, the preset picker and the theme editor stored in the browser, and the history and
replay of a guest's own matches. Built-in AI lane: an expectiminimax search over the 21
rolls. External AI lane: bot tokens that the operator issues, the Bot API and the Python
SDK, so an outside bot can play a whole match.

**Scope:**
- [ ] Platform: PostgreSQL repositories (BG-35), durable matches and the startup sweeper
  (BG-36), the database in Compose (BG-37), the preset picker and preferences in the browser
  (BG-42), the theme editor (BG-43), history and replay (BG-44, BG-45), end-to-end
  acceptance (BG-46), guest-session hardening (BG-52)
- [ ] Built-in AI: the evaluator contract and expectiminimax search (BG-47), fast search
  (BG-48)
- [ ] External AI: bot users and operator-issued tokens (BG-49), the Bot API (BG-50), the
  Python SDK (BG-51)
- Dropped on 2026-12-24: accounts and sessions (BG-38), OAuth sign-in (BG-39), account
  screens (BG-40), account emails (BG-41)

**Key Deliverables:**
- PostgreSQL 17+ adapters that pass BG-21's contract suite, Alembic migrations,
  `make db-migrate` and `make db-up`, and Compose with the database and a migration job
- Hardened guest sessions (hashed session ids, sliding expiry, Origin checks on unsafe cookie
  requests, rate-limited guest creation, guest clean-up) and hashed bot tokens issued from
  the operator's command line
- The preset picker and the theme editor stored in the browser, the history page and the
  replay viewer
- `SearchPolicy` on the `Evaluator` contract, registered in the arena
- `/ws/bot`, the REST long-poll pair, and `backgammon_bot` with an example bot
- ADR-009 (persistence and contract tests) and ADR-010 (guest-only identity, accepted on
  2026-12-24)

**Dependencies:**
- Depends on: EPIC-02-PLAYABLE-SLICE
- Blocks: EPIC-04-TD-GAMMON-MCP

**Acceptance Criteria:**
- [ ] A restart mid-match resumes without re-rolling: BG-36's restart test passes over
  PostgreSQL, and `docker compose restart app` mid-match is recorded (BG-37, BG-46)
- [ ] A replay matches the snapshot: the replay's last frame equals the stored final
  snapshot, in the API's tests and in the browser (BG-44 to BG-46)
- [ ] 1-ply beats 0-ply: a duplicate-dice arena run shows the search at 1-ply beating its own
  0-ply play with 95% confidence (BG-47)
- [ ] An SDK bot finishes a match: the example bot, with a token the operator issued, plays
  a whole match against a built-in bot, over the bot socket and over long-poll (BG-51)

**Related Blueprint Sections:**
- Implementation Phases > Phase 4: M3 Persistence and AI Connections
- Major Components > Components 3, 4, 5, 8 and 10
- Technical Decisions > Decisions 9, 10, 12 and 14
- Data Architecture

**Notes:**
BG-35 is the shared foundation: most platform tickets and the external AI lane build on it,
while the built-in AI lane needs only M2's AI lane. Since the scope change of 2026-12-24 the
owner has nothing to set up for M3: no OAuth apps and no email provider, and every test runs
without secrets. Open product questions settled in M3 specs: guest retention (PRD OQ-06,
BG-52), the replay's win-probability chart (OQ-08, BG-44; the chart itself is M5's, BG-64 and
BG-70) and Bot API limits (OQ-11, BG-49 and BG-50). Account emails (OQ-07) closed with the
accounts.

---

- [ ] **EPIC-04-TD-GAMMON-MCP: M4 TD-Gammon and the MCP Server**

**Issue Type:** Epic

**Summary:** M4 TD-Gammon and the MCP Server (written on 2026-12-25 for the re-scoped plan; it
was "M4 Online Play")

**Effort Estimate:** High (for reference only)

**Labels:** m4, ai-builtin, ai-external, backend, ai, training, mcp, ratings

**Description:**
Teach the built-in AI, let an LLM client play and rate the bots. Built-in AI lane: the TD
network and its model files, a numpy learner proved by a finite-difference gradient test, a
gate that promotes a champion only when it beats the incumbent with 95% confidence, the
champion on the ladder at 0, 1 and 2 plies, a cube strategy, matches to n points in the arena
and FIBS ratings from seeded round-robins. External AI lane: Bot API match reads and matches
the operator sets up, then the MCP server with its tools and its rules resource.

**Scope:**
- [ ] Built-in AI: the network, its encoding, its files and `TDEvaluator` (BG-53), the
  `backgammon_training` package (BG-54), gating and the first champion (BG-55), TD bots on the
  ladder (BG-56), `CubeStrategy` (BG-58), arena matches and round-robins (BG-57), FIBS
  ratings (BG-59)
- [ ] External AI: Bot API match reads and operator-set matches (BG-60), `backgammon_mcp`
  (BG-61), MCP game finding and the Claude Code acceptance run (BG-62)

**Key Deliverables:**
- `backgammon_ai`'s TD network, `weights.npz` and `manifest.json`, and the committed champion
  (about 65 KB) with its gating report
- `backgammon_training` with a gradient test, a self-play learner, a gating command and a
  promotion command; never installed in the server image
- `td-0ply`, `td-1ply` and `td-2ply` in the arena, `CubeStrategy`, `--length` and `--cube`
  in the arena and its round-robin
- A committed ratings report: FIBS ratings and points per game against PubEval, with their
  history
- `backgammon-mcp`, its tools, the `backgammon://rules` resource and the operator's snippets
- ADR-011 (FIBS rating for bots) and ADR-013 (numpy TD training)

**Dependencies:**
- Depends on: EPIC-03-ACCOUNTS-PERSISTENCE
- Blocks: EPIC-05-AI-IN-PRODUCT

**Acceptance Criteria:**
- [ ] TD beats PubEval: the network beats PubEval with 95% confidence over 10,000
  duplicate-dice games, and the gating report is recorded (BG-55)
- [ ] The champion plays on the ladder at 0, 1 and 2 plies (BG-56)
- [ ] Ratings repeat: a round-robin between the built-in bots updates each bot's FIBS rating
  and records the changes, and the same seed gives the same ratings (BG-59)
- [ ] An MCP client finishes a match: through `backgammon-mcp`, over stdio, with an
  operator-issued token, against a built-in bot, in an automated test; Claude Code does the
  same once the owner has approved its registration (BG-62)

**Related Blueprint Sections:**
- Implementation Phases > Phase 5: M4 TD-Gammon and the MCP Server
- Major Components > Components 5, 7 and 9
- Technical Decisions > Decisions 11, 12 and 13
- Risks and Mitigations > Risks 2 and 3

**Notes:**
BG-55's training campaign is the long pole and runs on the owner's machine; if it does not
reach PubEval, the owner decides how to go on (Risk 3). Registering the MCP server in Claude
Code needs the owner, because company policy requires IT/Security approval. Nothing in M4
spends on the Anthropic API. Questions settled in the tickets: where ratings are computed
(offline, committed), who is rated (built-in bots), how the MCP server finds a game
without a lobby (`start_match`, `list_matches`, `wait_for_turn`, and matches the operator sets
up) and where the network's code lives (inference in `backgammon_ai`, learning in
`backgammon_training`).

---

- [ ] **EPIC-05-AI-IN-PRODUCT: M5 AI in the Product**

**Issue Type:** Epic

**Summary:** M5 AI in the Product

**Effort Estimate:** Medium (for reference only)

**Labels:** m5, platform, ai-builtin, ai-external, backend, frontend, realtime, llm

**Description:**
Bring every AI to the browser. Backend: the whole ladder as server seats, with ratings; the
network's analysis of positions; Claude's seat with its global guards, a live kill switch, a
daily budget and usage records; commentary on the wire, in storage and in replays; and a live
arena of paced bot matches with watch-only connections. Frontend: the bot picker, the
commentary panel, the replay's win-probability chart, and the arena and leaderboard pages.

**Scope:**
- [ ] Platform: the bot catalogue (BG-63), position analysis (BG-64), commentary (BG-66), the
  live arena (BG-67), the picker (BG-68), the commentary panel (BG-69), the win-probability
  chart (BG-70), the arena and leaderboard pages (BG-71), end-to-end acceptance (BG-72)
- [ ] External AI: Claude in the product, with its guards and usage records (BG-65)

**Key Deliverables:**
- `GET /api/v1/bots`, every rung of the ladder as a server seat, and ratings from the
  committed report
- `PositionAnalyser`, the replay's optional `analysis` field and the chart
- Claude's seat, `backgammon-bots claude on|off|status`, the daily budget and `llm_usage`
- Commentary stored with events, sent on the match socket and returned in replays
- The arena scheduler, watch-only connections and ADR-017
- The picker, the commentary panel, the arena and watch pages and the leaderboard
- A fake Anthropic endpoint in `compose.e2e.yaml`, so no automated run spends money

**Dependencies:**
- Depends on: EPIC-04-TD-GAMMON-MCP
- Blocks: EPIC-06-SHIP

**Acceptance Criteria:**
- [ ] An end-to-end test picks the heuristic bot in the picker and plays a match to its end
  (BG-72)
- [ ] With an API key set, a match against Claude shows its comments and records its usage;
  the kill switch or a spent budget hides Claude and running games fall back to the heuristic
  bot (BG-65, BG-69, BG-72)
- [ ] An arena match can be watched live from another browser, and the watcher can neither act
  nor open a match with a person in it (BG-67, BG-71, BG-72)
- [ ] The bot leaderboard shows each bot's rating and its points per game against PubEval
  with confidence intervals (BG-63, BG-71)
- [ ] The operator issues and revokes a bot token from the command line, and a revoked token
  is refused at once (BG-49, re-run in BG-72)
- [ ] The replay shows the win-probability chart (BG-64, BG-70)

**Related Blueprint Sections:**
- Implementation Phases > Phase 6: M5 AI in the Product
- Major Components > Components 4, 5, 6 and 10
- Technical Decisions > Decisions 5, 11, 12 and 14
- Risks and Mitigations > Risks 4, 5 and 10

**Notes:**
The owner supplies the daily budget for Claude (PRD OQ-03) and approves any real Claude game,
which spends money; with no budget set, Claude is not offered. Questions settled in the tickets:
no operator page (the command line does the work, and a page would let HTTP mint
credentials), what the panel shows for bots other than Claude (PRD OQ-09: the network bots'
numbers, nothing for the others), watch-only connections for arena matches only, and the
win-probability chart in M5 (PRD OQ-08).

---

- [ ] **EPIC-06-SHIP: M6 Ship**

**Issue Type:** Epic

**Summary:** M6 Ship

**Effort Estimate:** Medium (for reference only)

**Labels:** m6, platform, observability, performance, accessibility, docs, deployment

**Description:**
Make the product ready to be judged: structured logs and metrics with an optional dashboard,
numeric server targets from a benchmark, the frontend's Lighthouse and accessibility budgets,
the landing page, the docs site on GitHub Pages, the README hero with a demo video recorded by
a Playwright spec, the deployment decision and, last, the final acceptance of every UAT
scenario. Clocks and an admin console are not built.

**Scope:**
- [ ] Observability: structured logs (BG-73), metrics and the optional Compose dashboard
  (BG-74)
- [ ] Budgets: the server's performance targets (BG-75), the frontend's Lighthouse,
  bundle-size, accessibility and keyboard-play budgets (BG-77)
- [ ] Showcase: the landing page and its hero (BG-76), the docs site (BG-78), the README hero
  (BG-79)
- [ ] Release: the deployment decision (BG-80) and the final acceptance (BG-81)

**Key Deliverables:**
- JSON logs correlated by request, match and command; `/metrics`; an `observability` Compose
  profile with one dashboard and alert rules; ADR-018
- The performance page with the targets of PRD OQ-04, `make bench-server`, `make lighthouse`
  and a bundle budget
- The landing page, the live docs site (or the owner's decision recorded), the README with its
  demo video and theme strip; ADR-015
- A deployment, or ADR-016's local-only decision, and the acceptance report with the PRD's
  checklist ticked

**Dependencies:**
- Depends on: EPIC-05-AI-IN-PRODUCT
- Blocks: the first release

**Acceptance Criteria:**
- [ ] Lighthouse scores at least 90, with accessibility at least 95, on the main pages, and a
  whole turn can be played by keyboard alone (BG-77)
- [ ] The observability in place: correlated JSON logs and metrics, and the dashboard and
  rules load in the optional profile (BG-73, BG-74)
- [ ] The docs site is live on GitHub Pages and the README carries its demo video, or the
  owner's decision about Pages is recorded in ADR-015 (BG-78, BG-79)
- [ ] A demo URL is live, or ADR-016 records the local-only decision (BG-80)
- [ ] Every UAT scenario has recorded evidence, and a fresh clone passes `make setup check
  docs validate-context` and starts with `make docker-up` (BG-81)

**Related Blueprint Sections:**
- Implementation Phases > Phase 7: M6 Ship
- Major Components > Component 11: Tooling, CI, Containers and Docs
- Technical Decisions > Decisions 15 and 16
- Non-Functional Requirements > Performance; Observability
- Risks and Mitigations > Risks 9 and 10

**Notes:**
Several steps need the owner: enabling GitHub Pages and setting `PAGES_ENABLED` (Pages from a
private repository needs a paid plan, or a public repository), any hosting account, CI changes
beyond the approved plan, the encoder for the demo video if it is installed on the host, and
the release tag. Questions settled in the tickets: clocks are dropped (they served timed
matches between people), the operator has no page, observability is logs, metrics and an
optional dashboard with nothing hosted, the landing page's hero is M6 (PRD OQ-15), and the
performance targets of PRD OQ-04 come from a measured baseline.

---

## Implementation Tickets by Epic

Detailed implementation tickets for each epic have been separated into individual files within the `bg-platform-tickets/` subdirectory. Each epic's tickets are organized in their own file for easier navigation and management.

**Epic Ticket Files:**
- [EPIC-00-FOUNDATIONS](./bg-platform-tickets/EPIC-00-FOUNDATIONS.md) - M0 Foundations (6 tickets)
- [EPIC-01-ENGINE-BOARD](./bg-platform-tickets/EPIC-01-ENGINE-BOARD.md) - M1 Engine and Board (12 tickets)
- [EPIC-02-PLAYABLE-SLICE](./bg-platform-tickets/EPIC-02-PLAYABLE-SLICE.md) - M2 Playable Slice (16 tickets)
- [EPIC-03-ACCOUNTS-PERSISTENCE](./bg-platform-tickets/EPIC-03-ACCOUNTS-PERSISTENCE.md) - M3 Persistence and AI Connections (18 tickets, 4 of them dropped)
- [EPIC-04-TD-GAMMON-MCP](./bg-platform-tickets/EPIC-04-TD-GAMMON-MCP.md) - M4 TD-Gammon and the MCP Server (13 tickets)
- [EPIC-05-AI-IN-PRODUCT](./bg-platform-tickets/EPIC-05-AI-IN-PRODUCT.md) - M5 AI in the Product (17 tickets)
- [EPIC-06-SHIP](./bg-platform-tickets/EPIC-06-SHIP.md) - M6 Ship (12 tickets)

**Note:** Epic definitions and summaries remain in this document above. For detailed task breakdowns, acceptance criteria, and implementation notes, please refer to the individual epic files linked above.
