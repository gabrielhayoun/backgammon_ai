# Spec: Frontend app shell, WsClient and GameSession

**File:** `.knowledge/artifacts/tickets/BG-26/spec.md`
**Task ID:** BG-26
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-26-frontend-session-layer`, uncommitted; Q001,
Q002, Q004, Q005, Q013 and Q015 are worth the owner's confirmation)

---

## Overview

- **Summary.** Give the frontend its runtime, on top of the generated client of BG-25:
  - `src/app`: the composition root that builds the services once, TanStack Router routes
    (a play page at `/` and a game room at `/matches/$matchId`), the TanStack Query, API
    client and theme providers;
  - `src/shared/api`: an API client bound to the page's origin, typed REST errors, the
    guest session created on first use and renewed when it expires, the protocol
    version;
  - `src/shared/match`: read-only, branded domain types for everything the server sends,
    and the mappers that build them from parsed frames;
  - `src/shared/ws`: `WsClient`, a class that connects to `/ws/matches/{id}`, says
    `hello` with the last applied `seq`, reconnects by close code with jittered backoff,
    gives each command a UUIDv7 `cmd_id`, resends unanswered commands after a reconnect,
    parses every frame and emits typed events; its connection status sits in a Zustand
    vanilla store;
  - `src/shared/game-session`: `GameSession`, a class that applies snapshots and events
    in `seq` order, ignores duplicates, resynchronises on gaps and refusals, and exposes
    the pending decision and its graph from a Zustand vanilla store; a registry keeps one
    session per match;
  - `src/features/play` (the new-game form) and `src/features/game` (the game room
    shell: the board from BG-15, the decision's actions, a temporary list of legal plays
    for BG-27 to replace, the connection status and the notices).
- **Problem.** The server plays whole matches over REST and the match socket (BG-23,
  BG-24), and BG-25 generated a typed, validating client, but the browser still shows a
  static board: nothing starts a match, opens the socket, survives a dropped connection
  or turns frames into state.
- **Goals.**
  - A guest opens the app, starts a match against Random or in hot-seat, and plays it to
    the end in the browser (with the temporary play list until BG-27).
  - Reconnects, duplicates and refusals behave exactly as the handshake page describes,
    and are proven by unit tests with a fake socket and a manual clock.
  - Nothing from the network reaches the UI without the generated Zod schemas and a
    mapping to branded domain types; nothing in TypeScript decides what is legal.

## Success Criteria

- **S001-ROUTES-AND-PROVIDERS**: TanStack Router routes for a play page (Random or
  hot-seat; a match length or a money game with the optional Jacoby rule) and a game room
  at `/matches/$matchId`; TanStack Query, API client and theme providers; the guest
  session is created on first use (AC 1).
- **S002-WSCLIENT**: `WsClient` connects to `/ws/matches/{id}`, sends `hello` with the
  last applied `seq`, reconnects with backoff, gives each command a UUIDv7 `cmd_id`, and
  after a reconnect resends unanswered commands with the same id (AC 2).
- **S003-VALIDATED-FRAMES**: every incoming frame is parsed with the generated Zod
  schemas and mapped to read-only, branded domain types; an invalid frame is reported,
  never cast into shape (AC 3).
- **S004-GAME-SESSION**: `GameSession` applies snapshots and events in `seq` order,
  ignores duplicates, and exposes the pending decision and its graph from a Zustand
  vanilla store (AC 4).
- **S005-ERRORS**: `STALE_TURN` and every other error code become user-facing messages
  and trigger a resync (AC 5).
- **S006-COVERAGE**: `src/shared` at least 90% and `src/features` at least 80% (lines and
  functions); `src/domain` stays at 95% or more (AC 6).
- **S007-PLAYABLE-AND-DOCUMENTED**: a game against Random is played in a real browser
  through the dev server and `make api` (screenshots of the play page and the game
  room); `frontend/README.md`, the daily-workflow page and the handshake page say how;
  `make check`, the build, `make docs`, `make e2e` and `pre-commit` pass (DoD).

## Requirements Analysis

**Functional Requirements**

- **F001-COMPOSITION-ROOT**: `createAppContext(platform)` builds, once per page, the
  `QueryClient`, the API client, and the registry of game sessions with their socket
  factory, scheduler and session renewal; `main.tsx` passes `browserPlatform()` and
  tests pass fakes. Services reach components through the router's context and React
  context, never as module-level singletons (TY712, Q003).
- **F002-ROUTES**: `/` renders the play page; `/matches/$matchId` loads the guest and the
  match snapshot, opens the match's session and renders the game room; an id that is not
  an `Identifier` shows "No such match"; any other path shows "Page not found". Each
  route has an error component with a way out (TY732, Q002).
- **F003-PROVIDERS**: `App` renders the theme provider of BG-16 (the preset follows the
  system's colour scheme), `QueryClientProvider`, the API client provider and
  `RouterProvider`.
- **F004-PLAY-PAGE**: a form with an opponent (Random, the default, or hot-seat) and a
  format (a match to N points, 1 to 64, default 5; or a money game, with a Jacoby
  checkbox); **Start the game** posts `CreateMatchRequest` and calls `onStarted` with the
  new match's id, which the app turns into a navigation; while it runs the button says
  "Starting…" and is disabled; a failure shows its message in an alert. The opening
  position of the old home page stays beside the form as a preview (Q002).
- **F005-GUEST-ON-FIRST-USE**: the first action that needs a session (starting a match,
  opening a game room) posts `/api/v1/guest-sessions` once and caches the user; a REST
  call refused with `NOT_AUTHENTICATED` renews it (a new post) and is retried once; the
  socket's 4401 renews it before reconnecting (Q004).
- **F006-API-CLIENT**: an instance of the generated fetch client whose base URL is the
  page's origin, with no `auth` (the browser sends the HttpOnly cookie itself); every
  REST call goes through it (Q005).
- **F007-API-ERRORS**: every REST failure becomes an `ApiError` whose `failure` is
  `refused` (the server's `ErrorResponse`, parsed with `zErrorResponse`), `unreachable`
  (no answer, or an answer that is not the API's) or `invalid-response` (a body the Zod
  schemas or the mappers refuse); `describeApiError` gives its user-facing text (Q005).
- **F008-PROTOCOL-VERSION**: `PROTOCOL_VERSION = 1`, written in TypeScript, equal to the
  golden fixtures' `protocol_version` and accepted by the generated `hello` schema.
- **F009-DOMAIN-TYPES**: read-only domain types for users, seats, settings, scores,
  games, match states, snapshots, events, moves, play graphs, decisions, presence and
  server messages, with the branded ids of BG-25 (`MatchId`, `UserId`, `CommandId`,
  `TurnId`, `PlayId`) and the board's types (`BoardPosition`, `CubeState`, `DieValue`,
  `Side`) (Q012).
- **F010-FRAME-PARSING**: `parseServerFrame(text)` decodes JSON, parses it with
  `zServerMessage` and maps it; JSON that does not decode, a frame the schema refuses,
  and a frame the mappers refuse (a decision whose graph does not match its kind, a
  point held by both sides, a cube value that is not a power of two) all give issues with
  paths, never a value (TY405, TZ103).
- **F011-WSCLIENT-CONNECTION**: `connect(signal)` opens the match's socket and keeps it
  open until `signal` aborts or the server refuses for good; on every open it sends
  `hello` (`PROTOCOL_VERSION`, `lastSeq()`), then the unanswered commands; the status
  (`idle`, `connecting`, `open`, `waiting`, `renewing-session`, `closed`, `refused`) lives
  in a Zustand vanilla store (Q006).
- **F012-WSCLIENT-RECONNECT**: after a close, the close code decides (Q007): 1013
  reconnects at once; 4401 renews the session, then reconnects after the backoff (a
  4401 counts as a failed attempt, so a cookie the browser never keeps does not make the
  client hammer the server); 4403, 4404, 4426 and 1009 stop for good with a reason; every
  other code (1000, 1001, 1006, 1011, 1012, unknown) reconnects after a jittered
  exponential delay (500 ms doubling to a cap of 30 s, equal jitter), whose attempt count
  resets once a connection delivers a valid frame.
- **F013-WSCLIENT-COMMANDS**: `send(command, turnId)` gives the command a new UUIDv7
  `cmd_id`, sends it if the socket is open (otherwise on the next open), keeps it until
  an `ack` or an `error` carries its id, and resolves with `applied` (with `duplicate`),
  `refused` (code and message) or `dropped` (the client stopped for good first). After
  every reconnect the unanswered commands are sent again, after `hello`, with the same
  ids, in their order (Q008, Q009).
- **F014-WSCLIENT-EVENTS**: typed events instead of strings (TY503): `opened` (a
  connection opened and said `hello`), `message` (a snapshot, an event, presence or a
  decision), `refusal` (an `error` that answers no pending command) and `invalidFrame`
  (a frame that could not be read, with its issues); listeners can be removed with the
  returned function or an `AbortSignal`.
- **F015-SESSION-ORDERING**: `GameSession` keeps the `seq` of the last applied event; an
  `event` at `seq + 1` replaces the match state and becomes `lastEvent`; one at or below
  is ignored; one further on is a gap: it is not applied and `hello` is sent again, once
  until the catch-up answers; a `snapshot` replaces everything, even with a lower `seq`;
  a REST snapshot (`load`) is adopted only when newer (Q010).
- **F016-SESSION-DECISIONS**: a `decision_required` whose `turnId` is the current `seq`
  becomes the pending decision; an older one is ignored; a newer one triggers a resync;
  the pending decision is dropped as soon as an event overtakes it and whenever a
  connection opens (the server sends it again after `hello`) (Q010).
- **F017-SESSION-COMMANDS**: `act(command)` sends a command for the pending decision,
  with its `turnId`, if the decision lists the command's type and no command already
  answers it (`answering`); the outcome clears `answering`; a refusal also sets a notice
  and resyncs (Q011).
- **F018-ERROR-MESSAGES**: every `ErrorCode` has a user-facing sentence
  (`describeErrorCode`, an exhaustive switch); a refused command or a free-standing
  `error` frame becomes a notice and triggers a resync, except
  `UNSUPPORTED_PROTOCOL_VERSION`, after which the server closes with 4426; an invalid
  frame becomes a notice without a resync (Q011).
- **F019-SESSION-REGISTRY**: `GameSessions.open(snapshot)` returns the one session of a
  match, creating it on first use, and loads the snapshot into it; the game room's effect
  connects it on mount and aborts on unmount (TY714).
- **F020-GAME-ROOM**: the game room shows the match's title, the players with their
  presence, the score, the connection status, the board of the current game (BG-15's
  `Board`, read-only, viewer at the bottom), the last event in words, the pending
  decision's prompt and buttons for its non-play actions (roll, double, take, drop,
  resign at a level, accept, reject, ready), the notice with a dismiss button, and the
  end of the match; a refused connection shows why, with a reload button for 4426 and
  1009 (Q013).
- **F021-TEMPORARY-PLAY-LIST**: for a play decision, `LegalPlayList` lists the graph's
  plays in notation (`13/7 8/7`, `bar/22`, `6/off`, `*` for a hit) as buttons that send
  `submit_play` with the play's id. It lives in its own file, says it is temporary, and
  BG-27's move input replaces it (Q013).
- **F022-DEV-PROXY**: the dev server forwards `/api` and `/ws` (WebSocket upgrades) to
  `http://localhost:8000`, or to `BG_DEV_API_URL` when set; `make dev` keeps serving the
  frontend, and the documents say to run `make api` beside it (Q015).
