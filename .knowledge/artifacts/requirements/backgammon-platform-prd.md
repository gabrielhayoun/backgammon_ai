# Backgammon Platform - Product Requirements Document

## Scope Change (2026-12-24)

On 2026-12-24 the owner narrowed the platform. Every id in this document is kept, so the
traces from the blueprint, the tickets and the specs stay valid: each goal, story, metric,
requirement, flow and scenario that the change touches is marked **Removed** or
**Re-scoped**, with the reason.

- **Removed: online play between people.** The lobby, invites, quick match, matchmaking and
  chat; spectating people's games; player ratings, player leaderboards and profiles.
- **Removed: user accounts.** Email and password, GitHub and Google sign-in, account
  emails, preferences synced to the server, and roles held by accounts.
- **Kept:**
  - play against the built-in bots, and hot-seat on one device;
  - the theme picker and the theme editor, stored in the browser;
  - outside AIs through the Bot API with hashed bot tokens, the Python bot SDK and the MCP
    server; with no accounts, the operator issues the bot tokens, for example with a
    command-line command;
  - PostgreSQL persistence: durable matches, and the history and replays of a guest's own
    matches;
  - every AI lane: n-ply search, the TD-Gammon network and its gating, the Claude opponent,
    the live AI arena where people watch bots play bots, and the bot leaderboard (only bots
    are rated);
  - shipping: the documentation, the README, performance and accessibility budgets,
    observability, and a deployment only if a fully free host exists.
- **User types** are now guests (people, known by a browser cookie), bots (built-in, and
  outside AIs with an operator-issued token) and the operator (whoever runs the server).
  ADR-010 records this guest-only identity.
- **The Claude opponent's cost guards are global:** an API key is configured, the
  kill-switch is off, and the operator's daily budget is not spent. A per-user quota cannot
  exist without accounts.
- **The milestones are re-planned:** M3 Persistence and AI connections, M4 TD-Gammon and the
  MCP server, M5 AI in the product, M6 Ship (section 6.1).

## 1. Document Metadata

| Field | Value |
|---|---|
| Status | **Delivered (2026-12-28).** Approved 2026-12-23, together with the build plan; scope change approved by the owner on 2026-12-24; milestones M0 to M6 are complete and the final acceptance (BG-81) is recorded in `.knowledge/artifacts/tickets/BG-81/acceptance-report.md`. Three items wait for the owner: UAT-22 (Claude Code over MCP, pending IT and Security approval), the first live ChatGPT game (no credit on the OpenAI account) and a live Claude game in the browser (UAT-25, covered by recorded evidence) |
| Owner | Hayoun-Gabriel |
| Designers | Hayoun-Gabriel (solo project) |
| Developers | Hayoun-Gabriel, working with AI coding agents |
| Stakeholders | Hayoun-Gabriel (owner and operator); portfolio reviewers (hiring managers, engineers); guest players; bot developers; LLM-tool users |
| Version | V3 - Final acceptance: the checklist ticked from the report, the open questions closed (2026-12-28); V2 - Scope change: no online play between people, no accounts (2026-12-24); V1 - Initial Draft (2026-12-23) |
| Last Updated | 2026-12-28 |
| Timeline | No fixed launch date. Delivered in shippable milestones M0 to M6; each milestone is tested and documented on its own |
| Related Documents | Blueprint `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md`; tickets `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets.md`; architecture overview and ADRs in `.knowledge/artifacts/architecture/`; build plan approved by the owner on 2026-12-23 (kept outside the repository; its decisions are recorded here, in the blueprint and in the ADRs) |

## 2. Executive Summary

The Backgammon Platform is a web-based backgammon game built to portfolio standard. Anyone can
open it and play at once: there are no accounts, and everyone is a guest, known by a browser
cookie that is the key to the history and the replays of their own matches. People play
built-in bots that range from a random mover to a TD-Gammon-style neural network that learns
by self-play, play an in-app Claude opponent, play a friend on the same device, or watch AI
play AI. People do not play each other online (scope change of 2026-12-24). Outside AI can
take a seat too: third-party bots connect through a Bot API and a Python SDK, and LLM clients
such as Claude Code or Claude Desktop connect through an MCP server, with bot tokens that the
operator issues. The rules are complete match-play backgammon (doubling cube, gammons and
backgammons, matches to N points with the Crawford rule, money games with an optional Jacoby
rule), and the board, checkers and background can be themed.

Today the repository holds no game code. It carries an unrelated ML-forecasting template whose
tooling contradicts itself (Poetry against uv, three line lengths, two Python versions, stale
rules, a docs workflow with no docs), so nothing in it shows how the owner builds software. The
platform fixes that. Its value is a playable, polished product plus visible engineering
practice: clear layers, typed class-oriented design, test-first development, decisions recorded
as ADRs, and generated documentation. The primary users are guest players, bot developers and
LLM-tool users, with the operator who runs the server; the main stakeholder audience is
portfolio reviewers. The expected impact is a credible portfolio piece that starts with one
command, and a reusable platform for AI experiments.

## 3. Goals & Success Metrics

### 3.1 Primary Goals

- **G1 - Correct, complete match play:** play full match-play backgammon in the browser,
  against a bot or against a person on the same device, with the rules enforced by the server
  so that no illegal move is ever possible. (Re-scoped 2026-12-24: no longer online.)
- **G2 - Durable guest play** (re-scoped 2026-12-24; was "Online play and accounts"): let
  anyone play at once as a guest, with matches that survive disconnects and restarts, and the
  history and replays of their own matches. Online play between people, accounts, roles,
  player ratings, spectating people's games and chat were removed by the scope change.
- **G3 - AI opponents and open AI access:** offer two AI tracks behind one seat contract: a
  built-in ladder from Random to a self-trained TD-Gammon network, and external AI (Bot API
  and SDK, MCP server, in-app Claude opponent).
- **G4 - Polished, accessible, themeable experience:** a board that feels good to play with
  mouse, touch or keyboard, with animation and sound, six theme presets and a theme editor, and
  accessibility checks on every preset.
- **G5 - Engineering showcase:** a monorepo whose layers, types, tests, docs and CI show how
  the owner builds software. Every milestone ships, one command starts it locally, and it is
  deployed only if a fully free host exists.

### 3.2 Success Metrics

