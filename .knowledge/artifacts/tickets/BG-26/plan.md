# Implementation Plan: Frontend app shell, WsClient and GameSession

**File:** `.knowledge/artifacts/tickets/BG-26/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-26/spec.md`
**Task ID:** BG-26
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `ft/BG-26-frontend-session-layer` for the
owner's review

---

## Progress Summary

**Status:** Every P### step and K### checkpoint is done; the commit points wait for the
review, and will be squashed into a single BG-26 commit
**Last Updated:** 2026-12-24
**Completed Steps:** 22 / 22

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-26-frontend-session-layer`, created from `main` at `9dfbe0f` ("feat(server):
  merge the WebSocket match channel (BG-24) (#44)").
- `npm ci --prefix frontend` and `uv sync` (for `make check`, `make api` and the contract
  tools).
- New npm packages come from the public registry, released at least 14 days before
  2026-12-24 (spec Q001).
- BG-32 (`backend/ai/`, `backend/server/main.py`) and BG-35
  (`backend/server/infrastructure/`) run in parallel: this ticket stays in `frontend/`,
  and its edits to shared files are one-line or additive (spec D006, R007).
- Experiments run in the session's scratchpad, never in the repository.

**Open questions (from spec Q###)**
- All decided in the spec. Q001 (MSW 2 rather than 3), Q002 (the play page at `/`, the
  preview kept beside the form), Q004 (the guest on first use), Q005 (an API client
  bound to the page's origin; `definedQueryOptions`), Q013 (the temporary play list) and
  Q015 (two terminals, `BG_DEV_API_URL`) deserve the owner's confirmation.

**Risks (from spec R###)**
- **R001-STALE-FLAGS-AFTER-RACES**: the resync flag's clearing rules (P013).
- **R002-RECONNECT-LOOPS**: the attempt count resets only after a valid frame (P011).
- **R003-ORIGIN-REFUSAL-LOOKS-LIKE-A-DROP**: documented (P020).
- **R004-IN-MEMORY-SERVER**: the refusal texts and the way back (P017, P018).
- **R005-QUERY-TYPES-AND-DEPRECATIONS**: `definedQueryOptions`, `queryClient.query`
  (P015).
- **R006-DEV-PROXY-ADDRESS**: checked in the manual run (P022).
- **R007-PARALLEL-SHARED-FILES**: the placements listed in P019 and P020.
- **R008-MSW-MAJOR**: recorded (Q001).

## 1. Implementation Strategy

- **From the leaves up, test first (Y415).** The packages; the pure pieces of
  `src/shared`; `WsClient` over a fake socket and a manual scheduler; `GameSession` and
  its registry over a real `WsClient`; the REST helpers against MSW; the two features;
  the app shell and the entry; the dev proxy; the documents; the full validation and the
  manual run in a browser.
- **Constraints.** ADR-003 (no rules in TypeScript), ADR-005 (the protocol), ADR-006
  (generated client, validation at the boundary), ADR-007 (the board), ADR-008 (theme
  tokens), ADR-002 and `.claude/rules/frontend.md` (layers, classes for services,
  no default exports).
- **No commits.** Everything stays uncommitted on `ft/BG-26-frontend-session-layer` for
  the owner's review; the commit points below are squashed into a single BG-26 commit
  after review.

## 1b. Related Documentation (Optional)

- Spec: `.knowledge/artifacts/tickets/BG-26/spec.md`
- Ticket: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-02-PLAYABLE-SLICE.md`
  (BG-26; BG-27 to BG-30 for what follows)
- ADRs: `ADR-003-legal-move-graph.md`, `ADR-005-real-time-protocol.md`,
  `ADR-006-contract-codegen.md`, `ADR-007-svg-board-html-overlay.md`,
  `ADR-008-theme-system.md`
- The protocol chapter: `.knowledge/02-protocol/` (handshake and reconnect, message
  reference, REST API); BG-23, BG-24 and BG-25 specs
- Similar code: `frontend/src/shared/api/wire.ts` (parse results),
  `frontend/src/shared/theme/` (context, provider and hook in three files),
  `frontend/src/test/match-media.ts` (a platform shim), `frontend/src/test/json.ts`
  (changing fixtures in tests)