- **F023-DOCS**: `frontend/README.md` (routes, providers, the session layer, playing
  locally, testing the network edge, coverage), the daily-workflow page, the handshake
  page (the browser's client) and the `AGENTS.md` comment on `make dev` (Q018).

**Non-Functional Requirements**

- **N001-NO-RULES**: no TypeScript decides legality, scoring or the match flow (ADR-003,
  TZ420): the action buttons come from `decision.actions`, the plays from the graph, the
  state from the server's `state`.
- **N002-VALIDATED-BOUNDARIES**: no `as` on wire data and no `any` (TZ100, TZ103); REST
  bodies are parsed by the generated SDK, socket frames by `parseServerFrame`, error
  bodies by `zErrorResponse`.
- **N003-STRICT-TYPES**: `tsc -b` under the existing strictness, including
  `exactOptionalPropertyTypes`; discriminated unions with exhaustive switches (TY106,
  TY400); read-only types (TY300).
- **N004-LAYERING**: `app` → `features` → `shared` → `domain`, features through their
  `index.ts` only, no default exports, `src/test` reachable from tests only; ESLint with
  `--max-warnings=0`. Inside `src/shared`, modules import the files of a sibling folder,
  never its `index.ts`, so `api`, `match`, `ws` and `game-session` have no import cycle
  (TZ200).
- **N005-DETERMINISTIC-TESTS**: no real timers, sockets or network in unit and component
  tests: an injected socket factory and scheduler, MSW for REST, Vitest fake timers only
  for the browser scheduler's own test (TY741).
- **N006-SUPPLY-CHAIN**: exact pins from the public registry, released at least 14 days
  before 2026-12-24; the lockfile gains only the new packages and their dependencies;
  `npm audit` stays clean (Q001).
- **N007-COVERAGE**: the gates of S006; the new modules of `src/shared` at or near 100%.
- **N008-ACCESSIBILITY**: native form controls with labels and legends, buttons named by
  what they do, `role="status"` for the connection and the last event, `role="alert"`
  for errors; theme tokens only (ADR-008, TY720, TY722, TY724).
- **N009-BUNDLE**: the production build stays free of dev-only modules
  (`devOnlyGuard`); MSW is a dev dependency and never reaches the bundle; React and the
  other libraries get chunks of their own, so no chunk passes Vite's 500 kB warning
  (Q019).

**Dependencies**

- **D001-BG-23**: `POST /api/v1/guest-sessions` (201 or 200, the `bg_session` cookie),
  `POST /api/v1/matches` (201 `MatchSnapshot`, refusals `NOT_AUTHENTICATED`, `FORBIDDEN`,
  `INVALID_MESSAGE`, `NOT_FOUND`), `GET /api/v1/matches/{id}` (200, 401, 403, 404, 422);
  `make api` on `http://localhost:8000` with the development settings.
- **D002-BG-24**: the match socket and its handshake page: `hello` first and again to
  resync; replay or snapshot, then presence, then the decisions owed; decisions only
  while current; answers by `cmd_id`, an `ack` possibly after the next decision; close
  codes 1009, 1011, 1012, 1013, 4401, 4403, 4404, 4426, an Origin refusal seen as 1006;
  bot matches start on the first `hello` and never send `next_game`.
- **D003-BG-25**: the generated SDK, Zod schemas and Query options;
  `parseWire`/`formatWireIssue`; the five brands and their mappers; the golden protocol
  fixtures and their loader.
- **D004-BG-15-AND-BG-16**: `Board` (`view`, `viewer`, `highlights`, `label`), the board
  domain (`createBoardPosition`, `CubeState`, `DiceState`, `NO_DICE`, `toCubeValue`,
  `countPips`), `ThemeProvider` and `usePreferredColorScheme`.
- **D005-PACKAGES**: `@tanstack/react-router` 1.171.0 and `zustand` 5.1.0 (runtime),
  `msw` 2.15.0 (dev) (Q001).
- **D006-PARALLEL-WORK**: BG-32 (`backend/ai/`, `backend/server/main.py`) and BG-35
  (`backend/server/infrastructure/`) run at the same time. This ticket stays in
  `frontend/` and edits shared files only additively: the `Makefile` (one help text), the
  daily-workflow page, the handshake page and `AGENTS.md` (one comment).
- **D007-DOWNSTREAM**: BG-27 replaces `LegalPlayList` with the move input and builds the
  room's player cards, score and action bar on the session's store; BG-28 subscribes to
  the session's store for events; BG-29 points the dev proxy at the app container with
  `BG_DEV_API_URL` and serves the SPA with a fallback to `index.html`; BG-30 drives the
  routes and the room by role and name.

**Edge Cases**

- **E001-SOCKET-BEFORE-OPEN-CLOSES**: a socket that closes before it opens (the server is
  down, or an Origin refusal: 1006) counts as a failed attempt and is retried with
  backoff; the status says "Reconnecting".
- **E002-COMMAND-WHILE-DISCONNECTED**: a command sent while no socket is open waits and
  goes out after the next `hello`.
- **E003-ACK-AFTER-NEXT-DECISION**: the `ack` of a roll that arrives after the next
  decision settles the roll, and does not block the new decision (R006 of BG-24).
- **E004-DUPLICATE-ACK**: an `ack` with `duplicate: true` (a resent command applied
  before the drop) settles the command as applied; nothing else changes.
- **E005-UNKNOWN-ANSWER**: an `ack` for an unknown `cmd_id` is ignored; an `error` for an
  unknown or missing `cmd_id` is a `refusal` event.
- **E006-STALE-SOCKET-EVENTS**: an event from a socket the client already replaced or
  closed is ignored.
- **E007-ABORT-WHILE-RENEWING**: aborting while the session renewal runs stops the
  client; the renewal's result changes nothing.
- **E008-RENEWAL-FAILS**: a renewal that fails counts as a failed attempt and is retried
  with backoff.
- **E009-RESYNC-STORM**: a burst of events after a gap sends one `hello`, not one per
  event; the flag clears with the catch-up (a contiguous event, a snapshot or the
  presence that follows every `hello`) or a new connection.
- **E010-SNAPSHOT-BEHIND**: a `snapshot` whose `seq` is below the session's (a server
  that lost its memory) still replaces the state.
