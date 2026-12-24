# Implementation Plan: WebSocket match channel with reconnect and idempotent commands

**File:** `.knowledge/artifacts/tickets/BG-24/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-24/spec.md`
**Task ID:** BG-24
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `ft/BG-24-websocket-match-channel` for the
owner's review

---

## Progress Summary

**Status:** Every P### step and K### checkpoint is done; the commit points wait for the
review, and will be squashed into a single BG-24 commit
**Last Updated:** 2026-12-24
**Completed Steps:** 21 / 21

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-24-websocket-match-channel`, created from `main` at `36a6b39` ("feat(server):
  merge the MatchSession actor and seat orchestration (BG-22) (#36)").
- `uv sync` and `npm ci --prefix frontend` (`make check` runs the frontend checks too).
- New packages come from PyPI and were released at least 14 days before 2026-12-24,
  transitive ones included (spec D004).
- BG-25 (`export-contracts`, `contracts/openapi.json`, CI), BG-18 (workflows, `Makefile`,
  docs) and BG-31 (`backend/ai/`) run in parallel: this ticket stays out of `frontend/`,
  `backend/ai/` and `.github/`, and every shared edit is small and additive (spec D005).

**Open questions (from spec Q###)**
- All decided in the spec. Q003 (no browser origin by default in production), Q004 (no
  REST Origin check before ADR-010), Q006 (the close codes), Q011 (stale decisions are
  dropped) and Q012 (overflow closes with 1013) deserve the owner's confirmation.

**Risks (from spec R###)**
- **R001-WHOLE-LOG-FOLD**: measured in P021.
- **R002-UVICORN-DEFAULTS**: the frame bound of P013.
- **R003-TEST-CLIENT-CANCELLATION**: synchronous leave (P013), bounded reads (P015).
- **R004-PRODUCTION-ORIGINS**: logged refusals (P014), documents (P020).
- **R005-PARALLEL-MERGE**: additive edits, listed in P003, P004, P018 and P020.
- **R006-ORDER-OF-ANSWERS**: order-tolerant tests (P016, P019), documents (P020).
- **R008-LARGE-DECISIONS**: measured before the spec (12 ms, 268 KiB to 15 KiB).

## 1. Implementation Strategy

- **Inside out, test first (Y415).** The dependency and the import contract; the
  settings; the application's two use cases; the pure parts of the socket (origins,
  commands and answers); the feed; the connection; the hub and the route; the test rig
  and the `TestClient` scenarios; the scripted match; the composition root; the
  properties and the state machine; the documents; the full validation and a manual run
  against `make api`.
- **Constraints.** ADR-002 (a thin delivery layer over use cases; only `main` wires;
  `api` imports no adapter), ADR-004 (events after the commit; the engine folds),
  ADR-005 (the endpoint, `hello`, replay or snapshot, ids, one writer, in-process
  fan-out).
- **No commits.** Everything stays uncommitted for the owner's review; the commit points
  below are squashed into a single BG-24 commit after review.

## 1b. Related Documentation (Optional)

- Spec: `.knowledge/artifacts/tickets/BG-24/spec.md`
- Ticket: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-02-PLAYABLE-SLICE.md`
  (BG-24; BG-26 and BG-30 for the consumers)
- ADRs: `ADR-002-layering-and-package-boundaries.md`,
  `ADR-004-event-sourced-match-decider.md`, `ADR-005-real-time-protocol.md`
- BG-19's spec (Q003, Q016, Q018, N008, R003), BG-21's (Q016), BG-22's (Q003, Q005,
  Q006, Q012, Q018), BG-23's (Q019, R006)
- Similar code: `backend/server/src/backgammon_server/application/match_session.py` (an
  actor with an error boundary), `backend/server/tests/server_sessions.py` (the rig and
  `eventually`), `backend/server/tests/server_api.py` (`TestClient` helpers)

## 2. Requirements Traceability

- **F001-WEBSOCKET-LIBRARY**: P003
- **F018-IMPORT-CONTRACT**: P004
- **F002-ALLOWED-ORIGINS**: P005
- **F016-USE-CASES**: P006, P007, P008, P009
- **F004-ORIGIN-CHECK**: P010 (the check), P014 (the handshake)
- **F012-COMMANDS**, **F007-FRAMES** (the answers): P011; (the reader): P013
- **F009-CATCH-UP**, **F010-LIVE-EVENTS**, **F011-DECISIONS**: P012 (the feed), P014
  (routing)