## 2. Requirements Traceability

- **F001-COMPOSITION-ROOT**, **F002-ROUTES**, **F003-PROVIDERS**: P018
- **F004-PLAY-PAGE**: P016
- **F005-GUEST-ON-FIRST-USE**, **F006-API-CLIENT**: P015
- **F007-API-ERRORS**: P008, P015
- **F008-PROTOCOL-VERSION**: P004
- **F009-DOMAIN-TYPES**, **F010-FRAME-PARSING**: P007
- **F011-WSCLIENT-CONNECTION**, **F014-WSCLIENT-EVENTS**: P010
- **F012-WSCLIENT-RECONNECT**: P005, P011
- **F013-WSCLIENT-COMMANDS**: P004 (ids), P012
- **F015** to **F017** (the session): P013; **F018-ERROR-MESSAGES**: P008, P013
- **F019-SESSION-REGISTRY**: P014
- **F020-GAME-ROOM**, **F021-TEMPORARY-PLAY-LIST**: P017
- **F022-DEV-PROXY**: P019; **F023-DOCS**: P020
- **N001** to **N009**: every step (types, layers, tests); P021 (coverage, build, audit)
- **E001** to **E019**: the U- and I-tests named in each step
- **Deferred** (spec Out of Scope): the move input and the room's final parts (BG-27),
  animation and sound (BG-28), Docker (BG-29), end-to-end specs (BG-30)

## 2b. Testing Strategy (High-Level)

- Every step starts with failing tests (Y415): pure functions with tables and properties;
  `WsClient` and `GameSession` with the fake socket and the manual scheduler, never real
  timers (N005); REST with MSW; components with Testing Library, by role and name, with
  real providers and stores (TY740, TY741).
- Checkpoints: K001 after the pure pieces, K002 after the session layer, K003 after the
  app, K004 at the end (full validation, e2e, manual run).

## 3. Implementation Steps (P###)

### Work Package: Set-up

- [x] **P001-BRANCH-AND-INSTALL**: create the branch and install
  - **Purpose**: a clean branch from `main` with every tool installed
  - **What to do**: `git switch -c ft/BG-26-frontend-session-layer`;
    `git log --oneline -2`; `npm ci --prefix frontend`; `uv sync`
  - **Implements**: D006
  - **Files affected**: none
  - **Code quality**: n/a
  - **Dependencies**: none
  - **Validation**: the top commit is `9dfbe0f`; both installs succeed

- [x] **P002-SPEC-AND-PLAN**: write the spec and this plan
  - **Purpose**: decide every open point before the code (Q001 to Q018)
  - **What to do**: read the ticket, the ADRs, the rules and standards, the protocol
    chapter and the BG-23 to BG-25 specs; spike in the scratchpad (package ages, MSW and
    relative URLs in jsdom, router parameters and errors, Query option types, the typed
    emitter) and probe the real server's frame order; write both documents
  - **Implements**: S001 to S007 (planning)
  - **Files affected**:
    - **W001**: `.knowledge/artifacts/tickets/BG-26/spec.md` (create)
    - **W002**: `.knowledge/artifacts/tickets/BG-26/plan.md` (create)
  - **Code quality**: n/a
  - **Dependencies**: P001
  - **Validation**: every Q### decided; every F### traced to a step

- [x] **P003-PACKAGES**: the router, Zustand and MSW
  - **Purpose**: the three packages, pinned and old enough
  - **What to do**: `npm install --prefix frontend --save-exact --min-release-age=14
    @tanstack/react-router zustand`; `npm install --prefix frontend --save-exact
    --save-dev --min-release-age=14 msw@2`; check every added package's release date;
    `npm audit`
  - **Implements**: D005, N006
  - **Files affected**:
    - **W003**: `frontend/package.json` (modify)
    - **W004**: `frontend/package-lock.json` (modify)
  - **Code quality**:
    - **Follows**: the 14-day rule; exact pins
    - **Avoids**: Z113 (no other package; no UUID package)
  - **Dependencies**: P002
  - **Validation**: the lockfile diff adds only these packages and their dependencies;
    `npm audit` finds nothing

