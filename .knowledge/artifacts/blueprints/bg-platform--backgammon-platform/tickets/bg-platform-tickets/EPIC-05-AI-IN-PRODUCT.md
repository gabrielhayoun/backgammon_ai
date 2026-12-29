# EPIC-05-AI-IN-PRODUCT: M5 AI in the Product

**Decomposed (2026-12-25):** this epic was written after the scope change of 2026-12-24
(PRD, "Scope Change"; ADR-010), so it holds no dropped tickets. Everything a visitor can do
here is something a guest does: pick a bot, play it, read its comments, watch bots play each
other, and read the bot leaderboard. The operator's part is the command line.

**Epic Details:**
Bring every AI to the browser. M2 to M4 built the bots, the Claude agent and the ratings;
this milestone seats them on the server, shows them to guests and guards the one that costs
money. Backend tickets first (the catalogue, position analysis, Claude's guards, commentary,
the live arena), then the screens that use them, then the end-to-end proof.

- **Platform lane:**
  - the built-in bot catalogue: the whole ladder as server seats, with ratings (BG-63);
  - position analysis from the network, for replays and commentary (BG-64);
  - commentary on the wire, in storage and in replays (BG-66);
  - the live AI arena with watch-only connections (BG-67);
  - the bot picker, the commentary panel, the replay's win-probability chart, and the arena
    and leaderboard pages (BG-68 to BG-71);
  - end-to-end tests and acceptance (BG-72).
- **External AI lane:** Claude in the product, with its global guards: an API key, a live
  kill switch and the operator's daily budget, and a record of every call's usage (BG-65);
  then ChatGPT beside it, once the owner's OpenAI account has credit (BG-84).
- **Done when:**
  - an end-to-end test picks the heuristic bot in the picker and plays a match to its end
    (BG-72);
  - with an API key set, a match against Claude shows its comments and records its usage;
    turning the kill switch on, or spending the day's budget, hides Claude and running games
    fall back to the heuristic bot (BG-65, BG-69, BG-72; the tests use a fake Anthropic
    endpoint, so they cost nothing);
  - an arena match can be watched live from another browser, and the watcher can neither act
    nor open a match with a person in it (BG-67, BG-71, BG-72);
  - the bot leaderboard shows each bot's rating and its points per game against PubEval
    with confidence intervals (BG-63, BG-71);
  - the operator issues and revokes a bot token from the command line, and a revoked token
    is refused at once (BG-49's command, re-run in BG-72);
  - the replay shows the win-probability chart (BG-64, BG-70).
- **First to start:** BG-64 needs only the network (BG-53) and the replay API (BG-44);
  BG-63 waits for the TD bots, the cube strategy and the ratings (BG-56, BG-58, BG-59).
  The frontend tickets wait for the backend ones they show. Claude's wiring (BG-65) can
  start as soon as the catalogue exists, with the fake client.
- **Owner's setup:**
  - the daily budget for Claude (PRD OQ-03): an amount in tokens, which BG-65 asks for; with
    no budget set, Claude is not offered, so spending is always a decision;
  - the Anthropic API key and any real Claude game: they spend money, and need the owner's
    explicit OK (BG-65, BG-72). Every test and every end-to-end run in the plan uses a fake
    endpoint and costs nothing;
  - CI: BG-72 adds specs to `e2e.yml`'s existing run; a change to the workflow itself, or
    starting the nightly run, needs the owner's OK.

**Decisions made while decomposing** (each one is repeated in the ticket that carries it):
- **No operator page.** The operator's part of M5 stays on the command line: BG-49 (bots and
  tokens), BG-62 (copy-ready snippets) and BG-65 (the Claude switch and budget). PRD FR-316
  and US-20 allow "an operator-only page, or the command line". A page would let an HTTP
  request register a bot or issue a token, which BG-49 and ADR-010 chose to make
  impossible, and it would add a secret, a session and CSRF handling to guard something
  one command already does. Ready-to-copy snippets, the page's one real benefit, are a
  command. There is no admin console either: with no accounts there is nothing to
  administer.
- **Commentary for bots other than Claude (PRD OQ-09; the owner may change it):** the
  network-backed bots comment with their own numbers, in a fixed template (win and gammon
  chances after the play); Random, Heuristic, PubEval and the search over the heuristic do
  not comment, and their panel says so. A canned sentence would pretend to explain a play
  the bot did not explain.
- **The win-probability chart is M5, not M4:** it needs the network's probabilities on the
  server (BG-64) and a chart in the viewer (BG-70), and BG-44 Q006 fixed its field as an
  optional addition to `ReplayFrame` (PRD OQ-08 closes here).
- **Watch-only connections are for the arena only.** A guest's own match is never watchable,
  not even by the guest's other tabs as a watcher; only matches that the arena scheduler
  starts carry the flag (BG-67, ADR-017).
- **The landing page's hero is M6** (PRD OQ-15), because it replays a finished arena match
  and belongs with the README's hero.

| Key | Title | Lane | Effort | Branch |
|---|---|---|---|---|
| BG-63 | Built-in bot catalogue: the ladder as server seats, with ratings | Platform | High | `ft/BG-63-bot-catalogue` |
| BG-64 | Position analysis: the network's probabilities for replays and commentary | Platform | Medium | `ft/BG-64-position-analysis` |
| BG-65 | Claude in the product: seat, live kill switch, daily budget and usage | External AI | High | `ft/BG-65-claude-in-product` |
| BG-66 | Commentary: the wire, storage and replay frames | Platform | Medium | `ft/BG-66-commentary-backend` |
| BG-67 | Live AI arena: paced bot matches and watch-only connections | Platform | High | `ft/BG-67-live-arena` |
| BG-68 | Bot picker and new-match setup | Platform | Medium | `ft/BG-68-bot-picker` |
| BG-69 | Commentary panel in the game room and the replay | Platform | Medium | `ft/BG-69-commentary-panel` |
| BG-70 | Win-probability chart in the replay viewer | Platform | Medium | `ft/BG-70-win-probability-chart` |
| BG-71 | Arena and leaderboard pages | Platform | High | `ft/BG-71-arena-leaderboard-pages` |
| BG-72 | M5 end-to-end tests and acceptance runs | Platform | Medium | `test/BG-72-m5-acceptance-e2e` |
| BG-82 | ChatGPT player, one arena bot per LLM model, recorded games and a spend guard | Built-in AI | High | `ft/BG-82-llm-players-recorded-arena` |
| BG-83 | Recorded tournament of the LLM models and the TD network, and the comparison report | Built-in AI | Medium | `test/BG-83-llm-tournament` |
| BG-84 | ChatGPT bots in the server's catalogue, beside Claude | External AI | Medium | `ft/BG-84-chatgpt-seats` |
| BG-86 | Strategy knowledge for the LLM players through retrieval, and a recorded experiment against TD-Gammon | Built-in AI | Medium | `test/BG-86-llm-strategy-rag` |
| BG-90 | Retrieval from the owner's own books, kept local, and a recorded re-run of BG-86 | Built-in AI | Medium | `test/BG-90-book-rag` |
| BG-91 | The LLM players with the engine: its advice, solved examples, or its play to explain, and a full tournament of the trained networks | Built-in AI | Medium | `ft/BG-91-llm-engine-aids` |
| BG-92 | The ladder: Claude's wins against PubEval and the TD networks, judged by GNU Backgammon | Built-in AI | Medium | `ft/BG-92-ladder-gnubg-judge` |

- [ ] **BG-63: Built-in bot catalogue: the ladder as server seats, with ratings**

**Issue Type:** Task

**Summary:** Built-in bot catalogue: the ladder as server seats, with ratings

**Effort Estimate:** High (for reference only)

**Labels:** m5, platform, backend, api, ai, database

**Parent Epic:** EPIC-05-AI-IN-PRODUCT (M5 AI in the Product)

**Milestone / Lane:** M5 AI in the product / Platform lane

**Branch:** `ft/BG-63-bot-catalogue`

**Description:**
Today the server seats one built-in bot, Random. Make the whole ladder available (FR-302,
FR-314): Random, Heuristic, PubEval, the search bots and the TD bots, each a user the server
seeds, each played by a `PolicyAgent` in the process pool with a deadline and the heuristic
fallback. A catalogue lists them in order of strength with their ratings from BG-59's report,
and a match can be started against any of them, by a guest and by an outside bot. Claude joins
the catalogue in BG-65.

**Acceptance Criteria:**
- [ ] A catalogue port in the application layer lists the built-in bots (id, display name, a
  one-line summary, its rung of the ladder, whether it is available) and is implemented in
  `infrastructure/` from `backgammon_ai`; the bots are `random`, `heuristic`, `pubeval`, the
  heuristic search bot, and the TD bots at 0, 1 and 2 plies (final list and names fixed in
  the spec)
- [ ] Each bot is a user of kind bot with a fixed id, seeded idempotently at start-up with the
  rest of BG-36's seeding, and the match sessions seat it through a `PolicyAgent` in the
  shared process pool, with the 5 s deadline and the heuristic fallback of ADR-012; search
  and TD seats use the depth and `budget` that BG-48 and BG-56 measured
- [ ] `GET /api/v1/bots` lists the catalogue in order of strength, each bot with its rating
  from BG-59's committed report (FIBS rating, matches played, points per game against PubEval
  with the 95% interval, the report's date) or none when the report has no entry; a missing
  or unreadable report leaves the ratings out and logs it, and the list still works
