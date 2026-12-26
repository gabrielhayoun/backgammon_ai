# Spec: M5 end-to-end tests and acceptance runs

**File:** `.knowledge/artifacts/tickets/BG-72/spec.md`
**Task ID:** BG-72
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `test/BG-72-m5-acceptance-e2e`, uncommitted; run natively in
Chromium, WebKit and the iPhone 13 profile; Q004, Q006, Q008 and Q009 are deviations from the ticket's
text, and Q005 is worth the owner's confirmation)

---

## Overview

- **Summary.** Prove M5's journeys in real browsers, with Claude as a fake Anthropic endpoint so that
  nothing costs money, and gather the evidence that closes the milestone:
  - a guest picks the Heuristic bot and plays a match of one point to its end;
  - the picker shows the ladder in its order; a bot that becomes unavailable is refused, and a retry works;
  - Claude is in the picker, its comments are in the Commentary panel, each call left a usage row;
  - the operator's kill switch and a spent budget hide Claude, and the running match goes on with the
    heuristic bot, with the notice shown;
  - the arena is watched from a second browser, whose commands are refused;
  - the leaderboard shows each bot's rating and its points per game against PubEval with the interval;
  - a finished match's replay shows the chart and the commentary;
  - UAT-24: a token issued with the command line plays the bot's first move and is refused after `revoke`;
  - axe on the picker, the arena pages, the leaderboard and the replay with its chart.
- **Problem.** M5's screens (BG-68 to BG-71) and guards (BG-65, BG-67) are proved by unit and component
  tests only; no run of the real server through a real browser shows the milestone's "done when".
- **Goals.** Every acceptance criterion has a spec that runs in the stack suite; the fake is a real
  Anthropic-shaped endpoint behind the SDK's own base-URL variable, so no production code path knows it;
  no real key is ever used; the specs work for any dice.

## Success Criteria

- **S001-HEURISTIC**: a guest picks the Heuristic bot in the picker, plays three turns with its replies,
  resigns, and the match is over, replayable and in the history (`heuristic-match.spec.ts`).
- **S002-LADDER**: the catalogue's rungs run 1 to n in the server's order, the picker lists the ladder
  (Random, Heuristic, PubEval, Heuristic 1-ply, TD 0-ply, TD 1-ply, TD 2-ply) in that order, each rated bot
  with its rating as text (`bot-picker.spec.ts`).
- **S003-REFUSAL**: with a bot chosen in a picker that was opened before the operator turned it off,
  Start is refused in words, the list updates without the bot, and a retry with another bot starts a match
  (`operator/claude-guards.spec.ts`).
- **S004-CLAUDE**: with a key and a budget, Claude's three bots are in the picker after the ladder; a
  match opens on the Commentary tab and shows Claude's comments; the usage of its model is in
  `backgammon-bots llm status` (`claude.spec.ts`).
- **S005-KILL-SWITCH**: after `backgammon-bots llm off`, Claude leaves a fresh picker within five
  seconds and the running match goes on with the heuristic bot, with the notice shown in the connection's
  area and in the panel (`operator/claude-guards.spec.ts`).
- **S006-BUDGET**: after a call that spends the day's budget, the same follows, with the budget's notice.
- **S007-ARENA-WATCHER**: a second browser watches a live exhibition and sees its moves; it has no
  action bar; a `roll`, a `submit_play` and an `offer_resign` sent by hand over its socket are each refused
  with `FORBIDDEN`; a guest's own match cannot be opened as a watcher (`arena.spec.ts`, existing for the
  last).
- **S008-LEADERBOARD**: each bot's rating, its points per game against PubEval and the 95% interval are
  on the page as the catalogue (the committed ratings report) says them (`leaderboard.spec.ts`).
- **S009-REPLAY**: a finished Claude match's replay shows the win-probability chart, the marks on the
  events that have commentary and the comments in step with the scrubber (`claude.spec.ts`).