| ID | Metric | Target | Measurement Method | Notes |
|---|---|---|---|---|
| SM-01 | Fresh-clone setup | `make setup check docs validate-context` passes; CI `ci-ok` is green | Run on a fresh clone and in GitHub Actions | M0, G5 |
| SM-02 | Engine correctness | 100% branch coverage of `backgammon_engine`; property tests pass at 2,000 examples in CI and 100,000 nightly | `uv run pytest backend/engine`; nightly workflow | M1, G1 |
| SM-03 | Rules regression set | About 60 hand-verified golden positions pass; movegen benchmark recorded | Golden test suite; benchmark report | M1, G1 |
| SM-04 | Themes render accessibly | Every fixture renders in all 6 presets; axe reports no violations | Playwright visual baselines and axe scans on `/dev/playground` | M1, G4 |
| SM-05 | Playable slice | A 5-point match against Random completes in the browser | Manual run after `make docker-up`; e2e suite | M2, G1 |
| SM-06 | Real-time robustness | Reconnect and duplicate-command end-to-end tests pass | `make e2e` (arrives in M1) in CI | M2, G2 |
| SM-07 | First real bot | Heuristic wins at least 90% against Random | `uv run backgammon-arena heuristic random --games 1000 --seed 1` | M2, G3 |
| SM-08 | Durable matches | A restart mid-match resumes without re-rolling; a replay matches the final snapshot | `docker compose restart app` mid-match; replay check | M3, G2 |
| SM-09 | Search and SDK | 1-ply search beats 0-ply; the SDK example bot finishes a match | Arena run; SDK example run | M3, G3 |
| SM-10 | Bot ratings (re-scoped 2026-12-24; was "Online play": people no longer play each other or get rated) | A round-robin between bots updates each bot's FIBS rating and records the change; the same seed gives the same ratings | Round-robin run report | M4, G3 |
| SM-11 | Learned bot | TD network beats PubEval with 95% confidence | Gating report over 10,000 duplicate-dice games | M4, G3 |
| SM-12 | LLM access | Claude Code finishes a full match over MCP | Manual run with `backgammon-mcp` registered in Claude Code | M4, G3 |
| SM-13 | AI in the product (re-scoped 2026-12-24: tokens are the operator's) | e2e test against the heuristic bot passes; the operator issues and revokes bot tokens from the bot-management page or the command line; arena games can be watched | e2e suite and manual checks | M5, G3 |
| SM-14 | Quality budgets | Lighthouse at least 90, accessibility at least 95; a whole turn playable by keyboard only | Lighthouse CI run; keyboard e2e spec | M6, G4 |
| SM-15 | Delivery | A demo URL is live, or an ADR records the local-only decision | ADR-016 and README | M6, G5 |
| SM-16 | Coverage gates | Backend at least 90% (engine 100% branch); frontend domain at least 95%, shared at least 90%, features at least 80% | Coverage gates in `make check` and CI | All milestones, G5 |

## 4. Definitions & Terminology

| Term | Definition |
|---|---|
| Backgammon | Two-player race-and-capture board game: each side moves 15 checkers around 24 points according to two dice and then bears them off. |
| Point | One of the 24 triangles on the board, numbered 1 to 24 from each side's own perspective (its pip numbers). |
| Checker | A playing piece; each side has 15 in standard backgammon. |
| Blot | A point that holds exactly one checker; it can be hit. |
| Hit | Landing on an opponent's blot, which sends that checker to the bar. |
| Bar | Where hit checkers wait. A side with checkers on the bar must enter them before making any other move. |
| Home board | A side's last six points (1 to 6 from its own perspective). |
| Bear-off | Removing checkers from the board, allowed once all of a side's checkers are in its home board. |
| Pip count | Total number of pips a side must move to bear off all its checkers; the standard race measure. |
| Opening roll | Each side rolls one die; the higher die moves first using both dice; ties are rolled again. |
| Play | A complete move for one roll: the sequence of checker moves that uses the dice legally. |
| Checker move | One checker moved by one die value. |
| Forced move | A roll with exactly one legal play; the UI plays it automatically. |
| Doubling cube | Cube that shows the stake multiplier (1, 2, 4 and so on). A side may offer to double before rolling. |
| Take / Drop | Responses to a double. A take continues the game at twice the stake and gives the taker the cube; a drop concedes the game at the stake before the double. |
| Gammon, backgammon (win) | A win worth 2 times the cube value (the loser has borne off no checker) or 3 times (the loser also has a checker on the bar or in the winner's home board). |
| Resignation | Conceding a single game, a gammon or a backgammon on one's own turn; the opponent accepts or rejects. |
| Match to N points | Games are played until one side reaches N points. |
| Crawford rule | In a match, the game right after a side first reaches N-1 points is played without the cube. |
| Post-Crawford | The games after the Crawford game; the cube is available again. |
| Money game | A session where each game is scored on its own. On this platform money games are unrated and involve no real money. |
| Jacoby rule | Optional money-game rule: gammons and backgammons count as single games unless the cube has been turned. |
| Beaver | Immediate redouble by the taker who keeps the cube; out of scope for v1. |
| Variant | A rule set with a different start layout or checker count (Nackgammon, Hypergammon). Added later, as data. |
| Hot-seat | Two people playing on one device, taking turns. |
| Guest | A real but unrated user identified by an opaque browser session cookie. Since the scope change of 2026-12-24 every person is a guest: a guest owns the history and replays of its matches while its browser keeps the cookie, and its themes and preferences live in the browser (ADR-010). |
| Registered account | **Removed (2026-12-24):** there are no accounts. Was: a user who signs in with email and password, or with GitHub or Google, and gets a rating, history and saved themes. |
| Role | A principal's permission set. Guests and bots hold the player role; the bot-owner and admin roles, which only accounts could hold, were removed on 2026-12-24 (ADR-010). |
| Bot owner | **Removed (2026-12-24):** bots have no owners; the operator registers them and issues their tokens. |
| Operator | Whoever runs the server. The operator registers outside bots, issues and revokes their tokens, and sets the Claude opponent's kill-switch and daily budget, through server-side commands or settings; the operator is not an account (ADR-010). |
| Seat | One side of a match. A human, an in-process bot, an external bot or an MCP-connected LLM can occupy it; all of them use the same commands and events. |
| Principal | The authenticated identity (a guest or a bot) on whose behalf a command runs; every permission check uses it. |
| Legal-move graph (PlayGraph) | What the server sends after a roll. Nodes are partial positions with the dice left, edges are single checker moves, leaves are the legal plays. The UI walks it and submits the chosen leaf id. |
| MatchDecider | Engine component that turns a command into events (`decide`) and applies events to state (`evolve`). |
| Event log | The append-only list of a match's events (dice, plays, cube actions and so on); state, replays and training data are rebuilt from it. |
| Snapshot | Saved match state, used to load a match quickly and to resync a client. |
| Command id (`cmd_id`) | UUIDv7 attached to every client command. A repeated id is acknowledged again instead of being applied twice. |
| Turn id (`turn_id`) | Identifies the decision a command answers. A command for an outdated decision is refused with `STALE_TURN`. |
| Sequence number (`seq`) | Position of an event in a match's log. Clients reconnect with the last number they saw. |
| Bot API | Public interface for external bots: a WebSocket, plus a REST long-poll pair, authenticated with bot tokens. |
| Bot token | Secret Bearer credential for a bot, issued by the operator; shown once and stored only as a hash. |
| MCP (Model Context Protocol) | Open protocol that lets LLM clients such as Claude Code call tools. `backgammon_mcp` exposes the game as MCP tools. |
| Claude opponent | In-app bot that asks Claude for each decision and falls back to the heuristic bot on any failure. |
| Policy, Agent | Built-in AI contracts. A `Policy` decides synchronously and uses only the CPU; an `Agent` is the asynchronous seat contract the server talks to. |
| Random bot, Heuristic bot | The first two rungs of the built-in ladder: uniformly random legal plays, and a hand-written evaluation. |
| PubEval | Tesauro's published linear evaluation function; the standard baseline opponent. |
| TD-Gammon | Tesauro's neural network that learned backgammon by self-play with temporal-difference learning; the built-in network follows its recipe. |
| TD(λ) | Temporal-difference learning with eligibility traces; this platform uses λ = 0.7. |
| n-ply search | Expectiminimax look-ahead over a side's plays and the opponent's 21 distinct rolls. |
| Duplicate dice | Playing pairs of games with the same dice and swapped sides, to cancel luck when comparing bots. |
| Points per game (ppg) | Average points won per game; the main strength measure between bots. |
| Match equity table (MET) | Probability of winning a match from each score; it gives the take points in match play. |
| Janowski formula | Money-game cube model that interpolates between cubeless equity and fully live cube equity. |
| FIBS rating | The rating formula of the First Internet Backgammon Server; it accounts for match length. Since 2026-12-24 only bots are rated. |
| Arena | Tools that pit bots against each other: an offline CLI and live, paced matches. |
| GNUBG Position ID, Match ID | GNU Backgammon's compact text encodings of a position and of the match state; used for import, export and fixtures. |
| Golden position | A hand-verified position with its expected legal plays, kept as a regression fixture. |
| Theme preset, ThemeV1 | One of the six built-in colour themes; `ThemeV1` is the versioned theme schema, which accepts hex colours only. |
| Property-based test | A test that checks an invariant on many generated inputs (Hypothesis in Python, fast-check in TypeScript). |
| ADR | Architecture Decision Record, kept under `.knowledge/artifacts/architecture/`. |

## 5. Assumptions & Prerequisites

### 5.1 Prerequisites

Status legend: ✅ Complete · 🟡 In Progress · ⬜ To Be Built · Removed (scope change of
2026-12-24).

| ID | Prerequisite | Status | Notes |
|---|---|---|---|
| PRE-01 | Build plan approved by the owner | ✅ Complete | Approved on 2026-12-23; it also approves the CI and workflow changes it lists |
| PRE-02 | Repository with the agent tooling (`.claude/`, `.knowledge/`) and branch `conf/BG-1-foundations` | ✅ Complete | Branch created from `main` |
| PRE-03 | ML template removed; clean monorepo baseline; agent configuration reset | ✅ Complete | BG-1 (M0) |
| PRE-04 | Python 3.13 uv workspace, frontend skeleton, Makefile, CI, docs skeleton | ✅ Complete | BG-1 (M0). The CI workflows were switched off on 2026-12-25, when the private repository's Actions minutes ran out; `make check` is the gate |
| PRE-05 | ADR-001 to ADR-006 | ✅ Complete | BG-1 (M0); the architecture folder now holds ADR-001 to ADR-019, all accepted |
| PRE-06 | GitHub Issues as the tracker, `PROJECT_KEY: BG` | ⬜ To Be Built | Not built: the tickets live in the blueprint's ticket files and `.knowledge/artifacts/tickets/`; creating issues needs the owner's OK |
| PRE-07 | GitHub Pages and Dependabot enabled in the repository settings | ⬜ To Be Built | Pages: declined (ADR-015: a private repository needs a paid plan, and the owner kept it private). Dependabot's configuration is in the repository; enabling it is the owner's |
| PRE-08 | Docker Compose stack | ✅ Complete | M2 (BG-29, BG-30). Optional since 2026-12-26 (BG-85): nothing needs Docker, and the final acceptance ran without it |
| PRE-09 | PostgreSQL 17+ with Alembic migrations | ✅ Complete | M3. A native server (`make db-local-up`) or the Compose database |
| PRE-10 | GitHub and Google OAuth apps registered | Removed | No accounts, so no OAuth sign-in (scope change of 2026-12-24) |
| PRE-11 | Anthropic API key and approved spend | 🟡 In Progress | The owner's key lives in a git-ignored `.env` and was used for BG-65's smoke test and the recorded games of BG-83 and BG-86 (about 85 US dollars for the tournament); every automated test uses a fake client. An OpenAI key is set too, with no credit yet (429 `credit_balance_exhausted`, 2026-12-28) |
| PRE-12 | License confirmed | ✅ Complete | MIT (`LICENSE`; OQ-02) |
| PRE-13 | A fully free host confirmed | ✅ Complete | Resolved as the local-only decision (OQ-01, ADR-016 accepted 2026-12-28): the check of 2026-12-26 found one pair that passes (Railway Free with Neon Free), and the owner declined the accounts and any public exposure |

### 5.2 Assumptions

| ID | Assumption | Impact If Wrong |
|---|---|---|
| AS-01 | Solo build, assisted by AI coding agents; no fixed dates; each milestone ships on its own | Scope per milestone would need to shrink |
| AS-02 | Portfolio-scale traffic served by one application instance with one uvicorn worker; its numeric targets are those of OQ-04 (`.knowledge/05-operations/07-performance.md`), a promise about one instance, one worker and one machine class, not a scalability claim | Scale-out needs Postgres LISTEN/NOTIFY, the documented upgrade path |
| AS-03 | Evergreen browsers (Chromium, Firefox, WebKit) on desktop and mobile; phones from 390 px wide | Extra browser support and tests |
| AS-04 | English-only UI in v1 (OQ-10) | Text extraction and a localisation layer |
| AS-05 | Standard backgammon only in v1; variants come later as data | Variant rules would move into v1 scope |
| AS-06 | The Claude opponent defaults to model `claude-opus-5-5`, changeable in settings, and is hidden when no API key is configured | Model or provider changes are configuration only |
| AS-07 | GitHub Issues is the tracker. `BG-<n>` is the repository's own key and is carried in issue titles, because GitHub numbers issues and pull requests in one shared sequence | Issue numbers never match ticket keys |
| AS-08 | Local first: the whole stack runs with Docker Compose; deployment happens only if a fully free host exists | A paid host would need a new decision and budget |
| AS-09 | MIT license unless the owner prefers another (OQ-02) | License file and headers change |

## 6. Scope

### 6.1 In Scope

- **M0 Foundations:** repository reset, Python workspace, frontend skeleton, Makefile,
  pre-commit, CI, docs skeleton, this PRD, the blueprint and ADR-001 to ADR-006.
- **M1 Engine & board:** the complete rules engine (moves, cube, match rules, scoring,
  codecs) and the board with its six theme presets, rendered from fixtures.
- **M2 Playable slice:** play against Random and hot-seat in the browser, as a guest, with
  reconnect, animation, sound and a Docker Compose stack. Heuristic and PubEval bots,
  process-pool agents and the arena CLI. The Claude agent, tested through the arena and a
  fake client.
- **M3 Persistence & AI connections** (re-planned 2026-12-24; was "Accounts & persistence"):
  PostgreSQL, durable matches, hardened guest sessions, the history and replay of a guest's
  own matches, the preset picker and the theme editor stored in the browser. n-ply search.
  Operator-issued bot tokens, the Bot API and the Python SDK.
- **M4 TD-Gammon & the MCP server** (re-planned 2026-12-24; was "Online play"): TD-Gammon
  training and gating, with the champion committed. The MCP server. FIBS ratings for bots,
  from round-robins between bots.
- **M5 AI in the product:** a bot picker with the difficulty ladder (including Claude, behind
  its global cost guards), a commentary panel, the live AI arena with watch-only
  connections, the bot leaderboard, and bot management for the operator (an operator-only
  page, or the command line).
- **M6 Ship:** observability, performance and accessibility budgets, the live docs site, the
  README hero, and deployment if a fully free host exists. (Admin pages and clocks were
  removed on 2026-12-24.)

### 6.2 Out of Scope

- Variants (Nackgammon, Hypergammon and others) in v1; they plug in later as data.
- Beavers and other redouble conventions.
- Real-money wagering of any kind. "Money game" is only a scoring mode.
- Native mobile or desktop apps (inferred); the web app is responsive instead.
- Running more than one application instance, and Redis. Postgres LISTEN/NOTIFY is the
  documented upgrade path.
- Paid hosting or paid services, except the Anthropic API spend the owner approves.
- Training code in the server image; training runs offline.
- A native-code move generator (Rust with PyO3), unless benchmarks prove it necessary.
- Bracketed tournaments for human players (inferred; bot round-robins are in scope).
- Online play between people (scope change of 2026-12-24): the lobby, invites, quick match,
  matchmaking and chat; spectating people's games; player ratings, player leaderboards and
  profiles; clocks for timed matches.
- User accounts (scope change of 2026-12-24): email and password, GitHub and Google sign-in,
  account emails, preferences synced to the server, account-based roles, and the admin pages
  that managed them.
- Seating a person against an outside bot (inferred from the scope change): with no lobby,
  people play the built-in ladder, and outside bots play the built-in bots and each other.
- Moving a guest's history to another browser, for example with a recovery code (inferred;
  ADR-010 leaves it for later).

### 6.3 Open Questions

| ID | Question | Owner | Needed By |
|---|---|---|---|
| OQ-01 | **Closed (2026-12-26, BG-80):** checked against a written list of "fully free" (ADR-016). Hugging Face Spaces needs a paid plan to create a Docker Space, and Render Free has 0.1 CPU and a database that is deleted after 44 days, so neither passes; Koyeb, Fly.io, Google Cloud Run, Oracle, Northflank and AWS ask for a card or give a credit that ends. One pair passes every line on the providers' pages: Railway Free for the app with Neon Free for the database. ADR-016 was Proposed; on 2026-12-28 the owner declined the two accounts and any public exposure, and ADR-016 is accepted as the local-only decision: nothing is deployed, the platform runs locally (natively, or with `make docker-up`) and the README's demo video stands in for a live link. Was: will a fully free host exist (Hugging Face Spaces or Render, with Neon Postgres)? If not, the local-only decision goes into ADR-016 | Hayoun-Gabriel | None |
| OQ-02 | **Closed (2026-12-28):** MIT, as `LICENSE` says. Was: confirm the license; MIT is suggested | Hayoun-Gabriel | M0 (BG-3) |
| OQ-03 | **Closed (2026-12-28):** the operator's daily budget is 100 US dollars (the owner's 100 euros a day), `BG_LLM_DAILY_BUDGET_USD`, shared by every paid model, and every run of the arena shares it through its spend ledger (ADR-014, BG-65, BG-82). Was: budget for the Claude opponent: the operator's daily budget and the overall spend cap (re-scoped 2026-12-24: no per-user quota without accounts) | Hayoun-Gabriel | M5 |
| OQ-04 | **Closed (2026-12-26, BG-75):** the server's targets come from `make bench-server`, on an Apple M4 Max with two pool workers, one uvicorn worker and PostgreSQL 16 on the host: the command round trip's p95 at 25 matches that never pause at most 60 ms in memory and 120 ms on PostgreSQL (measured 21 and 78 ms; 9 and 15 ms at the pace of people), throughput at least 500 and 120 commands a second (measured 967 and 228, the server's one core full), a 200-event catch-up's p95 at most 70 and 400 ms with 25 such matches in play (23 and 160 ms; 19 and 21 ms idle), at least 99% of the bots' decisions made without the fallback and the slowest within 40% of the 5 s deadline (100% and 18% measured), a match at most 0.75 MiB of the server process (0.32 and 0.36; 0.15 once open) and the whole server, with two pool workers, at most 330 MiB (218 and 219). The move-generation throughput is BG-9's baseline (31,045 positions a second). Margins, the machine and its load, the profile and the follow-ups are on `.knowledge/05-operations/07-performance.md`; `backend/server/benchmarks/targets.json` records the limits and `make bench-server-check` holds a run to them. Was: numeric performance targets (command round trip, move-generation throughput) beyond the Lighthouse budget | Hayoun-Gabriel | None |
| OQ-05 | **Closed (2026-12-24):** clocks were removed with online play between people (FR-213). Was: clock format for timed matches (delay, reserve, per-move limit) | Hayoun-Gabriel | None |
| OQ-06 | **Closed (2026-12-28, BG-52):** `backgammon-guests clean-up` removes a guest that never started a match 30 days after its last session expired (`BG_GUEST_RETENTION_DAYS`), and a guest with a match is never removed; the paid-call records are kept 90 days (`BG_LLM_USAGE_RETENTION_DAYS`). Was: data retention: guest clean-up (re-scoped 2026-12-24: there are no accounts to delete or export) | Hayoun-Gabriel | M3 |
| OQ-07 | **Closed (2026-12-24):** without accounts no email is sent. Was: which account emails exist (verification, password reset) and which provider sends them in production | Hayoun-Gabriel | None |
| OQ-08 | **Closed (2026-12-25, EPIC-05):** the chart waited for the TD network and shipped in M5 (BG-64, BG-70). Was: the replay win-probability chart needs an evaluator, but the TD network arrives in M4: ship the chart in M3 with an interim evaluator, or move it to M4? | Hayoun-Gabriel | M3 |
| OQ-09 | **Closed (2026-12-26, BG-66, BG-69):** the Commentary tab shows Claude's and ChatGPT's one-line comments and the TD bots' own win and gammon chances after each play; Random, Heuristic, PubEval and Heuristic 1-ply say nothing, and the tab says so. Was: what the commentary panel shows for bots other than Claude | Hayoun-Gabriel | M5 |
| OQ-10 | **Carried to Later (2026-12-28):** English only, as assumed (AS-04); no localisation layer was built, since the project is a solo portfolio piece. Was: is localisation needed? English-only is assumed | Hayoun-Gabriel | M6 |
| OQ-11 | **Closed (2026-12-28):** a Bot API token may make 1,200 calls a minute, a guest 600 cookie calls a minute and 60 match starts an hour, and a client address 120 new guests an hour; the operator decides which bots exist (BG-50, BG-52, `.knowledge/05-operations/06-deployment.md`). Was: rate limits and quotas for Bot API and MCP clients (re-scoped 2026-12-24: bots have no owners, and the operator decides which bots exist) | Hayoun-Gabriel | M3 |
| OQ-12 | **Closed (2026-12-24):** there is no chat. Was: chat moderation, and whether spectators can chat | Hayoun-Gabriel | None |
| OQ-13 | **Closed (2026-12-24, BG-12):** 64 (`DEFAULT_MAX_CUBE`), a setting of the match. Was: default maximum cube value | Hayoun-Gabriel | M1 (BG-12) |
| OQ-14 | **Closed (2026-12-24, BG-27):** the board turns to the side that acts, each player seeing their home at the bottom. Was: hot-seat orientation: does the board turn to the side on roll, or stay fixed? | Hayoun-Gabriel | M2 (BG-27) |
| OQ-15 | **Closed (2026-12-26, BG-76):** M6; the hero replays a recorded bot match. Was: milestone for the landing page hero, which replays an AI game (proposed M5 or M6) | Hayoun-Gabriel | M5 |

**Later.** What the project does not do, and why (none of it blocks a delivered project):

- **Localisation** (OQ-10): English only; a text-extraction and translation layer is a project of its own.
- **A public deployment and a demo URL** (OQ-01): the owner declined the accounts and any public exposure (ADR-016). A reversal starts from the pair that the check found.
- **Published documentation** (ADR-015): GitHub Pages from a private repository needs a paid plan; the site is built and read locally.
- **Security headers and a scheduler** for the guest clean-up and the pruning of finished arena matches: both belong to a public deployment (the deployment page's review).
- **Online play between people, accounts, player ratings** (the scope change of 2026-12-24).
- **Claude Code's run over MCP** (UAT-22, the owner's, after the IT and Security approval) and the first live ChatGPT game (credit on the OpenAI account): the owner's steps, in the acceptance report.

## 7. User Stories

### 7.1 Guest Player

#### US-01: Play a bot instantly

**As a** guest, **I want** to start a match against a bot without signing up, **so that** I
can try the game in seconds.

**Goal:** G1, G2. **Priority:** Must. **Milestone:** M2

**Acceptance criteria:**

- Given a first visit, when I choose to play the Random bot, then a match starts without any
  sign-up form and a guest identity is created behind a cookie.
- Given a running match, when I reload the page, then I return to the same match as the same
  guest.
- Guests are never rated.

#### US-02: Make only legal moves, in any order

**As a** guest, **I want** the board to offer only legal moves and to accept them in any
order, **so that** I never get stuck or cheated by a rules bug.

**Goal:** G1. **Priority:** Must. **Milestone:** M2

**Acceptance criteria:**

- Given a roll, when I select a checker, then only destinations reachable in the legal-move
  graph are offered.
- Given a legal play, when I enter its checker moves in any legal order, then the same play
  is submitted.
- Given a roll with a single legal play, when my turn starts, then it is played automatically.
- Given moves entered but not confirmed, when I undo, then the board returns to the start of
  the turn.

#### US-03: Move by click, drag or keyboard

**As a** guest, **I want** to move checkers by clicking, dragging or using the keyboard,
**so that** I can play the way that suits my device.

**Goal:** G4. **Priority:** Must. **Milestone:** M2

**Acceptance criteria:**

- Click-to-move and drag work with mouse, pen and touch.
- A whole turn can be played with the keyboard only (focus moves between points, shortcuts
  roll, undo and confirm), and every move is announced to screen readers.
- Points stay at least 24 px wide on a 390 px phone.

#### US-04: Use the cube and resign

**As a** guest, **I want** to double, take or drop, and to resign a single game, a gammon or
a backgammon, **so that** I play real match backgammon.

**Goal:** G1. **Priority:** Must. **Milestone:** M2

**Acceptance criteria:**

- Given my turn before rolling and a cube I may use, when I double, then the opponent must
  take or drop.
- Given the Crawford game, then doubling is not offered.
- When I offer a resignation, the opponent accepts or rejects it, and the score follows the
  cube value times 1, 2 or 3.

#### US-05: Reconnect without losing the game

**As a** guest, **I want** a dropped connection to resume where I left off, **so that** a
network glitch never costs me a match.

**Goal:** G2. **Priority:** Must. **Milestone:** M2

**Acceptance criteria:**

- Given I lose the connection mid-turn, when it comes back, then the board resyncs and the
  pending decision is offered again.
- Given the same command is sent twice, then it is applied once.
- Given I act on an outdated decision (for example from another tab), then the action is
  refused with a clear message and the board resyncs.

#### US-06: Play hot-seat

**As a** guest, **I want** to play against a friend on the same device, **so that** we can
play without a second computer.

**Goal:** G1. **Priority:** Must. **Milestone:** M2

**Acceptance criteria:**

- Given a hot-seat match, when a turn ends, then the other side acts from the same device.
- The match follows the same rules, cube and scoring as any other match.

#### US-07: Feel the game

**As a** guest, **I want** checkers to glide, hit checkers to fly to the bar, dice to tumble
and sounds to play, **so that** the game feels polished.

**Goal:** G4. **Priority:** Should. **Milestone:** M2

**Acceptance criteria:**

- Animations play events in order and never show a state the server did not send.
- With "reduce motion" set in the operating system, movement animations are replaced by
  instant updates.
- Animation speed is adjustable.

### 7.2 Returning Guest (formerly Registered Player)

Since the scope change of 2026-12-24 nobody registers: a returning player is a guest whose
browser still holds its session cookie.

#### US-08: Sign up and keep my guest history

**Status:** Removed (2026-12-24). There are no accounts to sign up for; a guest keeps its
history and themes for as long as its browser keeps them (ADR-010).

#### US-09: Survive a server restart

**As a** guest, **I want** a match to survive a server restart without re-rolled dice, **so
that** results can be trusted.

**Goal:** G2. **Priority:** Must. **Milestone:** M3

**Acceptance criteria:**

- Given a match in progress, when the server restarts, then the match resumes at the same
  position with the same dice.

#### US-10: Review and replay my matches

**Status:** Re-scoped (2026-12-24): the history is a guest's own matches, reachable while its
browser keeps the session cookie.

**As a** guest, **I want** to browse my match history and replay any match with a scrubber
and a win-probability chart, **so that** I can learn from my games.

**Goal:** G2. **Priority:** Must. **Milestone:** M3 (chart timing: OQ-08)

**Acceptance criteria:**

- The history lists my matches with opponent, result and date.
- The scrubber steps through every event of a match.
- The last replayed position equals the stored final snapshot.

#### US-11: Find an opponent online

**Status:** Removed (2026-12-24). People no longer play each other online, so there is no
lobby, invite link or quick match.

#### US-12: Theme the board my way

**Status:** Re-scoped (2026-12-24): themes and the choice of theme stay in the browser.

**As a** player, **I want** to pick one of six presets, or design my own theme with a live
preview, contrast warnings and a colour-blind simulation, and share it as JSON or a link,
**so that** the board looks the way I like and stays readable.

**Goal:** G4. **Priority:** Should. **Milestone:** M3

**Acceptance criteria:**

- The six presets can be selected.
- The editor accepts hex colours only and warns about insufficient contrast.
- Themes can be exported and imported as JSON or as a link.
- My choice and my own themes persist in this browser's local storage; nothing is synced to
  the server (re-scoped 2026-12-24: there are no accounts).

#### US-13: Play rated matches

**Status:** Removed (2026-12-24). People are never rated now; only bots are (US-23).

#### US-14: Chat and rematch

**Status:** Removed (2026-12-24). Chat needs another person online; starting the same match
again against a bot or in hot-seat is part of UF-01.

#### US-15: Profiles and leaderboards

**Status:** Removed (2026-12-24). There are no player profiles or player leaderboards; the bot
leaderboard stays (US-19, US-23).

#### US-16: Play Claude

**Status:** Re-scoped (2026-12-24): the cost guards are global, since no account can carry a
quota.

**As a** player, **I want** to pick Claude as an opponent at a chosen difficulty and read its
one-line comments, **so that** I can play a different kind of AI.

**Goal:** G3. **Priority:** Must. **Milestone:** M5

**Acceptance criteria:**

- Claude appears in the bot picker only when an API key is configured, the kill-switch is
  off and the operator's daily budget is not spent.
- Each Claude move shows a one-line comment.
- On any failure the heuristic bot plays the move and the game goes on.

#### US-17: Pick a fair bot

**As a** player, **I want** a bot picker with a difficulty ladder (Random, Heuristic,
PubEval, TD-Gammon levels and Claude), **so that** I can find a fair opponent.

**Goal:** G3. **Priority:** Must. **Milestone:** M5

**Acceptance criteria:**

- The picker lists the ladder in order of strength.
- An end-to-end test plays a match against the heuristic bot.

### 7.3 Watcher of AI Matches (formerly Spectator)

#### US-18: Watch live matches

**Status:** Re-scoped (2026-12-24): only matches between bots can be watched; people's games
are never shown to others.

**As a** watcher, **I want** to watch a live match between bots without being able to act,
**so that** I can follow the AIs.

**Goal:** G3. **Priority:** Should. **Milestone:** M5 (with the live arena)

**Acceptance criteria:**

- A watcher sees moves live, from a fixed perspective.
- A watcher never receives a decision request and cannot send match commands.
- A match with a person in it cannot be watched.

#### US-19: Watch the AI arena

**As a** watcher, **I want** to watch paced bot-against-bot matches and the bot
leaderboard, **so that** I can see how the AIs compare.

**Goal:** G3. **Priority:** Should. **Milestone:** M5

**Acceptance criteria:**

- Live arena matches are paced so a person can follow them.
- The bot leaderboard shows FIBS ratings and points per game against PubEval with confidence
  intervals.

### 7.4 Bot Developer and Operator (formerly Bot Owner and Bot Developer)

#### US-20: Manage bot tokens

**Status:** Re-scoped (2026-12-24): bots have no owners, so the operator issues the tokens.

**As the** operator, **I want** to register outside bots, issue and revoke their tokens, and
hand bot developers ready-to-copy SDK and MCP snippets, **so that** bots connect safely.

**Goal:** G3. **Priority:** Must. **Milestone:** M3 (command line), M5 (bot management:
an operator-only page, or the command line)

**Acceptance criteria:**

- A new token is shown once and stored only as a hash.
- A revoked token is refused at once.
- Issuing and revoking need no account: they run from the server's command line, or from an
  operator-only page guarded by a secret from the server's environment.
- The SDK and MCP snippets are ready to copy.

#### US-21: Write a bot with the Python SDK

**As a** bot developer, **I want** a Python SDK with a client, a bot protocol and a runner
that reconnects and handles command ids, plus an example bot, **so that** I can write a bot
in minutes.

**Goal:** G3. **Priority:** Must. **Milestone:** M3

**Acceptance criteria:**

- The example bot finishes a full match.
- After a dropped connection the runner reconnects without sending a command twice.

#### US-22: Same rules as humans

**As a** bot developer, **I want** my bot to receive the same decision requests and legal
plays as a human seat, **so that** it can never make an illegal move.

**Goal:** G3. **Priority:** Must. **Milestone:** M3

**Acceptance criteria:**

- Decision requests carry the legal plays.
- An illegal or outdated command is refused with an error code, never applied.

#### US-23: Rank my bot

**Status:** Re-scoped (2026-12-24): bots are the only rated players.

**As a** bot developer, **I want** my bot rated and listed on the bot leaderboard, **so
that** I can measure progress.

**Goal:** G3. **Priority:** Should. **Milestone:** M4 (ratings), M5 (leaderboard)

**Acceptance criteria:**

- Bots are users, and only bots are rated: round-robins between bots update their FIBS
  ratings.
- The leaderboard combines round-robin FIBS ratings with points per game against PubEval.

#### US-24: Run reproducible arena experiments

**As a** bot developer, **I want** an offline arena CLI with seeds, and a terminal play mode,
**so that** I can measure strength reproducibly.

**Goal:** G3. **Priority:** Must. **Milestone:** M2

**Acceptance criteria:**

- `uv run backgammon-arena heuristic random --games 1000 --seed 1` reports wins and points
  per game with confidence intervals.
- The same seed gives the same result.
- A person can play a policy from the terminal.

### 7.5 LLM-Tool User

#### US-25: Let Claude Code play over MCP

**As an** LLM-tool user, **I want** to add the backgammon MCP server to Claude Code with a
bot token from the operator and ask it to play, **so that** my assistant can play a full
match.

**Goal:** G3. **Priority:** Must. **Milestone:** M4

**Acceptance criteria:**

- `claude mcp add --env BG_BOT_TOKEN=… backgammon -- uv run backgammon-mcp` registers the
  server.
- Claude Code can find a game (re-scoped 2026-12-24: a match against a built-in bot, or a
  challenge between bots, since people are not matched online), read the state, list legal
  plays and act until the match ends.
- The MCP server has no access beyond an ordinary bot token.

#### US-26: Learn the rules from the server

**As an** LLM-tool user, **I want** the MCP server to expose the rules and the legal plays,
**so that** the model only chooses legal plays.

**Goal:** G3. **Priority:** Must. **Milestone:** M4

**Acceptance criteria:**

- The `backgammon://rules` resource describes the rules.
- `list_legal_plays` returns the legal plays; an invalid `make_play` is refused with an
  explanation.

### 7.6 Operator (formerly Admin)

#### US-27: Bound LLM spend

**Status:** Re-scoped (2026-12-24): the guards are global, since no account can carry a
quota.

**As the** operator, **I want** a global kill-switch and a daily budget for the Claude
opponent, **so that** spend stays bounded.

**Goal:** G3. **Priority:** Must. **Milestone:** M5 (operator settings; no admin page)

**Acceptance criteria:**

- With the kill-switch on, Claude disappears from the picker and running games fall back to
  the heuristic bot.
- Once the day's budget is spent, no new Claude game starts until the next day, and running
  games fall back to the heuristic bot.
- Without an API key, Claude is never offered.

#### US-28: Administer users and bots

**Status:** Removed (2026-12-24). There are no accounts or roles to administer; the operator
manages bots and their tokens (US-20), and the Claude guards are operator settings (US-27).

### 7.7 Maintainer and Portfolio Reviewer

#### US-29: Set up with one command

**As a** maintainer, **I want** `make setup` and `make check` to work on a fresh clone,
**so that** anyone can contribute safely.

**Goal:** G5. **Priority:** Must. **Milestone:** M0

**Acceptance criteria:**

- `make setup check docs validate-context` passes on a fresh clone.
- CI runs the same checks and reports them as one `ci-ok` check.

#### US-30: Trust the engine

**As a** maintainer, **I want** the rules engine at 100% branch coverage, with property
tests, golden positions and a benchmark, **so that** rules bugs are caught before players see
them.

**Goal:** G1, G5. **Priority:** Must. **Milestone:** M1

**Acceptance criteria:**

- `uv run pytest backend/engine` reaches 100% branch coverage.
- Property tests run at 2,000 examples in CI and 100,000 nightly.

#### US-31: Judge the engineering quickly

**As a** portfolio reviewer, **I want** a README with a demo video, a feature tour, an
architecture diagram and links to the ADRs, plus a docs site, **so that** I can judge the
engineering in minutes.

**Goal:** G5. **Priority:** Must. **Milestone:** M0 (skeleton), M6 (complete)

**Acceptance criteria:**

- The README follows the agreed outline (badges, demo, quick start, tour, diagram, layout,
  tech choices linked to ADRs, practices, credits).
- `make docs` builds with warnings as errors and the site deploys to GitHub Pages from `main`.

#### US-32: Run it locally in one step

**As a** portfolio reviewer, **I want** to start the whole stack with one command, or open a
demo link, **so that** I can try it without set-up pain.

**Goal:** G5. **Priority:** Must. **Milestone:** M2 (Compose), M6 (demo link if free)

**Acceptance criteria:**

- `make docker-up` (arrives in M2) starts the stack and the app answers on
  `http://localhost:3000`.

#### US-33: Promote only stronger networks

**As a** maintainer, **I want** to train the TD network by self-play and promote a model only
when it beats the champion with 95% confidence over 10,000 duplicate-dice games, **so that**
the shipped bot only gets stronger.

**Goal:** G3. **Priority:** Must. **Milestone:** M4

**Acceptance criteria:**

- Training runs offline and writes `weights.npz` plus `manifest.json`.
- The gating report states points per game against the champion with a confidence interval.
- The promoted champion (about 65 KB) is committed.

## 8. Functional Requirements

### 8.1 G1 - Correct, Complete Match Play

| ID | Requirement | Priority | Stories | Milestone |
|---|---|---|---|---|
| FR-101 | Standard backgammon: 24 points, 15 checkers a side, opening roll, hitting, the bar and bearing off | Must | US-02, US-30 | M1 |
| FR-102 | Legal-play rules: bar entry first; use as many dice as possible; play the higher die when only one can be used; doubles give four moves; bear off by the exact die, or by a higher die from the highest occupied point; a hit suspends bearing off | Must | US-02, US-30 | M1 |
| FR-103 | Doubling cube: offer before rolling, take or drop, cube ownership, a maximum cube value (OQ-13) | Must | US-04 | M1 (rules), M2 (UI) |
| FR-104 | Scoring: cube value times 1, 2 or 3; a dropped double pays the value before the double | Must | US-04 | M1 |
| FR-105 | Matches to N points with the Crawford game and post-Crawford games | Must | US-04 | M1 |
| FR-106 | Money games with an optional Jacoby rule; money games are unrated | Must | US-04, US-13 (removed) | M1 |
| FR-107 | Resignations (single, gammon, backgammon) offered on one's own turn, accepted or rejected by the opponent | Must | US-04 | M1 (rules), M2 (UI) |
| FR-108 | The server alone decides what is legal. After each roll the acting seat receives the legal-move graph and submits a final play; every legal move order is accepted; clients contain no rules code | Must | US-02, US-22 | M2 |
| FR-109 | Dice are rolled by the server and recorded before anyone sees them; a restart never re-rolls | Must | US-09 | M2 (record), M3 (restart) |
| FR-110 | Play against the Random bot, and hot-seat play on one device | Must | US-01, US-06 | M2 |
| FR-111 | Positions and match states can be imported and exported as GNUBG Position IDs and Match IDs | Should | US-30 | M1 (engine), UI later |
| FR-112 | Variants plug in as data (start layout, checkers per side) without changing the rules code | Could | None | Later |

### 8.2 G2 - Durable Guest Play (re-scoped 2026-12-24; was Online Play and Accounts)

| ID | Requirement | Priority | Stories | Milestone |
|---|---|---|---|---|
| FR-201 | **Re-scoped (2026-12-24):** every person is a guest: a real, unrated user behind an opaque session cookie, with no sign-up (ADR-010) | Must | US-01 | M2 |
| FR-202 | Reconnection resumes the match and re-sends the pending decision; repeated commands are applied once; outdated commands are refused with `STALE_TURN` | Must | US-05 | M2 |
| FR-203 | **Removed (2026-12-24):** no accounts. Was: registration with email and password; optional sign-in with GitHub or Google | None | US-08 (removed) | None |
| FR-204 | **Removed (2026-12-24):** no accounts to upgrade to. Was: a guest upgrades to an account and keeps its history and themes | None | US-08 (removed) | None |
| FR-205 | **Re-scoped (2026-12-24):** permissions are checked inside every use case against the principal, a guest or a bot, identically for browser, bot and MCP access; there are no account-based roles, and operator actions run outside the API (ADR-010) | Must | US-22 | M3 |
| FR-206 | Matches persist and resume after a restart | Must | US-09 | M3 |
| FR-207 | **Re-scoped (2026-12-24):** history and replay of a guest's own matches, with a scrubber; win-probability chart (OQ-08) | Must | US-10 | M3 |
| FR-208 | **Removed (2026-12-24):** no online play between people. Was: lobby, invite links and quick match | None | US-11 (removed) | None |
| FR-209 | **Re-scoped (2026-12-24):** FIBS ratings that account for match length, for bots only, updated by round-robins between bots; people and money games are unrated | Must | US-23 | M4 |
| FR-210 | **Removed (2026-12-24):** chat needs another person online. Was: in-match chat and rematch | None | US-14 (removed) | None |
| FR-211 | **Re-scoped (2026-12-24):** watch-only connections to live matches between bots; matches with a person in them cannot be watched | Should | US-18, US-19 | M5 |
| FR-212 | **Removed (2026-12-24):** no player profiles or player leaderboards; the bot leaderboard is FR-313. Was: profiles and leaderboards | None | US-15 (removed) | None |
| FR-213 | **Removed (2026-12-24):** clocks served timed matches between people online; bots keep their per-decision deadlines (FR-303). Was: clocks for timed matches (OQ-05) | None | None | None |
| FR-214 | **Removed (2026-12-24):** no users or roles to administer; bot management is the operator's (FR-316). Was: admin pages for users, roles and bots | None | US-28 (removed) | None |

### 8.3 G3 - AI Opponents and Open AI Access

| ID | Requirement | Priority | Stories | Milestone |
|---|---|---|---|---|
| FR-301 | One seat contract: browser humans, in-process bots, external bots and MCP-connected LLMs act through the same commands and events | Must | US-22 | M2 |
| FR-302 | Built-in ladder: Random, Heuristic and PubEval (M2); n-ply search (M3); TD-Gammon network at 0-ply and n-ply (M4) | Must | US-17, US-24 | M2 to M4 |
| FR-303 | A bot never stalls a match: each decision has a deadline, with a heuristic fallback, and bot thinking never blocks the server | Must | US-01 | M2 |
| FR-304 | Bot cube decisions: Janowski model for money games, match-equity take points for matches | Should | US-17 | M4 |
| FR-305 | TD-Gammon training by self-play, with promotion only after beating the champion with 95% confidence over 10,000 duplicate-dice games; the champion is committed | Must | US-33 | M4 |
| FR-306 | Claude opponent: one model call per decision, choosing among numbered legal plays (range-checked), with a one-line comment; forced moves skip the call; difficulty maps to effort; any failure falls back to the heuristic bot | Must | US-16 | M2 (agent), M5 (product) |
| FR-307 | **Re-scoped (2026-12-24):** Claude cost guards are global: hidden when no API key is configured, a global kill-switch, and the operator's daily budget; no per-user quota, since there are no accounts | Must | US-16, US-27 | M5 |
| FR-308 | **Re-scoped (2026-12-24):** Bot API with bot tokens issued by the operator (shown once, hashed, revocable): a bot WebSocket and a REST long-poll pair | Must | US-20, US-22 | M3 |
| FR-309 | Python SDK with a client, a bot protocol, a runner (reconnects, command ids) and an example bot | Must | US-21 | M3 |
| FR-310 | **Re-scoped (2026-12-24):** MCP server (stdio) with tools to find a game (a match against a built-in bot, or a challenge between bots, since people are not matched online; the planned `list_challenges`, `create_challenge`, `accept_challenge` and `wait_for_turn` are revised in the M4 spec), read it (`get_match_state`, `list_legal_plays`) and act (`roll_dice`, `make_play`, `offer_double`, `respond_to_double`, `offer_resignation`, `respond_to_resignation`), plus the `backgammon://rules` resource; ordinary bot token, no special access | Must | US-25, US-26 | M4 |
| FR-311 | Offline arena CLI with seeds and a terminal play mode | Must | US-24 | M2 |
| FR-312 | Live, paced bot-against-bot matches that people can watch | Should | US-19 | M5 |
| FR-313 | Bot leaderboard: round-robin FIBS ratings (FR-209) plus points per game against PubEval, with confidence intervals | Should | US-19, US-23 | M5 |
| FR-314 | Bot picker with the difficulty ladder, including Claude | Must | US-16, US-17 | M5 |
| FR-315 | Commentary panel in the game room (content for non-LLM bots: OQ-09) | Should | US-16 | M5 |
| FR-316 | **Re-scoped (2026-12-24):** bot management for the operator: register bots, issue and revoke tokens, and copy SDK and MCP snippets, from an operator-only page guarded by a secret from the server's environment, or from the command line; no bot-owner pages | Must | US-20 | M5 |

### 8.4 G4 - Polished, Accessible, Themeable Experience

| ID | Requirement | Priority | Stories | Milestone |
|---|---|---|---|---|
| FR-401 | Board drawn as SVG with an accessible HTML input overlay; the viewer is always at the bottom; points at least 24 px wide on a 390 px phone | Must | US-03 | M1 |
| FR-402 | Six presets: Classic Tournament, Walnut & Brass, Midnight, Nordic Minimal, Colour-blind Safe and High Contrast | Must | US-12 | M1 |
| FR-403 | Versioned `ThemeV1` schema: tokens for UI, board, points, checkers, dice, cube and background; hex colours only; solid, gradient, pattern or preset-image backgrounds | Must | US-12 | M1 |
| FR-404 | Move input: click-to-move and drag, forced moves played automatically, undo and confirm kept local until confirmed | Must | US-02, US-03 | M2 |
| FR-405 | Keyboard play: roving focus, shortcuts, typed notation and live-region announcements | Must | US-03 | M2 |
| FR-406 | **Re-scoped (2026-12-24):** game room: player cards, score with a Crawford badge, an action bar, and tabs for moves and commentary; watch-only (bot matches) and hot-seat modes; no chat | Must | US-04, US-06 | M2 (core), M5 (commentary, watch-only) |
| FR-407 | Animation: checkers keep stable identities, hops take about 220 ms times the speed setting, hit checkers fly to the bar, dice tumble, events play in order, reduced motion is respected | Should | US-07 | M2 |
| FR-408 | Sound effects | Could | US-07 | M2 |
| FR-409 | Theme editor: live board preview, contrast warnings, colour-blind simulation, import and export as JSON or a link | Should | US-12 | M3 |
| FR-410 | **Re-scoped (2026-12-24):** preferences and the player's own themes persist in the browser's local storage; nothing is synced to the server | Must | US-12 | M3 |
| FR-411 | Landing page with a hero board that replays an AI game (milestone: OQ-15) | Should | US-31 | M5 or M6 (proposed) |
| FR-412 | Accessibility: axe clean on every preset; Lighthouse at least 90 with accessibility at least 95 | Must | US-03, US-12 | M1 (axe), M6 (budgets) |

### 8.5 G5 - Engineering Showcase

| ID | Requirement | Priority | Stories | Milestone |
|---|---|---|---|---|
| FR-501 | Monorepo with enforced layers; the rules engine has zero runtime dependencies | Must | US-29, US-30 | M0 |
| FR-502 | Make is the single entry point: `make setup`, `make dev`, `make check`, `make test`, `make lint`, `make format`, `make typecheck`, `make docs`, `make validate-context`; later `make e2e` (M1), `make gen-types` and `make docker-up` (M2), `make db-migrate` (M3) | Must | US-29 | M0 onwards |
| FR-503 | CI: one required `ci-ok` check on every pull request; browser tests on pull requests and nightly; nightly property tests at 100,000 examples | Must | US-29, US-30 | M0, M1 |
| FR-504 | Generated contracts: the frontend client is generated from the backend contract; CI fails on drift | Must | US-22 | M2 |
| FR-505 | Docs site (architecture, rules, AI, frontend, WebSocket protocol, REST reference) built with warnings as errors, with ADRs and knowledge pages pulled in from one source, published to GitHub Pages | Must | US-31 | M0 (skeleton), M6 (live) |
| FR-506 | Local stack with Docker Compose | Must | US-32 | M2 |
| FR-507 | README: badges, demo video recorded by a Playwright spec, strip of themes, demo link or one-command start, feature tour, Mermaid architecture diagram, layout, tech choices linked to ADRs, engineering practices, credits | Must | US-31 | M0 (skeleton), M6 |
| FR-508 | Process: each ticket goes through `/spec`, `/plan` and `/implement`, test-first; pull requests on `<prefix>/BG-<n>-<slug>` branches with Conventional Commits; an ADR for each new decision; standards cited by ID | Must | US-29 | All |
| FR-509 | Coverage gates: backend at least 90% with the engine at 100% branch; frontend domain at least 95%, shared at least 90%, features at least 80% | Must | US-30 | M0 onwards |
| FR-510 | Deploy only if a fully free host exists; otherwise ADR-016 records the local-only decision and the README demo video stands in for a live link | Must | US-32 | M6 |

### 8.6 Cross-Cutting Requirements

| ID | Requirement | Priority | Milestone |
|---|---|---|---|
| FR-601 | **Re-scoped (2026-12-24):** security: opaque server-side session cookie (HttpOnly, Secure, SameSite=Lax) whose ids are stored hashed; WebSocket Origin allowlist against cross-site WebSocket hijacking, also applied to unsafe cookie requests; rate-limited guest creation; operator-issued, hashed bot tokens; no passwords or OAuth (ADR-010) | Must | M2 (cookie, Origin), M3 (hardened sessions, tokens) |
| FR-602 | Secrets never enter the repository: git-ignored `.env`, `.env.example` as the template, a secret-detection pre-commit hook, Dependabot updates, a `SECURITY.md` policy | Must | M0 |
| FR-603 | Error handling: clients receive typed error codes (for example `STALE_TURN`); failures never corrupt a match; bots fall back instead of stalling | Must | M2 |
| FR-604 | Input validation at every boundary: server messages validated against the contract, network data validated on the client | Must | M2 |
| FR-605 | Health checks for the application and its database in Docker Compose | Must | M2 (app), M3 (database) |
| FR-606 | Logging and observability: structured server logs and the observability scope defined in M6 | Should | M2 (logs), M6 |
| FR-607 | **Re-scoped (2026-12-24):** privacy: no personal data is collected (no email or sign-in identity; guests get generated names); prompts sent to Claude contain game state only | Must | M3, M5 |
| FR-608 | Abuse controls for the Bot API and MCP access (OQ-11) | Should | M3 |

### 8.7 Integration Requirements

| ID | Integration | Direction | Protocol / Mechanism | Authentication | Error Handling | Milestone |
|---|---|---|---|---|---|---|
| INT-01 | Anthropic Messages API (Claude opponent) | Outbound | HTTPS through the Anthropic SDK, optional `[llm]` extra | Server-side API key (`BG_ANTHROPIC_API_KEY`) | 60 s timeout, one retry, heuristic fallback on refusal, `max_tokens` stop, invalid output or API error | M2 (agent), M5 (product) |
| INT-02 | **Removed (2026-12-24):** no accounts. Was: GitHub OAuth | None | None | None | None | None |
| INT-03 | **Removed (2026-12-24):** no accounts. Was: Google OAuth | None | None | None | None | None |
| INT-04 | Browser SPA (re-scoped 2026-12-24: no lobby socket) | Bidirectional | REST under `/api/v1`; WebSocket `/ws/matches/{id}`, watch-only for bot matches from M5 | Guest session cookie plus Origin allowlist | Typed error codes; automatic reconnect with resync | M2 (watch-only in M5) |
| INT-05 | External bots (Python SDK or any client) | Bidirectional | WebSocket `/ws/bot`, or REST long-poll `GET /api/v1/bot/decisions?wait=30` with `POST /api/v1/bot/matches/{id}/commands` | Bearer bot token | Deadline plus fallback; duplicate commands acknowledged again | M3 |
| INT-06 | MCP clients (Claude Code, Claude Desktop) | Bidirectional | `backgammon_mcp` over stdio, calling the Bot API | Ordinary bot token (`BG_BOT_TOKEN`), issued by the operator | Tool errors explain why an action was refused | M4 |
| INT-07 | GitHub platform | Outbound | Actions (CI), Pages (docs), Issues (tracker), Dependabot | Repository settings | Required `ci-ok` check blocks merges | M0 |
| INT-08 | **Removed (2026-12-24):** without accounts no email is sent (OQ-07 closed). Was: email delivery over SMTP, with Mailpit for local development | None | None | None | None | None |
| INT-09 | Hosting (only if fully free) | Outbound | Docker image on Hugging Face Spaces or Render; Neon Postgres; GitHub Pages for docs | Provider accounts | Sleeping hosts rebuild matches on reconnect | M6 |

### 8.8 Data Requirements

| ID | Data / Entity | Description | Source | Retention | Sensitivity |
|---|---|---|---|---|---|
| DATA-01 | Users (re-scoped 2026-12-24) | Guests and bots, with their roles; no registered users | Guest creation; bots seeded by the server or registered by the operator | Guests with matches kept; guests without matches cleaned up after their session expires (OQ-06, BG-52) | Internal (generated names, no personal data) |
| DATA-02 | Identities: **Removed (2026-12-24)**, no accounts | Was: email-password and OAuth identities linked to a user | None | None | None |
| DATA-03 | Sessions (re-scoped 2026-12-24) | Opaque guest sessions, whose ids are stored hashed | Guest creation | Until expiry, which slides while the session is used (ADR-010) | Secret (hashes only) |
| DATA-04 | Bots and bot tokens (re-scoped 2026-12-24) | Bot profiles; token hashes | The operator | Tokens until revoked | Secret (hashes only) |
| DATA-05 | Matches and games | Settings, players, score, version, snapshot | Match play | Kept for history and replays | Internal (visible to the match's participants; bot matches can be watched) |
| DATA-06 | Match events | Append-only event log, dice included | Match play | Kept; it feeds replays, reconnection and training | Internal |
| DATA-07 | Ratings and rating changes (re-scoped 2026-12-24) | Bots' FIBS ratings and their history; people are never rated | Round-robins between bots | Kept | Public |
| DATA-08 | Preferences (re-scoped 2026-12-24) | Theme (`ThemeV1` JSON) and settings | Players | In the browser's local storage only; nothing on the server | Low |
| DATA-09 | LLM usage (re-scoped 2026-12-24) | Claude calls per day, for the operator's daily budget and spend tracking; no per-user quota | Claude opponent | [TBD] (OQ-06) | Internal |
| DATA-10 | AI models | `weights.npz` and `manifest.json`; the champion is committed | Offline training | Versioned in the repository | Public |
| DATA-11 | Golden fixtures and contracts | Positions, move graphs, notation, `contracts/openapi.json` | Engine and server | Versioned in the repository | Public |

## 9. UX Requirements

### 9.1 User Flows

#### UF-01: Guest plays a bot

- **Entry point:** the play page, on a first visit.
- **Steps:** choose the Random bot (or hot-seat) and the match length; the match opens in the
  game room; roll, move and confirm each turn; the match ends with a result screen.
- **Success state:** the match completes with the right score and can be started again.
- **Error states:** connection lost shows a reconnecting banner and resumes by itself; a
  server error shows a message with a retry; an outdated action shows a short notice and the
  board resyncs.

#### UF-02: Taking a turn

- **Entry point:** the acting seat receives a decision request after the roll.
- **Steps:** select a checker (click, tap or keyboard) and a highlighted destination, or drag
  it; repeat for each die; undo if needed; confirm.
- **Success state:** the play is submitted once, acknowledged and animated for both sides.
- **Error states:** a destination outside the graph is never offered; a rejected submission
  restores the last confirmed position.

#### UF-03: Doubling and resigning

- **Entry point:** the action bar, before rolling (double) or on one's own turn (resign).
- **Steps:** offer a double or choose the resignation level; the opponent takes or drops, or
  accepts or rejects.
- **Success state:** cube, score and game state update; a drop or an accepted resignation ends
  the game with the right points.
- **Error states:** doubling is hidden in the Crawford game and when the cube is not
  available.

#### UF-04: Reconnecting

- **Entry point:** the network drops or the tab is reopened.
- **Steps:** the client reconnects, sends the last sequence number it saw and receives the
  missed events (or a snapshot), then the pending decision.
- **Success state:** the board matches the server and play continues.
- **Error states:** after repeated failures the banner offers a manual retry.

#### UF-05: Hot-seat

- **Entry point:** the play page, hot-seat option.
- **Steps:** both sides act in turn on one device (board orientation: OQ-14).
- **Success state:** the match completes with the right score.
- **Error states:** as UF-01.

#### UF-06: Guest becomes a registered player

- **Status:** Removed (2026-12-24). There are no accounts to register.

#### UF-07: Theme editing

- **Entry point:** settings, theme section.
- **Steps:** pick a preset or start from one, edit colours with a live board preview, review
  contrast warnings and the colour-blind simulation, save, export or share.
- **Success state:** the theme applies everywhere and persists in this browser (re-scoped
  2026-12-24: nothing is stored on the server).
- **Error states:** invalid colours or a malformed imported theme are rejected with the
  failing field named.

#### UF-08: Inviting a friend online

- **Status:** Removed (2026-12-24). People no longer play each other online; a friend on the
  same device plays hot-seat (UF-05).

#### UF-09: Connecting an external bot or Claude Code

- **Status:** Re-scoped (2026-12-24): the operator issues the token, and a bot plays the
  built-in bots or other bots, never a person.
- **Entry point:** a bot token from the operator, who issues it with the server's command
  line or the operator-only bot-management page (M5).
- **Steps:** set the token, copy the SDK or MCP snippet, run the bot or register the MCP
  server, then start a match against a built-in bot, or take part in a challenge between
  bots.
- **Success state:** the bot plays a full match like any other seat.
- **Error states:** an invalid or revoked token is refused with a clear message.

#### UF-10: Replaying a match

- **Entry point:** match history.
- **Steps:** open a match, scrub through events, read the win-probability chart.
- **Success state:** every event can be shown; the end equals the final snapshot.
- **Error states:** a match still in progress shows only the events so far.

### 9.2 UI Components

| Component | Purpose | Notes |
|---|---|---|
| Board | Draws points, bar, trays, checkers, dice and cube | SVG with an HTML overlay of buttons for input, focus and roles; viewer at the bottom |
| Move input | Click, drag and keyboard entry over the legal-move graph | Idle, selected, dragging and choosing states; undo and confirm |
| Action bar | Roll, double, take or drop, resign, undo, confirm | Only valid actions are enabled |
| Player cards and score | Names (with a bot's rating), pip counts, score, Crawford badge | Clear turn indicator; people are never rated |
| Game room tabs | Moves list, commentary | Commentary in M5; chat removed (2026-12-24) |
| Connection banner | Shows reconnecting and offline states | Announced to screen readers |
| Theme picker and editor | Presets, colour editing, preview, warnings, import and export | Hex only; colour-blind simulation; stored in the browser |
| Lobby | **Removed (2026-12-24):** no online play between people | None |
| History and replay viewer | A guest's own matches; scrubber and win-probability chart | M3 |
| Arena and bot leaderboard | Live bot matches, watched read-only; bot rankings | M5; player rankings removed (2026-12-24) |
| Bot management (operator) | Bots, tokens, SDK and MCP snippets | Token shown once; an operator-only page or the command line (M5); replaces the bot-owner pages |
| Settings | Theme, animation speed, sound | Stored in the browser (re-scoped 2026-12-24) |
| Admin pages | **Removed (2026-12-24):** no users or roles to administer; the Claude kill-switch and budget are operator settings | None |

### 9.3 Monitoring, Alerting and Non-UI Surfaces

- REST API under `/api/v1`, documented by the generated OpenAPI contract and the docs site.
- Bot API and MCP tools as the developer-facing surfaces (FR-308, FR-310).
- Health checks used by Docker Compose (FR-605).
- Structured server logs; the M6 observability work defines dashboards and alerts.
- Arena reports and the TD gating report for bot strength.
- Claude usage records for the operator's daily budget and spend (DATA-09).
- GitHub Actions: `ci-ok` on every pull request, the nightly run, the docs deployment.

## 10. Testing & Validation

### 10.1 UAT Scenarios

| ID | Scenario | User / Role | Steps | Expected Result | Priority |
|---|---|---|---|---|---|
| UAT-01 | Fresh-clone setup | Maintainer | Clone; run `make setup check docs validate-context` | Every target passes; CI shows `ci-ok` green | P0 |
| UAT-02 | Engine gate | Maintainer | Run `uv run pytest backend/engine` | 100% branch coverage; properties and goldens pass | P0 |
| UAT-03 | Presets render | Maintainer | Run `make e2e` against the playground | Every fixture matches its baseline in all 6 presets; axe finds no violation | P0 |
| UAT-04 | Guest against Random | Guest | `make docker-up`; open `http://localhost:3000`; play a 5-point match against Random | The match completes with the right score; no illegal move is possible | P0 |
| UAT-05 | Any move order | Guest | Enter a legal play's checker moves in different orders | Each order submits the same play | P0 |
| UAT-06 | Forced move | Guest | Reach a roll with one legal play | It is played automatically | P1 |
| UAT-07 | Cube and resignation | Guest | Double, then have the bot take or drop; resign a gammon | Cube and score follow the rules, including Crawford | P0 |
| UAT-08 | Reconnect mid-turn | Guest | Drop the network mid-turn, then restore it | The board resyncs and the pending decision is offered again | P0 |
| UAT-09 | Duplicate command | Test client | Send the same command id twice | The second send gets the same acknowledgement marked duplicate; the play is applied once | P0 |
| UAT-10 | Outdated command | Guest with two tabs | Act from an outdated tab | `STALE_TURN` is returned and that tab resyncs | P1 |
| UAT-11 | Keyboard-only turn | Keyboard user | Play a full turn without a pointer | The turn completes; moves are announced | P1 |
| UAT-12 | Hot-seat | Two people, one device | Play a hot-seat game to the end | Both sides act in turn; the result is right | P1 |
| UAT-13 | Heuristic strength | Maintainer | `uv run backgammon-arena heuristic random --games 1000 --seed 1` | At least 90% wins | P0 |
| UAT-14 | Claude fallbacks | Maintainer | Run the fake-client tests | Every failure branch plays the heuristic move; forced moves make no call | P0 |
| UAT-15 | Restart mid-match | Guest | `docker compose restart app` during a match | The match resumes without re-rolling | P0 |
| UAT-16 | Guest upgrade: **Removed (2026-12-24)**, there are no accounts to upgrade to | None | None | None | None |
| UAT-17 | Theme persistence (re-scoped 2026-12-24: no server-side sync) | Guest | Change the theme, reload, then open the app in a new tab of the same browser | The theme is kept in the browser's storage; another browser starts from the default theme | P1 |
| UAT-18 | Replay equals snapshot | Guest | Replay one of your finished matches to the end | The final position equals the stored snapshot | P1 |
| UAT-19 | SDK bot (re-scoped 2026-12-24: operator-issued token) | Bot developer and operator | The operator issues a token from the command line; run the example bot with it | The bot finishes a full match against a built-in bot | P0 |
| UAT-20 | Two-browser rated match: **Removed (2026-12-24)**, people neither play each other online nor get rated | None | None | None | None |
| UAT-21 | Watching a bot match (re-scoped 2026-12-24; was "Spectating") | Watcher | Open a live arena match between two bots from another window | Moves appear live; no action is possible; a match with a person in it cannot be opened | P1 |
| UAT-22 | Claude Code over MCP | LLM-tool user | Register `backgammon-mcp` in Claude Code with an operator-issued bot token and ask it to play a built-in bot | Claude Code finishes a full match | P0 |
| UAT-23 | TD gating | Maintainer | Run the gating CLI against PubEval | TD beats PubEval with 95% confidence | P1 |
| UAT-24 | Token revocation (re-scoped 2026-12-24) | Operator | Issue a token, revoke it, then retry with it | The revoked token is refused | P0 |
| UAT-25 | Claude in the product (re-scoped 2026-12-24: global guards) | Guest, then the operator | With an API key set, pick Claude and play; then turn the kill-switch on, or let the day's budget run out | Comments appear; usage is recorded; with the kill-switch on or the budget spent, Claude is hidden and running games fall back | P1 |
| UAT-26 | Quality budgets | Maintainer | Run Lighthouse on the main pages | Score at least 90, accessibility at least 95 | P1 |

### 10.2 Acceptance Criteria Checklist

Ticked from the acceptance report (`.knowledge/artifacts/tickets/BG-81/acceptance-report.md`, 2026-12-28), which gives each item's evidence. An item that waits for the owner stays unticked and says so.

- [x] **M0:** on a fresh clone, `make setup check docs validate-context` passes (UAT-01, 2026-12-28); CI was green until the workflows were switched off on 2026-12-25, when the Actions minutes ran out, so `make check` is the gate.
- [x] **M1:** engine at 100% branch coverage; properties run (2,000 examples in CI, 100,000 nightly); goldens and benchmark in place; every fixture renders in all 6 presets; axe is clean (UAT-02, UAT-03; the screenshot comparison was last made in the Linux image, 2026-12-24).
- [x] **M2:** a 5-point match against Random in the browser; reconnect and duplicate-command e2e tests pass; Heuristic wins at least 90% against Random (UAT-04, UAT-08, UAT-09, UAT-13).
- [x] **M3:** a restart mid-match resumes; a replay matches the snapshot; 1-ply beats 0-ply; an SDK bot finishes a match with an operator-issued token (UAT-15, UAT-18, UAT-19).
- [x] **M4** (re-planned 2026-12-24), except the last item:
  - [x] TD beats PubEval with 95% confidence (UAT-23);
  - [x] a round-robin between bots updates their FIBS ratings (BG-59, BG-63, BG-88);
  - [ ] Claude Code finishes a match over MCP (UAT-22): the owner's step, pending IT and Security approval. The server's own acceptance test plays whole matches through `backgammon-mcp` over stdio (BG-62), and the runbook is `.knowledge/03-ai/13-mcp-server.md`.
- [x] **M5:** e2e test against the heuristic bot; with an API key, Claude plays and comments, and the kill-switch or a spent budget hides it; arena games can be watched read-only; the bot leaderboard shows ratings and points per game against PubEval; the operator issues and revokes tokens from the command line (UAT-21, UAT-24, UAT-25). Claude's live play is covered by recorded evidence (BG-65's smoke test, the tournament of BG-83, BG-86's runs) and, in the browser, by the specs that run against a fake Anthropic API (BG-72); a live game in the browser is the owner's to repeat.
- [x] **M6:** Lighthouse at least 90 (accessibility at least 95) (UAT-26); ADR-016 records the local-only decision, so no demo URL is live.

## 11. Dependencies & Risks

### 11.1 Dependencies

| ID | Dependency | Type | Owner | Status | Notes |
|---|---|---|---|---|---|
| DEP-01 | Python 3.13 and uv | External tool | Hayoun-Gabriel | In progress (M0) | uv workspace for every Python package |
| DEP-02 | Node.js 24 LTS and npm | External tool | Hayoun-Gabriel | In progress (M0) | Frontend toolchain |
| DEP-03 | Docker and Docker Compose | External tool | Hayoun-Gabriel | Optional since 2026-12-26 (BG-85) | The Compose stack and the Linux image for the visual baselines; nothing needs it, and the final acceptance ran without it |
| DEP-04 | PostgreSQL 17+ | External service | Hayoun-Gabriel | In use (M3) | A native server (`make db-local-up`, or `BG_TEST_DATABASE_URL` for the tests) or the Compose database |
| DEP-05 | GitHub Actions, Pages, Issues and Dependabot | External platform | Hayoun-Gabriel | Pages, Issues and Dependabot need the owner's OK | CI, docs hosting, tracker, updates |
| DEP-06 | Anthropic API key and approved spend | External service | Hayoun-Gabriel | Needs the owner's OK | Claude opponent (live play in M5) |
| DEP-07 | GitHub and Google OAuth apps | External service | Hayoun-Gabriel | Removed (2026-12-24) | No accounts, so no social sign-in |
| DEP-08 | MCP Python SDK (FastMCP) | External library | Hayoun-Gabriel | Planned (M4) | MCP server |
| DEP-09 | `@hey-api/openapi-ts`, pinned | External library | Hayoun-Gabriel | Planned (M2) | Contract code generation |
| DEP-10 | GNU Backgammon (optional) | External tool | Hayoun-Gabriel | Optional; needs the owner's OK to install | Cross-check of golden positions |
| DEP-11 | Free hosting (Hugging Face Spaces, Neon, Render) | External service | Hayoun-Gabriel | Checked 2026-12-26, not used | The local-only decision (ADR-016, accepted 2026-12-28) |
| DEP-12 | Published references: PubEval weights, the TD-Gammon recipe, GNUBG ID formats, the FIBS formula | Knowledge | Hayoun-Gabriel | Available | Credited in the README |

### 11.2 Risks

| ID | Risk | Category | Probability | Impact | Mitigation |
|---|---|---|---|---|---|
| RISK-01 | Move-generation edge cases produce illegal or missing plays | Technical | Medium | High | Reference oracle, differential property tests, about 60 golden positions, optional GNUBG cross-check |
| RISK-02 | Pure Python is too slow for search and training | Technical | Medium | Medium | Benchmarks from M1, run nightly; a Rust/PyO3 generator can sit behind the same interface, checked against the oracle |
| RISK-03 | TD training does not converge | Technical | Medium | Medium | Known recipe; unit tests for the perspective flip and the training targets; learning curve against PubEval; the n-ply heuristic bot ships either way |
| RISK-04 | Real-time race conditions corrupt matches | Technical | Medium | High | Single-writer actor per match; `seq`, `cmd_id` and `turn_id` guards; stateful tests that inject disconnects |
| RISK-05 | LLM cost, abuse or latency | Integration | Medium | Medium | Global guards (re-scoped 2026-12-24): an API key required, the kill-switch and the operator's daily budget; tight timeouts and the fallback chain. Without accounts nothing is limited per person, so one visitor can spend a day's budget, which stays bounded |
| RISK-06 | Too much scope for a solo build | Timeline | High | High | Every milestone ships on its own; M2 is already a playable game; the AI lanes can pause without blocking the platform; the scope change of 2026-12-24 removed online play and accounts |
| RISK-07 | Stolen or overwritten guest sessions, cross-site WebSocket hijacking or leaked bot tokens (re-scoped 2026-12-24; was account takeover) | Security | Low | High | Cookie flags, session ids stored hashed, the Origin allowlist on sockets and unsafe cookie requests, rate-limited guest creation, hashed bot tokens, permission checks in use cases, secret-detection hook, Dependabot, `SECURITY.md` |
| RISK-08 | No fully free host, or hosts that sleep | Operational | Medium | Medium | Local-only fallback recorded in an ADR; README demo video; matches rebuilt on reconnect; a startup sweeper resumes bot games |
| RISK-09 | Contract drift between server and clients | Data quality | Medium | Medium | Generated client, drift check in CI, golden fixtures shared by pytest and Vitest |
| RISK-10 | Reviewers never run the project | Adoption | Medium | Medium | README demo video, one-command start, demo link if free, docs site |
| RISK-11 | Third-party SDK or API changes (Anthropic SDK, MCP SDK, code generator) | Integration | Medium | Low | Pinned versions, fake-client tests, SDK bindings re-checked when the Claude agent is implemented |

## 12. Change Log

| Date | Change | Author | Reason |
|---|---|---|---|
| 2026-12-23 | Initial Draft; approved the same day together with the build plan | Hayoun-Gabriel | Initial PRD creation from the approved build plan |
| 2026-12-24 | V2, scope change: online play between people and user accounts removed; everyone is a guest; the operator issues bot tokens; the Claude cost guards become global; only bots are rated; M3 to M6 re-planned. Every affected id is kept and marked Removed or Re-scoped | Hayoun-Gabriel | The owner's decision of 2026-12-24 (see "Scope Change" at the top and ADR-010) |
| 2026-12-28 | V3, final acceptance: status Delivered; prerequisites and dependencies brought up to date; the open questions closed or carried to a Later list; the checklist of 10.2 ticked from the acceptance report, with UAT-22 left to the owner | Hayoun-Gabriel | BG-81 |
