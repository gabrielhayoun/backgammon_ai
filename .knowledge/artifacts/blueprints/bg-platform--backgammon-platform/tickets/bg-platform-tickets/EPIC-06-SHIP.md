# EPIC-06-SHIP: M6 Ship

**Decomposed (2026-12-25):** this epic was written after the scope change of 2026-12-24
(PRD, "Scope Change"; ADR-010), so it holds no dropped tickets. The admin pages and the clocks
went with online play between people and accounts (PRD FR-213 and FR-214); nothing in M6
administers users or times a person's moves.

**Epic Details:**
Make the product ready to be judged: observable, fast, accessible, documented and, if a free
host exists, live. M6 adds no game feature. It measures what M0 to M5 built against budgets,
publishes it, and records the evidence, so a reviewer can run it in one command and read about
it in minutes (G5, US-31, US-32).

- **Platform lane (all of M6):**
  - structured, correlated logs, and the observability ADR (BG-73);
  - metrics, with an optional Compose profile for a dashboard and alerts (BG-74);
  - numeric performance targets for the server, from a benchmark (BG-75);
  - the frontend's quality budgets: Lighthouse, bundle size, accessibility and a whole turn by
    keyboard (BG-77);
  - the landing page with a hero board that replays an AI match (BG-76);
  - the docs site published on GitHub Pages, with ADR-015 (BG-78);
  - the README hero: a demo video recorded by a Playwright spec, and a strip of the themes
    (BG-79);
  - the deployment decision, ADR-016, and a deployment only if a fully free host exists
    (BG-80);
  - the final end-to-end acceptance (BG-81);
  - development without Docker, which the owner asked for on 2026-12-26 (BG-85);
  - short shareable clips of the recorded games, with the models' comments as captions
    (BG-89);
  - the repository made public, with a cleaned history, at the owner's request of 2026-12-29
    (BG-94).
- **Done when:**
  - Lighthouse scores at least 90, with accessibility at least 95, on the main pages, and a
    whole turn can be played by keyboard alone (BG-77);
  - structured logs and metrics are in place, and the optional dashboard and alert rules load
    (BG-73, BG-74);
  - the docs site is live on GitHub Pages and the README carries its demo video, or the
    owner's decision about Pages is recorded in ADR-015 (BG-78, BG-79);
  - a demo URL is live, or ADR-016 records the local-only decision (BG-80);
  - every UAT scenario of the PRD has recorded evidence, and a fresh clone passes
    `make setup check docs validate-context` and starts with `make docker-up` (BG-81).
- **First to start:** BG-73 and BG-75 need only M5's backend and can start as soon as BG-65 and
  BG-67 land. The landing page (BG-76) waits for the arena pages (BG-71); the quality budgets
  (BG-77) wait for every page, the landing included; the README hero (BG-79) waits for the
  landing and M5's tests. BG-81 closes the project.
- **Owner's setup:**
  - GitHub Pages: enabling it and setting the repository variable `PAGES_ENABLED` need the
    owner (AGENTS.md); and GitHub Pages from a private repository needs a paid plan, while on
    the Free plan the repository must be public. The owner chooses: a plan that allows it,
    making the repository public, or no published site (BG-78);
  - any hosting account, any card and any public exposure of the app (BG-80);
  - CI changes beyond the approved plan: a Lighthouse job, the server benchmark in the nightly
    run, and starting nightly runs (`NIGHTLY_ENABLED`) (BG-75, BG-77);
  - installing a global tool, if the demo video's encoder is not kept inside the e2e image
    (BG-79);
  - the release tag at the end (BG-81);
  - the Anthropic key stays unset in any public deployment unless the owner approves the spend.

**Decisions made while decomposing** (each one is repeated in the ticket that carries it):
- **Clocks are dropped.** They served timed matches between people online (FR-213, removed on
  2026-12-24). Bots keep their per-decision deadlines (FR-303), and a hot-seat game on one
  device has no opponent to wait for. No ticket, and no key.
- **No admin console and no operator page.** The operator's surface is the command line, as
  decided in M5. The metrics endpoint is not an admin page: it is off by default and, when on,
  needs a secret from the environment (BG-74).
- **Observability is logs, metrics and an optional dashboard, nothing hosted.** JSON logs
  correlated by request, connection, match and command; Prometheus-format metrics; and a
  Compose profile with Prometheus, one Grafana dashboard and alert rules, kept in the
  repository. No tracing and no hosted service, since a free, solo project has neither the
  need nor the budget (BG-73, BG-74, ADR-018).
- **The landing page's hero is M6** (PRD OQ-15): it replays a finished arena match and shares
  its recording with the README (BG-76, BG-79).
- **Performance targets (PRD OQ-04) are set from a measured baseline,** not guessed: a
  benchmark first, numbers second, with a margin (BG-75).

| Key | Title | Lane | Effort | Branch |
|---|---|---|---|---|
| BG-73 | Structured logs with request, match and command correlation (ADR-018) | Platform | Medium | `ft/BG-73-structured-logs` |
| BG-74 | Metrics, and an optional dashboard and alert rules in Compose | Platform | Medium | `ft/BG-74-metrics-observability` |
| BG-75 | Server performance targets from a benchmark | Platform | Medium | `test/BG-75-server-performance` |
| BG-76 | Landing page with a hero board that replays an AI match | Platform | Medium | `ft/BG-76-landing-hero` |
| BG-77 | Frontend quality budgets: Lighthouse, bundle size, accessibility and keyboard play | Platform | High | `ft/BG-77-quality-budgets` |
| BG-78 | Docs site on GitHub Pages (ADR-015) | Platform | Medium | `doc/BG-78-docs-site` |
| BG-79 | README hero: a demo video recorded by Playwright, and a strip of the themes | Platform | Medium | `doc/BG-79-readme-hero` |
| BG-80 | Deployment: the free-host check, ADR-016 and a deployment if one exists | Platform | Medium | `conf/BG-80-deployment` |
| BG-81 | Final end-to-end acceptance | Platform | Medium | `test/BG-81-final-acceptance` |
| BG-85 | Docker-free development: PostgreSQL tests, a development database and the browser stack suite, natively | Platform | Medium | `conf/BG-85-docker-free` |
| BG-89 | Shareable clips of the recorded games | Platform | Medium | `ft/BG-89-shareable-clips` |

- [ ] **BG-73: Structured logs with request, match and command correlation (ADR-018)**

**Issue Type:** Task

**Summary:** Structured logs with request, match and command correlation (ADR-018)

**Effort Estimate:** Medium (for reference only)

**Labels:** m6, platform, backend, observability, security

**Parent Epic:** EPIC-06-SHIP (M6 Ship)

**Milestone / Lane:** M6 Ship / Platform lane

**Branch:** `ft/BG-73-structured-logs`

**Description:**
Make the server's logs something an operator can search (FR-606, NFR Observability). Every line
is one JSON object with stable field names; the request, the socket connection, the match and
the command that a line belongs to are in it; and nothing secret ever is. ADR-018 records the
whole observability scope, so BG-74's metrics and the optional dashboard follow from it.

**Acceptance Criteria:**
- [ ] ADR-018 (observability) is written and accepted. It records the scope (JSON logs,
  Prometheus-format metrics, an optional dashboard and alert rules; no tracing and no hosted
  service), the field names, the rule on label cardinality that BG-74 applies, and the rule
  that no secret is ever logged