- **F008-HELLO**, **F014-SEND-QUEUE**, **F015-SHUTDOWN**: P013, P014
- **F005-AUTHENTICATION**, **F006-AUTHORIZATION**, **F013-PRESENCE**: P014
- **F003-ENDPOINT**: P015
- **F017-COMPOSITION-ROOT**: P018
- **F019-DOCS**: P020
- **N001** to **N009**: P004 (boundaries), every step (types, docstrings, security),
  P019 (CI time), P021 (coverage, determinism, the full check)
- **E001** to **E023**: the U- and I-tests named in each step
- **Deferred** (spec Out of Scope): spectators, the lobby and the bot channel (M3, M4),
  REST Origin checks (ADR-010), rate limits, the frontend (BG-26), Compose (BG-29), the
  browser tests (BG-30)

## 2b. Testing Strategy (High-Level)

- Every step starts with failing tests (Y415).
- The use cases are tested over BG-21's in-memory database; the pure parts of `api/` on
  their own; the feed, the connection and the hub with the real use cases and, where a
  socket must stall, a fake socket (Z303 allows a fake at the edge).
- The socket is tested end to end through Starlette's `TestClient`, one client per test
  in a `with` block, every frame parsed with the protocol (spec Q019).
- Two properties and a state machine (Y414), scaled to the Hypothesis profile.
- Checkpoints: K001 after the application, K002 after the parts of `api/`, K003 after the
  integration and properties, K004 at the end.

## 3. Implementation Steps (P###)

### Work Package: Set-up

- [x] **P001-BRANCH-AND-INSTALL**: create the branch and install the workspace
  - **Purpose**: a clean branch from `main` with every tool installed
  - **What to do**: `git switch -c ft/BG-24-websocket-match-channel`;
    `git log --oneline -2`; `uv sync`; `npm ci --prefix frontend`
  - **Implements**: D005
  - **Files affected**: none
  - **Code quality**: **Follows**: `AGENTS.md` (public registries only)
  - **Dependencies**: none
  - **Validation**: the top commit is `36a6b39`; both installs succeed

- [x] **P002-SPEC-AND-PLAN**: write the spec and this plan
  - **Purpose**: the design and the ordered steps, before any code
  - **Implements**: all S###
  - **Files affected**: **W001**, **W002**
  - **Code quality**: **Follows**: `.claude/skills/spec/SKILL.md`,
    `.claude/skills/plan/SKILL.md`
  - **Dependencies**: P001
  - **Validation**: every S### and F### maps to a step (section 2)

### Work Package: Package, contract and settings

- [x] **P003-DEPENDENCY**: `websockets` for uvicorn
  - **Purpose**: let uvicorn serve WebSockets (spec Q001)
  - **What to do**: check `upload_time` of `websockets` 17.4 on PyPI; test first: the
    server's runtime dependencies include `websockets`;
    `uv add --package backgammon-server "websockets>=17.4,<18"`; add `websockets` to
    deptry's DEP002 ignores with a comment
  - **Interface/contract notes**: no module imports it (F018)
  - **Implements**: F001, D004
  - **Files affected**: **W003**, **W004**, **W005**
  - **Code quality**: **Follows**: Y103 (uvicorn picks the implementation)
  - **Dependencies**: P002
  - **Validation**: U002; `uv lock --check`; `(cd backend/server && uv run deptry src)`

- [x] **P004-IMPORT-CONTRACT**: no WebSocket library in the server's code
  - **Purpose**: the app speaks ASGI only (spec F018)
  - **What to do**: append a forbidden contract after the existing ones:
    `backgammon_server` may not import `websockets` or `wsproto`
  - **Implements**: F018, N001
  - **Files affected**: **W006**
  - **Code quality**: **Follows**: ADR-002 (enforced boundaries)
  - **Dependencies**: P003
  - **Validation**: `uv run lint-imports` (12 contracts kept)

