---
generated: 2026-12-23
source_blueprint: .knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md
blueprint_id: bg-platform
total_tickets: 34
epics_count: 3
---

# Implementation Tickets: Backgammon Platform

**Source Blueprint:** `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md`

## Summary

This document contains 34 implementation tickets decomposed from the Backgammon Platform
blueprint, organized into 3 epics: one per milestone, M0 to M2. Milestones M3 to M6 are
decomposed when they start.

**Conventions:**
- **Keys:** one global sequence, `BG-1`, `BG-2` and so on (`PROJECT_KEY: BG` in `AGENTS.md`),
  instead of a per-epic prefix. BG-1 is the M0 work already in progress.
- **Epics are milestones:** `EPIC-00` is M0, `EPIC-01` is M1, `EPIC-02` is M2. Within M1 and M2
  each ticket names its lane: platform, built-in AI or external AI.
- **Extra fields:** every ticket adds `Milestone / Lane` and `Branch`. Branches follow
  `<prefix>/BG-<n>-<slug>`, with a prefix from `ft/`, `fix/`, `rf/`, `doc/`, `test/` and
  `conf/`. The M0 subtasks BG-2 to BG-6 add `Parent Task: BG-1` and share its branch.
- **Dependencies:** `Blocks` lists the tickets that need this one first; `Is Blocked By` lists
  this ticket's prerequisites.
- **Workflow:** from M1 on, each ticket goes through `/spec`, `/plan` and `/implement`,
  test-first (Y415); its artifacts live in `.knowledge/artifacts/tickets/BG-<n>[-slug]/`. M0
  is executed directly from the approved build plan.
- **Tracker:** GitHub Issues, once the owner enables it. GitHub numbers issues and pull
  requests in one shared sequence, so the `BG-<n>` key goes in the issue title. The layout
  stays Jira-compatible, so `/ticket-to-jira` can still read these files.
- **Commands:** `make setup`, `make dev`, `make check`, `make test`, `make test-backend`,
  `make test-frontend`, `make lint`, `make format`, `make typecheck`, `make docs` and
  `make validate-context` exist from M0. `make e2e` arrives in M1 (BG-17), `make gen-types`
  (BG-25) and `make docker-up` (BG-29) in M2, and `make db-migrate` in M3.

**Quick Stats:**
- Total Tickets: 34 (plus 3 epic tickets)
- Total Epics: 3
- Epic Effort Breakdown: 2 High, 1 Medium, 0 Low
- Ticket Types: 29 Tasks, 5 Subtasks
- Ticket Effort Breakdown: 13 High, 18 Medium, 3 Low
- Lanes: 29 platform, 4 built-in AI, 1 external AI

**Epics Overview:**
- EPIC-00-FOUNDATIONS: M0 Foundations (6 tickets, Effort: Medium)
- EPIC-01-ENGINE-BOARD: M1 Engine and Board (12 tickets, Effort: High)
- EPIC-02-PLAYABLE-SLICE: M2 Playable Slice (16 tickets, Effort: High)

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

**Recommended Implementation Order:**
1. EPIC-00-FOUNDATIONS - everything else builds on the workspace, the tooling and CI; BG-1 is
   already in progress on `conf/BG-1-foundations`.
2. EPIC-01-ENGINE-BOARD - the engine lane (BG-7 to BG-12) and the board lane (BG-13 to BG-17)
   run in parallel; BG-18 closes the milestone once the benchmark and the browser suite exist.
3. EPIC-02-PLAYABLE-SLICE - the platform lane (BG-19, BG-21 to BG-30) needs the engine's graph
   and decider; BG-20 opens the built-in AI lane (BG-31 to BG-33) and unblocks bot seats;
   the external AI lane (BG-34) follows the arena and the heuristic bot.

**Dependency Graph:**

```text
Epics
  EPIC-00-FOUNDATIONS (M0)
    -> EPIC-01-ENGINE-BOARD (M1)
         -> EPIC-02-PLAYABLE-SLICE (M2)
              -> M3 Accounts and persistence (not yet decomposed)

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
- Blocks: M3 Accounts and persistence (not yet decomposed)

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
for bot seats. The Claude agent is not exposed to players until M5, where the cost guards
(registered users only, daily quota, kill-switch) become product features.

---

## Implementation Tickets by Epic

Detailed implementation tickets for each epic have been separated into individual files within the `bg-platform-tickets/` subdirectory. Each epic's tickets are organized in their own file for easier navigation and management.

**Epic Ticket Files:**
- [EPIC-00-FOUNDATIONS](./bg-platform-tickets/EPIC-00-FOUNDATIONS.md) - M0 Foundations (6 tickets)
- [EPIC-01-ENGINE-BOARD](./bg-platform-tickets/EPIC-01-ENGINE-BOARD.md) - M1 Engine and Board (12 tickets)
- [EPIC-02-PLAYABLE-SLICE](./bg-platform-tickets/EPIC-02-PLAYABLE-SLICE.md) - M2 Playable Slice (16 tickets)

**Note:** Epic definitions and summaries remain in this document above. For detailed task breakdowns, acceptance criteria, and implementation notes, please refer to the individual epic files linked above.