- **S010-UAT-24**: a bot registered and issued a token with `backgammon-bots` reads `GET /bot/me`, starts
  a match, plays its first move over the Bot API, and after `revoke` every request answers 401 (and the
  SDK's example bot, in the native run, plays a match, then is refused) (`operator/bot-token.spec.ts`).
- **S011-AXE**: axe finds nothing on the picker, the arena pages, the leaderboard and the replay with its
  chart (the existing and the new specs).
- **S012-STACK**: `compose.e2e.yaml` has the fake endpoint, the operator's bridge and the arena's short
  pace; the stack's specs run in the four profiles and the operator project follows them.

## Requirements Analysis

**Functional Requirements**

- **F001-FAKE-ENDPOINT** (`frontend/e2e/fake-anthropic/server.ts`): a Node server with no dependency that
  answers `POST /v1/messages` with a Messages API message whose text is `{"play_id": 0, "comment": "Fake
  Claude plays <play>, as scripted."}`, where `<play>` is the first play the request lists (always legal);
  a small fixed usage (420 input, 60 output, 860 cache-read tokens); `POST /control {"output_tokens": N}`
  makes the next reply report `N` output tokens, once; `GET /calls`, `GET /health`.
- **F002-OPERATOR-BRIDGE** (`backend/server/scripts/e2e_operator.py`): an HTTP server that runs the
  operator's `backgammon-bots` for `POST /run {"args": [...]}` and answers its status and output; only
  the commands `create`, `issue`, `revoke`, `list` and `llm`.
- **F003-SUPPORT** (`frontend/e2e/support/`): `operator.ts` (`operator`, `operatorSucceeds`, `llmStatus`,
  `fakeAnthropic`, the skip gate), `bots.ts` (the catalogue, waiting for a bot to be listed or not, starting
  a match against a bot by name), `watch-socket.ts` (commands sent by hand over a watcher's socket).
- **F004-SPECS**: the specs of S001 to S011.
- **F005-CONFIG**: `playwright.stack.config.ts` gains the `operator` project.
- **F006-COMPOSE**: `compose.e2e.yaml` gains `fake-anthropic` and `operator`, the app's Claude settings
  and the arena's settings, and the runner's variables.
- **F007-DOCS**: this spec and plan; the daily-workflow page; `frontend/README.md`; the feature tour of
  `README.md`.

**Non-Functional Requirements**

- **N001-NO-FAKE-IN-PRODUCTION**: no server, SDK-adapter or frontend code names the fake: the only link is
  the Anthropic SDK's own `ANTHROPIC_BASE_URL`, set on the app by `compose.e2e.yaml`.
- **N002-NO-REAL-KEY**: the key is a dummy literal; nothing reads a `.env`, and the stack pins every Claude
  variable so that none of this machine's environment reaches it.
- **N003-ANY-DICE**: no spec assumes a roll. A spec that waits for what a bot says about a play plays on
  until it is said (a roll that allows no move gives no decision).
- **N004-NO-DOCKER-HERE**: the compose changes are text, not run (Q009).
- **N005-NO-PACKAGE**: no dependency is added.

**Edge Cases**

- **E001-SWITCH-DELAY**: the server reads the kill switch within five seconds, so each spec waits for the
  catalogue to say what the operator did before it goes on (`untilListed`).
- **E002-NO-DECISION**: a bot whose roll allows no move is asked for nothing, so it says nothing: the
  specs of the notices play turns until the notice shows, at most six.
- **E003-SPENT-BUDGET-STAYS**: a spent budget stays spent until the next UTC day, so the budget spec is the
  last of the stack run and the stack's database is empty at each start.
- **E004-SKIP**: a run against a stack without the fake and the bridge (`make docker-up`) skips the specs
  that need them, with the reason.

**Out of Scope**

- The `e2e.yml` run and any change under `.github/`; Docker runs of the stack (the owner's request); the
  owner's manual runs (below); a seeded-dice setting (Q002); Claude in the arena through the fake.

## Technical Approach

- **A fake behind the SDK's own door.** The Anthropic SDK reads `ANTHROPIC_BASE_URL` when no base URL is
  given, and `anthropic_client` gives none: pointing the variable at the fake changes nothing in the code.
  The server's key variable is a dummy, so the catalogue offers Claude as it does with a real key.
- **The operator's real command.** The specs call `backgammon-bots` itself through the bridge, so the kill
  switch, the status, `issue` and `revoke` are the commands the operator runs, on the stack's database.
- **One serial project for the global guards.** See Q004.

### Related ADRs

ADR-003 (the server decides), ADR-010 (guests, no accounts), ADR-014 (the LLM agents), ADR-017 (the arena).

### Code Quality Considerations (Coding Standards IDs)

- **TY740** (query by role and name), **Z302** (tests share nothing; the operator project is the one
  exception and is serial), **Z300**, **Z303** (a fake endpoint rather than a mock), **TY405** (the bridge's
  and the control's answers are checked before they are read), **PY400**, **PY118** for the bridge.

## Detailed Component Design

- **C001-FAKE** `frontend/e2e/fake-anthropic/server.ts` (F001).
- **C002-BRIDGE** `backend/server/scripts/e2e_operator.py` (F002); `run_operator_command` is its one
  function and the only place a process starts.
- **C003-SUPPORT** `frontend/e2e/support/{operator,bots,watch-socket}.ts` (F003).
- **C004-SPECS** `frontend/e2e/stack/{heuristic-match,claude,leaderboard}.spec.ts`,
  `operator/{claude-guards,bot-token}.spec.ts`, and additions to `bot-picker`, `arena`, `replay` and
  `commentary` specs.
- **C005-STACK** `compose.e2e.yaml`, `frontend/playwright.stack.config.ts`.

## Testing Strategy

- **E001**: the specs above, in Chromium, WebKit and the iPhone 13 profile, natively through a runner
  that starts the API on PostgreSQL, Vite, the fake and the bridge; then the operator project alone on a
  fresh database.
- **U001**: `make check` runs the bridge's lint, `mypy --strict` and import by pytest's doctest collection
  (it has no side effect on import); the frontend's lint, format and `tsc` cover the specs and the fake.
- **Flakiness**: each new spec ran three times in each of the three profiles, four workers at once.

## Risk Assessment

- **R001-LOAD**: a loaded machine (several workers, a shared host) makes a bot's analysis or a landing
  page's animation late: seen once at seven workers in three profiles at a time, and gone at four.
  CI runs four workers.
- **R002-COMPOSE-UNTESTED**: the compose changes were not run (Docker off). The risk is in the wiring
  (a service sharing the app's network namespace, the read-only bind mount, the healthchecks); the owner
  runs `make e2e-stack` when Docker is back.
- **R003-PATH-FILTER**: `e2e.yml` starts on changes under `backend/server/src/`, not `backend/server/scripts/`
  (Q012).

## Open Questions

Every question is decided for this ticket.

### Q001-NODE-FAKE
**Decision:** the fake is a TypeScript file run by Node 24 (`node e2e/fake-anthropic/server.ts`, type
stripping, no package), in `frontend/e2e/fake-anthropic/`, started as a service from the runner's image.
**Rationale:** the spec says "a small service"; `frontend/e2e/` is typed, linted and shipped in the runner's
image already, and `engines.node` is 24.

### Q002-NO-SEEDED-DICE
**Question:** the ticket says "seeded dice". **Decision:** none. **Rationale:** no spec assumes a roll (they
play what the page offers), and a seed would be a server setting that production must refuse; the cost is
not worth the determinism. **Impact:** a spec that waits for a bot's line plays on until it comes (E002).

### Q003-MATCH-TO-ITS-END
**Decision:** a match of one point is "played to its end" with three real turns and the bot's replies, then
a resignation of a single game, which the Heuristic bot accepts, so that the match is over. **Rationale:**
a whole game is some sixty turns on each side; BG-30 chose the same (the whole match is a manual run).

### Q004-OPERATOR-PROJECT
**Decision:** the specs that change what every guest sees (`operator/`) are one Chromium project,
`operator`, that `dependencies` makes start after the four profiles. They do not run in Firefox, WebKit or
the phone profile: they test the server, not the engines. **Rationale:** the kill switch and the budget are
global; with them in the profiles, a spec playing Claude in another profile would see Claude vanish. A
deviation from "specs on Chromium, Firefox, WebKit and mobile" for these.

### Q005-OPERATOR-BRIDGE
**Question:** how do the specs run `backgammon-bots` when the runner has no Python? **Decision:** a
small HTTP bridge in the app's image, started by `compose.e2e.yaml`, on the app's own network with no port
published, that runs only `backgammon-bots` and only five commands. **Alternatives:** mounting the Docker
socket (never), a Python runtime in the runner's image (a second environment to keep in step), phasing the
commands in the Makefile (the guards must switch in the middle of a spec). **Impact:** a test-only HTTP
route that runs operator commands exists in the stack; the server still has none (BG-49, BG-65).
**Worth the owner's confirmation.**

### Q006-BUDGET-IN-ONE-RUN
**Question:** the ticket says "a tiny budget in a second run". **Decision:** one run: the budget is 2
dollars, and the fake can report millions of output tokens for one reply, which the server prices at
Haiku's rate and records, so one call spends the day. **Rationale:** a second run needs the app recreated
with another variable (Makefile and CI changes); the guard under test is the same code. The budget spec is
the last of the stack run (E003).

### Q007-SKIP-WITHOUT-THE-FAKE
**Decision:** the specs that need the fake and the bridge call `test.skip` when `E2E_OPERATOR_URL` or
`E2E_FAKE_ANTHROPIC_URL` is unset. **Rationale:** `make docker-up` and any other stack have no fake; a skip
with its reason is better than a failure there, and `compose.e2e.yaml` sets both.

### Q008-UAT-24-IN-THE-RUNNER
**Decision:** the stack spec speaks the Bot API with plain requests (`/me`, start a match, wait for the
decision, roll, play, refused with 401 after `revoke`); the SDK's example bot plays too when the run
sets `E2E_SDK_BOT` (the native runs; the app's image has no SDK, and the runner has no Python). **Impact:**
in the compose stack the SDK's example bot is not run; its native run is recorded in the plan.

### Q009-NO-DOCKER-NO-FIREFOX
**Decision:** the compose changes are text. Firefox is installed (build 1572) but does not start on this
machine (`Could not find profile folder`, even with a hand-made profile), so the new specs ran in Chromium,
WebKit and the iPhone 13 profile only. **Impact:** the four-profile run is the owner's, with Docker.

### Q010-LADDER-BY-RUNG
**Decision:** the ladder's order is its rung order (1 to n), checked by id; the ratings are not a strict
order of the rungs (PubEval rates below Heuristic and sits above it), so the spec asserts only that Random
is below Heuristic and Heuristic below the TD network. **Rationale:** the ladder is the design (BG-63).

### Q011-PINNED-ENVIRONMENT
**Decision:** the stack gives the app literal values for the key, the kill switch, the budget, the arena's
pace and size, and `ANTHROPIC_BASE_URL`, rather than `${VAR:-}` interpolations. **Rationale:** a key in
this machine's environment or `.env` must never reach the stack.

### Q012-NO-WORKFLOW-CHANGE
**Decision:** `.github/` is untouched. `e2e.yml` runs `make e2e-stack-run`, which runs the whole config,
so the new specs run in CI. **Impact:** its path filter does not list `backend/server/scripts/`, so a change
to the bridge alone does not start it; the owner may add the folder when he next edits the workflow.

### Q013-COMMENTARY-SPEC-FLAKE
**Decision:** BG-69's `commentary.spec.ts` waited for one more line after one more turn; a turn in which
the bot cannot move says nothing, so it failed once in a run. It now plays up to four turns.
**Rationale:** E002; a flaky spec is a failure.

## Waiting for the owner (not possible here)

- the `e2e.yml` run, and the four-profile run against `compose.e2e.yaml` with Docker (Firefox included);
- one real Claude game with the owner's key and its usage read against the Anthropic Console, if the owner
  approves the spend;
- a live arena match watched for a few minutes on a phone-sized window;
- BG-62's Claude Code run (UAT-22), pending IT and Security approval.