- [x] **P005-SETTINGS**: `BG_ALLOWED_ORIGINS`
  - **Purpose**: the allowlist the handshake checks (spec Q003)
  - **What to do**: tests first (U001); `Settings.allowed_origins`, the splitting and
    canonical validators, the default by environment, `DEVELOPMENT_ORIGINS`; the
    module's docstring
  - **Interface/contract notes**: V001; `tuple[str, ...]`; an invalid entry raises
    `SettingsError` naming the variable
  - **Implements**: F002, C001, M005, V001
  - **Files affected**: **W007**, **W008**
  - **Code quality**: **Follows**: Y314, PY107, PY400; **Avoids**: PZ201
  - **Dependencies**: P002
  - **Validation**: U001; `uv run pytest backend/server/tests/test_settings.py -q`

### Work Package: Application

- [x] **P006-LOAD-PLAYERS**: one way to read a match's players
  - **Purpose**: share `GetMatchSnapshot`'s player reading with the new use cases
  - **What to do**: `load_players(uow, record)` in `loading.py`, tested with a missing
    user; `GetMatchSnapshot` uses it; its tests stay green
  - **Implements**: F016, C004, A013
  - **Files affected**: **W009**, **W010**, **W011**
  - **Code quality**: **Follows**: Y100, Y107; **Avoids**: Z101 (no duplicate helper)
  - **Dependencies**: P002
  - **Validation**: `uv run pytest backend/server -q -k "loading or snapshot"`

- [x] **P007-GET-PARTICIPATION**: a participant's place in a match
  - **Purpose**: the socket's authorisation and the players for presence (spec Q009)
  - **What to do**: tests first (U003); `Participation`, `GetParticipation`
  - **Interface/contract notes**: A010; raises `MatchNotFoundError`,
    `NotAParticipantError`, `UserNotFoundError`
  - **Implements**: F006, F016, C002, M002
  - **Files affected**: **W012**, **W013**
  - **Code quality**: **Follows**: Y100, Y103, PY301; **Avoids**: Z200
  - **Dependencies**: P006
  - **Validation**: U003

- [x] **P008-CATCH-UP**: what a participant missed
  - **Purpose**: replay or snapshot, decided by the application (spec Q009, L005)
  - **What to do**: tests first (U004); `FoldedEvent`, `MissedEvents`, `fold_events`,
    `CatchUp`
  - **Interface/contract notes**: A011, A012; `ValueError` for negative arguments
  - **Implements**: F009, F016, C003, M003
  - **Files affected**: **W014**, **W015**
  - **Code quality**: **Follows**: Y100, PY302, PY301; **Avoids**: Z203
  - **Dependencies**: P006
  - **Validation**: U004

- [x] **P009-APPLICATION-EXPORTS**: the layer's public names
  - **Purpose**: one import path for `api/` and the composition root
  - **What to do**: export the new names from `application/__init__.py`; list the new
    modules and values in `test_package.py`
  - **Implements**: F016
  - **Files affected**: **W016**, **W005**
  - **Code quality**: **Follows**: PY201
  - **Dependencies**: P007, P008
  - **Validation**: U002; K001

### Work Package: The socket's parts

- [x] **P010-PATHS-AND-ORIGINS**: where the channel lives, and who may open it
  - **Purpose**: the route's path and the origin check (spec F004)
  - **What to do**: tests first (U005); `MATCH_CHANNEL_PATH`, `match_channel_path`;
    `admits_origin`
  - **Implements**: F004, C005, C006, A002
  - **Files affected**: **W017**, **W018**, **W019**
  - **Code quality**: **Follows**: Y314, PY302
  - **Dependencies**: P005
  - **Validation**: U005

- [x] **P011-COMMANDS-AND-ANSWERS**: frames to commands, outcomes to answers
  - **Purpose**: the socket's mapping tables (spec M006, M007)
  - **What to do**: tests first (U006, U007); `CommandMessage`, `turn_command`,
    `ack_message`, `error_message`, `invalid_frame_message`, `hello_first_message`,
    `unsupported_version_message`
  - **Implements**: F007, F008, F012, C007, A003, A004
  - **Files affected**: **W020**, **W021**
  - **Code quality**: **Follows**: Y222, PY107; **Avoids**: PZ103
  - **Dependencies**: P009
  - **Validation**: U006, U007

- [x] **P012-FEED**: one connection's view of its match's log
  - **Purpose**: a gap-free event stream and current decisions (spec Q010, Q011, L004)
  - **What to do**: tests first (U009) over the real `CatchUp` and the in-memory
    database; `REPLAY_LIMIT`, `MatchFeed`
  - **Implements**: F009, F010, F011, C008, A005
  - **Files affected**: **W022**, **W023**
  - **Code quality**: **Follows**: Y100, Y102; **Avoids**: Z102
  - **Dependencies**: P008, P011
  - **Validation**: U009