### Work Package: Shared pieces

- [x] **P004-PROTOCOL-VERSION-AND-COMMAND-IDS**: `PROTOCOL_VERSION`, UUIDv7
  - **Purpose**: the version the client speaks and the ids of its commands
  - **What to do**: write U001 and U002 (with fast-check); see them fail; write
    `protocol-version.ts` and `command-id.ts`
  - **Interface/contract notes**: A014; `PROTOCOL_VERSION = 1`
  - **Implements**: F008, F013 (ids), C001, C007
  - **Files affected**:
    - **W005**: `frontend/src/shared/api/protocol-version.ts` (+ test) (create)
    - **W006**: `frontend/src/shared/ws/command-id.ts` (+ test) (create)
  - **Code quality**:
    - **Follows**: TY107, TY101, TY605
    - **Avoids**: TZ103
  - **Dependencies**: P003
  - **Validation**: U001, U002; `npm --prefix frontend run test -- src/shared`

- [x] **P005-RECONNECT-POLICY**: backoff and close codes
  - **Purpose**: the two pure decisions behind reconnecting
  - **What to do**: write U003 and U004; see them fail; write `backoff.ts` and
    `close-codes.ts`
  - **Interface/contract notes**: A015, A016, M011
  - **Implements**: F012, C008
  - **Files affected**:
    - **W007**: `frontend/src/shared/ws/backoff.ts` (+ test) (create)
    - **W008**: `frontend/src/shared/ws/close-codes.ts` (+ test) (create)
  - **Code quality**:
    - **Follows**: TY106, TY302, TY400, TY605
    - **Avoids**: TY109 (no enums)
  - **Dependencies**: P003
  - **Validation**: U003, U004

- [x] **P006-EMITTER-SOCKET-SCHEDULER**: the transport's seams
  - **Purpose**: typed events, the socket factory and the scheduler that tests replace
  - **What to do**: write U005 and U006; see them fail; write `typed-emitter.ts`,
    `socket.ts` and `scheduler.ts`
  - **Interface/contract notes**: A017 to A019, C010
  - **Implements**: F011, F014, C009, C010
  - **Files affected**:
    - **W009**: `frontend/src/shared/ws/typed-emitter.ts` (+ test) (create)
    - **W010**: `frontend/src/shared/ws/socket.ts` (+ test) (create)
    - **W011**: `frontend/src/shared/ws/scheduler.ts` (+ test) (create)
  - **Code quality**:
    - **Follows**: Y103, TY502, TY503
    - **Avoids**: TZ303
  - **Dependencies**: P003
  - **Validation**: U005, U006

- [x] **P007-MATCH-MODEL**: domain types, mappers, frames, commands, notation
  - **Purpose**: the only way wire data becomes domain data (S003)
  - **What to do**: write U007 and U008 on the golden fixtures; see them fail; write
    `match-types.ts`, `match-mapping.ts`, `server-frame.ts`, `client-messages.ts`,
    `notation.ts` and the barrel
  - **Interface/contract notes**: A009 to A013, L001, M001 to M010, M015, M017
  - **Implements**: F009, F010, C006, V001
  - **Files affected**:
    - **W012**: `frontend/src/shared/match/` (`match-types.ts`, `match-mapping.ts`,
      `server-frame.ts`, `client-messages.ts`, `notation.ts`, `index.ts`, tests)
      (create)
  - **Code quality**:
    - **Follows**: TY106, TY107, TY300, TY400, TY403, TY405
    - **Avoids**: TZ100, TZ103, Z200
  - **Dependencies**: P004
  - **Validation**: U007, U008

- [x] **P008-ERRORS**: user-facing sentences and REST failures
  - **Purpose**: one sentence per error code; one error type for REST
  - **What to do**: write U017; see it fail; write `error-messages.ts` and `api-error.ts`
  - **Interface/contract notes**: A003, A004
  - **Implements**: F007, F018, C004
  - **Files affected**:
    - **W013**: `frontend/src/shared/api/error-messages.ts` (+ test) (create)
    - **W014**: `frontend/src/shared/api/api-error.ts` (+ test) (create)
  - **Code quality**:
    - **Follows**: TY400, TY401, TY402, TY405
    - **Avoids**: TZ103
  - **Dependencies**: P007
  - **Validation**: U017; K001