- [ ] `BG_LOG_FORMAT` (`json`, the default in production; `text` for development) and
  `BG_LOG_LEVEL` are settings; a JSON line holds at least the time (UTC, ISO 8601), the level,
  the logger, a stable `event` name, a message, and the correlation fields that apply
- [ ] Correlation: an `X-Request-ID` header is accepted when it is well-formed, or generated, and
  echoed in the response; a WebSocket connection gets a connection id; the match id and the
  command id are set where the use case runs, so one command's lines, from the socket's frame
  to the event's append, share the same ids
- [ ] What is logged: each request (method, route template, status, duration; never a query
  string or a body), socket connects, closes and close codes, commands applied, refused or
  repeated (with the error code), each bot decision (the bot, the time taken, whether the
  fallback played), the start-up sweeper, the arena scheduler, each Claude call's outcome and
  tokens (never the prompt, the answer or the key), and every error once, at the boundary
- [ ] Redaction is tested, not promised: a scenario that uses a session cookie, a bot token, an
  API key and a database URL with planted canary values (guest session, bot Bearer, Claude and
  operator settings) leaves none of them in any log line, in either format; settings and
  tokens have `repr`s that hide their secrets
- [ ] uvicorn's own access log is replaced by the request line above, in `make api`, the
  Dockerfile's command and Compose, so each request is logged once
- [ ] The existing ad-hoc `logging` calls follow the same fields and levels; log volume at
  INFO is bounded for a quiet server (no line per event of a replay)
- [ ] A short operator's page shows how to read the logs (`docker compose logs app | jq ...`)
  and lists the events and fields

**Technical Details:**

**Packages and Paths:**
- `backend/server/src/backgammon_server/infrastructure/` (the logging set-up, the formatter,
  the context variables), `api/` (the request middleware and the socket), `application/` (the
  match and command context, set through a port or a context manager), `main.py`,
  `backend/server/tests/`
- `Dockerfile`, `compose.yaml`, `Makefile` (`api`), `AGENTS.md` (settings)
- `.knowledge/artifacts/architecture/` (ADR-018; the planned list in `architecture.md`),
  `.knowledge/00-getting-started/` or an operations page (reading the logs)

**Dependencies:**
- Blocks: BG-74, BG-80, BG-81
- Is Blocked By: BG-65, BG-67
- Related To: BG-24 (the socket), BG-36 (the sweeper), BG-52 (the limiter's refusals)

**Testing Requirements:**
- Unit Tests: the formatter on every level and with an exception; the context variables'
  isolation between concurrent tasks; the request id's validation; the redaction of `repr`s
- Integration Tests: FastAPI's test client and a socket scenario that capture the logs: one
  command's ids; the canary scan; each format; the access log appears once
- E2E Tests: none
- Manual Testing: `make docker-up`, play a few moves, read the lines with `jq`

**Related Sections from Blueprint:**
- Non-Functional Requirements > Observability
- Technical Decisions > Decision 5 (the ids that already travel with commands)
- PRD: FR-606, FR-607, FR-601, section 9.3

**Implementation Notes:**
- Prefer the standard library's `logging` with a small JSON formatter and `contextvars`; add a
  dependency only if the spec shows it earns its place (Z113).
- Log an error once, where it is handled, and never again as it travels (PY510).
- Never log an identifier that is a credential: session ids and bot tokens are secrets, and the
  guest's user id is the most that a line may carry.
- Standards: Y102, Y103, PY510, PY507, Z200, Z304, Y406.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-73/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-73-structured-logs`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the operator's page; `AGENTS.md` lists the new
  settings)
- [ ] ADR written and accepted
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-74: Metrics, and an optional dashboard and alert rules in Compose**

**Issue Type:** Task

**Summary:** Metrics, and an optional dashboard and alert rules in Compose

**Effort Estimate:** Medium (for reference only)

**Labels:** m6, platform, backend, observability, docker

**Parent Epic:** EPIC-06-SHIP (M6 Ship)

**Milestone / Lane:** M6 Ship / Platform lane

**Branch:** `ft/BG-74-metrics-observability`

**Description:**
Give the server numbers (FR-606, PRD section 9.3): how many requests and how fast, how many
sockets and matches, how long each bot takes and how often its fallback plays, how busy the
pool is, whether the database answers, what Claude has used today. They are served in the
Prometheus text format, off by default. An optional Compose profile runs Prometheus and one
Grafana dashboard with alert rules, all kept in the repository, so a reviewer can see them
without hosting anything.

**Acceptance Criteria:**
- [ ] `GET /metrics`, outside `/api/v1`, serves the metrics in the Prometheus text format only
  when `BG_METRICS_ENABLED` is true (default: off in production, on in development and
  Compose); outside development it also needs `Authorization: Bearer <BG_METRICS_TOKEN>`,
  compared in constant time, and refuses cookies and everyone else with 404 or 401 (the spec
  fixes which); it is a secret from the environment, never an account (ADR-010)
- [ ] The metrics cover: requests by route template and status, with a latency histogram;
  open sockets by kind (player, watcher, bot); commands applied and refused by error code;
  bot decision latency by bot, and fallbacks by bot and reason; the process pool's busy
  workers and queue; the database's health; active match sessions; arena matches running and
  finished; Claude calls, tokens and the day's budget used; and the process's own
  metrics
- [ ] Label cardinality is bounded by rule: no match id, user id, session, token or address is
  ever a label; a test creates a hundred matches and shows that the number of series does not
  grow with them
- [ ] The registry is a port in the application layer and an adapter in `infrastructure/`, so
  the use cases are timed and counted without importing the metrics library (ADR-002); the
  adapter uses `prometheus-client` unless the spec shows a smaller way
- [ ] A Compose profile (proposal: `observability`, started by a `make` target) runs Prometheus
  and Grafana from pinned image tags at least 14 days old, bound to `127.0.0.1` on ports that
  do not clash with the others (not 3000, 3100, 8000, 8001), with the data source and one
  dashboard provisioned from files in the repository: request rate and latency, sockets and
  matches, bot latency and fallbacks, the pool, Claude's tokens against its budget, and the
  arena
- [ ] Alert rules in a file Prometheus loads, shown in its interface (no alert manager, no
  notification): a high fallback rate, a decision latency above its deadline, an unhealthy
  database, a rising error rate and a budget above 80%
- [ ] A test reads the dashboard and the rules and checks that every metric they name exists
  in the registry, so they cannot drift from the code; the rules file is checked with
  `promtool` in the recorded manual run
- [ ] The default stack (`make docker-up`) is unchanged and starts none of this

**Technical Details:**

**Packages and Paths:**
- `backend/server/src/backgammon_server/application/` (the metrics port),
  `infrastructure/` (the adapter, the settings), `api/` (the endpoint, the request middleware),
  `main.py`, `backend/server/pyproject.toml`
- `compose.yaml` or a new `compose.observability.yaml` (the profile), `observability/`
  (Prometheus configuration, the alert rules, Grafana provisioning and the dashboard),
  `Makefile`, `.env.example`, `AGENTS.md` (ports and settings)
- `.knowledge/` (an operations page on the metrics and the dashboard)

**Dependencies:**
- Blocks: BG-78, BG-80, BG-81
- Is Blocked By: BG-65, BG-67, BG-73
- Related To: BG-37 (the Compose stack), BG-75 (the benchmark reads the latency histograms)

**Testing Requirements:**
- Unit Tests: the endpoint's access rules; the adapter's counters and histograms; the bound on
  label cardinality
- Integration Tests: a scenario that plays a match, a Claude call with the fake client and an
  arena match, then reads `/metrics` and finds each family; the dashboard and rules against
  the registry
- E2E Tests: none
- Manual Testing: `make` target for the profile, open the dashboard, play a match and watch
  it move; load the rules in Prometheus

**Related Sections from Blueprint:**
- Non-Functional Requirements > Observability; Performance
- Technical Decisions > Decision 12 (the pool's deadlines and fallbacks)
- PRD: FR-606, FR-605, section 9.3, DATA-09

**Implementation Notes:**
- The endpoint is the one place where the server shows internals; keep it off unless
  asked, and say in the docs that it must not be exposed publicly without its token.
- Grafana is AGPL-licensed: run its unmodified image as a separate container and keep none of
  its code in the repository, only the dashboard's JSON.
- New dependencies must have been released at least 14 days earlier.
- Standards: Y104, Y103, Y232, PY102, PY507, Z200, Z304, Y406.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-74/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-74-metrics-observability`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] The profile starts and its dashboard shows data; the run is recorded in the pull request
- [ ] Documentation updated (reST docstrings; the operations page; `AGENTS.md`)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-75: Server performance targets from a benchmark**