- **E011-DECISION-AHEAD**: a decision whose `turnId` is above the session's `seq` is
  dropped and triggers a resync.
- **E012-DOUBLE-CLICK**: a second action for a decision that is already being answered
  is ignored.
- **E013-ACTION-NOT-OFFERED**: an action that the pending decision does not list, or with
  no pending decision, sends nothing.
- **E014-GAME-BETWEEN-GAMES**: a match whose `game` is `null` (before the first game, or
  while the next one waits for its opening) shows a message instead of the board.
- **E015-INVALID-ROUTE-ID**: `/matches/has%20space` shows "No such match" without a
  request.
- **E016-SESSION-EXPIRED-ROOM**: a game room whose guest session expired loads as a new
  guest and is refused (403): the page says so and offers a new game.
- **E017-PROXY-DOWN**: the dev proxy's own error page (the API is not running) is
  `unreachable`: "Can't reach the server".
- **E018-STRICT-MODE**: React's development double mount opens a socket, closes it with
  1000 and opens another; nothing leaks and no command is lost.
- **E019-INVALID-FORM-LENGTH**: a match length outside 1 to 64 or not an integer is
  refused by the form before any request.

**Out of Scope**

- Choosing a play on the board: `MoveGraph`, the `move-input` reducer, highlights,
  keyboard play, player cards and the action bar's final form (BG-27).
- Animations and sound (BG-28); Docker and Compose (BG-29); Playwright specs of the
  playable flow (BG-30).
- Accounts, a lobby, spectators, chat and clocks (M3 to M6); a landing page with a hero
  board (later milestones).
- Any change to the protocol, the server or the generated code.

## Technical Approach

- **Strategy.** Test-first (Y415), from the leaves up:
  1. the packages; the pure pieces of `src/shared` (protocol version, command ids,
     backoff, close codes, emitter, scheduler, socket adapter, notation, mappers, frame
     parsing, error texts, API errors);
  2. `WsClient` against a fake socket and a manual scheduler;
  3. `GameSession` and its registry, on a real `WsClient` over the fake socket;
  4. the REST helpers (API client, query options, guest session) against MSW;
  5. the features, rendered with real providers, MSW and the fake socket;
  6. the app: composition root, router, routes, entry;
  7. the dev proxy, the documents, the full validation and the manual run.
- **Technology.**
  - TanStack Router 1.171 with code-based routes: three routes need no file-based route
    generation, Vite plugin or generated route tree.
  - Zustand 5 vanilla stores (`createStore`), read with `useStore` (TY712).
  - TanStack Query 5 (already installed) for REST, with `queryClient.query`, which
    replaces the deprecated `fetchQuery` and `ensureQueryData`.
  - MSW 2 for REST in component and app tests (TY741).
  - The Web Crypto API (`crypto.getRandomValues`) and `Date.now` for UUIDv7.
- **Integration points.**
  - `frontend/package.json`, `package-lock.json`, `vite.config.ts` (proxy, coverage
    gate).
  - `frontend/src/main.tsx`, `src/app/` (rewritten `App.tsx`, new routing and context
    modules), `src/features/play/`, `src/features/game/` (new).
  - `src/shared/api/` (additions), `src/shared/match/`, `src/shared/ws/`,
    `src/shared/game-session/` (new), `src/test/` (fakes, MSW, builders, a `scrollTo`
    shim in `setup.ts`).
  - Documents: `frontend/README.md`, `.knowledge/00-getting-started/03-daily-workflow.md`,
    `.knowledge/02-protocol/02-handshake-and-reconnect.md`, `AGENTS.md`, the `Makefile`'s
    help text for `dev`.

### Related ADRs

- `ADR-003 - Server-authoritative legal-move graph` (the client walks the graph; no rules
  in TypeScript)
- `ADR-005 - Real-time protocol` (hello, seq, cmd_id, turn_id, reconnect)
- `ADR-006 - Contract code generation` (generated SDK and Zod schemas; validation at the
  boundary; branded types in `src/shared`)
- `ADR-007 - SVG board with an HTML overlay` (the board the room renders)
- `ADR-008 - Theme system` (theme tokens; the provider at the root)
- `ADR-002 - Layering and package boundaries` (app → features → shared → domain)
- No new ADR: the choices below apply these decisions inside the frontend.

### Code Quality Considerations (Coding Standards IDs)

- **General:** Y100-SINGLE-RESPONSIBILITY (one concern per module: ids, backoff, close
  policy, socket, client, session, registry), Y102-SEPARATION-OF-CONCERNS (transport,
  state and screens apart), Y103-DEPENDENCY-INJECTION (socket factory, scheduler, random,
  id source, renewal, API client), Y221-OBSERVER-PATTERN (typed events, store
  subscriptions), Y222-COMMAND-PATTERN (commands with their own ids), Y225-STATE-PATTERN
  (the connection status), Y404, Y406, Y415, Y416.
- **Anti-patterns avoided:** Z113-SPECULATIVE-GENERALITY (no transport abstraction beyond
  what tests need), Z200-LEAKY-ABSTRACTION (wire DTOs never reach components),
  Z300-TESTING-IMPLEMENTATION, Z303-OVER-MOCKING (real client, session, Query and stores;
  only the socket and HTTP are faked).
- **TypeScript:** TY100, TY101, TY106-DISCRIMINATED-UNIONS (statuses, outcomes, messages,
  decisions, notices, failures), TY107-BRANDED-TYPES, TY109 (no enums),
  TY201, TY203, TY204, TY300-READONLY-BY-DEFAULT, TY400-EXHAUSTIVE-CHECKS,
  TY401-CUSTOM-ERROR-CLASSES (`ApiError`), TY402, TY403-RESULT-TYPE (frame parsing),
  TY404, TY405-VALIDATE-BOUNDARIES, TY500-ASYNC-AWAIT, TY502-ABORT-SIGNALS (connect,
  listeners), TY503-TYPED-EVENT-EMITTERS, TY604-MOCK-BOUNDARIES, TY605; avoided:
  TZ100, TZ102, TZ103-UNSAFE-TYPE-ASSERTION, TZ300-UNHANDLED-PROMISES (outcomes resolve,
  never reject; every promise is awaited or voided on purpose), TZ302, TZ303.
- **React:** TY700, TY702, TY703 (services do the work), TY704 (hooks as adapters),
  TY705, TY706, TY707, TY710, TY711 (REST in Query), TY712 (vanilla stores owned by
  services), TY713, TY714 (the connect effect with its clean-up), TY720 to TY724, TY732
  (route error components), TY740, TY741; avoided: TZ400, TZ410, TZ412, TZ414, TZ415
  (the REST snapshot is handed over to the session, never copied into a store that the
  UI also reads from Query), TZ420, TZ421 (services built in the composition root),
  TZ423, TZ424.

## Detailed Component Design

- **C001-PROTOCOL-VERSION**: `src/shared/api/protocol-version.ts`:
  `PROTOCOL_VERSION = 1` (`as const`).

- **C002-API-CLIENT**: `src/shared/api/api-client.ts`.
  - **A001-CREATE-API-CLIENT**: `createApiClient(origin: string): ApiClient`, a client
    of the generated `createClient(createConfig({ baseUrl: origin }))`; `ApiClient` is
    the generated `Client`.
  - `ApiClientContext` (`api-client-context.ts`), `ApiClientProvider`
    (`ApiClientProvider.tsx`) and `useApiClient()` (`use-api-client.ts`, which throws
    outside a provider).

- **C003-QUERY-OPTIONS**: `src/shared/api/query-options.ts`.
  - **A002-DEFINED-QUERY-OPTIONS**: `definedQueryOptions({ queryKey, queryFn })` returns
    the key and the function, the function no longer optional, so that generated Query
    options type-check with `queryClient.query` and `useQuery` under
    `exactOptionalPropertyTypes`; throws `TypeError` when there is no function.