### Work Package: WsClient

- [x] **P009-TEST-FAKES**: the fake socket, the manual scheduler, frame builders
  - **Purpose**: the network edge and the clock under the tests' control (N005)
  - **What to do**: write `src/test/fake-socket.ts`, `manual-scheduler.ts` and
    `protocol-frames.ts` (fixtures parsed with the generated schemas, then changed)
  - **Implements**: T001 to T003
  - **Files affected**:
    - **W015**: `frontend/src/test/fake-socket.ts`, `manual-scheduler.ts`,
      `protocol-frames.ts` (create)
  - **Code quality**:
    - **Follows**: TY601, TY604
    - **Avoids**: Z303
  - **Dependencies**: P006, P007
  - **Validation**: exercised by P010 to P014

- [x] **P010-WSCLIENT-CONNECTION**: connect, hello, frames, events, abort
  - **Purpose**: one connection, its status and its frames
  - **What to do**: write U009 and U012; see them fail; write `ws-client.ts` (L002's
    connection part)
  - **Interface/contract notes**: A020, A022, A023, M012 to M014
  - **Implements**: F011, F014, C011, E006, E018
  - **Files affected**:
    - **W016**: `frontend/src/shared/ws/ws-client.ts` (+ test), `index.ts` (create)
  - **Code quality**:
    - **Follows**: Y103, Y221, TY502, TY503, TY712
    - **Avoids**: TZ300, TZ303
  - **Dependencies**: P009
  - **Validation**: U009, U012

- [x] **P011-WSCLIENT-RECONNECT**: the close policy at work
  - **Purpose**: retries, renewal and stops (S002)
  - **What to do**: write U010; see it fail; add the close handling to `ws-client.ts`
  - **Interface/contract notes**: L002 (close), Q007
  - **Implements**: F012, E001, E007, E008
  - **Files affected**: W016 (modify)
  - **Code quality**:
    - **Follows**: Y225, TY500, TY502
    - **Avoids**: TZ300
  - **Dependencies**: P010
  - **Validation**: U010

- [x] **P012-WSCLIENT-COMMANDS**: ids, answers, resends
  - **Purpose**: idempotent commands across reconnects (S002)
  - **What to do**: write U011; see it fail; add `send` and the pending commands
  - **Interface/contract notes**: A021, M017, Q009
  - **Implements**: F013, E002 to E005
  - **Files affected**: W016 (modify)
  - **Code quality**:
    - **Follows**: Y222, TY106, TY500
    - **Avoids**: TZ300, TZ304
  - **Dependencies**: P011
  - **Validation**: U011

### Work Package: GameSession

- [x] **P013-GAME-SESSION**: ordering, decisions, actions, notices
  - **Purpose**: the match state behind a vanilla store (S004, S005)
  - **What to do**: write U013 to U015 over a real `WsClient` and the fake socket; see
    them fail; write `game-session.ts`
  - **Interface/contract notes**: A024 to A027, L003 to L005, M016
  - **Implements**: F015 to F018, C012, E003, E009 to E013
  - **Files affected**:
    - **W017**: `frontend/src/shared/game-session/game-session.ts` (+ test) (create)
  - **Code quality**:
    - **Follows**: Y102, Y221, TY300, TY712
    - **Avoids**: TZ303, TZ415, Z303
  - **Dependencies**: P012, P008
  - **Validation**: U013 to U015

- [x] **P014-REGISTRY-HOOKS-AND-SCRIPTED-MATCH**: one session per match, React adapters
  - **Purpose**: the sessions' lifetime and their hooks; a whole scripted match
  - **What to do**: write U016 and I002; see them fail; write `game-sessions.ts`,
    `use-game-session.ts` and the barrel
  - **Interface/contract notes**: A028, C014
  - **Implements**: F019, S002, S004, S005
  - **Files affected**:
    - **W018**: `frontend/src/shared/game-session/game-sessions.ts`,
      `use-game-session.ts`, `index.ts` (+ tests) (create)
  - **Code quality**:
    - **Follows**: TY704, TY714
    - **Avoids**: TZ412, TZ421
  - **Dependencies**: P013
  - **Validation**: U016, I002; K002