**Issue Type:** Task

**Summary:** Server performance targets from a benchmark

**Effort Estimate:** Medium (for reference only)

**Labels:** m6, platform, backend, performance, testing

**Parent Epic:** EPIC-06-SHIP (M6 Ship)

**Milestone / Lane:** M6 Ship / Platform lane

**Branch:** `test/BG-75-server-performance`

**Description:**
Answer PRD OQ-04: what numbers does the server promise? A benchmark drives many matches at once
against the real server and records the round trip of a command, the time of a reconnect's
catch-up, the time of each rung of the ladder's decisions against their deadlines, and the
memory a match costs, on the in-memory store and on PostgreSQL. The targets are then written
down from those measurements, with a margin, and a regression check keeps them honest.

**Acceptance Criteria:**
- [ ] A benchmark (`make bench-server`, never part of `make check`) starts the server over
  loopback and plays a number of concurrent matches, each a guest against the Random bot,
  with seeded dice and a fixed command mix; it reports the command round trip (p50, p95 and
  p99), the throughput, the process's memory per match and for the whole server, on the
  in-memory store and on PostgreSQL (`make db-up`)
- [ ] A second part measures a reconnect that catches up 200 events (the bound of ADR-005), and
  the decision time of every rung of BG-63's ladder over the benchmark positions of BG-56,
  each against its deadline, through the pool