- [ ] `POST /api/v1/matches` takes the opponent as a bot id or hot-seat (the contract change,
  and whether `protocol_version` moves, fixed in the spec; the old `random` value keeps
  working for the generated client's sake until the frontend moves); an unknown or unavailable
  id is refused with a typed error code, and a guest can have no more matches against bots
  in progress than the spec's limit
- [ ] The Bot API's `POST /api/v1/bot/matches` accepts the same ids, so the SDK and the MCP
  server's `start_match` can play every rung with no change of their own
- [ ] A seat that needs the network (the TD bots) loads it once per pool worker at the
  worker's start-up, never per decision; a model that cannot be loaded makes those bots
  unavailable and logged, not the server unable to start
- [ ] Every bot completes a whole match against the Random bot, in-process, with seeded
  dice and short budgets, and always returns a legal play; a pool test shows no fallback on
  a fixed set of positions for each rung
- [ ] The generated contract and the TypeScript client are regenerated, never edited by
  hand, and the contract-drift job is green

**Technical Details:**

**Packages and Paths:**
- `backend/server/src/backgammon_server/application/` (the catalogue port, the seeding, the
  match-creation use case), `infrastructure/` (the catalogue built from `backgammon_ai`, the
  ratings reader), `api/` (the bots route and the match-creation route), `main.py`
- `backend/protocol/src/backgammon_protocol/` (`Opponent`, the catalogue bodies),
  `contracts/openapi.json` and `frontend/src/shared/api/generated/` (regenerated)
- `backend/server/tests/`, `.knowledge/02-protocol/` (the REST reference), `.knowledge/03-ai/`
  (the ladder as the product shows it)

**API Endpoints (if any):** proposed paths; final shapes are fixed in the spec.
- List the bots:
  - Method: GET
  - Path: `/api/v1/bots`
  - Request Schema: none
  - Response Schema: the bots in order of strength, each with its rating or none
  - Status Codes: 200
- Start a match:
  - Method: POST
  - Path: `/api/v1/matches`
  - Request Schema: the opponent (a bot id or hot-seat) and the format
  - Response Schema: the match, as today
  - Status Codes: 201, 401, 403, 404 (no such bot), 409 (bot unavailable, or too many
    matches in progress), 422

**Database Changes (if any):**
- None expected: bots are `users` rows seeded at start-up and the ratings are a file; the
  spec says if the match's seat configuration needs a column.

**Dependencies:**
- Blocks: BG-65, BG-67, BG-68, BG-71, BG-75
- Is Blocked By: BG-23, BG-36, BG-50, BG-56, BG-58, BG-59
- Related To: BG-20 (the pool), BG-62 (`start_match` takes these ids), BG-25 (the generated
  client)

**Testing Requirements:**
- Unit Tests: the catalogue's order and its ratings join; seeding is idempotent; the
  opponent's validation; the refusals
- Integration Tests: API scenarios on both stores for each rung of the ladder (short seeded
  matches against Random); a missing ratings file; a pool test with a deadline; the Bot API
  start with a catalogue id
- E2E Tests: BG-72 picks a bot in the browser
- Manual Testing: `make api`, `curl /api/v1/bots`, start a match against each rung

**Related Sections from Blueprint:**
- Major Components > Component 5: Built-in AI; Component 4 (the pool and the seats)
- Technical Decisions > Decision 12 (the Policy/Agent split and the pool); Decision 11
- Data Architecture > Data Models (ratings: a file the server reads)
- PRD: FR-302, FR-303, FR-313, FR-314, US-17, DATA-07

**Implementation Notes:**
- The ladder's order comes from the ratings report when it has the bot, and from the spec's
  fixed order otherwise, so a bot with no rating still has a place.
- Deadlines and budgets are settings with defaults from the benchmarks, so a slower host can
  lower them without a code change.
- Seating more bots makes more work for one pool: size it from the machine's cores and
  record the choice. BG-67's arena must never starve a guest's match.
- Standards: Y103, Y104, Y231, PZ113, PY500, PY507, Y406, Z304.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-63/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-63-bot-catalogue`
- [ ] Tests written and passing on both backends; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the REST reference; the bot ladder)
- [ ] API documented (OpenAPI)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-64: Position analysis: the network's probabilities for replays and commentary**

**Issue Type:** Task

**Summary:** Position analysis: the network's probabilities for replays and commentary

**Effort Estimate:** Medium (for reference only)

**Labels:** m5, platform, backend, api, ai

**Parent Epic:** EPIC-05-AI-IN-PRODUCT (M5 AI in the Product)

**Milestone / Lane:** M5 AI in the product / Platform lane

**Branch:** `ft/BG-64-position-analysis`

**Description:**
Give the server a way to ask the network what it thinks of a position, once, for two
features: the replay's win-probability chart and the network bots' commentary (FR-207,
FR-315). A port evaluates positions in batches and the infrastructure implements it with
BG-53's `TDEvaluator` and the committed champion. `ReplayFrame` gains an optional analysis,
as BG-44 Q006 planned, so every frame of a replay carries the chances of the position it
shows.

**Acceptance Criteria:**
- [ ] An application port `PositionAnalyser` takes a batch of positions (as match views) and
  returns, for each, the chances of a win, of a gammon or better and of a backgammon for each
  side, cubeless, from White's point of view; the infrastructure adapter uses `TDEvaluator`
  with the champion, loaded once at start-up
- [ ] The adapter runs off the event loop (a worker thread or the pool, fixed in the spec),
  evaluates a whole replay page in one batch, and a page of 200 frames takes no more than
  the budget the spec sets after measuring; a failing or missing model returns no analysis
  and logs it, never an error to the client
- [ ] `ReplayFrame` gains an optional `analysis` field (the contract change is additive; the
  spec says whether `protocol_version` moves); frames at the end of a game carry the exact
  result (1 and 0), and frames that change nothing on the board (a roll, a cube offer) carry
  the analysis of the position they follow, as the spec defines
- [ ] Chances are consistent: each lies in [0, 1] and a win is at least a gammon and a gammon
  at least a backgammon, as a property test over generated matches; the two sides' chances
  sum to one
- [ ] The analysis of a finished match never changes, so it is cached in-process by match id
  and page, bounded in size and cleared on restart; the cache never serves a match in progress
- [ ] A function for commentary (BG-66) analyses the position after a bot's play and returns
  the numbers its template needs, without a second path to the network
- [ ] The contract and the generated client are regenerated; BG-45's viewer, which ignores
  the new field, still passes its tests

**Technical Details:**

**Packages and Paths:**
- `backend/server/src/backgammon_server/application/` (the port, the replay use case's
  call to it), `infrastructure/` (the adapter and the cache), `api/`
- `backend/protocol/src/backgammon_protocol/history.py` (`ReplayFrame`),
  `contracts/openapi.json` and `frontend/src/shared/api/generated/` (regenerated)
- `backend/server/tests/`, `.knowledge/02-protocol/` (the replay reference)

**Dependencies:**
- Blocks: BG-66, BG-70
- Is Blocked By: BG-44, BG-53, BG-55
- Related To: BG-56 (the same champion plays the TD bots), BG-63 (shared model loading)

**Testing Requirements:**
- Unit Tests: the adapter on the seeded model from BG-53; the mapping from views to
  positions and from outputs to chances; the cache's bound
- Integration Tests: the replay endpoint with and without a model, on both stores; the
  consistency property over generated matches; a long replay's timing
- E2E Tests: BG-72 (the chart in the browser)
- Manual Testing: replay a finished match against the TD bot and read the chances against
  its play

**Related Sections from Blueprint:**
- Open Questions (the replay's win-probability evaluator, PRD OQ-08)
- Major Components > Component 3: Server Application Core (queries); Component 5
- PRD: FR-207, FR-315, US-10, UF-10, OQ-08

**Implementation Notes:**
- The chances are the network's, cubeless: they are not an equity with the cube and not a
  solved position. The viewer says so (BG-70).
- Positions repeat across frames; evaluate each distinct position once per batch.
- Standards: Y103, Y104, PY102, PY611, PY604, Y414, Z304, Z305.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-64/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-64-position-analysis`
- [ ] Tests written and passing on both backends; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the REST reference)
- [ ] API documented (OpenAPI)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-65: Claude in the product: seat, live kill switch, daily budget and usage**

**Issue Type:** Task

**Summary:** Claude in the product: seat, live kill switch, daily budget and usage

**Effort Estimate:** High (for reference only)

**Labels:** m5, ai-external, backend, ai, llm, cost

**Parent Epic:** EPIC-05-AI-IN-PRODUCT (M5 AI in the Product)

**Milestone / Lane:** M5 AI in the product / External AI lane

**Branch:** `ft/BG-65-claude-in-product`

**Description:**
Seat Claude on the server and guard its cost (FR-306, FR-307, US-16, US-27, ADR-014). BG-34
built the agent and its seams: `available`, `ClaudeCall` and a kill switch read at every
decision. This ticket builds what ADR-014 left to M5: the composition root's wiring, a kill
switch the operator can flip without a restart, the operator's daily budget fed by the
usage records, a seat deadline, and a difficulty chosen per game. With no accounts, every
guard is global.

**Acceptance Criteria:**
- [ ] The composition root builds the Claude agent only when the `[llm]` extra is installed
  and `BG_ANTHROPIC_API_KEY` is set (ADR-014's import contract: only the composition root
  and the arena's registry import `backgammon_ai.llm`); otherwise the bot does not exist and
  nothing about it appears; the API key is never logged and appears in no response
- [ ] Claude is a user of kind bot with a fixed id, seeded like the others, and joins BG-63's
  catalogue only while it is available: a key is set, the kill switch is off, and the day's
  budget is not spent (US-16)
- [ ] The kill switch is live: the operator flips it from the command line
  (`backgammon-bots claude on|off|status`, names fixed in the spec), the server reads it
  from the database (a small `operator_settings` table) within a few seconds, and
  `BG_CLAUDE_KILL_SWITCH` is the initial value; with the in-memory store, the environment
  is the only source and the docs say so
- [ ] Every call's `ClaudeCall` record is stored (the time, the match, the model, the effort,
  the token usage with cache tokens, and the outcome or the fallback reason) in an
  `llm_usage` table, written off the decision's path; a retention is set in the spec (PRD
  DATA-09, OQ-06) and a clean-up applies it