### Work Package: REST

- [x] **P015-API-CLIENT-AND-GUEST-SESSION**: the client, the guest, start and load
  - **Purpose**: REST through the generated client, with the guest on first use (F005)
  - **What to do**: write U018 and I001 against MSW (with `src/test/mock-api.ts`); see
    them fail; write `api-client.ts`, the API client context, provider and hook,
    `query-options.ts` and `guest-session.ts`; export from the barrel
  - **Interface/contract notes**: A001, A002, A005 to A008, Q004, Q005
  - **Implements**: F005, F006, F007, C002, C003, C005, E017
  - **Files affected**:
    - **W019**: `frontend/src/shared/api/api-client.ts`, `api-client-context.ts`,
      `ApiClientProvider.tsx`, `use-api-client.ts`, `query-options.ts`,
      `guest-session.ts` (+ tests), `index.ts` (create, modify)
    - **W020**: `frontend/src/test/mock-api.ts` (create)
  - **Code quality**:
    - **Follows**: TY405, TY500, TY711
    - **Avoids**: TZ103, TZ414, TZ415
  - **Dependencies**: P008
  - **Validation**: U018, I001

### Work Package: Features

- [x] **P016-PLAY-FEATURE**: the play page
  - **Purpose**: start a match against Random or in hot-seat (F004)
  - **What to do**: write U019 and I003 (with `src/test/render-app.tsx`); see them fail;
    write `new-game.ts`, `use-start-match.ts`, `NewGameForm.tsx`, `OpeningPreview.tsx`,
    `PlayPage.tsx` and `index.ts`
  - **Interface/contract notes**: C015, M018
  - **Implements**: F004, E019
  - **Files affected**:
    - **W021**: `frontend/src/features/play/` (create)
    - **W022**: `frontend/src/test/render-app.tsx` (create)
  - **Code quality**:
    - **Follows**: TY700, TY706, TY710, TY711, TY720, TY722, TY740
    - **Avoids**: TZ410, TZ414, TZ423
  - **Dependencies**: P015
  - **Validation**: U019, I003

- [x] **P017-GAME-FEATURE**: the game room shell
  - **Purpose**: play a match through the session (F020, F021)
  - **What to do**: write U020 and I004; see them fail; write `game-room-text.ts`,
    `ConnectionBanner.tsx`, `DecisionPanel.tsx`, `LegalPlayList.tsx` (temporary),
    `GameRoom.tsx` and `index.ts`
  - **Interface/contract notes**: C016
  - **Implements**: F020, F021, E014, N001, N008
  - **Files affected**:
    - **W023**: `frontend/src/features/game/` (create)
  - **Code quality**:
    - **Follows**: TY703, TY704, TY707, TY713, TY714, TY722, TY724
    - **Avoids**: TZ420, TZ421, TZ422
  - **Dependencies**: P014, P016
  - **Validation**: U020, I004

### Work Package: App

- [x] **P018-APP-SHELL**: composition root, routes, providers, entry
  - **Purpose**: the app as one piece (S001)
  - **What to do**: write I005; see it fail; write `app-context.ts`, `router.ts`,
    `match-id-param.ts`, `game-room-loader.ts`, `RootLayout.tsx`, `PlayRoute.tsx`,
    `GameRoomRoute.tsx`, `RouteErrors.tsx`; rewrite `App.tsx` and its test; update
    `main.tsx`; add the `scrollTo` shim to `src/test/setup.ts`; add the features gate to
    `vite.config.ts`
  - **Interface/contract notes**: C017, Q002, Q003
  - **Implements**: F001 to F003, E015, E016, S006
  - **Files affected**:
    - **W024**: `frontend/src/app/` (create, modify)
    - **W025**: `frontend/src/main.tsx` (modify)
    - **W026**: `frontend/src/test/setup.ts` (modify)
    - **W027**: `frontend/vite.config.ts` (modify: coverage gate)
  - **Code quality**:
    - **Follows**: Y103, TY705, TY710, TY712, TY732, TY733
    - **Avoids**: TZ200 (route APIs through `getRouteApi`), TZ421
  - **Dependencies**: P016, P017
  - **Validation**: I005; `make lint-frontend typecheck-frontend test-frontend`; K003