- [ ] The numbers are written in a performance page, with the machine and its load: the
  targets for OQ-04 (the command round trip's p95 at a stated number of concurrent matches,
  the catch-up time, the fraction of decisions made without the fallback, the memory per match
  and the whole server's resident memory) are set from the measurements with a stated margin,
  and the movegen and search figures of BG-9's and BG-48's benchmarks are quoted beside them
- [ ] Where a measurement misses what the product needs (a command taking longer than a
  person notices, a decision missing its deadline), the cause is found by profiling first
  (PY601) and fixed in this ticket if the fix is small, or recorded with a follow-up if not
- [ ] PRD OQ-04 is closed in the PRD with the numbers and a pointer to the page
- [ ] A regression check compares a short run to the recorded targets with a tolerance and
  prints the verdict; it runs locally; adding it to the nightly workflow changes `e2e.yml`,
  which needs the owner's OK, and until then the check stays local

**Technical Details:**

**Packages and Paths:**
- `backend/server/benchmarks/` (new: the driver and the report), `Makefile` (`bench-server`),
  `backend/server/pyproject.toml` (dev dependencies, if any)
- `.knowledge/` (the performance page, linked from the architecture page's quality section),
  `.knowledge/artifacts/requirements/backgammon-platform-prd.md` (OQ-04)

**Dependencies:**
- Blocks: BG-80, BG-81
- Is Blocked By: BG-63, BG-67
- Related To: BG-9 (the movegen benchmark), BG-48 and BG-56 (the search benchmark), BG-74
  (the latency histograms), BG-37 (PostgreSQL in Compose)

**Testing Requirements:**
- Unit Tests: the report's statistics (percentiles) and the regression check's verdict on
  fixture numbers
- Integration Tests: a one-match, few-command run of the benchmark exits 0 and prints its
  table
- E2E Tests: none
- Manual Testing: the full benchmark on the owner's machine, with its load average, recorded in
  the pull request

**Related Sections from Blueprint:**
- Non-Functional Requirements > Performance; Scalability
- Risks and Mitigations > Risk 2
- Open Questions (numeric performance targets, PRD OQ-04)
- PRD: OQ-04, FR-303, FR-202

**Implementation Notes:**
- Targets are a promise about one instance, one worker and one machine class (ADR-005); say so,
  and do not quote them as a scalability claim.
- A time-bounded benchmark is noisy: print the load average, run the pass more than once and
  keep the median, as BG-48's did.
- Standards: PY600, PY601, Y411, Z305, Y414.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-75/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `test/BG-75-server-performance`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (the performance page; `make help`)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-76: Landing page with a hero board that replays an AI match**

**Issue Type:** Task

**Summary:** Landing page with a hero board that replays an AI match

**Effort Estimate:** Medium (for reference only)

**Labels:** m6, platform, frontend, accessibility, design

**Parent Epic:** EPIC-06-SHIP (M6 Ship)

**Milestone / Lane:** M6 Ship / Platform lane

**Branch:** `ft/BG-76-landing-hero`

**Description:**
Give the app a front door (FR-411, US-31, PRD OQ-15, settled here as M6): a landing page
whose hero is the board itself, replaying a recorded match between two bots, with a way to play
now, watch the arena or read the leaderboard. The match is a file in the repository, so the
page works with no server, looks the same every time, and gives the README's video and the
visual baselines something stable to show.

**Acceptance Criteria:**
- [ ] A landing page at the app's root shows the hero: the board, read-only, replaying a
  recorded match between two bots on a loop, in the guest's theme, with the moves animated
  by the same queue as the game room (BG-28); beside it a short statement of what the
  project is and three calls to action: play a bot, watch the arena, see the leaderboard, plus
  links to the docs and the repository
- [ ] The recorded match is a committed fixture in the replay endpoint's frame format,
  validated against the generated Zod schema in a test, produced from a finished arena match by
  a documented script (the command and the seed are in the docs); it is small enough to keep the
  page within BG-77's budgets, and it is loaded after the first paint
- [ ] Accessibility: the hero has a text alternative that says what it is (a recorded game
  between two bots), a visible pause and play control that works by keyboard (WCAG 2.2.2), no
  focus trap and no live announcements; with reduced motion on, it shows a still position and
  waits for the guest to press play
- [ ] If the route that served the new-game page moves, every link, test and e2e spec that
  used it is updated, and the new-game page is still one click away
- [ ] The page works offline of the API: with the server down, the hero still plays, and the
  calls to action say so only when followed
- [ ] axe reports no violations in the six presets; visual baselines of the landing (the
  first frame, reduced motion) are committed; coverage gates met

**Technical Details:**

**Packages and Paths:**
- `frontend/src/features/landing/`, `frontend/src/fixtures/` (the recorded match),
  `frontend/src/app/` (routes and links), `frontend/e2e/`; a script to record the match
  (place fixed in the spec: for example `scripts/` or beside the arena)
- `.knowledge/` (the frontend docs page; how to re-record the hero)

**Frontend Components (if any):**
- Component Name: landing page, hero board player, calls to action (names fixed in the spec)
- Props: the recorded frames
- State: a reducer for the player's play, pause and position (TY715); no server state
- Styling: Tailwind v4 with theme tokens

**Dependencies:**
- Blocks: BG-77, BG-79, BG-81
- Is Blocked By: BG-45, BG-67, BG-71
- Related To: BG-28 (the animation queue), BG-17 (the baselines), BG-30 (e2e specs that start
  at the root)

**Testing Requirements:**
- Unit Tests: the player's reducer (play, pause, loop, reduced motion); the fixture's
  validation
- Integration Tests: Testing Library: the hero's controls and text alternative; the calls to
  action's links
- E2E Tests: the landing's baseline and axe scan; the route change's effect on older specs
- Manual Testing: open the page with the server down, with reduced motion and on a phone-sized
  window

**Related Sections from Blueprint:**
- Major Components > Component 10: Frontend SPA (features: landing)
- Implementation Phases > Phase 7: M6 Ship
- PRD: FR-411, US-31, OQ-15

**Implementation Notes:**
- The hero is decoration with a purpose: it must never delay the first paint or take focus.
- Re-recording is a documented command, not a manual capture, so the fixture can be refreshed
  when the board or the bots change.
- Standards: TY302, TY715, TY720, TY722, TY724, TY725, TY733, Y406.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-76/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-76-landing-hero`
- [ ] Tests written and passing; frontend coverage gates met
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (the frontend docs page; how to re-record the hero)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-77: Frontend quality budgets: Lighthouse, bundle size, accessibility and keyboard play**

**Issue Type:** Task

**Summary:** Frontend quality budgets: Lighthouse, bundle size, accessibility and keyboard play

**Effort Estimate:** High (for reference only)

**Labels:** m6, platform, frontend, performance, accessibility, testing

**Parent Epic:** EPIC-06-SHIP (M6 Ship)

**Milestone / Lane:** M6 Ship / Platform lane

**Branch:** `ft/BG-77-quality-budgets`

**Description:**
Hold the finished frontend to the budgets of the PRD (FR-412, UAT-26): Lighthouse at least 90
for performance and at least 95 for accessibility on the main pages, and a whole turn playable by
keyboard alone. The ticket measures every page on the production build, fixes what misses, and
leaves a budget check behind: Lighthouse over the main routes and a size budget for the bundle.

**Acceptance Criteria:**
- [ ] `make lighthouse` (name fixed in the spec) builds the frontend, serves it from the app
  against a seeded stack, and runs Lighthouse, mobile and desktop, on the main pages: the
  landing, the new-game page, a game room mid-match, the history, a finished replay with its
  chart, the arena, a watch page, the leaderboard, the settings and the theme editor; it
  takes the median of three runs and fails under 90 for performance or 95 for accessibility;
  Lighthouse is a pinned dev dependency, and the reports are git-ignored
- [ ] Every main page meets the budget on the production build, or the ticket lists the page,
  the audit it misses and why, and the owner decides; fixes are made first (route-level code
  splitting for the replay, the theme editor, the arena and the chart; fonts that are subset or
  system fonts; no layout shift where the board loads; assets sized for their use)
- [ ] A size budget (a file in `frontend/`, such as `budgets.json`) fixes the maximum gzipped
  initial JavaScript, the largest route chunk and the CSS, from the measured baseline with a
  margin; a script checks them after `vite build` and fails over budget; the numbers are in the
  frontend docs
- [ ] Accessibility sweep: axe runs on every page in the six presets, in light and dark, with
  no violation; focus is always visible, headings and landmarks are in order, text stays
  readable at 200% zoom and with increased text spacing, targets are at least 24 px (WCAG
  2.2), and reduced motion is respected everywhere; a recorded manual pass with VoiceOver on
  the game room, the replay and the picker notes what it announces
- [ ] A whole turn is played by keyboard alone on the production build, in Chromium, Firefox
  and WebKit: BG-30's keyboard-only spec, run against the production build and extended to
  the picker and the watch page (UAT-11); a missing path is fixed here
- [ ] A Lighthouse run and the size budget are proposed as a CI job; the workflow change is
  shown in the pull request and applied only with the owner's OK, otherwise both stay local
  commands that the docs describe

**Technical Details:**

**Packages and Paths:**
- `frontend/` (`package.json` for the dev dependency, the budget file and its script, route
  code, fonts, assets), `frontend/e2e/` (the sweep and the keyboard specs), `Makefile`
- `.github/workflows/` only after the owner's OK
- `.knowledge/` (the frontend docs page on budgets and how to run them)

**Frontend Components (if any):**
- Whichever pages miss a budget; the spec lists them after the first measurement.

**Dependencies:**
- Blocks: BG-79, BG-81
- Is Blocked By: BG-72, BG-76
- Related To: BG-17 (the visual and axe set-up), BG-30 (the keyboard spec), BG-75 (the
  server's budgets)

**Testing Requirements:**
- Unit Tests: the budget script on a fixture build output
- Integration Tests: none beyond the unit tests
- E2E Tests: the axe sweep and the keyboard-only turn, in all browsers
- Manual Testing: Lighthouse reports kept in the pull request as a table; the VoiceOver pass

**Related Sections from Blueprint:**
- Non-Functional Requirements > Performance (Lighthouse at least 90, accessibility at least 95
  from M6); Maintainability
- Major Components > Component 10: Frontend SPA (performance and accessibility budgets in M6)
- Success Metrics > Technical Metrics (Frontend)
- PRD: FR-412, FR-407, UAT-11, UAT-26, US-03

**Implementation Notes:**
- Measure first, then optimise (PY601's lesson applies as much here): a budget from a baseline
  is a promise, one from a guess is a wish.
- Lighthouse varies with the machine: run it in the Linux image of the browser suite, where
  the visual baselines are made, so its numbers repeat.
- The React Compiler is on; do not add memoisation unless a profile shows a need (TY731).
- Standards: TY720, TY721, TY723, TY725, TY730, TY731, TY733, TZ201, Y406.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-77/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-77-quality-budgets`
- [ ] Tests written and passing; frontend coverage gates met
- [ ] `make check` passes and `ci-ok` is green
- [ ] The Lighthouse table and the manual pass are recorded in the pull request
- [ ] Documentation updated (the frontend docs page; `make help`)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-78: Docs site on GitHub Pages (ADR-015)**

**Issue Type:** Task

**Summary:** Docs site on GitHub Pages (ADR-015)

**Effort Estimate:** Medium (for reference only)

**Labels:** m6, platform, docs, ci, sphinx

**Parent Epic:** EPIC-06-SHIP (M6 Ship)

**Milestone / Lane:** M6 Ship / Platform lane

**Branch:** `doc/BG-78-docs-site`

**Description:**
Finish the docs site and put it online (FR-505, US-31). The site has been building since M0
from `.knowledge/`; this ticket makes it complete (every chapter the PRD lists, every package in
the API reference), records the stack in ADR-015, and turns on the deployment that `docs.yml`
already has behind a switch. Publishing is the owner's decision, and the ticket says what it
costs.

**Acceptance Criteria:**
- [ ] ADR-015 (the docs stack: Sphinx, MyST, sphinx-autoapi, Furo and Mermaid, with warnings
  as errors, and the knowledge base as the single source) is written and accepted, with the
  alternatives it weighed (MkDocs) and the published site's address when it exists
- [ ] The site has a chapter for each subject of FR-505: the architecture and the ADRs, the
  game domain (the rules), the AI players (including the network, the cube strategy, the
  ratings, the arena, Claude and the MCP server), the frontend (the board, themes, move input,
  the session layer, accessibility and budgets: created here as `.knowledge/04-frontend/` if
  the earlier tickets' pages are still missing), the wire protocol and the REST reference
  (with the Bot API), and operations (running it, every setting, the operator's guide, logs,
  metrics and deployment); each chapter has an index with a description line
- [ ] `docs/conf.py` mirrors every new chapter and the API reference covers every Python
  package (`backgammon_training`, the SDK and the MCP server included); `docs/index.md`'s
  introduction describes the finished project, not its first milestone
- [ ] `make docs` passes with warnings as errors; Mermaid diagrams render; the build's time
  stays within what CI tolerates; the pages that the site mirrors keep the rules of
  `.claude/rules/knowledge-docs.md`
- [ ] External links are checked once with Sphinx's `linkcheck` and the result is recorded; it
  stays out of CI, since external sites flake
- [ ] The owner decides about publishing, and this is recorded in the pull request and in
  ADR-015: GitHub Pages from a private repository needs a paid GitHub plan, and on the Free
  plan the repository must be public. With the owner's OK on one of those, Pages is enabled
  (Settings, then Pages, source GitHub Actions), the repository variable `PAGES_ENABLED` is
  set to `true`, a deployment from `main` succeeds, and the README's docs badge and link
  point to the live address. Without it, the site is not published, the README says how to
  build and read it (`make docs-serve`), and ADR-015 says that this was the decision
- [ ] The docs workflow's change, if any, is limited to what the existing `docs.yml` needs; any
  other change to it is shown in the pull request and needs the owner's OK

**Technical Details:**

**Packages and Paths:**
- `docs/` (`conf.py`, `index.md`), `.knowledge/` (new chapters, their indexes and
  `index.md`), `.github/workflows/docs.yml` (only if needed), `README.md` (the link)
- `.knowledge/artifacts/architecture/` (ADR-015; the planned list in `architecture.md`)

**Dependencies:**
- Blocks: BG-81
- Is Blocked By: BG-72, BG-74
- Related To: BG-62 (the MCP page), BG-80 (the deployment page and the docs host), BG-79
  (the README links the site)

**Testing Requirements:**
- Unit Tests: none
- Integration Tests: `make docs` with warnings as errors; `make validate-context`
- E2E Tests: none
- Manual Testing: read the built site in a browser, search it, follow the links of the README

**Related Sections from Blueprint:**
- Technical Decisions > Decision 15: Documentation Stack
- Major Components > Component 11: Tooling, CI, Containers and Docs
- External Integrations > GitHub platform
- PRD: FR-505, US-31, DEP-05

**Implementation Notes:**
- Owner approval: enabling GitHub Pages, setting a repository variable, and publishing a
  private repository's code or paying for a plan are the owner's decisions (AGENTS.md; the
  M0 notes). Do none of them unasked.
- Edit pages in `.knowledge/`, never in their copies under `docs/knowledge/` (the rules file).
- Standards: Y304, Y310, PY400, PY401, PY402.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-78/`
- [ ] Documentation implemented and reviewed in a pull request from `doc/BG-78-docs-site`
- [ ] `make docs` and `make validate-context` pass; `ci-ok` is green
- [ ] The publishing decision is recorded
- [ ] ADR written and accepted
- [ ] Indexes updated for every new page
- [ ] Meets acceptance criteria

---

- [ ] **BG-79: README hero: a demo video recorded by Playwright, and a strip of the themes**

**Issue Type:** Task

**Summary:** README hero: a demo video recorded by Playwright, and a strip of the themes

**Effort Estimate:** Medium (for reference only)

**Labels:** m6, platform, docs, testing, design

**Parent Epic:** EPIC-06-SHIP (M6 Ship)

**Milestone / Lane:** M6 Ship / Platform lane

**Branch:** `doc/BG-79-readme-hero`

**Description:**
Finish the README (FR-507, US-31). A Playwright spec plays a scripted match in the real app and
records it, so the demo is code that reruns when the product changes; a second spec composes one
image of the same position in all six presets; and the README is rewritten around them: badges,
the hero, a quick start, a feature tour, the architecture diagram, the layout, the choices linked
to their ADRs, the engineering practices and the credits.

**Acceptance Criteria:**
- [ ] A Playwright spec (run on demand through a `make` target, not part of `make e2e` or CI)
  scripts a short demo against the seeded stack: the landing, a match against a TD bot with a
  hit and a double, the commentary tab, a theme change, a watched arena match and a replay
  with its chart; it records video at a fixed size and speed, and runs the same way every time
- [ ] The recording becomes something the README can show inline: a short animated image
  (WebP or GIF, 30 seconds at most), under the size the repository allows, with the full-length
  recording linked from the docs site or a release; the encoder runs inside a container, so no
  global tool is installed on the host
- [ ] A second spec renders the same position in the six presets and composes one image (a
  strip), through the same Linux image as the visual baselines, with a `make` target that
  regenerates both assets
- [ ] The README is rewritten from its M0 skeleton: badges (CI, E2E, docs, licence), the hero,
  the quick start (`make docker-up`, with the commands checked as written), a feature tour with
  the strip, the architecture diagram, the repository layout, the technology choices linked to
  their ADRs, the engineering practices (test-first, property tests, enforced layers, contract
  generation, ADRs), the demo link or the local-only statement from ADR-016, and the credits
  (Tesauro's PubEval and TD-Gammon, the FIBS rating formula, GNU Backgammon's position IDs,
  the match equity table's authors, Janowski's cube model)
- [ ] The status line, the "planned" label on the features and any M0 wording are gone; every
  claim in the README is true of the code, checked by a reader who runs its commands

**Technical Details:**

**Packages and Paths:**
- `frontend/e2e/` (the two specs and their support), `frontend/e2e/Dockerfile` or a separate
  image for the encoder (fixed in the spec), `Makefile` (the target), `compose.e2e.yaml`
- `README.md`, `docs/assets/` (or the folder the spec chooses, the images), `.knowledge/`
  (how the assets are made)

**Dependencies:**
- Blocks: BG-81
- Is Blocked By: BG-72, BG-76, BG-77
- Related To: BG-78 (the docs link), BG-80 (the demo link, or the local-only statement), BG-43
  (the theme set the strip shows)

**Testing Requirements:**
- Unit Tests: none
- Integration Tests: the two specs run to completion in the Linux image and write their files
- E2E Tests: the specs are the tests
- Manual Testing: read the README on GitHub's rendering, on a phone and with images off

**Related Sections from Blueprint:**
- Major Components > Component 11: Tooling, CI, Containers and Docs (README)
- PRD: FR-507, US-31, RISK-10

**Implementation Notes:**
- The pre-commit hook rejects files over 500 KB: keep each committed asset under it. Widening
  the hook changes repository tooling and needs the owner's OK, as does a release that carries
  the full recording.
- If the encoder cannot live inside the shared e2e image without changing it, use a separate
  image: changing what `e2e.yml` builds is a CI change that needs the owner's OK.
- Never show a real API key, a token or a personal path in a recording; the demo uses the
  seeded stack and no Claude.
- Standards: Y304, Y313, Z301, TY740.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-79/`
- [ ] Specs and README reviewed in a pull request from `doc/BG-79-readme-hero`
- [ ] The assets regenerate with the documented command
- [ ] `make check` and `make docs` pass; `ci-ok` is green
- [ ] Documentation updated (how the assets are produced)
- [ ] Meets acceptance criteria

---

- [ ] **BG-80: Deployment: the free-host check, ADR-016 and a deployment if one exists**

**Issue Type:** Task

**Summary:** Deployment: the free-host check, ADR-016 and a deployment if one exists

**Effort Estimate:** Medium (for reference only)

**Labels:** m6, platform, infrastructure, deployment, security

**Parent Epic:** EPIC-06-SHIP (M6 Ship)

**Milestone / Lane:** M6 Ship / Platform lane

**Branch:** `conf/BG-80-deployment`

**Description:**
Decide, with evidence, whether the app goes live (FR-510, PRD OQ-01, Risk 9). The plan allows
a deployment only on a host that is fully free, so the candidates are checked again when this
ticket starts, against a written list of what free must mean, and ADR-016 records the outcome:
a deployment, or the local-only decision with the failing lines. Either outcome closes the
ticket.

**Acceptance Criteria:**
- [ ] A checklist of "fully free" is written first and applied to each candidate on the day:
  no payment card on file; no trial or credit that expires; no paid add-on needed for the app to
  work (a database that is not deleted after a few weeks included); the container runs with a
  WebSocket and a process pool within its CPU and memory limits (BG-75's numbers); the host's
  sleeping and wake-up time are survivable (BG-36, BG-24); the terms allow the use. The
  candidates are Hugging Face Spaces and Render Free, each with Neon's free PostgreSQL, and any
  other that the check finds; the sources and the date are recorded
- [ ] ADR-016 (deployment) is written and accepted with the checklist, each candidate's result
  and the decision
- [ ] If every line holds and the owner approves creating the account or accounts, the app is
  deployed: production settings (`BG_ENV=production`, secure cookies, `BG_ALLOWED_ORIGINS` the
  public origin, `BG_DATABASE_URL` from the host's secret store, metrics off or tokened, the
  arena at a size the host can bear, no Anthropic key unless the owner separately approves
  the spend); the image is built by the host or by a workflow only with the owner's OK; the
  database is migrated by the migration job or a documented command
- [ ] A smoke test against the live URL is recorded: a guest plays a match to its end, the host
  is made to sleep and wake and the match resumes without re-rolling, a bot token issued from
  the operator's command works, and the response headers and cookies are what production
  expects; the URL goes into the README and the docs
- [ ] A security review precedes any public exposure: `SECURITY.md` is current; the rate
  limits, the Origin allowlist and the secure cookie are verified on the live host; logs and
  metrics show no secret (BG-73, BG-74); the guest clean-up and the arena's retention are on
- [ ] A short runbook lists how to deploy, roll back, rotate a secret and what to do when the
  host sleeps or the database is full
- [ ] Otherwise (any line fails, or the owner declines), ADR-016 records the local-only
  decision with the lines that failed, no deployment configuration is added (Z113), PRD OQ-01
  is closed, and the README says that `make docker-up` is the way to run it, with the demo
  video in the hero

**Technical Details:**

**Packages and Paths:**
- `.knowledge/artifacts/architecture/` (ADR-016; the planned list in `architecture.md`), `.knowledge/`
  (the deployment and runbook page), `README.md`
- Only if deploying: the host's configuration files, `Dockerfile` adjustments,
  `.env.example`, `.github/workflows/` (only with the owner's OK)

**Dependencies:**
- Blocks: BG-81
- Is Blocked By: BG-73, BG-74, BG-75
- Related To: BG-78 (the docs host), BG-79 (the demo link), BG-37 (the stack the host
  imitates), BG-52 (the limits that face the public)

**Testing Requirements:**
- Unit Tests: none
- Integration Tests: if deployed, the smoke test above against the live URL
- E2E Tests: if deployed, BG-30's core specs run against the live URL once, from the owner's
  machine
- Manual Testing: the sleep and wake run; the security review

**Related Sections from Blueprint:**
- Technical Decisions > Decision 16: Deployment
- External Integrations > Hosting providers
- Risks and Mitigations > Risk 9
- Non-Functional Requirements > Reliability; Security
- PRD: FR-510, INT-09, US-32, DEP-11, OQ-01, RISK-08

**Implementation Notes:**
- Owner approval: any hosting account, any card, any public exposure of the app, and any
  change to CI to build or push an image. A free service that asks for a card is not free for
  this plan (PRD section 6.2: no paid hosting or paid services).
- A public app without an Anthropic key never shows Claude (US-16), which is the safe
  default; enabling it publicly needs a budget and the owner's explicit OK (BG-65).
- Do not research from memory: free tiers change. Record what each provider's pages said on
  the day, with their addresses.
- Standards: Y100, Z113, Z304.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-80/`
- [ ] Decision and any configuration reviewed in a pull request from `conf/BG-80-deployment`
- [ ] ADR written and accepted
- [ ] If deployed, the smoke test is recorded; if not, the README states the local-only way
- [ ] `make check` and `make docs` pass; `ci-ok` is green
- [ ] Documentation updated (the deployment page; the README)
- [ ] Meets acceptance criteria

---

- [ ] **BG-81: Final end-to-end acceptance**

**Issue Type:** Task

**Summary:** Final end-to-end acceptance

**Effort Estimate:** Medium (for reference only)

**Labels:** m6, platform, testing, e2e, docs

**Parent Epic:** EPIC-06-SHIP (M6 Ship)

**Milestone / Lane:** M6 Ship / Platform lane

**Branch:** `test/BG-81-final-acceptance`

**Description:**
Close the project with evidence. Run every acceptance scenario of the PRD, on a fresh clone,
and record what each one showed: a pass with a link to the test or the run, or what is missing
and why. Fix what is small; record what is not. At the end, the PRD's checklist is ticked
from the record, the documents say the project is done, and a release is ready for the owner to
tag.

**Acceptance Criteria:**
- [ ] On a fresh clone in a clean directory (or a clean container), `make setup check docs
  validate-context` passes (UAT-01), and `make docker-up` starts the stack so that the app
  answers on `http://localhost:3000` and a 5-point match against Random can be played (UAT-04)
- [ ] An acceptance report lists every UAT scenario of the PRD section 10.1 (UAT-01 to UAT-26,
  with the removed ones marked as such) with its status, the evidence (a test, a recorded run
  or a pull request) and the date; each scenario that needs the owner (UAT-22 with Claude Code,
  UAT-25 with a real key) is marked as run, or as waiting on the owner and why; nothing is
  marked passed without evidence
- [ ] The whole browser suite passes in the Linux image (`make e2e-docker`) in all four
  projects, with axe clean; the properties run once at the nightly profile on the owner's
  machine (`HYPOTHESIS_PROFILE=nightly`); the coverage gates, `make check-types` (no contract
  drift) and the three benchmarks (movegen, search, server) are recorded
- [ ] A dependency and secret review is recorded: the Python and npm audits with their
  findings, the repository history searched once for secrets with a tool run without installing
  it globally (a pinned one-off command), and `SECURITY.md` read against the final design
- [ ] The documents match the code: every command in the README and the getting-started chapter
  runs as written; the knowledge base's indexes list every page; the architecture page lists
  ADR-011, ADR-013, ADR-015, ADR-016, ADR-017 and ADR-018 as accepted; `AGENTS.md`'s project
  status and structure are current (the `sdk/` and `backend/training/` folders included)
- [ ] The PRD's acceptance checklist (section 10.2) is ticked from the report, the PRD and the
  blueprint carry their final status, the open questions are closed or carried to a "later"
  list with a reason, and the blueprint's risks note how each ended
- [ ] A changelog entry and release notes are drafted for the first release; tagging and
  publishing it is the owner's step

**Technical Details:**

**Packages and Paths:**
- `.knowledge/artifacts/tickets/BG-81/` (the acceptance report beside the spec and plan),
  `.knowledge/artifacts/requirements/backgammon-platform-prd.md` (section 10.2 and the
  statuses), `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md`
  (status and risks), `AGENTS.md`, `README.md`, a changelog file at the root
- `frontend/e2e/` only for a specification that the report finds missing

**Dependencies:**
- Blocks: completion of EPIC-06-SHIP and of the project
- Is Blocked By: BG-72, BG-73, BG-74, BG-75, BG-76, BG-77, BG-78, BG-79, BG-80
- Related To: every earlier acceptance ticket (BG-30, BG-46, BG-62, BG-72)

**Testing Requirements:**
- Unit Tests: none
- Integration Tests: none
- E2E Tests: the full suite, as above
- Manual Testing: the fresh-clone run, the owner-dependent scenarios and the recorded runs

**Related Sections from Blueprint:**
- Implementation Phases > Phase 7: M6 Ship (done when)
- Success Metrics > Technical Metrics and Business Metrics
- Risks and Mitigations (all)
- PRD: section 10 (UAT-01 to UAT-26 and the acceptance checklist), US-29, US-32, SM-08, SM-09

**Implementation Notes:**
- A scenario that cannot be run (the owner's approval is missing, or the host does not exist)
  is reported as such, never as passed.
- Do not tag, publish or push a release: that is the owner's decision.
- Reuse earlier evidence where it still holds (BG-30, BG-46, BG-62, BG-72) and re-run what
  has changed since.
- **Update of 2026-12-28 (owner's decisions, recorded in the spec).** No Docker: wherever a
  criterion names `make docker-up`, `make e2e-docker` or `make e2e-stack`, the run is the
  native equivalent (`make db-local-up`, `make db-migrate` and the app serving the production
  build; `make e2e-native`; `BG_TEST_DATABASE_URL`), and the substitution is in the report.
  Browsers: Chromium only, since WebKit and Firefox play the game's sounds aloud. ADR-016 is
  accepted as the local-only decision. UAT-22 is the owner's step (IT and Security approval),
  and UAT-25 rests on recorded live runs. Spec, plan, report and release notes:
  `.knowledge/artifacts/tickets/BG-81/`.
- Standards: Y406, Y416, Z301, Z309.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-81/`
- [ ] The report and the document updates reviewed in a pull request from
  `test/BG-81-final-acceptance`
- [ ] `make check`, `make docs` and `make e2e-docker` pass; `ci-ok` is green
- [ ] Owner-dependent scenarios are run or marked as waiting
- [ ] Documentation updated (README, `AGENTS.md`, the PRD checklist, the blueprint's status)
- [ ] Meets acceptance criteria

---

- [ ] **BG-85: Docker-free development: PostgreSQL tests, a development database and the browser stack suite, natively**

**Issue Type:** Task

**Summary:** Docker-free development: PostgreSQL tests, a development database and the browser stack suite, natively

**Effort Estimate:** Medium (for reference only)

**Labels:** m6, platform, conf, testing, e2e, docs

**Parent Epic:** EPIC-06-SHIP (M6 Ship)

**Milestone / Lane:** M6 Ship / Platform lane

**Branch:** `conf/BG-85-docker-free`

**Description:**
The owner said on 2026-12-26: "do everything without docker you don't need it it makes my computer
crash". Three things still assumed Docker: the PostgreSQL tests (testcontainers, skipped without
it), the development database (`make db-up` is Compose) and the browser stack suite
(`make e2e-stack` runs the Compose stack in a Linux image). This ticket makes each of them run
natively, so nobody needs Docker to develop, test or check the project. The Docker paths stay for
anyone who has Docker, and CI keeps using containers: Docker becomes optional everywhere and is
required nowhere.

**Acceptance Criteria:**
- [ ] `BG_TEST_DATABASE_URL`, the URL of an existing PostgreSQL server's maintenance database, makes
  the server's and the MCP server's PostgreSQL tests create their databases on that server and use
  no container; every database it makes is named after the run (`bg_test_<process id>_...`), the
  template and any leftover are dropped when the session ends, and no other database is ever
  touched; unset, nothing changes (a container, or a skip that names the variable as the way to run
  them, and a failure in CI); a URL that cannot be used fails the test, and the URL is never printed
- [ ] `make db-local-up`, `make db-local-down` and `make db-local-url` run a development PostgreSQL
  from the programs on the `PATH` (`initdb`, `pg_ctl`), in a git-ignored folder of the repository,
  on `127.0.0.1` and a port that clashes with none of the project's (not 5432 or 55432), over TCP
  only (no Unix socket, whose path can pass 103 bytes), with trust authentication for the local
  user; `make db-migrate` and `make api` work with the URL it prints; a missing PostgreSQL gets a
  message that says how to install it; it never stops a server other than its own
- [ ] `make e2e-native` runs the whole stack suite with no Docker: it builds the frontend, serves
  it from the app, starts the app in memory or, when `E2E_DATABASE_URL` names a PostgreSQL server,
  on a scratch database that it drops afterwards, with the fake Anthropic API and the operator's
  bridge set up as `compose.e2e.yaml` sets them; it runs Chromium, which Playwright launches
  muted (WebKit, the iPhone profile and Firefox play sound aloud, so they run only on request),
  and the operator's specs when there is a database; every Playwright context starts with the app's
  sound preference off; it stops everything
  it started, even on failure, and its ports clash with nothing
- [ ] The documents put the native path first and describe Docker as optional: the getting-started
  setup and daily-workflow pages, `AGENTS.md` (Environment Setup, Testing, Quick Reference) and the
  operations chapter's running page
- [ ] `make check` passes with `BG_TEST_DATABASE_URL` set, the PostgreSQL tests running and not
  skipped, and without it, where they skip and say how to run them

**Technical Details:**

**Packages and Paths:**
- `backend/server/tests/server_postgres.py` and its tests, `backend/server/scripts/`
  (`scratch_database.py`, `local_postgres.py`), `frontend/scripts/` (`native-stack.ts`,
  `e2e-native.ts`), `Makefile`, `.gitignore`
- `AGENTS.md`, `.knowledge/00-getting-started/`, `.knowledge/05-operations/01-running-it.md`
- Not changed: `.github/`, the Dockerfile and the Compose files

**Dependencies:**
- Blocks: none
- Is Blocked By: BG-35, BG-37, BG-30, BG-72, BG-77
- Related To: BG-81 (the acceptance run can use the native paths), BG-79 (the README, which is
  rewritten there)

**Testing Requirements:**
- Unit Tests: the test server's naming, clean-up and failures; the scratch-database and local-server
  helpers; the stack runner's settings, choice of browsers and process handling
- Integration Tests: a real server started in a temporary folder on a free port
- E2E Tests: `make e2e-native` in memory and on PostgreSQL
- Manual Testing: `make db-local-up`, `make db-migrate`, the API on it, `make db-local-down`

**Implementation Notes:**
- Spec and plan: `.knowledge/artifacts/tickets/BG-85/`. Standards: Y415, Z303, PY102, PY500.
- The browser suite's visual baselines still need the Linux image (`make e2e-docker`): they are
  compared only there, and no native run changes that.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-85/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `conf/BG-85-docker-free`
- [ ] `make check` passes with and without `BG_TEST_DATABASE_URL`; `make docs` passes
- [ ] No linter errors
- [ ] Documentation updated (setup, daily workflow, running it, `AGENTS.md`)
- [ ] Meets acceptance criteria

---

- [ ] **BG-89: Shareable clips of the recorded games**

**Issue Type:** Task

**Summary:** Shareable clips of the recorded games

**Effort Estimate:** Medium (for reference only)

**Labels:** m6, platform, showcase, docs

**Parent Epic:** EPIC-06-SHIP (M6 Ship)

**Milestone / Lane:** M6 Ship / Platform lane

**Branch:** `ft/BG-89-shareable-clips`

**Description:**
The owner wants to share the most striking games, for example on TikTok. The tournament's games
are recorded with every roll, every play and the models' comments (BG-83, BG-86). This ticket
turns a chosen recorded game, or a stretch of one, into a short vertical clip: the board animates
each move, and the model's comment appears as a caption. The owner posts the clips; the tool never
uploads anything. It was recorded on 2026-12-26, at the owner's request.

**Acceptance Criteria:**
- [ ] A `make` target (name fixed in the spec) renders a clip from a record file and a game, and
  optionally a range of moves, natively: frames of the game's own board taken in muted headless
  Chromium, as BG-79's `make readme-assets` does, and composed with Pillow; no Docker
- [ ] The clip is vertical (9:16, 1080 × 1920), at most 60 seconds, legible on a phone: the
  players' names, each roll and play, and the model's comment as a caption on its moves, with a
  title card and an end card that gives the result
- [ ] The output is animated WebP or WebM, made without a new global tool. MP4, which most
  platforms prefer, needs ffmpeg, a global install that is the owner's decision; the docs say how
  to convert once it is installed
- [ ] A short list of candidate games, chosen from the records with a reason for each (for
  example Opus's double hit, its best play, a TD-Gammon win over Opus), and three clips rendered
  from it. Large files stay out of git, with the command that regenerates them
- [ ] Nothing is uploaded or posted

**Technical Details:**

**Packages and Paths:**
- `frontend/scripts/` (the clip runner), a page or spec that replays a record on the board,
  `docs/assets/compose.py` (reused or extended), a converter from an arena record to board
  positions, `Makefile`
- `frontend/README.md` or a docs page (how to make a clip)

**Dependencies:**
- Blocks: none
- Is Blocked By: BG-79, BG-83
- Related To: BG-86 (more recorded games), BG-76 (the hero player)

**Testing Requirements:**
- Unit Tests: the record-to-positions converter; the caption layout
- Integration Tests: one short clip rendered at low resolution in a test
- E2E Tests: none
- Manual Testing: watch the three clips on a phone

**Implementation Notes:**
- Muted Chromium only: WebKit and Firefox play the game's sounds aloud (the owner's rule).
- No personal data in a clip.
- Standards: Y415, Z301, TY740.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-89/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-89-shareable-clips`
- [ ] `make check` passes
- [ ] Documentation updated (how to make a clip)
- [ ] Meets acceptance criteria

---

- [ ] **BG-94: Publish the repository with a cleaned history**

**Issue Type:** Task

**Summary:** Publish the repository with a cleaned history

**Effort Estimate:** Small (for reference only)

**Labels:** m6, platform, showcase, security

**Parent Epic:** EPIC-06-SHIP (M6 Ship)

**Milestone / Lane:** M6 Ship / Platform lane

**Branch:** `conf/BG-94-public-release`

**Description:**
On 2026-12-29 the owner asked to make the repository public, once it was checked to be safe, so
that a post can link to it. The check found no secret and no book content in any pushed commit.
It found two things that cannot stay: agent tooling that came from a private template (the
workflow skills and commands, the coding-standards packs and their tools, the issue and
pull-request templates, and the template's first commits), which the owner does not publish;
and personal email addresses in the commits' metadata. A published repository cannot drop
either from its history, because GitHub keeps every pull request's commits. So the private
repository becomes an archive, and a new public repository takes its name, with a history
rewritten from the archive's `main`.

**Acceptance Criteria:**
- [ ] `main` no longer tracks the template's tooling, which stays on the owner's disk,
  git-ignored; `make validate-context` passes without it and says so
- [ ] The issue and pull-request templates and the knowledge base's folder READMEs are the
  project's own words, and the template's pull-request summary workflow is gone
- [ ] The pages that said the repository is private say it is public
- [ ] The public history keeps every project commit from the workspace's set-up on, never
  contains a template file, and has the GitHub no-reply address as every author's and
  committer's email; its last tree is identical to the archive's `main`
- [ ] gitleaks and a pattern search over every public commit find no secret, and searches find
  no template file, no book content and no personal email address
- [ ] The public repository has Actions switched off, as the archive has, and private
  vulnerability reporting on, as `SECURITY.md` says

**Technical Details:**

**Packages and Paths:**
- `.gitignore`, `Makefile` (`validate-context`, `format-context`), `.github/`, `.claude/rules/`
- `AGENTS.md`, `README.md`, `SECURITY.md`, `CONTRIBUTING.md`, `CHANGELOG.md`
- `.knowledge/README.md` and the READMEs under `.knowledge/artifacts/`, the getting-started
  pages, the deployment page, the architecture overview, and a dated note on ADR-015

**Dependencies:**
- Blocks: none
- Is Blocked By: BG-81
- Related To: BG-78 (the docs site, which a public repository could host for free), BG-90 (the
  books, which stay local)

**Testing Requirements:**
- Unit Tests: none; no code changes
- Integration Tests: `make check` and `make docs` in a fresh checkout of the branch, where the
  tooling is absent
- E2E Tests: none
- Manual Testing: a fresh clone of the public repository, searched as above, its last tree
  compared with the archive's

**Implementation Notes:**
- The history is rewritten in a scratch clone with git-filter-repo, run with `uvx` and never a
  project dependency; the archive is never force-pushed.
- The local clone's `origin` points to the archive, so its old branches can never reach the
  public repository.

**Definition of Done:**
- [ ] Spec and plan written in `.knowledge/artifacts/tickets/BG-94/`
- [ ] `make check` passes in a fresh checkout of `conf/BG-94-public-release`
- [ ] The public repository is live, and the checks above pass on a fresh clone of it
- [ ] Meets acceptance criteria

---