- [ ] The operator's daily budget is an amount of tokens per UTC day (`BG_CLAUDE_DAILY_BUDGET`,
  or the operator's setting; amount decided by the owner, PRD OQ-03); with no budget set,
  Claude is not offered, so spending is always a decision; once the day's tokens reach it, no
  new Claude match starts until the next UTC day, and a running match falls back to the
  heuristic bot at its next decision
- [ ] A difficulty (easy, medium or hard) is chosen per match, stored with the match's seat
  configuration, and restored after a restart; it maps to the effort of BG-34's agent
- [ ] A seat deadline, shorter than BG-34's worst case of about two minutes and set from the
  latency measured in the owner's live run, makes the heuristic bot play when Claude is too
  slow, and the late answer is dropped; the deadline is a setting
- [ ] A guest can have one Claude match in progress at a time; an optional per-session limit
  per day is decided in the spec (BG-34's note on a rate limit per guest session)
- [ ] When a match falls back for the whole match (the switch, or the budget), the seat emits
  one notice for BG-66 to show; single-call fallbacks stay quiet
- [ ] All of it is tested with BG-34's fake client and a fake clock; no test calls the real
  API, and `make check` needs no key

**Technical Details:**

**Packages and Paths:**
- `backend/server/src/backgammon_server/main.py` (the wiring and the `[llm]` import),
  `application/` (the guards port, the usage port, the budget rule), `infrastructure/` (the
  agent adapter with its deadline, the settings, the stores), `bots_cli.py` (the `claude`
  command)
- `backend/protocol/src/backgammon_protocol/` (the difficulty on the match request),
  migrations for `operator_settings` and `llm_usage`; `contracts/openapi.json` and the
  generated client (regenerated)
- `backend/server/pyproject.toml` (the optional `llm` extra), `Dockerfile` (whether the image
  installs the extra; fixed in the spec), `AGENTS.md` (settings)

**Database Changes (if any):**
- Tables: `operator_settings` (key, value, updated), `llm_usage` (id, time, match id, model,
  effort, token counts, outcome or fallback reason)
- Migrations: one revision; upgrade and downgrade tested
- Indexes: `llm_usage` by day, for the budget's sum

**Dependencies:**
- Blocks: BG-66, BG-68, BG-72, BG-73, BG-74
- Is Blocked By: BG-22, BG-34, BG-36, BG-63
- Related To: BG-49 (the operator's command line), BG-52 (limits per client address)

**Testing Requirements:**
- Unit Tests: the availability rule in every combination of key, switch and budget; the
  budget's day boundary with a fake clock; the deadline; the difficulty round trip
- Integration Tests: a match against Claude with the fake client on both stores: comments,
  a usage row per call, the switch flipped mid-match (the next decision is the heuristic's),
  the budget spent mid-match, a restart that keeps the difficulty
- E2E Tests: BG-72, against a fake Anthropic endpoint
- Manual Testing: with the owner's key and an approved budget, one real game, its cost read in
  the Anthropic Console against the usage table

**Related Sections from Blueprint:**
- Major Components > Component 6: Claude Opponent
- Technical Decisions > Decision 14: Claude Opponent and Cost Controls
- Risks and Mitigations > Risk 5
- PRD: FR-306, FR-307, FR-607, US-16, US-27, UAT-25, DATA-09, OQ-03, INT-01

**Implementation Notes:**
- Owner approval: the API key, the daily budget's amount and every real Claude game spend
  money, so they need the owner's explicit OK. Without them the feature is complete and
  hidden, which is also the safe default.
- One visitor can spend a day's budget: that is the price of having no accounts (ADR-010), and
  the budget is what bounds it.
- The count is of tokens, which are what is billed (BG-34 Q009: tokens summed over every
  attempt); the owner turns an amount of money into tokens with the model's price.
- Standards: Y103, Y104, PY102, PY500, PY507, PY510, Z200, Z304.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-65/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-65-claude-in-product`
- [ ] Tests written and passing on both backends; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the Claude page; the operator's guide;
  `AGENTS.md` lists the new settings)
- [ ] API documented (OpenAPI)
- [ ] Migration tested (upgrade and downgrade)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-66: Commentary: the wire, storage and replay frames**

**Issue Type:** Task

**Summary:** Commentary: the wire, storage and replay frames

**Effort Estimate:** Medium (for reference only)

**Labels:** m5, platform, backend, api, protocol, database

**Parent Epic:** EPIC-05-AI-IN-PRODUCT (M5 AI in the Product)

**Milestone / Lane:** M5 AI in the product / Platform lane

**Branch:** `ft/BG-66-commentary-backend`

**Description:**
Carry what a bot says about its play from the bot to the screen (FR-315). Claude's one-line
comment, the network bots' numbers and the seat's notices become commentary: stored with the
event they belong to, in the same unit of work, sent with that event on the match socket, and
returned in the replay's frames. Commentary is plain text, never part of the rules, and never
an engine event.

**Acceptance Criteria:**
- [ ] Commentary has an author (the bot's user), a kind (`comment` from Claude, `analysis` from
  a network bot, `notice` from the seat), a text of at most 200 characters, and the `seq` of
  the event it belongs to; it is plain text: the wire models reject markup-bearing control
  characters and the client renders it as text
- [ ] The agent contract gets a way to return a comment with a decision (proposal: an
  optional `comment` on `Decision`, an additive change recorded in the spec against ADR-012);
  the Claude seat fills it from its `ClaudeCall`; the network bots' analysis lines come from
  BG-64 in a fixed template ("TD-Gammon 2-ply: wins 61%, gammon 18%"); Random, Heuristic,
  PubEval and the heuristic search bots have none; the spec records the choice for PRD OQ-09
- [ ] Commentary is stored in a `match_commentary` table (match id, `seq`, author, kind,
  text), written in the unit of work that appends the event (ADR-004), and passes the
  repository contract suite on both stores
- [ ] The match socket's `event` message gains an optional `commentary` field, so a client
  that reconnects with `last_seq` receives the commentary of the events it missed with those
  events, and a `snapshot` catch-up includes the recent commentary the spec bounds; duplicate
  commands never duplicate commentary
- [ ] `ReplayFrame` gains the same optional field, so a replay shows what was said at each
  event; the protocol and the generated client are regenerated, and `protocol_version` is
  decided in the spec
- [ ] The notice of BG-65 (Claude is off for the rest of the match, and the heuristic bot
  plays) is stored once, at the event where the switch took effect
- [ ] Commentary never reaches a client that cannot see the match: it follows the match's
  access rules, participants for a guest's match and anyone for an arena match (BG-67)

**Technical Details:**

**Packages and Paths:**
- `backend/ai/src/backgammon_ai/decisions.py` and `llm/agent.py` (the comment on a decision),
  the TD bots' analysis line (`backend/ai/src/backgammon_ai/`; place fixed in the spec)
- `backend/server/src/backgammon_server/application/` (the unit of work, the port,
  `HandleTurnCommand`), `infrastructure/` (both stores, migrations), `api/`
- `backend/protocol/src/backgammon_protocol/` (`messages.py`, `history.py`),
  `contracts/openapi.json` and the generated client (regenerated)
- `.knowledge/02-protocol/` (the message reference, the replay reference)

**Database Changes (if any):**
- Table: `match_commentary` (match id, `seq`, author, kind, text), unique on (match id, `seq`,
  author, kind)
- Migrations: one revision; upgrade and downgrade tested

**Dependencies:**
- Blocks: BG-69
- Is Blocked By: BG-64, BG-65
- Related To: BG-24 (catch-up), BG-44 (the replay), BG-67 (arena matches carry it too)

**Testing Requirements:**
- Unit Tests: the message and frame models (parse and serialise, the length bound); the
  analysis template; the comment on a decision
- Integration Tests: the contract suite on both stores; a session test with the fake Claude
  client: the comment is stored, sent, and re-sent after a reconnect; replay frames carry it;
  a duplicate command adds none; a Random bot match has none
- E2E Tests: BG-72
- Manual Testing: play a match against a TD bot and read the commentary in a WebSocket
  client

**Related Sections from Blueprint:**
- Major Components > Component 3: Server Application Core; Component 6: Claude Opponent
- Technical Decisions > Decision 4: Event-Sourced Match Decider; Decision 5
- PRD: FR-306, FR-315, FR-607, US-16, OQ-09

**Implementation Notes:**
- Commentary is a side record, not an event: the engine's log stays rules only, and a match
  replays the same with or without it (ADR-004).
- Keep it to what the seat knows when it plays. Analysis after the fact, such as "blunder"
  labels, is out of scope (Z113).
- Standards: Y233, Y235, Y102, PY500, Z108, Z304, Y406.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-66/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-66-commentary-backend`
- [ ] Tests written and passing on both backends; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the message and REST references)
- [ ] API documented (OpenAPI)
- [ ] Migration tested (upgrade and downgrade)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-67: Live AI arena: paced bot matches and watch-only connections**

**Issue Type:** Task

**Summary:** Live AI arena: paced bot matches and watch-only connections

**Effort Estimate:** High (for reference only)

**Labels:** m5, platform, backend, realtime, ai, security

**Parent Epic:** EPIC-05-AI-IN-PRODUCT (M5 AI in the Product)

**Milestone / Lane:** M5 AI in the product / Platform lane

**Branch:** `ft/BG-67-live-arena`

**Description:**
Let people watch the AIs play each other (FR-211, FR-312, US-18, US-19). A scheduler in the
server keeps a few matches between built-in bots going, paced so a person can follow them,
and anyone can connect to them read-only. A watcher sees the match from a fixed perspective,
never receives a decision, and cannot send a command; a match with a person in it can never be
watched. ADR-017 records the rules, since they extend ADR-005's spectators to bots only.

**Revised 2026-12-25 (the owner's decision, `.knowledge/artifacts/tickets/BG-67/spec.md`, Q001
and Q002):** no scheduler starts matches by itself. A guest starts each *exhibition*, between
any two bots of the catalogue, Claude included, through a REST route; the guards of BG-65 and a
limit on paid exhibitions bound the cost, which "never Claude" was meant to avoid. The flag is
the column `matches.exhibition_by`. The criteria below read as the spec's requirements
replace them where they differ.

**Acceptance Criteria:**
- [ ] ADR-017 (the live arena and watch-only connections) is written and accepted. It records
  the scheduler's place in the process (one instance, ADR-005), the pacing, the watchability
  rule, the limits, the retention and the relationship to ADR-005 and ADR-010
- [ ] An arena scheduler, started with the application and off when `BG_ARENA_MATCHES` is 0
  (default 1 in development and Compose, 0 in the test settings), keeps that many matches
  running: it picks two built-in bots from the catalogue, never Claude, favouring close
  ratings with a seeded choice in tests, and starts a match of a short length with the cube
  (proposal: to 3 points), and starts the next when one ends
- [ ] Pacing: each bot decision takes at least `BG_ARENA_PACE` seconds (default fixed in the
  spec from watching a real match) so that a person can follow, with the injected clock in
  tests; pacing delays the seat, never the process pool, and never counts against a decision's
  deadline
- [ ] The scheduler yields to guests: it starts no new arena match while the pool's queue is
  longer than a bound the spec sets, so a guest's bot never waits behind the show
- [ ] Arena matches are ordinary stored matches between two bot users, flagged watchable at
  creation by the scheduler alone; no request, token or command line sets the flag
- [ ] `GET /api/v1/arena/matches` lists the live arena matches and the last finished ones (the
  bots, the score, the start time); the match socket accepts a watcher on a watchable match:
  its `welcome` says it is a watcher, it receives the events (and commentary, BG-66) from a
  fixed perspective, it never receives a `decision`, and every command it sends is refused
  with a typed error and never applied
- [ ] A match with any guest or outside-bot seat is not watchable: the socket refuses it and
  the replay stays with its participants (a test for each way to try, including a guessed
  match id); finished arena matches' replays can be read by anyone, read-only
- [ ] Limits: watchers per match and per client address are bounded and refused past the bound
  with a typed error; the Origin allowlist applies to watchers as to players (BG-24, BG-52)
- [ ] Retention: only the last N finished arena matches are kept (default 50), older ones are
  deleted with their events and commentary by the scheduler; guests' matches are never
  touched; arena matches still running at a restart are deleted and the scheduler starts
  afresh, or resumed by the sweeper, as the spec decides
- [ ] The contract change (the watcher role on `welcome`, the arena list) is additive; the
  generated client is regenerated and `protocol_version` is decided in the spec

**Technical Details:**

**Packages and Paths:**
- `backend/server/src/backgammon_server/application/` (the scheduler, the watch use case, the
  retention rule), `infrastructure/` (the paced agent, settings, stores and migrations),
  `api/` (the arena route, the socket's watcher path), `main.py`
- `backend/protocol/src/backgammon_protocol/` (`welcome`'s role, the arena bodies),
  `contracts/openapi.json` and the generated client (regenerated)
- `.knowledge/artifacts/architecture/` (ADR-017; the planned list in `architecture.md`),
  `.knowledge/02-protocol/` (the watcher's part of the handshake)

**API Endpoints (if any):** proposed paths; final shapes are fixed in the spec.
- List arena matches:
  - Method: GET
  - Path: `/api/v1/arena/matches`
  - Request Schema: none
  - Response Schema: live and recently finished arena matches
  - Status Codes: 200
- Watch a match:
  - Method: GET with a WebSocket upgrade
  - Path: `/ws/matches/{id}` (a watcher is a connection without a seat to a watchable match)
  - Request Schema: `hello`, as today
  - Response Schema: `welcome` as a watcher, then events
  - Status Codes: 101 on upgrade; a close code for a match that cannot be watched

**Database Changes (if any):**
- `matches` gains a `watchable` flag (index on it with the end time, for the list and the
  retention); one migration, upgrade and downgrade tested

**Dependencies:**
- Blocks: BG-71, BG-72, BG-73, BG-74, BG-75, BG-76
- Is Blocked By: BG-22, BG-24, BG-36, BG-44, BG-52, BG-63
- Related To: BG-66 (commentary in arena matches), BG-65 (Claude never plays in the arena)

**Testing Requirements:**
- Unit Tests: the pairing rule; the pacing with a fake clock; the concurrency and yield rules;
  the retention's choice of matches; the watchability rule
- Integration Tests: a scheduler over the in-memory and the PostgreSQL stores with fake agents;
  a watcher receives what a player would, minus decisions; a command from a watcher is
  refused; a guest's match refuses a watcher; the limits; a stateful test that interleaves
  watchers joining, leaving and reconnecting while a match runs
- E2E Tests: BG-72 (two browser contexts)
- Manual Testing: `make docker-up`, open the arena from two browsers

**Related Sections from Blueprint:**
- Major Components > Component 4 (watch-only connections); Component 5 (live, paced matches)
- Technical Decisions > Decision 5: Real-Time Protocol; Decision 10
- Risks and Mitigations > Risk 4 (real-time races); Risk 6
- PRD: FR-211, FR-312, INT-04, US-18, US-19, UAT-21

**Implementation Notes:**
- A show must not hurt the product. The arena is the first thing to switch off on a small
  host, and the owner can do it with one setting.
- Bots that think hard make slow matches; the pacing's minimum is a floor, and a longer
  decision just takes longer.
- Never Claude in the arena: its calls cost money, and no guest asked for them.
- Standards: Y221, Y225, Y235, PY500, PZ113, Y406, Z304, Z305.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-67/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-67-live-arena`
- [ ] Tests written and passing on both backends; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the handshake page; `AGENTS.md` lists the new
  settings)
- [ ] ADR written and accepted
- [ ] API documented (OpenAPI and the watcher's message flow)
- [ ] Migration tested (upgrade and downgrade)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-68: Bot picker and new-match setup**

**Issue Type:** Task

**Summary:** Bot picker and new-match setup

**Effort Estimate:** Medium (for reference only)

**Labels:** m5, platform, frontend, accessibility

**Parent Epic:** EPIC-05-AI-IN-PRODUCT (M5 AI in the Product)

**Milestone / Lane:** M5 AI in the product / Platform lane

**Branch:** `ft/BG-68-bot-picker`

**Description:**
Let a guest choose who to play (FR-314, US-17). The new-game page lists the ladder in order of
strength, from the catalogue, with each bot's name, a line about how it plays and its rating
when there is one. Claude appears only when the catalogue says it is available, with a choice
of difficulty. Hot-seat stays as it is, and the last choice is remembered in the browser.

**Acceptance Criteria:**
- [ ] The new-game page reads `GET /api/v1/bots` through the generated client and TanStack
  Query (TY711) and shows the ladder as a labelled radio group built with React Aria
  Components, in the order the server gives, each entry with its name, its summary and its
  rating (FIBS rating and points per game against PubEval, as text) when present; hot-seat is
  one more entry, apart from the ladder
- [ ] Claude is listed only when the catalogue includes it; selecting it reveals a
  difficulty choice (easy, medium, hard) that is sent with the match request; nothing on the
  page hints at Claude otherwise
- [ ] Starting a match sends the chosen bot's id, the format and, for Claude, the difficulty;
  a refusal that the bot has become unavailable (the kill switch, the budget) or that the guest
  has too many matches in progress is shown in words, and the list is fetched again
- [ ] The last opponent, format and difficulty are kept in the preferences service (BG-42) and
  restored; a stored bot that the catalogue no longer lists falls back to the first rung
- [ ] The page works with the keyboard alone, names every control, announces a refusal in a
  live region, and axe reports no violations; a visual baseline is committed in the six
  presets
- [ ] The catalogue's loading and failure states are shown (a skeleton, then an error with a
  retry), and the page still offers hot-seat when the catalogue cannot load
- [ ] Coverage: `src/domain` at least 95%, `src/shared` at least 90%, `src/features` at least
  80%

**Technical Details:**

**Packages and Paths:**
- `frontend/src/features/play/` (the picker, the form, the start hook), `frontend/src/app/`
  (the route), `frontend/src/shared/` (the preferences service's new fields),
  `frontend/e2e/` (baseline and axe scan)

**Frontend Components (if any):**
- Component Name: bot picker, bot entry, difficulty choice, the extended new-game form (names
  fixed in the spec)
- Props: the catalogue's bots and the selected id
- State: the catalogue through TanStack Query; the form through a reducer (TY715); the last
  choice in the preferences service
- Styling: Tailwind v4 with theme tokens; React Aria Components

**Dependencies:**
- Blocks: BG-72
- Is Blocked By: BG-27, BG-42, BG-63, BG-65
- Related To: BG-71 (the leaderboard shows the same ratings), BG-25 (the generated client)

**Testing Requirements:**
- Unit Tests: the form's reducer; the mapping from the catalogue to entries; the restore of a
  stored choice that no longer exists
- Integration Tests: Testing Library with MSW serving catalogues with and without Claude, a
  refusal on start, and a failing catalogue
- E2E Tests: BG-72
- Manual Testing: pick each rung and start; switch the kill switch and reload

**Related Sections from Blueprint:**
- Major Components > Component 10: Frontend SPA (features: bots, the picker)
- PRD: FR-314, US-16, US-17, UF-01, UAT-25

**Implementation Notes:**
- The server decides what exists; the page never lists a bot it was not told about, and
  never decides whether Claude is available (ADR-003's spirit, applied to the catalogue).
- Show a rating as a rating, with its meaning in the page's text: bots only, relative, from
  round-robins (BG-59).
- Standards: TY107, TY405, TY711, TY715, TY720, TY721, TY722, TY723, TY724, TZ415.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-68/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-68-bot-picker`
- [ ] Tests written and passing; frontend coverage gates met
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (the frontend docs page on starting a match)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-69: Commentary panel in the game room and the replay**

**Issue Type:** Task

**Summary:** Commentary panel in the game room and the replay

**Effort Estimate:** Medium (for reference only)

**Labels:** m5, platform, frontend, accessibility

**Parent Epic:** EPIC-05-AI-IN-PRODUCT (M5 AI in the Product)

**Milestone / Lane:** M5 AI in the product / Platform lane

**Branch:** `ft/BG-69-commentary-panel`

**Description:**
Show what a bot says about its play (FR-315, FR-406). The game room's tabs gain a Commentary
tab next to the move list, and the replay viewer shows the commentary of the current event. The
panel lists comments from Claude, analysis lines from the network bots and the seat's notices,
and tells the guest plainly when a bot does not comment.

**Acceptance Criteria:**
- [ ] The game room has a Commentary tab, built with React Aria Components' tabs, beside the
  moves; it lists the commentary in event order, each line with its author (the bot's name),
  its kind and its text, and keeps the newest in view without stealing focus
- [ ] Text is rendered as text, never as markup (TZ103); long lines wrap and nothing overflows
  a 390 px screen
- [ ] New commentary is announced politely in a live region, throttled so that a fast bot does
  not flood a screen reader, and the guest can turn announcements off; reduced motion is
  respected
- [ ] Against a bot that does not comment (Random, Heuristic, PubEval, the heuristic search
  bots), the tab says that this bot does not comment on its plays; hot-seat shows no
  commentary tab
- [ ] A notice that the match fell back to the heuristic bot (the kill switch, or the budget)
  is shown in the panel and in the connection area, in words
- [ ] The replay viewer shows the commentary of the current frame, in step with the scrubber,
  and its move list marks the events that have commentary
- [ ] Commentary received after a reconnect appears once, in order, with no duplicates
- [ ] axe reports no violations on the room and the replay; a visual baseline of the tab is
  committed; coverage gates met

**Technical Details:**

**Packages and Paths:**
- `frontend/src/features/game/` (the tab, the live region), `frontend/src/features/replay/`,
  `frontend/src/shared/` (the session layer keeps commentary with events), `frontend/e2e/`

**Frontend Components (if any):**
- Component Name: commentary tab, commentary line, notice banner (names fixed in the spec)
- Props: the commentary list and the bot's name
- State: commentary in the session layer beside the events (TY713: derive, do not store twice)
- Styling: Tailwind v4 with theme tokens

**Dependencies:**
- Blocks: BG-72
- Is Blocked By: BG-27, BG-45, BG-66
- Related To: BG-71 (watchers see commentary too), BG-28 (animation order)

**Testing Requirements:**
- Unit Tests: merging commentary into the event list and de-duplicating after a catch-up;
  the announcement throttle
- Integration Tests: Testing Library with a fake session: a commenting bot, a silent bot, a
  notice; MSW for the replay's frames with commentary
- E2E Tests: BG-72
- Manual Testing: play the TD bot and read the panel with a screen reader

**Related Sections from Blueprint:**
- Major Components > Component 10: Frontend SPA (features: game, replay)
- PRD: FR-315, FR-406, US-16, OQ-09

**Implementation Notes:**
- The panel only shows; the server decided what was said and when (ADR-003).
- Standards: TY703, TY713, TY720, TY722, TY724, TY725, TZ103, TZ402.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-69/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-69-commentary-panel`
- [ ] Tests written and passing; frontend coverage gates met
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (the frontend docs page; the replay's keyboard notes)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-70: Win-probability chart in the replay viewer**

**Issue Type:** Task

**Summary:** Win-probability chart in the replay viewer

**Effort Estimate:** Medium (for reference only)

**Labels:** m5, platform, frontend, accessibility, charts

**Parent Epic:** EPIC-05-AI-IN-PRODUCT (M5 AI in the Product)

**Milestone / Lane:** M5 AI in the product / Platform lane

**Branch:** `ft/BG-70-win-probability-chart`

**Description:**
Show how a match swung (FR-207, UF-10). BG-64 puts the network's chances on every replay
frame; this ticket draws them as a chart under the board in the replay viewer: the chance of a
win after each event, with gammon chances as a second band, the games' boundaries, and a
cursor that follows the scrubber. The chart is a view of the scrubber, not a second control,
and it is as accessible as the board.

**Acceptance Criteria:**
- [ ] The chart plots the viewer's side's chance of a win for every frame, drawn as SVG by
  `src/domain` functions that map frames to coordinates (the way BoardGeometry does for the
  board, ADR-007), with the gammon-or-better chance as a lighter band; long replays are
  reduced to a bounded number of points without losing the extremes
- [ ] Game boundaries and cube events are marked; the cursor shows the current frame and
  moves with the scrubber; clicking the chart moves the scrubber, through the viewer's own
  control, never beside it
- [ ] Accessibility: the chart has a text alternative that states the start, the biggest swing
  and the end, and a data table of the points behind it, reachable from the chart; the
  viewer's keyboard controls (BG-45) work unchanged and the chart takes no tab stop of its own
  beyond its table toggle
- [ ] Colours come from theme tokens and the two series differ by more than hue (line style
  and band), so the chart reads in the colour-blind-safe and high-contrast presets; reduced
  motion is respected
- [ ] The chart says what the numbers are: the network's cubeless chances, not a solved
  position and not an equity with the cube
- [ ] A replay whose frames carry no analysis (no champion, or a match in progress before
  its analysis exists) shows no chart and says why, and the viewer works as before
- [ ] axe reports no violations; visual baselines of the chart (a finished match, a long
  match, no analysis) are committed; coverage gates met

**Technical Details:**

**Packages and Paths:**
- `frontend/src/domain/` (the series, the downsampling and the scales, as pure functions),
  `frontend/src/features/replay/` (the chart component), `frontend/e2e/` (baselines)

**Frontend Components (if any):**
- Component Name: win-probability chart, chart table, cursor (names fixed in the spec)
- Props: the frames' analyses, the current index and the scrub callback
- State: derived from the frames (TY713); no store of its own
- Styling: Tailwind v4 with theme tokens; hand-drawn SVG, no chart library, unless the spec
  shows one that meets the accessibility criteria at a lower cost

**Dependencies:**
- Blocks: BG-72
- Is Blocked By: BG-45, BG-64
- Related To: BG-69 (commentary in the same viewer), BG-17 (visual baselines)

**Testing Requirements:**
- Unit Tests: the series from frames; the downsampling keeps extremes (fast-check); the
  scales; the text alternative's figures
- Integration Tests: Testing Library with MSW serving a recorded match with analyses: the
  cursor follows the scrubber; clicking the chart seeks; the table opens; no analysis, no chart
- E2E Tests: BG-72 (the chart on a finished match, axe)
- Manual Testing: replay a match with the keyboard and with a screen reader

**Related Sections from Blueprint:**
- Open Questions (the replay's win-probability evaluator, PRD OQ-08)
- Technical Decisions > Decision 7: SVG Board with an HTML Overlay (the same approach)
- PRD: FR-207, FR-412, US-10, UF-10, OQ-08

**Implementation Notes:**
- BG-45 notes that a long replay loads every page before it shows; the chart is the reason to
  load progressively if the measured delay is too long, and BG-45's R003 names it.
- Standards: TY302, TY703, TY713, TY720, TY722, TY725, TZ103, Y414.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-70/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-70-win-probability-chart`
- [ ] Tests written and passing; frontend coverage gates met
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (the frontend docs page; the replay's reading of the chart)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-71: Arena and leaderboard pages**

**Issue Type:** Task

**Summary:** Arena and leaderboard pages

**Effort Estimate:** High (for reference only)

**Labels:** m5, platform, frontend, realtime, accessibility

**Parent Epic:** EPIC-05-AI-IN-PRODUCT (M5 AI in the Product)

**Milestone / Lane:** M5 AI in the product / Platform lane

**Branch:** `ft/BG-71-arena-leaderboard-pages`

**Description:**
Let guests watch the AIs and compare them (FR-211, FR-312, FR-313, US-18, US-19). The arena
page lists the live matches between bots and the last finished ones; a watch page shows one
match read-only, live, with its moves and commentary; the leaderboard ranks the bots by FIBS
rating beside their points per game against PubEval with their intervals. A watcher is a
different kind of session: the types make it impossible to send a command from it.

**Acceptance Criteria:**
- [ ] The arena page lists live and recent matches from `GET /api/v1/arena/matches` (bots with
  ratings, score, started), refreshes itself while open, and says so when nothing is
  running; each entry opens the watch page, and a finished one opens its replay
- [ ] The watch page shows the board read-only from the fixed perspective the server sends,
  the score, the cube, the dice and the Crawford state, the moves and the commentary tabs
  (BG-69), a "you are watching" banner and the connection banner; it has no action bar, no
  move input and no shortcut that acts
- [ ] The session layer has a watcher session whose type has no method to submit a command,
  and a test proves it at the type level (TY600) and at run time (nothing is ever sent but
  `hello`); a match that cannot be watched (a guest's own, or a bot match that is not in the
  arena) shows a plain message, from the server's refusal
- [ ] Events animate in order as in the game room, with reduced motion respected, and a
  watcher that reconnects resumes with `hello` and `last_seq` (BG-24)
- [ ] The leaderboard page reads the catalogue's ratings (BG-63) and shows, for each bot, its
  rank, its FIBS rating, its matches, and its points per game against PubEval with the 95%
  interval, as numbers and as an interval bar, plus the report's date and a short text on
  how the numbers are made (bots only, relative ratings, round-robins, cubeless money games
  for the PubEval column); the table is sortable by keyboard and by pointer with React Aria
  Components, and readable on a 390 px phone
- [ ] The app's navigation links the arena and the leaderboard; both pages work for a guest
  with no session yet, which starts one as every page does
- [ ] axe reports no violations on the three pages in the six presets; visual baselines of the
  arena list, the watch page and the leaderboard are committed; coverage gates met

**Technical Details:**

**Packages and Paths:**
- `frontend/src/features/arena/` (the list, the watch page), `frontend/src/features/bots/`
  (the leaderboard), `frontend/src/shared/` (the watcher session), `frontend/src/app/`
  (routes), `frontend/e2e/`

**Frontend Components (if any):**
- Component Name: arena list, watch page, watcher banner, leaderboard table, interval bar
  (names fixed in the spec)
- Props: the match id from the route; the catalogue's bots
- State: the list and the leaderboard through TanStack Query; the match through the watcher
  session (TY711, TY712)
- Styling: Tailwind v4 with theme tokens; React Aria Components

**Dependencies:**
- Blocks: BG-72, BG-76
- Is Blocked By: BG-27, BG-45, BG-59, BG-63, BG-67
- Related To: BG-69 (commentary tabs), BG-24 (the reconnect rules), BG-76 (the landing
  page links here)

**Testing Requirements:**
- Unit Tests: the watcher session's states and the type-level test; the interval bar's
  scale; the leaderboard's order and sorting
- Integration Tests: Testing Library with a fake session and MSW: the list, a live match,
  a finished one, a refusal, the leaderboard with and without a rating
- E2E Tests: BG-72 (two browser contexts)
- Manual Testing: watch a match from a phone-sized window; read the leaderboard with the keyboard

**Related Sections from Blueprint:**
- Major Components > Component 10: Frontend SPA (features: arena, bots)
- Technical Decisions > Decision 3 and Decision 5
- PRD: FR-211, FR-312, FR-313, FR-406, US-18, US-19, UAT-21

**Implementation Notes:**
- Reuse the game room's board and tabs read-only, as BG-45 did for the replay, rather than
  build a third board.
- The leaderboard shows what BG-59 measured and does not rank people: there are no
  players on it.
- Standards: TY106, TY405, TY600, TY711, TY712, TY720, TY721, TY723, TY724, TY725.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-71/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-71-arena-leaderboard-pages`
- [ ] Tests written and passing; frontend coverage gates met
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (the frontend docs page; the arena and the leaderboard)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-72: M5 end-to-end tests and acceptance runs**

**Issue Type:** Task

**Summary:** M5 end-to-end tests and acceptance runs

**Effort Estimate:** Medium (for reference only)

**Labels:** m5, platform, testing, e2e

**Parent Epic:** EPIC-05-AI-IN-PRODUCT (M5 AI in the Product)

**Milestone / Lane:** M5 AI in the product / Platform lane

**Branch:** `test/BG-72-m5-acceptance-e2e`

**Description:**
Prove the milestone's journeys in real browsers and gather the evidence that closes M5: a
guest who picks a bot and plays a match to its end, a Claude game with comments, usage and the
guards, a live arena match watched from a second browser, the leaderboard, and a replay with
its chart. Claude is a fake Anthropic endpoint in every automated run, so nothing here costs
money.

**Acceptance Criteria:**
- [ ] Playwright specs on Chromium, Firefox, WebKit and mobile, against `compose.e2e.yaml` with
  PostgreSQL and seeded dice, cover: a guest who picks the heuristic bot in the picker and
  plays a short match to its end (the milestone's first criterion); the ladder order in the
  picker; a refusal and a retry when a bot becomes unavailable
- [ ] A fake Anthropic endpoint, a small service in `compose.e2e.yaml` that the Anthropic
  SDK's base URL points at, answers with scripted replies: with an API key and a budget set,
  Claude is in the picker, a match against it shows its comments in the panel, and a usage
  row exists; after the operator turns the kill switch on through the command line, Claude
  disappears from a fresh picker and the running match goes on with the heuristic bot, with
  the notice shown; the same with a spent budget; no production code path knows about the
  fake
- [ ] A live arena match is watched from a second browser context: moves appear, the watcher
  has no way to act (no action bar, and a command sent by hand is refused), and a guest's own
  match cannot be opened as a watcher; the arena scheduler runs with a short pace in this
  stack
- [ ] The leaderboard shows each bot's rating and its points per game against PubEval with
  its interval, from the committed report; a finished match's replay shows the chart and the
  commentary
- [ ] A token issued with BG-49's command, run in the app container, plays the SDK's example
  bot's first move; after `revoke`, the next request is refused (UAT-24)
- [ ] axe reports no violations on the picker, the arena pages, the leaderboard and the replay
  with its chart; the suite runs in `e2e.yml` on pull requests and is green
- [ ] The pull request records the manual runs: one real Claude game with the owner's key,
  if the owner approved the spend, with its usage read against the Anthropic Console, and a
  live arena match watched for a few minutes on a phone-sized window; and links BG-62's
  Claude Code run if it has happened

**Technical Details:**

**Packages and Paths:**
- `frontend/e2e/` (the specs and their support), `compose.e2e.yaml` (the fake endpoint, the
  arena settings, the seeded dice), the fake endpoint's small source (under `frontend/e2e/`
  or a `tests/` folder; place fixed in the spec); `.github/workflows/e2e.yml` only if the stack
  needs it

**Dependencies:**
- Blocks: completion of EPIC-05-AI-IN-PRODUCT; BG-77, BG-78, BG-79, BG-81
- Is Blocked By: BG-30, BG-46, BG-51, BG-65, BG-67, BG-68, BG-69, BG-70, BG-71
- Related To: BG-62 (the Claude Code run), BG-63, BG-67

**Testing Requirements:**
- Unit Tests: none
- Integration Tests: none
- E2E Tests: as in the acceptance criteria
- Manual Testing: the recorded runs listed above

**Related Sections from Blueprint:**
- Implementation Phases > Phase 6: M5 AI in the Product (done when)
- Risks and Mitigations > Risk 4, Risk 5 and Risk 10
- PRD: SM-09, UAT-21, UAT-24, UAT-25, US-16, US-17, US-18, US-19

**Implementation Notes:**
- Reuse BG-30's and BG-46's set-up: a fresh database per run, reduced motion, seeded dice,
  traces kept on failure.
- Owner approval: a real Claude game spends the owner's API money, so the manual run waits for
  the owner's OK and a budget. The build plan approved `e2e.yml`; a change to it beyond running
  the suite against the new stack, or starting the nightly run, needs the owner's OK.
- Standards: Y406, Z301, Z302, TY603, TY740.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-72/`
- [ ] Specs reviewed in a pull request from `test/BG-72-m5-acceptance-e2e`
- [ ] Suite green in `e2e.yml`; manual runs recorded or marked as waiting for the owner
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (how to run the suite with the fake endpoint; the README's feature
  tour)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-82: ChatGPT player, one arena bot per LLM model, recorded games and a spend guard**

**Issue Type:** Task

**Summary:** ChatGPT player, one arena bot per LLM model, recorded games and a spend guard

**Effort Estimate:** High (for reference only)

**Labels:** m5, built-in-ai, backend, llm, arena, cost-controls

**Parent Epic:** EPIC-05-AI-IN-PRODUCT (M5 AI in the Product)

**Milestone / Lane:** M5 AI in the product / Built-in AI lane

**Branch:** `ft/BG-82-llm-players-recorded-arena`

**Description:**
Prepare the comparison of the Claude models, the GPT models and the TD-Gammon network that the
owner wants (BG-83). The Claude agent of BG-34 becomes one provider of two: a ChatGPT player
joins it behind the same `llm` extra and the same seat contract. The arena gets one bot for each
model, so that the models play each other and the TD bots; every game can be recorded, with the
dice, each decision and each call's model, latency, tokens, cost and comment; and a price table
and a spend guard stop a run before the owner's cap of 100 euros a day, read as 100 US dollars,
is passed. The owner's keys sit in a git-ignored `.env` that no tool opens: the arena loads it
with `--env-file`.

**Acceptance Criteria:**
- [ ] `OpenAIAgent` asks the OpenAI Responses API for each play with a real choice, with a strict
  JSON schema and the difficulty as the reasoning effort; it reuses BG-34's prompt and answer
  check, range-checks the play and falls back to the heuristic bot on a refusal, an incomplete or
  invalid answer, an API error and a timeout; the SDK is pinned to a release at least 14 days old
- [ ] The registry lists one bot for each model: Claude Opus 5.5, Sonnet 5.5, Haiku 5.5 and Fable
  5.2, and a flagship and a small GPT model chosen from the models the key lists and OpenAI's
  documentation; `claude` keeps working; a bot is refused without its key, with its kill switch
  on, or with no price for its model
- [ ] `--record DIR` on the series and round-robin commands writes every game as gzipped JSON
  Lines under 500 KB a file, in a documented format; a test replays a record with the engine to
  its final position
- [ ] A price table holds each model's prices in USD per million tokens, dated and sourced;
  `cost_usd(model, usage)` prices a call; `--max-spend-usd` (100 by default) and a daily ledger
  stop new games and stop a game in progress cleanly; the records carry the running total
- [ ] `--env-file` loads `BG_*` variables from a dotenv file without echoing them; no key reaches
  a record, a log or an error
- [ ] No test reaches a network; the AI package stays at 100% coverage
- [ ] Two live games, recorded: Claude Haiku 5.5 and the small GPT model against the random bot,
  under a spend cap of 2 dollars, with their cost and duration reported

**Technical Details:**

**Packages and Paths:**
- `backend/ai/src/backgammon_ai/llm/` (`pricing`, `openai_client`, the neutral port), `backend/ai/src/backgammon_ai/arena/`
  (`recording`, `spend`, `llm_bots`, `envfile`, the commands), the root `pyproject.toml`'s import
  contracts, `.knowledge/03-ai/16-llm-players.md`

**Dependencies:**
- Blocks: BG-83; gives BG-65 the price table and the cost function
- Is Blocked By: BG-34, BG-57, BG-59
- Related To: BG-65 (the server's Claude seats and budget), BG-63

**Testing Requirements:**
- Unit Tests: the loader, the prices, both clients over fake transports, the agent, the ledger,
  the record's round trip and replay
- Integration Tests: the commands with fake LLM bots: a recorded series and round-robin, the guard
  stopping them, the keys never in an output
- Manual Testing: the two live games above

**Implementation Notes:**
- Spec and plan: `.knowledge/artifacts/tickets/BG-82/`. Standards: Y415, Z303, PY102, PY500.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-82/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-82-llm-players-recorded-arena`
- [ ] `make check` passes; documentation updated (the LLM players page, the arena page, the AI
  README, `AGENTS.md`)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-83: Recorded tournament of the LLM models and the TD network, and the comparison report**

**Issue Type:** Task

**Summary:** Recorded tournament of the LLM models and the TD network, and the comparison report

**Effort Estimate:** Medium (for reference only)

**Labels:** m5, built-in-ai, llm, arena, report

**Parent Epic:** EPIC-05-AI-IN-PRODUCT (M5 AI in the Product)

**Milestone / Lane:** M5 AI in the product / Built-in AI lane

**Branch:** `test/BG-83-llm-tournament`

**Description:**
Play the tournament that BG-82 prepares and report which models are better: the Claude models, the
GPT models and the TD-Gammon bots, in recorded round-robins whose spend stays under the owner's
cap, with their results, ratings, cost per game and latency side by side. The games are recorded
and committed (each file under 500 KB), so the report can be checked against them.

**Acceptance Criteria:**
- [ ] A round-robin of the models and the TD bots, with duplicate dice and a fixed seed, is run
  with `--record` and `--json` under the daily cap; every game is recorded
- [ ] The report ranks the bots with their intervals and FIBS ratings (`ratings --pubeval-games 0`
  on a separate report file, `models/ratings.json` untouched), and compares cost per game, cost per
  match won, latency, fallbacks and tokens, from the records
- [ ] The report says how it can be reproduced, which prices it used and what the run cost

**Technical Details:**

**Dependencies:**
- Blocks: none
- Is Blocked By: BG-82, BG-55, BG-56, BG-58, BG-59
- Related To: BG-65

**Testing Requirements:**
- Unit Tests: the report's reading of a record
- Manual Testing: the tournament itself, with the owner's keys and the owner's OK to spend

**Implementation Notes:**
- Commands and the cost and latency per game of each model: `.knowledge/03-ai/16-llm-players.md`.
- Spec and plan: `.knowledge/artifacts/tickets/BG-83/`; the report: `.knowledge/03-ai/17-llm-tournament.md`; the records and figures: `.knowledge/03-ai/extras/llm-tournament-2026-12/`. The tournament plays single money games (`roundrobin --money`) and not matches, so that a model is told the game it is judged on; the report command is `backgammon-arena llm-report` (spec Q001).

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-83/`
- [ ] The report and its records reviewed in a pull request from `test/BG-83-llm-tournament`
- [ ] `make check` passes
- [ ] Meets acceptance criteria

---

- [ ] **BG-84: ChatGPT bots in the server's catalogue, beside Claude**

**Issue Type:** Task

**Summary:** ChatGPT bots in the server's catalogue, beside Claude

**Effort Estimate:** Medium (for reference only)

**Labels:** m5, external-ai, backend, llm, cost

**Parent Epic:** EPIC-05-AI-IN-PRODUCT (M5 AI in the Product)

**Milestone / Lane:** M5 AI in the product / External AI lane

**Branch:** `ft/BG-84-chatgpt-seats`

**Description:**
The owner wants every model in the menu, so that they can play each other (decisions of
2026-12-24 and 2026-12-25). BG-82 made a ChatGPT player for the arena's command line, and BG-65
put Claude in the server with a money cap shared by every provider, a live kill switch and a
record of every call. This ticket seats the ChatGPT models in the server's catalogue the same way,
beside the Claude bots, so that a guest can play GPT and the arena can match GPT against Claude or
TD-Gammon. It waits on credit on the owner's OpenAI account: every call so far was answered 429
`credit_balance_exhausted`. It was recorded on 2026-12-26, at the owner's request.

**Acceptance Criteria:**
- [ ] With `BG_OPENAI_API_KEY` set, the catalogue lists one bot for each OpenAI model of BG-82's
  price table, after the Claude bots, each with its difficulties; without the key they are absent,
  as the Claude bots are without theirs
- [ ] The seats reuse BG-65's `MeteredSeat` and `LlmGuard`: the same daily cap, shared by every
  provider (`BG_LLM_DAILY_BUDGET_USD`); the live kill switch (`backgammon-bots llm off`) and
  `BG_OPENAI_KILL_SWITCH`; a usage record of every call; the deadline and the heuristic fallback,
  with its notice in the Commentary panel
- [ ] GPT's comments reach the Commentary panel as Claude's do (BG-66, BG-69), and the catalogue's
  `commentary` field says `comment`
- [ ] Compose passes `BG_OPENAI_API_KEY` and `BG_OPENAI_KILL_SWITCH` to the app, and the image
  installs what the OpenAI client needs
- [ ] Every test uses a fake OpenAI client; one recorded live game is played only once the owner
  has added credit and approved the spend

**Technical Details:**

**Packages and Paths:**
- `backend/server/src/backgammon_server/infrastructure/catalogue.py` (OpenAI entries beside the
  Claude ones), `infrastructure/llm.py`, `main.py`, `backend/server/tests/`
- `compose.yaml`, `AGENTS.md` (settings), `.knowledge/03-ai/16-llm-players.md`

**Dependencies:**
- Blocks: none
- Is Blocked By: BG-65, BG-82, and credit on the owner's OpenAI account
- Related To: BG-66, BG-69 (comments), BG-71 (the arena's pickers), BG-86 (strategy notes for any
  LLM player)

**Testing Requirements:**
- Unit Tests: the catalogue with and without the key; the cap and the kill switch shared across
  providers
- Integration Tests: a match against a fake GPT seat, with its comments, a kill switch and a spent
  budget
- E2E Tests: BG-72's fake-endpoint pattern, extended to OpenAI if needed
- Manual Testing: one recorded live game, after the owner adds credit and approves the spend

**Implementation Notes:**
- Spend needs the owner's OK; never log the key; the fallback keeps every match playable.
- Standards: Y415, Z303, PY102, PY500.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-84/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-84-chatgpt-seats`
- [ ] `make check` passes
- [ ] Documentation updated (`AGENTS.md`, the LLM players page)
- [ ] Meets acceptance criteria

---

- [ ] **BG-86: Strategy knowledge for the LLM players through retrieval, and a recorded experiment against TD-Gammon**

**Issue Type:** Task

**Summary:** Strategy knowledge for the LLM players through retrieval, and a recorded experiment against TD-Gammon

**Effort Estimate:** Medium (for reference only)

**Labels:** m5, built-in-ai, llm, rag, arena, report

**Parent Epic:** EPIC-05-AI-IN-PRODUCT (M5 AI in the Product)

**Milestone / Lane:** M5 AI in the product / Built-in AI lane

**Branch:** `test/BG-86-llm-strategy-rag`

**Description:**
BG-83 found the Claude models far behind TD-Gammon and that most of their big mistakes were hits.
The owner asked whether books on how to play and on strategy, used as retrieval, help the models.
Write an original corpus of strategy notes (no book's text is copied), a pure-Python retriever
(BM25 over a description of the position), an option on the LLM agent and the arena's LLM bots
(`none`, `rag`, `primer`; `none` by default everywhere), and play a recorded experiment against
`td-1ply` on the dice of BG-83's baseline: does the knowledge narrow the gap and cut the mistakes?

**Acceptance Criteria:**
- [ ] A verified list of about eight best-regarded books, with authors, years and what each teaches
- [ ] The corpus (openings for the 15 non-double rolls and the doubles, points and primes, hitting,
  blitzes, anchors, holding and back games, the race, the bear-off, gammons) and a deterministic,
  tested retriever, with no new dependency
- [ ] `--strategy none|rag|primer` on the arena; `none` is today's request byte for byte; the
  records name the strategy; the server's Claude seats are unchanged
- [ ] The experiment is recorded under `.knowledge/03-ai/extras/llm-strategy-2026-12/`, judged as
  BG-83 was, and reported beside BG-83's baseline, under 60 dollars in all

**Technical Details:**

**Dependencies:**
- Blocks: none
- Is Blocked By: BG-82, BG-83
- Related To: BG-65

**Testing Requirements:**
- Unit Tests: the corpus, the description and ranking, the prompt in each mode, the flag, the
  records' field and the report's comparison, all on fake clients
- Manual Testing: the experiment itself, with the owner's keys under the daily cap

**Implementation Notes:**
- Spec and plan: `.knowledge/artifacts/tickets/BG-86/`; the report: `.knowledge/03-ai/18-llm-strategy.md`; the records and figures: `.knowledge/03-ai/extras/llm-strategy-2026-12/`; the corpus: `backend/ai/src/backgammon_ai/llm/strategy/`.
- The pair seed depends on the bots' names, so a strategy changes no name: it is an option of the run, noted in the record's header, and the report labels such a bot `MODEL [STRATEGY]`.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-86/`
- [ ] The report and its records reviewed in a pull request from `test/BG-86-llm-strategy-rag`
- [ ] `make check` passes
- [ ] Meets acceptance criteria

---

- [ ] **BG-90: Retrieval from the owner's own books, kept local, and a recorded re-run of BG-86**

**Issue Type:** Task

**Summary:** Retrieval from the owner's own books, kept local, and a recorded re-run of BG-86

**Effort Estimate:** Medium (for reference only)

**Labels:** m5, built-in-ai, llm, rag, ocr, arena, report, copyright

**Parent Epic:** EPIC-05-AI-IN-PRODUCT (M5 AI in the Product)

**Milestone / Lane:** M5 AI in the product / Built-in AI lane

**Branch:** `test/BG-90-book-rag`

**Description:**
BG-86 tested retrieval over notes written for this project. The owner has put a scanned copy of
Paul Magriel's *Backgammon* (1976) in the git-ignored `documents/` folder and will add more
books. Read a scanned book into text on the owner's machine with a pinned one-off OCR tool, cut
it into titled sections of the size of BG-86's notes, let `rag` look in such a folder
(`strategy_corpus=PATH`, `--strategy-corpus PATH`), give the owner `make book-corpus`, and
re-run BG-86's experiment against `td-1ply` on BG-83's dice with the book as the corpus. The
book's text, its OCR, its sections and any index never leave the machine: the records and the
report hold numbers and the models' own comments only.

**Acceptance Criteria:**
- [ ] `/documents/` is in the repository's `.gitignore`; nothing under `documents/` is staged or
  tracked, and no committed file, test or record holds a run of six words of the book
- [ ] A pinned one-off OCR tool (no global install, no project dependency) reads the PDF, with
  its quality measured on pages read by hand
- [ ] The text is cut by chapter and heading into sections of BG-86's size, one PDF at a time,
  for every PDF in `documents/` (`make book-corpus`)
- [ ] `--strategy-corpus` / `strategy_corpus=` on the arena and the agent; the packaged notes stay
  the default; a record's header names the corpus by a label and a hash
- [ ] The experiment is recorded, judged as BG-83's was, reported beside BG-83's baseline and
  BG-86's notes, under 35 dollars

**Technical Details:**

**Dependencies:**
- Blocks: none
- Is Blocked By: BG-83, BG-86
- Related To: BG-82

**Testing Requirements:**
- Unit Tests: the chunker on invented pages, the external corpus, the agent and the arena over a
  synthetic corpus, the report's labels, the script; no test reads a book
- Manual Testing: the OCR of the real book and the experiment, with the owner's keys under the
  daily cap

**Implementation Notes:**
- Spec and plan: `.knowledge/artifacts/tickets/BG-90/`; the report: `.knowledge/03-ai/22-book-rag.md`; the records and figures: `.knowledge/03-ai/extras/book-rag-2026-12/`; the code: `backend/ai/scripts/book_ocr.py`, `backend/ai/scripts/book_corpus.py`, `backend/ai/src/backgammon_ai/llm/strategy/books.py`.
- The corpus never reaches the repository: the arena writes its raw records to `documents/derived/runs/`, and the committed copies have the models' comments that repeat six words of the book replaced by a marker.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-90/`
- [ ] The report and its records reviewed in a pull request from `test/BG-90-book-rag`
- [ ] `make check` passes
- [ ] Meets acceptance criteria

---

- [ ] **BG-91: The LLM players with the engine: its advice, solved examples, or its play to explain, and a full tournament of the trained networks**

**Issue Type:** Task

**Summary:** The LLM players with the engine: its advice, solved examples, or its play to explain, and a full tournament of the trained networks

**Effort Estimate:** Medium (for reference only)

**Labels:** m5, built-in-ai, llm, td, arena, report

**Parent Epic:** EPIC-05-AI-IN-PRODUCT (M5 AI in the Product)

**Milestone / Lane:** M5 AI in the product / Built-in AI lane

**Branch:** `ft/BG-91-llm-engine-aids`

**Description:**
BG-86 and BG-90 gave the LLM players knowledge (notes, a book, and the owner's further test of
notes written from free expert articles), and none of it closed the gap to TD-Gammon. The
owner asked the next question: what does a model do best, given the right tool? Give the LLM
players an engine's work instead of knowledge, in three new strategies of the arena and the
agent: `advice` (the engine's top three plays with their equities and chances, the model
chooses), `examples` (solved positions like the decision's, with the same roll, from a bank an
engine ranked), and `explain` (the engine's first play is played and the model explains it to a
person learning the game). Record each against `td-expert-deep-1ply`, judge them as BG-83's
games were, give the cost of each role, and play every trained network against every other in
cubeless money games at 0 and 1 ply to settle which one is best.

**Acceptance Criteria:**
- [ ] `--strategy advice|examples|explain`, `--advisor BOT` (a TD bot at 0 or 1 ply,
  `td-expert-deep-1ply` by default) and `--examples-bank PATH` on the arena; `advisor=` and
  `examples=` on the agent; a record's header names the advisor or the bank by a label and a hash
- [ ] Under `explain` the engine's first play is always played, whatever the model answers and
  when the call fails; under `advice` the model's play stands
- [ ] A script writes the bank from recorded games of other bots, on other dice
- [ ] The experiment is recorded, judged, and reported beside the earlier conditions, with the
  cost of each role, under the daily cap
- [ ] A round-robin of the ten bots of the five networks (0 and 1 ply), cubeless money games in
  duplicate pairs, with intervals

**Technical Details:**

**Dependencies:**
- Blocks: none
- Is Blocked By: BG-83, BG-86, BG-88
- Related To: BG-89, BG-90

**Testing Requirements:**
- Unit Tests: the three prompts, the agent's three modes on in-memory clients (the explain mode's
  play on an answer and on a failure), the advisor on the committed networks, the bank's
  likeness, its reading and its writing from recorded games, the arena's options and its bots
- Manual Testing: the experiment and the tournament, with the owner's keys under the daily cap

**Implementation Notes:**
- Spec and plan: `.knowledge/artifacts/tickets/BG-91/`; the report: `.knowledge/03-ai/23-llm-with-the-engine.md`; the records and figures: `.knowledge/03-ai/extras/llm-engine-2026-12/`; the code: `backend/ai/src/backgammon_ai/advice.py`, `backend/ai/src/backgammon_ai/arena/llm_aids.py`, `backend/ai/scripts/example_bank.py`.
- The agent's package still imports no network: the arena builds the advisor and the bank, and hands them to the agent through `backgammon_ai.advice`'s two protocols.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-91/`
- [ ] The report and its records reviewed in a pull request from `ft/BG-91-llm-engine-aids`
- [ ] `make check` passes
- [ ] Meets acceptance criteria

---

- [ ] **BG-92: The ladder: Claude's wins against PubEval and the TD networks, judged by GNU Backgammon**

**Issue Type:** Task

**Summary:** The ladder: Claude's wins against PubEval and the TD networks, judged by GNU Backgammon

**Effort Estimate:** Medium (for reference only)

**Labels:** m5, built-in-ai, llm, arena, report

**Parent Epic:** EPIC-05-AI-IN-PRODUCT (M5 AI in the Product)

**Milestone / Lane:** M5 AI in the product / Built-in AI lane

**Branch:** `ft/BG-92-ladder-gnubg-judge`

**Description:**
The owner asked for results people outside backgammon can read: games won against named
opponents, category by category, with BG-91's error per move kept as a bonus. Since every
opponent and the judge were networks of this project, PubEval (Tesauro's published evaluator,
1993) joins as an outside opponent and GNU Backgammon becomes an outside judge. Claude Haiku,
Sonnet and Opus, alone, with the strategy notes and with TD Expert Deep's advice, each meet
PubEval, the champion and TD Expert Deep; the two networks also play PubEval. A script judges
every recorded decision with GNU Backgammon's networks, which run beside the project and are
never one of its dependencies (GPL).

**Acceptance Criteria:**
- [ ] The missing cells played in cubeless money games in duplicate pairs, on the earlier cells'
  seeds, recorded, under the daily cap
- [ ] `backend/ai/scripts/gnubg_judge.py` judges records as GNU Backgammon's "world class"
  analysis does, loading `gnubg-nn` only through `uv run --with`
- [ ] The report's judging takes any `Valuer`, so both judges share the walk through the records
- [ ] The page gives the wins out of 10 by category and opponent, the error per move by GNU
  Backgammon with its scale, and the cost of a game

**Dependencies:**
- Depends on: BG-91 (the strategies, the advisor and the records)

**Paths:**
- Spec and plan: `.knowledge/artifacts/tickets/BG-92/`; the report: `.knowledge/03-ai/24-the-ladder.md`; the records and figures: `.knowledge/03-ai/extras/llm-ladder-2026-12/`; the code: `backend/ai/src/backgammon_ai/arena/llm_judge.py`, `backend/ai/scripts/gnubg_judge.py`.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-92/`
- [ ] Tests written first, with a stand-in for GNU Backgammon
- [ ] The report and its records reviewed in a pull request from `ft/BG-92-ladder-gnubg-judge`
- [ ] `make check` passes
- [ ] Meets acceptance criteria

---