- [x] **P019-DEV-PROXY**: `/api` and `/ws` to the API
  - **Purpose**: play through the dev server (F022)
  - **What to do**: add `server.proxy` to `vite.config.ts` with `BG_DEV_API_URL`; update
    the `dev` target's help text in the `Makefile` (one line)
  - **Implements**: F022
  - **Files affected**:
    - W027 (modify: the proxy)
    - **W028**: `Makefile` (modify: the help text of `dev`)
  - **Code quality**:
    - **Follows**: Y103 (the target from the environment)
    - **Avoids**: Z113
  - **Dependencies**: P018
  - **Validation**: `make help`; the manual run (P022)

### Work Package: Documents and validation

- [x] **P020-DOCS**: README, daily workflow, handshake page, AGENTS.md
  - **Purpose**: F023
  - **What to do**: update `frontend/README.md`; the daily-workflow page (the `make dev`
    row and a "Playing locally" section); the handshake page (the browser's client);
    the `make dev` comment in `AGENTS.md`
  - **Implements**: F023, S007
  - **Files affected**:
    - **W029**: `frontend/README.md` (modify)
    - **W030**: `.knowledge/00-getting-started/03-daily-workflow.md` (modify)
    - **W031**: `.knowledge/02-protocol/02-handshake-and-reconnect.md` (modify)
    - **W032**: `AGENTS.md` (modify: one comment)
  - **Code quality**:
    - **Follows**: `.claude/rules/knowledge-docs.md`
    - **Avoids**: links outside a mirrored page's folder
  - **Dependencies**: P019
  - **Validation**: `make docs`; Prettier on the README

- [x] **P021-FULL-VALIDATION**: every gate
  - **Purpose**: I006
  - **What to do**: `make check`; `npm --prefix frontend run build`; `make docs`;
    `make e2e`; `uv run pre-commit run --files <every changed file>`; `npm audit`
  - **Implements**: S006, S007, N004, N006, N007, N009
  - **Files affected**: none
  - **Code quality**: n/a
  - **Dependencies**: P020
  - **Validation**: all green; coverage per folder recorded below

- [x] **P022-MANUAL-RUN**: a game against Random in a real browser
  - **Purpose**: I007
  - **What to do**: start `make api` and `make dev` in the background; a Playwright
    script in the scratchpad opens the play page, starts a match against Random, plays
    several turns through the room, and saves screenshots of both pages in the
    scratchpad; stop both servers
  - **Implements**: S007, R006
  - **Files affected**: none
  - **Code quality**: n/a
  - **Dependencies**: P021
  - **Validation**: the screenshots and the script's log; K004

## 4. File Change Summary (W###)

- [x] **W001**, **W002**: the spec and this plan (create)
- [x] **W003**, **W004**: `frontend/package.json`, `frontend/package-lock.json` (P003)
- [x] **W005**: `frontend/src/shared/api/protocol-version.ts` (P004)
- [x] **W006** to **W011**, **W016**: `frontend/src/shared/ws/` (P004 to P006, P010 to
  P012)
- [x] **W012**: `frontend/src/shared/match/` (P007)
- [x] **W013**, **W014**, **W019**: `frontend/src/shared/api/` (P008, P015)
- [x] **W015**, **W020**, **W022**, **W026**: `frontend/src/test/` (P009, P015, P016,
  P018)
- [x] **W017**, **W018**: `frontend/src/shared/game-session/` (P013, P014)
- [x] **W021**: `frontend/src/features/play/` (P016)
- [x] **W023**: `frontend/src/features/game/` (P017)
- [x] **W024**, **W025**: `frontend/src/app/`, `frontend/src/main.tsx` (P018)
- [x] **W027**: `frontend/vite.config.ts` (P018, P019)
- [x] **W028**: `Makefile` (P019)
- [x] Also: `.knowledge/00-getting-started/index.md` and `.knowledge/02-protocol/index.md`
  (their description lines follow the pages, P020)
- [x] **W029** to **W032**: the documents (P020)

## 5. Integration Points (G###) (Optional)

- **G001-REST**: the play page and the room's loader → the generated SDK and Query
  options → BG-23's routes (A001 to A008); implemented in P015, P016, P018.
- **G002-SOCKET**: `WsClient` → BG-24's `/ws/matches/{id}` (A017 to A023); implemented in
  P010 to P012; proven in P022.
- **G003-BOARD**: the room → BG-15's `Board` through `boardViewOf` (A012); P017.

## 6. Testing Checkpoints (K###)

- [x] **K001-PURE-PIECES**
  - **After step**: P008
  - **Run**: `npm --prefix frontend run test -- src/shared`; `npm --prefix frontend run
    typecheck`; `npm --prefix frontend run lint`
  - **Validates**: U001 to U008, U017

- [x] **K002-SESSION-LAYER**
  - **After step**: P014
  - **Run**: the same, plus coverage of `src/shared`
  - **Validates**: U009 to U016, I002

- [x] **K003-APP**
  - **After step**: P018
  - **Run**: `make lint-frontend typecheck-frontend test-frontend`
  - **Validates**: U018 to U020, I001, I003 to I005

- [x] **K004-FINAL**
  - **After step**: P022
  - **Run**: P021's commands; P022's run
  - **Validates**: I006, I007

## 7. Commit Points (X###)

The commit points are squashed into a single BG-26 commit after review; nothing is
committed before.

- [ ] **X001-SESSION-LAYER**: the shared pieces, `WsClient`, `GameSession`
  - **After step**: P014
  - **Includes files**: W003 to W018
  - **Message template**: `feat(frontend): add WsClient and GameSession (BG-26)`
- [ ] **X002-APP-SHELL**: REST, features, app, proxy
  - **After step**: P019
  - **Includes files**: W019 to W028
  - **Message template**: `feat(frontend): add the app shell, play page and game room (BG-26)`
- [ ] **X003-DOCS**: documents, spec and plan
  - **After step**: P022
  - **Includes files**: W001, W002, W029 to W032
  - **Message template**: `docs(frontend): document the session layer and local play (BG-26)`

## 8. Final Validation & Acceptance

- Functional validation: F001 to F023 (the tests named per step; the manual run).
- Non-functional validation: N001 to N009 (lint, types, coverage, build, audit).
- Edge cases: E001 to E019 (the U- and I-tests).
- Manual testing: P022.
- Acceptance criteria: S001 to S007.

## 9. Rollback Plan

- Safe stop points: X001, X002, X003 (each leaves `make check` green).
- Revert procedure: the work is uncommitted on its branch; dropping the branch, or
  restoring the listed files from `main`, undoes it. No data, contract or server change
  is involved.

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- None open. The spec was brought in line with what was built (its status, F012, N004,
  N009, A003, C016, C017, Q002, Q011, and the new Q019).

## Lessons Learned

- Hey API's generated Query options do not type-check with `useQuery` or
  `queryClient.query` under `exactOptionalPropertyTypes` (their `queryFn` is optional and
  possibly `undefined`); `definedQueryOptions` keeps the generated key and function. In
  TanStack Query 5.108, `fetchQuery` and `ensureQueryData` are deprecated in favour of
  `queryClient.query`.
- Node's `fetch` (jsdom tests) refuses relative URLs, so the API client is bound to the
  page's origin, which also keeps browser requests same-origin; MSW then resolves
  relative handler paths against jsdom's `http://localhost:3000`.
- TanStack Router wraps what `params.parse` throws in its own error, as the `cause`;
  `notFound()` is not an `Error`, which `only-throw-error` refuses.
- `@types/react` 19.3 deprecates `FormEvent` (use `SyntheticEvent`); MSW's
  `SetupServerApi` class is deprecated as a type (use the `SetupServer` interface).
- Inside `src/shared`, importing sibling folders' barrels created import cycles (`api` →
  `match` → `api`); importing their files avoids them.