- **C004-API-ERRORS**: `src/shared/api/api-error.ts` and `error-messages.ts`.
  - **A003-TO-API-ERROR**: `toApiError(error: unknown): ApiError`: an `ApiError` as is; a
    value `zErrorResponse` accepts → `refused`; a `ZodError` (the response validator) or
    a `RangeError` (a mapper's `WireMappingError`) → `invalid-response`; anything else (a
    `TypeError` from `fetch`, a proxy's text) → `unreachable`. The sentences of
    `describeErrorCode` fit every context (`FORBIDDEN`: "You are not allowed to do
    that."); the room's error page and its connection banner say more where they know
    more.
  - **A004-DESCRIBE**: `describeErrorCode(code: ErrorCode): string` (exhaustive) and
    `describeApiError(error: ApiError): string`.
  - `class ApiError extends Error { readonly failure: ApiFailure }`, `name = "ApiError"`.

- **C005-GUEST-SESSION**: `src/shared/api/guest-session.ts`.
  - **A005-GUEST-SESSION-OPTIONS**: `guestSessionOptions(api)`: query key
    `["guest-session"]`, a query function that posts `/api/v1/guest-sessions` and maps
    the `UserView` to a `User`, `staleTime: Infinity`.
  - **A006-ENSURE-AND-RENEW**: `ensureGuest(queryClient, api): Promise<User>` (cached);
    `renewGuest(queryClient, api): Promise<User>` (`staleTime: 0`: posts again; two
    concurrent renewals share one request).
  - **A007-WITH-GUEST**: `withGuest(queryClient, api, call)`: ensures the guest, runs
    `call`, and on `NOT_AUTHENTICATED` renews and runs it once more; every failure leaves
    as an `ApiError`.
  - **A008-START-AND-LOAD**: `startMatchAsGuest(queryClient, api, request)` and
    `loadMatchAsGuest(queryClient, api, matchId)` return a domain `MatchSnapshot`
    (`startMatch` through the SDK; `loadMatch` through `loadMatchOptions` and
    `queryClient.query`).

- **C006-MATCH-MODEL**: `src/shared/match/` (types, mappers, frames, commands, notation).
  - **A009-MAPPERS**: `toUser`, `toMatchSnapshot`, `toMatchState`, `toMatchEvent`,
    `toDecision`, `toPlayGraph`, `toServerMessage`: wire → domain; they throw
    `RangeError` on what the schemas cannot express (L001).
  - **A010-PARSE-SERVER-FRAME**: `parseServerFrame(text: string): ServerFrameResult`
    (M015).
  - **A011-CLIENT-MESSAGES**: `helloMessage(lastSeq)` and `toClientMessage(command,
    cmdId, turnId)` build the wire's `HelloMessage` and game commands (exhaustive).
  - **A012-BOARD-VIEW**: `boardViewOf(game: GameState): BoardView` (dice drawn on the
    side on turn) and `viewerOf(seats, me): Side` (Q014).
  - **A013-NOTATION**: `formatMove(move)` and `formatMoves(moves)`: `13/7`, `bar/22`,
    `6/off`, `*` after a hit; `formatMoves([])` is "no move". Display only.
  - **L001-CROSS-FIELD-RULES**: a `play` decision carries a graph and other kinds carry
    none; a game's board passes `createBoardPosition`; a cube value passes
    `toCubeValue`; ids pass their brands.

- **C007-COMMAND-IDS**: `src/shared/ws/command-id.ts`.
  - **A014-CREATE-COMMAND-ID**: `createCommandId(nowMs: number, fillRandom: (bytes:
    Uint8Array) => void): CommandId`: RFC 9562 UUIDv7 (48-bit Unix milliseconds, version
    7, variant `10`, 74 random bits), lower-case text, branded through `toCommandId`.
  - `randomCommandId(): CommandId` uses `Date.now()` and `crypto.getRandomValues`.

- **C008-RECONNECT-POLICY**: `src/shared/ws/backoff.ts`, `close-codes.ts`.
  - **A015-RECONNECT-DELAY**: `reconnectDelay(attempt, random)`: `d = min(30 000, 500 ×
    2^attempt)`, returns `d / 2 + random() × d / 2` milliseconds.
  - **A016-CLOSE-POLICY**: `closePolicy(code): ClosePolicy` (M011): 1013 → `retry-now`;
    4401 → `renew-session`; 4403 → `stop` `forbidden`; 4404 → `stop` `not-found`; 4426 →
    `stop` `outdated`; 1009 → `stop` `frame-too-large`; anything else → `retry`.

- **C009-SOCKET-AND-SCHEDULER**: `src/shared/ws/socket.ts`, `scheduler.ts`.
  - **A017-SOCKET-FACTORY**: `type SocketFactory = (url: string, handlers:
    SocketHandlers) => MatchSocket`, where the handlers are `onOpen()`,
    `onMessage(text)`, `onClose(code, reason)`, and the socket has `send(text)` and
    `close(code, reason)`. `createBrowserSocketFactory(WebSocketClass = WebSocket)` wraps
    the browser's `WebSocket` (a binary frame reaches `onMessage` as an empty text, which
    the parser refuses).
  - **A018-SOCKET-URL**: `matchSocketUrl(location: { protocol; host }, matchId)`:
    `ws://` or `wss://`, the page's host, `/ws/matches/{id}`.
  - **A019-SCHEDULER**: `interface Scheduler { schedule(delayMs, task): () => void }`
    (the function cancels); `browserScheduler` uses `window.setTimeout`.

- **C010-TYPED-EMITTER**: `src/shared/ws/typed-emitter.ts`: `TypedEmitter<Events>` with
  `on(type, listener, { signal })` → remove function, and `emit(type, payload)`;
  listeners run in subscription order, on a copy of the list (TY503).

- **C011-WS-CLIENT**: `src/shared/ws/ws-client.ts`, the transport of one match.
  - Constructor `new WsClient(options: WsClientOptions)` (M012).
  - **A020-CONNECT**: `connect(signal: AbortSignal): void`; throws `Error` if already
    connected; does nothing if `signal` has aborted.
  - **A021-SEND**: `send(command: GameCommand, turnId: TurnId):
    Promise<CommandOutcome>`; never rejects.
  - **A022-RESYNC**: `resync(): boolean`: sends `hello` again when open.
  - **A023-ON**: `on(type, listener, options?)`: the events of M013.
  - `readonly store: ReadonlyStore<ConnectionState>` (M014).
  - **L002-RUN**: one run per `connect`: `#open` creates the socket with handlers bound
    to it (events from another socket are ignored); on open: status `open`, `hello`,
    resend the pending commands, emit `opened`; on a frame: parse; an invalid frame →
    `invalidFrame`; a valid one resets the attempt count; `ack` and `error` settle their
    pending command, an `error` without one is a `refusal`, other messages are
    `message`; on close: `closePolicy` (A016); `retry` → status `waiting`, schedule
    `#open` after `reconnectDelay(attempt++)`; `retry-now` → `#open`; `renew-session` →
    status `renewing-session`, await `renewSession()` (whether it succeeds or not), then
    wait like `retry`; `stop` → status `refused`, settle every pending command as
    `dropped`.
    Abort: cancel the timer, close the socket with 1000, status `closed`; pending
    commands stay for the next `connect`.
  - **Follows:** Y103, Y221, Y222, TY502, TY503, TY712. **Avoids:** TZ300, TZ303.

- **C012-GAME-SESSION**: `src/shared/game-session/game-session.ts`.
  - Constructor `new GameSession({ matchId, client: (lastSeq) => WsClient })`: builds its
    client with a `lastSeq` callback that reads its store, and listens to its events.
  - **A024-LOAD**: `load(snapshot: MatchSnapshot): void`: adopts a REST snapshot of its
    match when its `seq` is above the session's (or the session has none).
  - **A025-CONNECT**: `connect(signal): void`: connects its client.
  - **A026-ACT**: `act(command: GameCommand): void` (F017).
  - **A027-DISMISS-NOTICE**: `dismissNotice(): void`.
  - `readonly store: ReadonlyStore<GameSessionState>` (M016) and `readonly connection:
    ReadonlyStore<ConnectionState>` (its client's).
  - **L003-ON-MESSAGE**: `snapshot` → replace (seats, state, `seq`), drop `lastEvent`,
    drop a decision older than the new `seq`, clear the resync flag; `event` → L004;
    `presence` → store it, clear the resync flag; `decision_required` → F016.
  - **L004-APPLY-EVENT**: `seq ≤ current` → ignore; `seq = current + 1` → state, `seq`,
    `lastEvent`, drop a decision whose `turnId` is below, clear the resync flag;
    otherwise → resync once.
  - **L005-OUTCOMES**: `applied` or `dropped` → clear `answering` if it is that turn;
    `refused` → clear it, notice, resync (except `UNSUPPORTED_PROTOCOL_VERSION`).
  - **Follows:** Y102, Y221, TY712, TY300. **Avoids:** TZ303, TZ415.

- **C013-GAME-SESSIONS**: `src/shared/game-session/game-sessions.ts`:
  `new GameSessions(create: (matchId) => GameSession)`; **A028-OPEN**:
  `open(snapshot): GameSession`.

- **C014-SESSION-HOOKS**: `src/shared/game-session/use-game-session.ts`:
  `useSessionState(session, selector)` and `useConnectionStatus(session)` (`useStore` on
  the two stores) and `useConnectedSession(session)` (the effect: connect on mount, abort
  on unmount) (TY704, TY714).

- **C015-PLAY-FEATURE**: `src/features/play/`.
  - `PlayPage({ onStarted })`: the heading, `NewGameForm`, `OpeningPreview`.
  - `NewGameForm`: native radios, a number input and a checkbox in two fieldsets;
    `useStartMatch()` (a mutation over `startMatchAsGuest`); the alert.
  - `new-game.ts`: `NewGameChoice`, `DEFAULT_CHOICE`, `parseMatchLength(text)` and
    `toCreateMatchRequest(choice)` (pure).
  - `OpeningPreview`: the board in the opening position, as on the old home page.
  - `index.ts`: `PlayPage`, `PlayPageProps`.

- **C016-GAME-FEATURE**: `src/features/game/`.
  - `GameRoom({ session, me, onReload, children })`: connects the session, renders the
    parts below from narrow store selections; `children` sit at the top of its header (the
    app's "New game" link). Every text sits on the theme's surface, never on the page's
    background, which may be a texture (found in the manual run: text on the felt failed
    contrast).
  - `ConnectionBanner`: the status text (M014), and the reload button for `outdated` and
    `frame-too-large`.
  - `DecisionPanel`: the prompt and one button per non-play action of the decision.
  - `LegalPlayList`: temporary (F021).
  - `game-room-text.ts`: `matchTitle(settings, seats)`, `describeEvent(event)`,
    `decisionPrompt(decision, state)`, `connectionText(status)`, `scoreText(...)` (pure).
  - `index.ts`: `GameRoom`, `GameRoomProps`.

- **C017-APP-SHELL**: `src/app/`.
  - `app-context.ts`: `AppPlatform` (origin, location, socket factory, scheduler,
    random), `browserPlatform()`, `AppContext` (`queryClient`, `api`, `games`),
    `createAppContext(platform)`.
  - `router.ts`: the route tree, `createAppRouter(context, history?)` and the `Register`
    declaration; `game-room-loader.ts`: `loadGameRoom(context, matchId)` →
    `{ me, session }`; `room-errors.ts`: `parseMatchIdParam` (throws
    `InvalidMatchIdError`, which the router wraps as the cause of its own error) and
    `describeRoomError` (title, sentence, whether to offer "Try again").
  - `RootLayout.tsx` (top bar with the home link, `<main>`), `PlayRoute.tsx`,
    `GameRoomRoute.tsx`, `RouteErrors.tsx` (`GameRoomError`, `GameRoomPending`,
    `NotFound`); route components read their route through `getRouteApi` (no circular
    import).
  - `App({ context, router })`: providers and `RouterProvider`; the router, like the
    services, is built outside React (TZ421).
  - `main.tsx`: `createAppContext(browserPlatform())` and `createAppRouter(context)`,
    then `<App>`.

## Data Model

- **M001-USER**: `{ id: UserId; displayName: string; kind: UserKind }`.
- **M002-SEATS-SCORE-PRESENCE**: `Seats = Readonly<Record<Side, User>>`; `Score =
  Readonly<Record<Side, number>>`; `Presence = Readonly<Record<Side, PresenceStatus>>`.
- **M003-MATCH-SETTINGS**: `{ length: number | null; crawford; jacoby; maxCube; variant
  }` (`length` `null` for money).
- **M004-GAME-STATE**: `{ position: BoardPosition; turn: Side; cube: CubeState; dice:
  readonly [DieValue, DieValue] | null; positionId: string }` (`cube.owner` `center`
  when the wire's is `null`).
- **M005-MATCH-STATE**: `{ settings; phase: Phase; score; gameNumber; crawford:
  CrawfordStatus; game: GameState | null; resignation: WinLevel | null; winner: Side |
  null }`.
- **M006-MATCH-SNAPSHOT**: `{ matchId: MatchId; seq: number; seats: Seats; state:
  MatchState }`.
- **M007-MATCH-EVENT**: a union on `type` with the wire's fifteen types and camel-case
  fields: `match_created` (`settings`, `white`, `black`: `UserId`), `game_started`
  (`number`, `score`, `crawford`), `opening_rolled` (`dice`, `opener`), `dice_rolled`
  (`side`, `dice`), `play_made` (`side`, `moves`), `resign_offered` (`side`, `level`),
  `game_won` (`winner`, `level`, `points`), `match_won` (`winner`), and `turn_passed`,
  `cube_offered`, `cube_taken`, `cube_dropped`, `resign_accepted`, `resign_rejected`,
  `match_forfeited` (`side`).
- **M008-CHECKER-MOVE**: `{ from: number; to: number; die: DieValue; hit: boolean }`, in
  the mover's pip numbers.
- **M009-PLAY-GRAPH**: `{ nodes: readonly GraphNode[]; plays: readonly LegalPlay[] }`;
  `GraphNode { id: number; diceLeft: readonly DieValue[]; playId: PlayId | null; edges:
  readonly GraphEdge[] }`; `GraphEdge { from; to; die; hit; target: number }`;
  `LegalPlay { id: PlayId; moves: readonly CheckerMove[] }`.
- **M010-DECISION**: `{ turnId: TurnId; side; actions: readonly CommandType[]; deadline:
  string | null }` and either `{ kind: "play"; graph: PlayGraph }` or `{ kind: "turn" |
  "double" | "resignation" | "next_game" }`.
  - **V001-DECISION-GRAPH**: a graph exactly for `play` (L001).
- **M011-CLOSE-POLICY**: `{ kind: "retry" } | { kind: "retry-now" } | { kind:
  "renew-session" } | { kind: "stop"; reason: RefusalReason }`, `RefusalReason =
  "forbidden" | "not-found" | "outdated" | "frame-too-large"`.
- **M012-WS-CLIENT-OPTIONS**: `{ url; socketFactory; scheduler; lastSeq: () => number;
  renewSession: () => Promise<unknown>; random?: () => number; createCommandId?: () =>
  CommandId }`.
- **M013-WS-CLIENT-EVENTS**: `{ opened: { reconnect: boolean }; message: MatchMessage;
  refusal: Refusal; invalidFrame: InvalidFrame }`, where `MatchMessage` is the snapshot,
  event, presence and decision variants of M015, `Refusal { cmdId: CommandId | null;
  code; message }` and `InvalidFrame { issues: readonly WireIssue[] }`.
- **M014-CONNECTION-STATE**: `{ status: ConnectionStatus }`, `ConnectionStatus = { kind:
  "idle" } | { kind: "connecting"; attempt } | { kind: "open" } | { kind: "waiting";
  attempt; delayMs } | { kind: "renewing-session" } | { kind: "closed" } | { kind:
  "refused"; reason: RefusalReason }`.
- **M015-SERVER-MESSAGE**: `{ type: "snapshot"; snapshot } | { type: "event"; seq;
  event; state } | { type: "ack"; cmdId; duplicate } | { type: "error"; cmdId: CommandId
  | null; code; message } | { type: "presence"; presence } | { type:
  "decision_required"; decision }`; `ServerFrameResult = { ok: true; message } | { ok:
  false; issues }`.
- **M016-GAME-SESSION-STATE**: `{ matchId; seats: Seats | null; seq: number; match:
  MatchState | null; lastEvent: { seq; event } | null; decision: Decision | null;
  answering: TurnId | null; presence: Presence | null; notice: SessionNotice | null }`,
  `SessionNotice = { kind: "refusal"; code; text } | { kind: "invalid-frame"; text;
  issues }`.
- **M017-GAME-COMMAND**: `{ type: "roll" } | { type: "submit_play"; playId } | { type:
  "offer_double" } | { type: "respond_double"; response: DoubleResponse } | { type:
  "offer_resign"; level: WinLevel } | { type: "respond_resign"; accept: boolean } | {
  type: "ready" }`; `CommandOutcome = { kind: "applied"; duplicate } | { kind: "refused";
  code; message } | { kind: "dropped" }`.
- **M018-NEW-GAME-CHOICE**: `{ opponent: Opponent; format: "match" | "money"; length:
  string; jacoby: boolean }` (the form's draft); `toCreateMatchRequest` returns the
  wire's `CreateMatchRequest` or an error text.
- **Immutability.** Every type is read-only (TY300); stores are replaced, never mutated;
  the closed sets (`Phase`, `CommandType`, `ErrorCode`, …) are the generated literal
  unions (TY109).

## Testing Strategy

**Unit Test Scenarios**

- **U001-PROTOCOL-VERSION**: `PROTOCOL_VERSION` equals the fixtures' `protocol_version`,
  and `zHelloMessage` accepts a `hello` built with it (F008).
- **U002-COMMAND-IDS**: ids from fixed times and bytes have the timestamp, version and
  variant at their places, lower case; random inputs always give ids that `zCommandId`
  accepts (fast-check); ids from later times sort after earlier ones (F013).
- **U003-BACKOFF**: delays per attempt stay within `[d/2, d]` and reach the cap (F012).
- **U004-CLOSE-POLICY**: the table of A016, parametrised (F012).
- **U005-EMITTER**: listeners receive payloads in order; removal by function and by
  signal; a listener removed during an emit still lets the others run (F014).
- **U006-SOCKET-ADAPTER-AND-SCHEDULER**: the browser factory forwards open, text frames
  and close, and sends and closes; `matchSocketUrl` for http and https; the browser
  scheduler runs and cancels with Vitest's fake timers (A017 to A019).
- **U007-MAPPERS-AND-FRAMES**: every `ServerMessage` fixture parses and maps; field by
  field checks of a snapshot, an event, a play decision and an error; invalid JSON, a
  schema failure, a play decision without a graph, a turn decision with one, a point
  held by both sides and a cube of 3 each give issues with paths (F009, F010, V001).
- **U008-CLIENT-MESSAGES-AND-NOTATION**: each command builds its wire message, which
  `zClientMessage` accepts; `formatMoves` writes bar, off and hits (A011, A013).
- **U009-WS-CLIENT-CONNECTION**: connect opens the URL, sends `hello` with `lastSeq()`
  on open, emits `opened`; statuses `connecting`, `open`, `waiting`, `closed`;
  connecting twice throws; an aborted signal does nothing; abort closes with 1000 and
  stops reconnecting; events from a replaced socket are ignored (F011, E006, E018).
- **U010-WS-CLIENT-RECONNECT**: backoff delays from the scheduler for 1006, 1011 and
  1012, growing, reset by a valid frame; 1013 at once; 4401 renews then reconnects, a
  failed renewal waits; abort during renewal stops; 4403, 4404, 4426 and 1009 stop with
  their reason and drop pending commands (F012, E001, E007, E008).
- **U011-WS-CLIENT-COMMANDS**: `send` writes `cmd_id` and `turn_id`; `ack` resolves
  `applied` with `duplicate`; `error` with the id resolves `refused`; an `error` without
  a pending id is a `refusal`; an unknown `ack` is ignored; a command sent while closed
  goes out after `hello`; after a reconnect every unanswered command is resent with the
  same id, in order, after `hello`; an answered one is not (F013, E002 to E005).
- **U012-WS-CLIENT-FRAMES**: valid frames become `message` events; invalid ones
  `invalidFrame` with issues (F010, F014).
- **U013-GAME-SESSION-ORDER**: `load` seeds and only moves forward; events apply in
  order; duplicates are ignored; a gap sends one `hello` until the catch-up; a snapshot
  replaces, even behind (F015, E009, E010).
- **U014-GAME-SESSION-DECISIONS**: a current decision is pending; an older one is
  ignored; a newer one resyncs; an event drops it; a new connection drops it (F016,
  E011).
- **U015-GAME-SESSION-ACTIONS**: `act` sends with the decision's `turnId`; an action not
  offered or without a decision sends nothing; a second action is ignored while one
  answers; outcomes clear `answering`, an ack after the next decision leaves the new
  one free; a refusal sets a notice and resyncs, `UNSUPPORTED_PROTOCOL_VERSION` does not
  resync; an invalid frame sets a notice; `dismissNotice` (F017, F018, E003, E012, E013).
- **U016-REGISTRY-AND-HOOKS**: `open` returns one session per match and loads the
  snapshot; the hooks read the stores and the connect effect aborts on unmount (F019).
- **U017-API-ERRORS-AND-TEXTS**: `toApiError` for an `ErrorResponse`, a `ZodError`, a
  `RangeError`, a `TypeError`, a string and an `ApiError`; every `ErrorCode` has a
  sentence (F007, F018).
- **U018-QUERY-OPTIONS**: `definedQueryOptions` keeps key and function, and throws
  without a function (A002).
- **U019-NEW-GAME-CHOICE**: the four combinations of opponent and format build their
  requests; lengths `0`, `65`, `2.5`, `""` and `abc` are refused with a sentence (F004,
  E019).
- **U020-GAME-ROOM-TEXT**: titles, prompts for each decision kind, each event's sentence
  and each connection status's text (F020).

**Integration Test Scenarios**

- **I001-GUEST-SESSION-AND-REST**: against MSW: the guest is posted once and cached;
  `withGuest` renews and retries once on `NOT_AUTHENTICATED`; other refusals, network
  errors and invalid bodies become their `ApiError`s; start and load return domain
  snapshots (F005, F006, F007, E017).
- **I002-SCRIPTED-MATCH**: a `GameSession` over a real `WsClient` and the fake socket
  plays a scripted match from the fixtures: `hello` with the REST `seq`, the opening,
  decisions, commands with their ids, `ack`s before and after the next decision, a drop
  and a reconnect with the resend, a duplicate `ack`, a `STALE_TURN` with its notice and
  resync (S002, S004, S005).
- **I003-PLAY-PAGE**: rendered with real providers and MSW: the defaults; starting
  against Random posts the guest then the match with its body and reports the id;
  hot-seat money with Jacoby; a refusal shows its sentence; an invalid length shows its
  message without a request; the button is disabled while the request runs (F004).
- **I004-GAME-ROOM**: rendered with a real session over the fake socket: the status
  while connecting; the board and the players once events arrive; each decision kind's
  buttons send their command; the temporary list submits a play id; the notice shows and
  can be dismissed; 4404 and 4426 show their texts and the reload button calls
  `onReload`; the end of the match (F020, F021, E014).
- **I005-APP**: the whole app with a memory history, MSW and the fake socket: `/` shows
  the play page; starting a game navigates to `/matches/<id>`, loads the snapshot,
  connects and sends `hello` with its `seq`, and shows the room; a refused load (403,
  404) shows its page with a way back; an invalid id shows "No such match"; an unknown
  path shows "Page not found" (S001, F002, E015, E016).
- **I006-FULL-VALIDATION**: `make check` (with `check-types`), `npm --prefix frontend
  run build`, `make docs`, `make e2e` (BG-17's suite, natively) and `uv run pre-commit
  run --files <every changed file>` (S007).
- **I007-MANUAL-RUN**: `make api` and `make dev`; headless Chromium through Playwright
  starts a match against Random on the play page and plays several turns through the
  room; screenshots of both pages, kept in the session's scratchpad (S007).

**Test Data Requirements**

- **T001-PROTOCOL-FIXTURES**: `contracts/fixtures/protocol-messages.json` through
  `src/fixtures/protocol-fixtures.ts`; builders in `src/test/protocol-frames.ts` parse a
  fixture with the generated schema and change its `seq`, `turn_id` or ids.
- **T002-FAKE-SOCKET**: `src/test/fake-socket.ts`: a factory that records connections;
  each connection records the frames sent, and lets a test open it, deliver frames or
  text, and close it with a code.
- **T003-MANUAL-SCHEDULER**: `src/test/manual-scheduler.ts`: tasks run only when a test
  advances its time.
- **T004-MOCK-API**: `src/test/mock-api.ts`: an MSW server with handlers for the guest
  session, starting and loading a match, built from the fixtures, and failing on
  unhandled requests; `src/test/render-app.tsx` renders with fresh providers.

## Risk Assessment

- **R001-STALE-FLAGS-AFTER-RACES**: a lost catch-up could leave the resync flag set and
  hide a later gap. Impact medium, probability low. Mitigation: the flag clears on
  presence (sent after every `hello`) and on every new connection (E009).
- **R002-RECONNECT-LOOPS**: a server that accepts then fails at once could make the
  client reconnect every half second. Impact low, probability low. Mitigation: the
  attempt count resets only after a valid frame; 4403, 4404 and 4426 stop for good.
- **R003-ORIGIN-REFUSAL-LOOKS-LIKE-A-DROP**: a misconfigured origin is 1006 to the
  browser, so the client retries forever, capped at 30 s. Impact medium (a deployment
  that never connects), probability low. Mitigation: the status says it is
  reconnecting; the handshake page names the cause; BG-29 sets the origins.
- **R004-IN-MEMORY-SERVER**: in M2 a server restart forgets every session and match; the
  room then renews its guest and is refused (4404 or 4403). Impact low (development),
  probability certain with `make api --reload`. Mitigation: the refusal's text, and a
  way back to a new game.
- **R005-QUERY-TYPES-AND-DEPRECATIONS**: the generated Query options do not type-check
  with `useQuery` or `queryClient.query` under `exactOptionalPropertyTypes`, and
  `fetchQuery`/`ensureQueryData` are deprecated in 5.108. Impact low, probability
  certain. Mitigation: `definedQueryOptions` (Q005), `queryClient.query` everywhere.
- **R006-DEV-PROXY-ADDRESS**: `make api` listens on 127.0.0.1 only, and a proxy that
  resolves `localhost` to `::1` first would fail. Impact medium, probability low (Node's
  automatic address family selection tries both). Mitigation: checked in the manual run;
  `BG_DEV_API_URL` overrides the target.
- **R007-PARALLEL-SHARED-FILES**: BG-32 and BG-35 may touch the `Makefile`, `AGENTS.md`
  or the knowledge pages. Impact low, probability medium. Mitigation: one-line, additive
  edits, listed in the plan.
- **R008-MSW-MAJOR**: MSW 3 is out; MSW 2 receives few updates. Impact low (a dev
  dependency), probability certain. Mitigation: the move to 3 is mechanical (imports from
  `msw/http`, `onUnhandledRequest` renamed); a Dependabot pull request can do it (Q001).

## Open Questions

Every question is decided; the decisions are recorded for review and for BG-27 to BG-30.

### Q001-PACKAGES-AND-VERSIONS
**Question:** Which packages, at which versions?

**Decision:** installed with `--save-exact --min-release-age=14`:

| Package | Version | Released | Why |
|---|---|---|---|
| `@tanstack/react-router` | 1.171.0 | 2026-12-05 | runtime: the routes (1.172.x is too young) |
| `zustand` | 5.1.0 | 2026-11-06 | runtime: the vanilla stores (5.1.1 is too young) |
| `msw` | 2.15.0 | 2026-07-08 | dev: REST at the network edge in component and app tests |

The router brings `@tanstack/router-core` 1.172.0, `@tanstack/history` 1.162.5,
`@tanstack/react-store` 0.11.4, `@tanstack/store` 0.11.3, `isbot`, `cookie-es`,
`seroval`, `seroval-plugins` and `use-sync-external-store`, the youngest released on
2026-12-09; MSW brings 43 dev packages, the youngest on 2026-12-05. No UUID package: a
generator of 30 lines on the Web Crypto API (Q008).

**Rationale:** the approved stack names TanStack Router, Zustand vanilla stores and MSW 2.
MSW 3.0.10 (2026-12-08) is old enough and leaner (GraphQL becomes optional), but the
stack and the ticket name MSW 2, whose API the standards' examples use; the upgrade is
mechanical and belongs to a Dependabot pull request of its own (R008).

**Impact:** `package.json` and the lockfile; `npm audit` stays clean.

### Q002-ROUTES-AND-PAGES
**Question:** Which routes, and where does the old home page go?

**Decision:** code-based TanStack Router routes: `/` is the play page, with the new-game
form and, beside it, the old home page's board in the opening position as a preview;
`/matches/$matchId` is the game room; anything else is "Page not found". A top bar links
home ("Backgammon AI"), and the room's header has a "New game" link. The match id is
parsed in the route's `params.parse`
with `isMatchId`; an invalid one throws, and the route's error component says "No such
match". The room's loader returns `{ me, session }`.

**Rationale:** the fastest path to playing is the first page; a landing page with a hero
board is a later screen of the blueprint and can take `/` then. Three routes need no
file-based routing. Throwing an `Error` from `params.parse` keeps the lint rule
`only-throw-error` (TanStack Router's `notFound()` is not an `Error`) and reaches the
route's error component, as a spike showed.

**Impact:** BG-30's specs start at `/`; BG-29's server must answer client routes with
`index.html`.

### Q003-COMPOSITION-ROOT-AND-INJECTION
**Question:** Where are the services built, and how do components reach them?

**Decision:** `createAppContext(platform)` in `src/app` builds the `QueryClient`, the API
client and the `GameSessions` registry once; `main.tsx` passes `browserPlatform()`
(origin, location, browser socket factory, browser scheduler, `Math.random`), tests pass
fakes. The router's context carries all three to loaders and route components; React
context carries the query client (`QueryClientProvider`) and the API client
(`ApiClientProvider`) to features. Game sessions reach the room as a prop from its
route.

**Rationale:** TY712 and TZ421: services are created once, outside React, and injected;
features stay router-agnostic (the play page reports `onStarted`, the room gets its
session), so they are tested without a router.

**Impact:** F001, C017; the app test builds its own context.

### Q004-GUEST-SESSION-ON-FIRST-USE
**Question:** When is the guest session created, and how is it renewed?

**Decision:** lazily, by the first action that needs it: starting a match, or loading a
game room. A query (`["guest-session"]`, `staleTime: Infinity`) posts
`/api/v1/guest-sessions` and caches the user; renewing runs it again with `staleTime: 0`
(concurrent renewals share the request). REST calls refused with `NOT_AUTHENTICATED`
renew and retry once; the socket's 4401 renews before reconnecting.

**Rationale:** "created on first use" (AC 1): a visitor who only looks at the page creates
no user; the endpoint is safe to repeat (BG-23), and posting it is one request for both a
new and a returning visitor, where reading `/me` first would be two for a new one.

**Impact:** a guest whose session expired comes back as a new guest and is refused by its
old match (E016), which the room explains.

### Q005-API-CLIENT-ERRORS-AND-QUERY-TYPES
**Question:** How does the frontend call REST and handle its failures?

**Decision:** its own client instance with `baseUrl` set to the page's origin and no
`auth`; reads through the generated Query options wrapped by `definedQueryOptions` and
`queryClient.query`; writes through the SDK with `throwOnError`; every failure becomes an
`ApiError` (`refused` from a parsed `ErrorResponse`, `invalid-response` from a `ZodError`
or a mapper's `RangeError`, `unreachable` otherwise).

**Rationale:** Node's `Request` (jsdom tests) needs absolute URLs, and the page's origin
keeps requests same-origin in the browser, so the cookie goes along; an instance rather
than the generated singleton follows Q003. The generated client throws the error body as
it came; parsing it with `zErrorResponse` keeps TY405. The generated options' optional
`queryFn` fails `exactOptionalPropertyTypes` with `useQuery` and `query`, and
`fetchQuery`/`ensureQueryData` are deprecated in TanStack Query 5.108 (spike, R005).

**Impact:** C002 to C005; the play page and the loader show `describeApiError`.

### Q006-WSCLIENT-SHAPE
**Question:** What is `WsClient`'s interface?

**Decision:** a class per match: `connect(signal)`, `send(command, turnId)` resolving
with an outcome, `resync()`, typed `on(type, listener, { signal })` for `opened`,
`message`, `refusal` and `invalidFrame`, and a read-only Zustand store with the
connection status. Its options inject the URL, the socket factory, the scheduler,
`lastSeq`, `renewSession`, and optionally `random` and the command id source.

**Rationale:** the ticket's notes (classes for services, `AbortSignal`, typed events,
vanilla stores) and testability without real sockets or timers. The status is state, so
it is a store (TY712); frames are events, so they are emitted (TY503). Outcomes resolve
and never reject (TZ300).

**Impact:** C011; `GameSession` builds its client with its own `lastSeq`.

### Q007-RECONNECT-POLICY
**Question:** What does the client do after each close, and how long does it wait?

**Decision:** A016 and A015: 1013 at once; 4401 renew, then reconnect; 4403, 4404,
4426 and 1009 stop; anything else after `d/2 + random × d/2` with `d = min(30 s, 500 ms ×
2^attempt)`; a connection that delivers a valid frame resets the count. Aborting closes
with 1000 and stops.

**Rationale:** BG-24's table; equal jitter spreads reconnections after a server restart
without ever reconnecting at once; resetting only after a frame avoids a fast loop
against a server that accepts and then fails. 1009 means this page sent a frame the
server will not read: retrying would repeat it.

**Impact:** C008, U004, U010; the room's texts for each reason.

### Q008-COMMAND-IDS
**Question:** How are UUIDv7 command ids made without a package?

**Decision:** `createCommandId(nowMs, fillRandom)`: the 48-bit millisecond timestamp in
bytes 0 to 5, version 7 in the high nibble of byte 6, variant `10` in the high bits of
byte 8, random bits elsewhere, written as lower-case 8-4-4-4-12 text and branded with
`toCommandId`, which checks it against the contract's pattern. `randomCommandId` uses
`Date.now()` and `crypto.getRandomValues`.

**Rationale:** RFC 9562's layout is a few lines of code; the brand's check ties the
generator to the server's rule; ids sort by time, as ADR-005 wants.

**Impact:** U002; injected in tests for readable ids.

### Q009-PENDING-COMMANDS
**Question:** Which commands are resent, and when are they forgotten?

**Decision:** a command stays pending from `send` until an `ack` or `error` with its id.
Every open sends `hello` first, then every pending command in order, with the same id.
A stop for good (4403, 4404, 4426, 1009) settles them as `dropped`; an abort keeps them
for the next `connect` of the same client.

**Rationale:** the handshake page: unanswered commands are sent again with the same
`cmd_id`; duplicates are acknowledged, so resending is always safe; a 1012 answers
nothing. Keeping them across an abort means leaving and re-entering the room loses no
command.

**Impact:** U011, I002.

### Q010-GAME-SESSION-ORDERING
**Question:** How does `GameSession` keep the state in order, and which decision is
pending?

**Decision:** F015 and F016: `seq + 1` applies, at or below is ignored, beyond is a gap
that sends one `hello` until the catch-up answers (a contiguous event, a snapshot, the
presence after `hello`, or a new connection); a `snapshot` always replaces; REST
snapshots only move forward. A decision is pending only when its `turnId` is the
current `seq`; an event drops it; a new connection drops it.

**Rationale:** the handshake page's rules for events, snapshots and decisions; one
`hello` per gap avoids a storm; the server only sends current decisions and resends the
pending one after every `hello`.

**Impact:** C012, U013, U014, I002.

### Q011-ERRORS-AND-RESYNC
**Question:** What does the player see when a command is refused, and what happens next?

**Decision:** a notice with the code's sentence (`describeErrorCode`), shown until
dismissed or replaced, then a `hello` to resync, for every refusal except
`UNSUPPORTED_PROTOCOL_VERSION`, after which the server closes with 4426 and the room
offers a reload. An invalid frame gives a notice ("The server sent something this page
can't read…") with its issues, and no resync: replaying the same frame would fail again.
`STALE_TURN` reads "That came too late: the game had already moved on."

**Rationale:** AC 5; a resync after a refusal costs one catch-up and guarantees that the
board and the decision are the server's.

**Impact:** F018, U015, U017.

### Q012-DOMAIN-TYPES-AND-MAPPING
**Question:** Which domain types, and where?

**Decision:** read-only types in `src/shared/match/`, mapped from the parsed wire by
pure functions: camel-case fields, the five brands, the board's own types for positions,
dice and the cube, and the generated literal unions for closed sets. The mappers enforce
what the schemas cannot (L001). Node ids stay numbers: BG-27's `MoveGraph` decides
whether to brand them.

**Rationale:** TY107 and BG-25 Q008 (mapping lives in `src/shared`); the board domain
already defines positions and dice; a mapper that throws `RangeError` lets the frame
parser report it as an issue.

**Impact:** C006; BG-27 reads `Decision`, `PlayGraph` and `LegalPlay` from the session.

### Q013-GAME-ROOM-SHELL-AND-TEMPORARY-PLAY-LIST
**Question:** How much of the game room belongs here, and can a game be played before
BG-27?

**Decision:** a shell: title, players and presence, score, connection status, the board
(read-only), the last event in words, the decision's prompt and native buttons for the
non-play actions (resign offers three levels), the notice and the match's end. A play
decision lists its legal plays in notation as buttons (`LegalPlayList`), in a file of its
own marked temporary; BG-27 replaces it with the move input on the board and removes it.

**Rationale:** the ticket welcomes a temporary list that keeps the slice playable end to
end, provided it stays separate; listing the server's plays implements no rule (the
graph's plays are the legal ones).

**Impact:** F020, F021; BG-27 deletes `LegalPlayList.tsx` and its test.

### Q014-VIEWER-AND-HOT-SEAT
**Question:** Which side is at the bottom of the board?

**Decision:** the seat the player holds (`viewerOf`): White against Random; in hot-seat,
where the player holds both seats, White, until BG-27 decides the orientation (PRD
OQ-14).

**Rationale:** the server seats the player as White against Random; hot-seat
orientation is BG-27's acceptance criterion.

**Impact:** A012.

### Q015-DEV-PROXY-AND-RUNNING-BOTH
**Question:** How does a developer play locally?

**Decision:** Vite's dev server forwards `/api` and `/ws` (with WebSocket upgrades) to
`http://localhost:8000`, or to `BG_DEV_API_URL` when it is set. `make dev` still serves
only the frontend; the documents say to run `make api` in a second terminal. No combined
target.

**Rationale:** two terminals keep each server's logs and reloads apart, and a combined
target would need job control that the Makefile does not have yet. The variable lets
BG-29 point the proxy at the app container, and lets a developer use another port when
8000 is taken.

**Impact:** `vite.config.ts`; the `dev` help text; the daily-workflow page and the
README.

### Q016-TEST-STRATEGY
**Question:** How are the network and time faked?

**Decision:** services take a fake socket factory and a manual scheduler (no MSW for the
socket); REST goes through MSW 2 in the REST helpers', features' and app's tests, with
`onUnhandledRequest: "error"` and responses built from the golden fixtures; a fresh
`QueryClient` per test without retries; `window.scrollTo` (which jsdom lacks and the
router calls) is a platform shim in `src/test/setup.ts`.

**Rationale:** TY604 and TY741: mock only the edges, render with real providers and real
stores; MSW exercises the generated client, its Zod validation and Query together.

**Impact:** `src/test/` gains the fakes, the mock API and a render helper.

### Q017-COVERAGE-GATES
**Question:** Which gate for `src/features`?

**Decision:** `src/features/**` at 80% of lines and functions, like `src/shared` counts
lines and functions only (the React Compiler adds branches to components).

**Rationale:** AGENTS.md's gate, and the reason BG-15 gave for `src/shared`.

**Impact:** `vite.config.ts`.

### Q018-DOCS
**Question:** Which documents change?

**Decision:** `frontend/README.md` (stack, layering, routes and providers, playing
locally, the session layer with its reconnect table, the game room shell, testing the
network edge, coverage); the daily-workflow page (`make dev` and `make api` together);
the handshake page (a short section on the browser's client); `AGENTS.md` (the `make
dev` comment); the `Makefile`'s help text for `dev`.

**Rationale:** the DoD names TSDoc on `WsClient` and `GameSession` and the frontend docs
page; the other pages said the API "arrives in M2".

**Impact:** `make docs` builds the mirrored pages with warnings as errors.

### Q019-BUNDLE-SPLIT
**Question:** The approved stack's libraries (TanStack Router and Query) and the
generated client take the single chunk from 350 kB to 508 kB (160 kB gzipped), past
Vite's 500 kB warning. Raise the limit, split the routes, or split the libraries?

**Decision:** split the libraries with Rolldown's `codeSplitting` groups: React (218 kB),
the other libraries (193 kB) and the app (97 kB), plus a small runtime. No limit is
raised.

**Rationale:** the libraries change less often than the app, so their chunks stay cached
across releases; lazy routes would move only the features' few kilobytes, since the
libraries are shared. Performance budgets arrive in M6 (ADR-008 already names
`zod/mini` as a fallback).

**Impact:** `vite.config.ts` (`build.rolldownOptions`); the dev server and the tests are
unchanged.