- [x] **P013-CONNECTION**: the reader, the sender and the queue between
  - **Purpose**: one socket's life (spec L002, L003, L007, Q012)
  - **What to do**: tests first (U011 and the reader's paths with a fake socket);
    `CloseCode`, `MAX_FRAME_SIZE`, `SEND_QUEUE_LIMIT`, `FrameSocket`, `ChannelHub`,
    `Connection`
  - **Interface/contract notes**: A006; leaving the hub is synchronous (R003)
  - **Implements**: F007, F008, F012, F014, C009, M001, M004
  - **Files affected**: **W024**, **W025**
  - **Code quality**: **Follows**: Y103, PY102, PY510; **Avoids**: PZ113, PZ203
  - **Dependencies**: P012
  - **Validation**: U011

- [x] **P014-CHANNELS**: the hub of match channels
  - **Purpose**: the handshake, routing and presence (spec L001, L006, Y221)
  - **What to do**: tests first (U008, U010); `ChannelUseCases`, `presence_of`,
    `MatchChannels`, `match_channel_router`
  - **Implements**: F004, F005, F006, F010, F011, F013, F015, C010, A007, A008, A014
  - **Files affected**: **W026**, **W027**
  - **Code quality**: **Follows**: Y221, Y103; **Avoids**: Z100, PZ201
  - **Dependencies**: P010, P013
  - **Validation**: U008, U010

- [x] **P015-APP-AND-RIG**: the route in the app, and the test rig
  - **Purpose**: `create_api` serves the socket; tests get a wired server
  - **What to do**: `create_api(..., channels=None)`; export the new names from
    `api/__init__.py`; list the modules in `test_api_package.py`; write
    `server_sockets.py` (`SocketRig`, `Peer`, command builders, a two-person match)
  - **Implements**: F003, C011, C015
  - **Files affected**: **W028**, **W029**, **W030**, **W031**
  - **Code quality**: **Follows**: Y103, Y412, PY201
  - **Dependencies**: P014
  - **Validation**: U002; K002

### Work Package: Integration

- [x] **P016-SOCKET-SCENARIOS**: the socket through `TestClient`
  - **Purpose**: every acceptance criterion end to end
  - **What to do**: I001 to I012 and I015 in `test_match_socket.py`, red then green
  - **Implements**: S001 to S008; E001 to E023
  - **Files affected**: **W032**
  - **Code quality**: **Follows**: Y406, Y404; **Avoids**: Z300
  - **Dependencies**: P015
  - **Validation**: I001 to I012, I015

- [x] **P017-SCRIPTED-MATCH**: a match against Random over the socket
  - **Purpose**: the whole loop with seeded dice and an in-process agent
  - **What to do**: I013 in `test_socket_matches.py`
  - **Implements**: S003, S009
  - **Files affected**: **W033**
  - **Code quality**: **Follows**: Y406
  - **Dependencies**: P016
  - **Validation**: I013

- [x] **P018-COMPOSITION-ROOT**: wire the channels
  - **Purpose**: the real server serves the socket (spec Q018)
  - **What to do**: tests first (I014 in `test_create_app.py`); `Application` gains the
    two use cases; `build_application` builds them; `create_app` builds the hub,
    subscribes it, passes it and the allowlist, closes it in the lifespan
  - **Implements**: F017, C012
  - **Files affected**: **W034**, **W035**
  - **Code quality**: **Follows**: Y103 (wiring only)
  - **Dependencies**: P016
  - **Validation**: I014

- [x] **P019-PROPERTIES-AND-STATE-MACHINE**: Y414
  - **Purpose**: the catch-up and the feed under any input; reconnects at any point
  - **What to do**: U012, U013 and I016 in `test_socket_properties.py`; measure their
    time at the `dev` and `ci` profiles
  - **Implements**: F009, F010, F011, E017, N009
  - **Files affected**: **W036**
  - **Code quality**: **Follows**: Y414
  - **Dependencies**: P017
  - **Validation**: U012, U013, I016; K003

### Work Package: Documents and validation

- [x] **P020-DOCS**: the handshake page and the shared documents
  - **Purpose**: S010
  - **What to do**: rewrite `.knowledge/02-protocol/02-handshake-and-reconnect.md`; its
    index line; the REST page's settings row; `architecture.md` (the delivery layer, the
    turn flow's order); `AGENTS.md` (the setting); the server README
  - **Implements**: F019, C014
  - **Files affected**: **W037** to **W042**
  - **Code quality**: **Follows**: `.claude/rules/knowledge-docs.md`
  - **Dependencies**: P019
  - **Validation**: `make docs`

- [x] **P021-VALIDATION-AND-MANUAL-RUN**: everything CI runs, and the ticket's extras
  - **Purpose**: S011
  - **What to do**: `make check`; `make test-properties`; `make docs`;
    `uv run lint-imports`; pre-commit on every created or changed file; the server's
    tests three times; `make api` and a scratchpad script that plays a few turns against
    Random
  - **Implements**: S009, S011, N006, N007
  - **Files affected**: this plan
  - **Dependencies**: P020
  - **Validation**: K004

## 4. File Change Summary (W###)

- [x] **W001**: `.knowledge/artifacts/tickets/BG-24/spec.md` (create; P002)
- [x] **W002**: `.knowledge/artifacts/tickets/BG-24/plan.md` (create; every step)
- [x] **W003**: `backend/server/pyproject.toml` (modify: `websockets`, deptry; P003)
- [x] **W004**: `uv.lock` (modify; P003)
- [x] **W005**: `backend/server/tests/test_package.py` (modify; P003, P009)
- [x] **W006**: `pyproject.toml` (modify: one contract appended; P004)
- [x] **W007**: `backend/server/src/backgammon_server/infrastructure/settings.py`
  (modify; P005)
- [x] **W008**: `backend/server/tests/test_settings.py` (modify; P005)
- [x] **W009**: `backend/server/src/backgammon_server/application/loading.py` (modify;
  P006)
- [x] **W010**: `backend/server/src/backgammon_server/application/get_match_snapshot.py`
  (modify; P006)
- [x] **W011**: `backend/server/tests/test_loading.py` (modify; P006)
- [x] **W012**: `backend/server/src/backgammon_server/application/participation.py`
  (create; P007)
- [x] **W013**: `backend/server/tests/test_participation.py` (create; P007)
- [x] **W014**: `backend/server/src/backgammon_server/application/catch_up.py` (create;
  P008)
- [x] **W015**: `backend/server/tests/test_catch_up.py` (create; P008)
- [x] **W016**: `backend/server/src/backgammon_server/application/__init__.py` (modify;
  P009)
- [x] **W017**: `backend/server/src/backgammon_server/api/paths.py` (modify; P010)
- [x] **W018**: `backend/server/src/backgammon_server/api/origins.py` (create; P010)
- [x] **W019**: `backend/server/tests/test_api_origins.py` (create; P010)
- [x] **W020**: `backend/server/src/backgammon_server/api/commands.py` (create; P011)
- [x] **W021**: `backend/server/tests/test_api_commands.py` (create; P011)
- [x] **W022**: `backend/server/src/backgammon_server/api/feed.py` (create; P012)
- [x] **W023**: `backend/server/tests/test_api_feed.py` (create; P012)
- [x] **W024**: `backend/server/src/backgammon_server/api/connection.py` (create; P013)
- [x] **W025**: `backend/server/tests/test_api_connection.py` (create; P013)
- [x] **W026**: `backend/server/src/backgammon_server/api/channels.py` (create; P014)
- [x] **W027**: `backend/server/tests/test_api_channels.py` (create; P014)
- [x] **W028**: `backend/server/src/backgammon_server/api/app.py` (modify; P015)
- [x] **W029**: `backend/server/src/backgammon_server/api/__init__.py` (modify; P015)
- [x] **W030**: `backend/server/tests/test_api_package.py` (modify; P015)
- [x] **W031**: `backend/server/tests/server_sockets.py` (create; P015)
- [x] **W032**: `backend/server/tests/test_match_socket.py` (create; P016)
- [x] **W033**: `backend/server/tests/test_socket_matches.py` (create; P017)
- [x] **W034**: `backend/server/src/backgammon_server/main.py` (modify; P018)
- [x] **W035**: `backend/server/tests/test_create_app.py` (modify; P018)
- [x] **W036**: `backend/server/tests/test_socket_properties.py` (create; P019)
- [x] **W037**: `.knowledge/02-protocol/02-handshake-and-reconnect.md` (modify; P020)
- [x] **W038**: `.knowledge/02-protocol/index.md` (modify: one line; P020)
- [x] **W039**: `.knowledge/02-protocol/04-rest-api.md` (modify: one settings row, one
  sentence; P020)
- [x] **W040**: `.knowledge/artifacts/architecture/architecture.md` (modify: the delivery
  layer, the turn flow's order; P020)
- [x] **W041**: `AGENTS.md` (modify: one setting; P020)
- [x] **W042**: `backend/server/README.md` (modify; P020)

## 5. Integration Points (G###) (Optional)

- **G001-FRONTEND**: BG-26's `WsClient` connects to A001 with the cookie, sends `hello`
  with its last `seq`, retries on 1011, 1012 and 1013, renews the session on 4401, stops
  on 4403, 4404 and 4426, and resends unanswered commands with their `cmd_id`.
  **Contract**: A001, M001, M006. **Implemented in**: P013 to P016.
- **G002-CONTAINERS**: BG-29 sets `BG_ALLOWED_ORIGINS` (or `BG_ENV=development`) for the
  Compose stacks. **Contract**: F002. **Implemented in**: P005, P018.
- **G003-END-TO-END**: BG-30's reconnect and duplicate-command tests rely on E017 and
  S004. **Contract**: A001. **Implemented in**: P016, P019.
- **G004-CONTRACTS**: BG-25's exported document is unchanged by the socket (I015).
  **Implemented in**: P015, P016.

## 6. Testing Checkpoints (K###)

- [x] **K001-APPLICATION-GREEN**: the dependency, the settings and the use cases
  - **After step**: P009
  - **Run**: `uv run pytest backend/server -q`; `uv run mypy backend/server/src
    backend/server/tests`; `uv run lint-imports`
  - **Validates**: U001 to U004
- [x] **K002-PARTS-GREEN**: the socket's parts and the route
  - **After step**: P015
  - **Run**: as K001, plus `uv run ruff check backend/server`,
    `uv run ruff format --check backend/server`, `(cd backend/server && uv run deptry src)`
  - **Validates**: U005 to U011
- [x] **K003-INTEGRATION-AND-PROPERTIES-GREEN**: the socket end to end
  - **After step**: P019
  - **Run**: `make test-backend`; `HYPOTHESIS_PROFILE=ci uv run pytest backend/server -q`
  - **Validates**: I001 to I016, U012, U013
- [x] **K004-FULL-VALIDATION**: everything CI runs, and the ticket's extras
  - **After step**: P021
  - **Run**: `make check`; `make test-properties`; `make docs`; `uv run lint-imports`;
    `uv run pre-commit run --files <W001 to W042>`; the server's tests three times; the
    manual run
  - **Validates**: I017; S001 to S011

## 7. Commit Points (X###)

Commits wait for the owner: this run leaves every change uncommitted on
`ft/BG-24-websocket-match-channel`, and the owner commits one commit per ticket after
review.

- [ ] **X001-SPEC-AND-PLAN**: the spec and the plan (squashed into a single BG-24 commit
  after review)
  - **After step**: P002
  - **Includes files**: W001, W002
  - **Message template**: `docs: add the BG-24 spec and plan (BG-24)`
- [ ] **X002-DEPENDENCY-SETTINGS-AND-USE-CASES**: the package, the contract, the setting
  and the application (squashed into a single BG-24 commit after review)
  - **After step**: P009
  - **Includes files**: W003 to W016
  - **Message template**: `feat(server): add the catch-up and participation use cases (BG-24)`
- [ ] **X003-SOCKET**: the socket's parts, the route and its tests (squashed into a
  single BG-24 commit after review)
  - **After step**: P017
  - **Includes files**: W017 to W033
  - **Message template**: `feat(server): serve the WebSocket match channel (BG-24)`
- [ ] **X004-COMPOSITION-AND-PROPERTIES**: the wiring and the properties (squashed into
  a single BG-24 commit after review)
  - **After step**: P019
  - **Includes files**: W034 to W036
  - **Message template**: `feat(server): wire the match channels into the app (BG-24)`
- [ ] **X005-DOCS**: the handshake page and the shared documents (squashed into a single
  BG-24 commit after review)
  - **After step**: P020
  - **Includes files**: W037 to W042
  - **Message template**: `docs: document the WebSocket match channel (BG-24)`

Suggested message for the single commit:
`feat(server): add the WebSocket match channel with reconnect and idempotent commands (BG-24)`.

## 8. Final Validation & Acceptance

- Functional validation: F001 to F019 (K001 to K003)
- Non-functional validation: N001 to N009 (K004, review)
- Edge cases: E001 to E023 (the U- and I-tests listed in each step)
- Manual testing: P021 (`make api` and a scratchpad client playing against Random)
- Acceptance criteria: S001 to S011

## 9. Rollback Plan

- Safe stop points: X001 to X005 (each leaves a green tree)
- Revert procedure: the work is uncommitted, so discard the BG-24 changes on the branch
  and run `uv sync`; after the squash commit, revert that single commit and run
  `uv sync` to drop `websockets` from the environment

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- **No "client gone" flag (L007).** The first version skipped the close for a client
  that had left; closing a gone socket is now simply suppressed (Starlette raises
  `WebSocketDisconnect`, or `WebSocketDisconnected` after a close), which needs no state
  and no race between the reader's disconnect and an abort. The spec says so.
- **`ConnectionPorts` (C009).** The connection's collaborators made a seven-argument
  constructor (PLR0913); like BG-22's `SessionPorts`, those every connection shares now
  travel in one frozen value that the hub builds once.
- **A refused `hello` keeps the reader alive (Q008).** The first version stopped the
  reader after queuing the error and the close, which ended the connection before the
  sender had sent either (a `TestClient` test timed out on it). The reader now ignores
  later frames until the sender has closed; a fake-socket test pins it.
- **Origin refusals are warnings (Q003).** The spec said "at info", but the default
  logging shows warnings only: the manual run showed uvicorn's `403` line and nothing of
  the app. A deployment that forgot its origin now sees why.
- **`RuntimeError` instead of `assert` in the feed.** ruff's S101 forbids `assert` in
  the sources: a feed asked for events before its first catch-up raises, and a test
  pins it.
- **The REST page's `ready` sentence (W039).** Since BG-22, a bot match's first game
  starts when its session is built, not on `ready`; one sentence of `04-rest-api.md`
  says so now, next to the new settings row.

## Lessons Learned

- **`asyncio.gather` loses a cancellation's identity.** Awaiting `gather` on tasks it had
  just cancelled, while its own task was being cancelled, made the connection raise its
  children's `CancelledError` instead of its own. anyio's cancel scope, which
  `TestClient` uses to stop a socket's app, recognises its cancellation by its message,
  so it let the error through, and leaving a socket's `with` block failed with
  `CancelledError`. A pure-Python task subclass that logs every `cancel()` found it;
  `asyncio.wait` keeps the outer cancellation intact.
- **`TestClient` cancels a socket's app as soon as the test leaves it.** Cleanup that
  awaits may be cut short, so leaving the hub is synchronous and runs first; the presence
  tests that watch a departure pass in every run.
- **`TestClient` sockets never stall and never time out.** Their sends go to an unbounded
  stream, so overflow is tested on a fake socket; their `receive()` waits forever, so
  `Peer` reads through the socket's portal with a 10 s bound, which only a failing test
  reaches.
- **Secure cookies travel over `wss://` only**: the production test opens
  `wss://testserver/...`.
- **A decision belongs to its connection.** The state machine found that a client must
  forget its pending decision when it reconnects and wait for the one the new connection
  sends again; otherwise it acts while that decision is still on its way. BG-26's
  `WsClient` should do the same.
- **mypy narrows a `match` wildcard** to the union members left: the last arm of the
  command mapping reads a field only `offer_resign` has, so a new message without its
  own case fails the type check, and no branch is left that coverage cannot reach.
- **The delivery layer's contract forbids `uuid` even for annotations**: the protocol's
  `CommandId` types the command ids instead.
- **Explicit command numbers collided with the helper's counter**, which now starts at
  `0x100000`.

## Key Decisions and Deviations From Plan

- **`server_sockets.py` started early** (P008, for `play_on`) and grew with P015 to P019:
  the rig, `Peer`, the message builders, `ClientView` and `play_to_the_end`.
- **The hub's tests** (`test_api_channels.py`) cover `presence_of`, what reaches a match
  nobody follows and a failed handshake; routing between connections is shown end to end
  by `test_match_socket.py` (I009, I010), with probes for what must not arrive.
- **A failed command** is tested with 100 tied opening rolls, the one failure the real use
  case can raise; it is answered `INTERNAL_ERROR` and logged.
- **The scripted match** runs three seeds of a 3-point match, doubling once; the
  composition root plays one 1-point match against the real bot in the real pool.

## Validation Results

All commands ran on 2026-12-24 from the worktree, on `ft/BG-24-websocket-match-channel`.

| Command | Result |
|---|---|
| `make check` | Pass: ruff, formatting (301 files), 15 import contracts kept, deptry (engine, ai, protocol, server), mypy strict (engine 59 files, ai 21, protocol 31, server 96, the shared conftest), 2,969 backend tests at 100% line and branch coverage (4,649 statements, 886 branches; the engine at 100%), 1,184 frontend tests in 45 files, 170 context files |
| `make test-properties` | Pass: 2,969 tests at 2,000 examples per property, 133 s |
| `make docs` | Pass with warnings as errors; the handshake page, the delivery-layer section and the API reference of the new modules build |
| `uv run lint-imports` | 15 kept, 0 broken; a probe import of `websockets` in `api/health.py` broke the new contract, then was removed |
| `uv run pre-commit run --files <W001 to W042>` | Every hook passes on the 42 files |
| The server's tests, three times in a row | 783 passed each time, in 8.8 s, 5.7 s and 4.5 s (10 s, 6 s and 6 s of wall time; the first run shared the machine with `make test-properties`) |
| `HYPOTHESIS_PROFILE=ci uv run pytest backend/server -q` | 783 passed in 9.9 s |
| `uv lock --check` | The lock matches the requirements |
| PyPI `upload_time` of `websockets` 17.4 | 2026-10-30, 55 days before 2026-12-24; no dependencies of its own, and the only newly locked package |

- **The server package**: 783 tests, 158 of them new (doctests included): 127 in the ten
  new modules (`test_match_socket.py` 38, `test_api_commands.py` 28, `test_catch_up.py`
  13, `test_api_origins.py` 11, `test_api_channels.py` 9, `test_api_connection.py` 8,
  `test_api_feed.py` 8, `test_participation.py` 6, `test_socket_matches.py` 3,
  `test_socket_properties.py` 3), 29 in the test modules they extend (`test_settings.py`
  17, `test_package.py` 6, `test_create_app.py` 4, `test_loading.py` 2) and 2 doctests
  (`origins.py`, `channels.py`).
- **The properties at the `ci` profile**: the catch-up, 100 examples in 0.17 s (68%
  snapshots, 32% replays); the feed, 100 examples in 0.28 s; the state machine, 50
  examples of 20 steps in 0.9 s. Counted over a run of its size, the machine closed a
  socket right after sending a command 84 times: 78 of those commands had been applied
  and came back as duplicates, 6 were applied when sent again.
- **Measurements**: replaying 200 events takes 3.3 ms on a log of 300 events, 11 ms on
  1,000 and 34 ms on 3,000 (R001); the largest double's decision (837 nodes) takes about
  12 ms to build and travels as 15 KiB of 268 KiB (N008).
- **The manual run (P021)**: `make api` served `http://127.0.0.1:8000` with the
  development settings; a scratchpad script using the `websockets` client became a guest
  and started a 1-point match against Random over REST; a page from
  `https://evil.example` got HTTP 403 (uvicorn logged `connection rejected (403
  Forbidden)`); a socket without a cookie closed with 4401; from
  `http://localhost:3000` the socket negotiated `permessage-deflate;
  server_max_window_bits=12; client_max_window_bits=12`, replayed `match_created`, sent
  the presence (both online), then the game that the `hello` started (the bot opened with
  2-4 and played), and Alice rolled and played twice, each command acknowledged after its
  events, a play decision once arriving before the roll's `ack`; resending the first
  command got `duplicate: true`, a `roll` for turn 1 got `STALE_TURN`; a new connection
  with `last_seq` 9 replayed events 10 to 12, the presence and the decision of turn 12; a
  `hello` in version 2 got `UNSUPPORTED_PROTOCOL_VERSION`, then a close with 4426.
  SIGTERM to the reloader shut the app down cleanly.