- The manual run caught what jsdom cannot: text drawn straight on a textured theme
  background (the felt) lacks contrast. Every text now sits on the theme's surface.
- React's StrictMode mounts the room twice in development, so the browser warns once
  that a socket closed before it opened; production mounts once.

## Key Decisions and Deviations From Plan

- **4401**: the client renews the guest session, then reconnects after the backoff
  rather than at once, and counts the 4401 as a failed attempt, so a cookie the browser
  never keeps cannot make it hammer the server (spec F012, L002).
- **Error sentences**: `FORBIDDEN` and `NOT_FOUND` got sentences that fit REST and the
  socket alike; the room's error page and connection banner say more where they know
  more (spec A003).
- **App shell**: `App({ context, router })` (the router is built outside React, like the
  services); `room-errors.ts` holds `parseMatchIdParam`, `InvalidMatchIdError` and
  `describeRoomError` instead of a `match-id-param.ts`; a `GameRoomPending` component
  shows while the room loads (spec C017).
- **Room layout, after the manual run**: the top bar, the last move and the room's links
  sit on surface panels; the "New game" link goes into the room's header through
  `GameRoom`'s `children`; resign buttons are outlined, so "Roll" stays the main action
  (spec C016).
- **Bundle**: the build passed Vite's 500 kB warning (350 kB on `main`, 508 kB with the
  router, Query and the generated client); React and the other libraries now get chunks
  of their own (spec Q019). `vite preview` proxies the API too.
- **More test helpers than planned**: `src/test/command-ids.ts` (readable UUIDv7 ids)
  and `src/test/game-sessions.ts` (a session over the fake socket); and a
  `src/shared/store/readonly-store.ts` type for the stores' readers.
- **Coverage**: two guards of `WsClient` that coverage showed unreachable were removed
  (the timer of a stopped run, which `#stop` cancels; a run that is not the current one).
- **TDD**: P005's tests and code were written in one pass, so its red phase was not seen
  separately; every other step ran its tests red first.
- **Commits**: none; X001 to X003 stay unchecked, to be squashed into a single BG-26
  commit after review.

## Validation Results

- K001 to K003: see each checkpoint; `make lint-frontend typecheck-frontend
  test-frontend` green at K003.
- `make check`: green (exit 0). Backend 4,051 tests, 100% coverage (engine 100% branch);
  frontend 74 files, 1,659 tests; `check-types`: the contract and the generated client
  are up to date.
- Frontend coverage (lines): `src/shared/api` 100%, `src/shared/ws` 100%,
  `src/shared/game-session` 100%, `src/shared/match` 97.8%, `src/features/game` 100%,
  `src/features/play` 100%, `src/app` 98.9%; functions 100% in `src/shared` and
  `src/features`; every gate holds.
- `npm --prefix frontend run build`: green, chunks of 97 kB (app), 193 kB (libraries) and
  218 kB (React).
- `make docs`: green (warnings are errors).
- `npm audit`: 0 vulnerabilities.
- Manual run (P022): `make api` and `make dev`, headless Chromium through Playwright: a
  5-point match against Random started from the play page, 8 plays and 8 rolls in the
  room, a reload that resumed the room, the same in dark mode (Midnight), and a hot-seat
  money game with the Jacoby rule (ready, then both sides' rolls and plays); axe found no
  violation on the play page or the room in either colour scheme; the Vite proxy reached
  `make api` on 127.0.0.1 through `localhost` (R006). Screenshots in the session's
  scratchpad (not the repository).
- `make e2e` (BG-17's suite, natively): 50 passed on Chromium, WebKit and the iPhone
  profile; 186 skipped (the screenshot comparisons, which run only in the Linux image);
  13 failed, every one on Firefox, which cannot start in this sandbox: a bare
  `firefox.launch()` fails the same way ("Could not find profile folder"), with or
  without a temporary folder in the scratchpad. The suite covers the playground, which
  this ticket does not change; `make e2e-docker` or CI's E2E job runs Firefox.
- `uv run pre-commit run --files` on the 99 changed and new files: every hook passes.
- After the last edits (the bundle split, the room's link class, the documents):
  `make lint-frontend typecheck-frontend test-frontend` green again (74 files, 1,659
  tests).
