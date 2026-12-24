# Implementation Plan: REST API v1 and guest sessions

**File:** `.knowledge/artifacts/tickets/BG-23/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-23/spec.md`
**Task ID:** BG-23
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `ft/BG-23-rest-api-guest-sessions` for the
owner's review

---

## Progress Summary

**Status:** Every P### step and K### checkpoint is done; the commit points wait for the
review, and will be squashed into a single BG-23 commit
**Last Updated:** 2026-12-24
**Completed Steps:** 20 / 20

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-23-rest-api-guest-sessions`, created from `main` at `edaada5`
  ("feat(protocol): merge the wire protocol package (BG-19) (#30)").
- `uv sync` and `npm ci --prefix frontend` (`make check` runs the frontend checks too).
- New packages come from PyPI and were released at least 14 days before 2026-12-24,
  transitive ones included (spec Q017).
- BG-17 (`frontend/`), BG-22 (`application/`, `main.py`) and BG-31 (`backend/ai/`) run
  in parallel: this ticket stays in `api/`, `infrastructure/settings.py` and the
  composition root, and every shared edit is small and additive (spec D004).

**Open questions (from spec Q###)**
- All decided in the spec. Q003 (a repeated guest visit answers 200), Q005 (Secure as a
  setting, refused off in production), Q006 (no `pydantic-settings`), Q015 (a missing
  bot is 422) and Q017 (`httpx2` rather than `httpx`) deserve the owner's confirmation.

**Risks (from spec R###)**
- **R001-WEBKIT-SECURE-LOCALHOST**: the setting and the production guard (P005), the
  development values in `make api` (P016); BG-30 confirms.
- **R002-PARALLEL-SHARED-FILES**: additive edits, listed in P003, P004, P015, P016 and
  P018.
- **R003-YOUNG-RELEASES** and **R004-STARLETTE-TEST-CLIENT**: bounds, one constraint and
  `httpx2` (P003).
- **R005-FASTAPI-VALIDATION-MODE**: the property of P017.
- **R007-SPEC-VERSUS-FRAMEWORK**: the OpenAPI contract test (P013).

## 1. Implementation Strategy

- **Inside out, test first (Y415).** Packages and import contracts; the settings; the
  pure parts of `api/` (refusals, the cookie and principal resolution, the views); the
  app factory and the routes, each driven by `TestClient` tests over BG-21's harness;
  the OpenAPI contract; the composition root and `make api`; the properties; the
  documents; the full validation and a manual run on port 8000.
- **Constraints.** ADR-002 (a thin delivery layer; only `main` wires; the application
  knows neither FastAPI nor the protocol), ADR-005 (REST under `/api/v1`, the cookie the
  socket reuses), ADR-006 (the protocol's models are the only wire types; one OpenAPI
  document).
- **No commits.** Everything stays uncommitted for the owner's review; the commit points
  below are squashed into a single BG-23 commit after review.

## 1b. Related Documentation (Optional)

- Spec: `.knowledge/artifacts/tickets/BG-23/spec.md`
- Ticket: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-02-PLAYABLE-SLICE.md`
  (BG-23; BG-24 to BG-26, BG-29 and BG-30 for the consumers)
- ADRs: `ADR-002-layering-and-package-boundaries.md`, `ADR-005-real-time-protocol.md`,
  `ADR-006-contract-codegen.md`
- BG-21's spec (Q008, Q013 to Q015, Q021, Q022) and BG-19's spec (Q009, Q013, Q014,
  R002)
- Similar code: `backend/server/src/backgammon_server/application/__init__.py` (the
  package's public names), `backend/server/tests/server_harness.py` (the wired use
  cases), `backend/protocol/src/backgammon_protocol/mappers.py` (explicit vocabulary
  tables)

## 2. Requirements Traceability

- **F001-DEPENDENCIES**: P003
- **F017-IMPORT-CONTRACTS**: P004
- **F002-SETTINGS**: P005
- **F010-ERROR-MAPPING** (the table): P006; (the handlers): P009, P012
- **F003-SESSION-COOKIE**, **F004-PRINCIPAL-RESOLUTION**: P007
- **F011-WIRE-RESPONSES**, **F012-VIEWS**: P008
- **F014-APP-FACTORY**, **F005-HEALTH**: P009
- **F006-CREATE-GUEST-SESSION**, **F007-READ-ME**: P010
- **F008-START-MATCH**, **F009-LOAD-MATCH**: P011
- **F013-OPENAPI**: P013
- **F015-COMPOSITION-ROOT**: P015
- **F016-MAKE-TARGET**: P016
- **F018-DOCS**: P018
- **N001** to **N008**: P004 (layering), every step (types, security, a thin layer,
  docstrings), P017 (CI time), P019 (coverage and the full check)
- **E001** to **E013**: the U- and I-tests named in each step
- **Deferred** (spec Out of Scope): the socket and its Origin allowlist (BG-24), the
  exported contract and the client (BG-25), the frontend (BG-26), Docker (BG-29), the
  WebKit confirmation (BG-30), accounts and sign-out (M3), ratings (M4)

## 2b. Testing Strategy (High-Level)

- Every step starts with failing tests (Y415). Routes are tested with `TestClient`
  against `create_api` over BG-21's `Harness`: real use cases and in-memory database,
  manual clock, counting ids, scripted dice (Z303). Setup steps that call use cases
  directly run with `asyncio.run` (spec Q021).
- Unit tests cover the pure parts: the settings, the refusal table, the cookie and
  principal resolution, the views.
- One contract test pins the OpenAPI document (I007); two bounded Hypothesis properties
  check the request boundary (I009).
- Checkpoints: K001 after the pure parts, K002 after the routes, K003 after the
  composition root and the properties, K004 at the end.

## 3. Implementation Steps (P###)

### Work Package: Set-up

- [x] **P001-BRANCH-AND-INSTALL**: create the branch and install the workspace
  - **Purpose**: a clean branch from `main` with every tool installed
  - **What to do**: `git switch -c ft/BG-23-rest-api-guest-sessions`;
    `git log --oneline -2`; `uv sync`; `npm ci --prefix frontend`
  - **Implements**: D004
  - **Files affected**: none
  - **Code quality**: **Follows**: `AGENTS.md` (public registries only)
  - **Dependencies**: none
  - **Validation**: the top commit is `edaada5`; both installs succeed

- [x] **P002-SPEC-AND-PLAN**: write the spec and this plan
  - **Purpose**: the design and the ordered steps, before any code
  - **Implements**: all S###
  - **Files affected**: **W001**, **W002**
  - **Code quality**: **Follows**: `.claude/skills/spec/SKILL.md`,
    `.claude/skills/plan/SKILL.md`
  - **Dependencies**: P001
  - **Validation**: every S### and F### maps to a step (section 2)

### Work Package: Packages and contracts

- [x] **P003-DEPENDENCIES**: the new runtime and dev dependencies
  - **Purpose**: FastAPI, Starlette, uvicorn, Pydantic and the protocol for the server;
    httpx2 for the test client; nothing younger than 14 days
  - **What to do**:
    - change `test_the_engine_is_the_only_runtime_dependency` in `test_package.py` to
      check the runtime dependencies by name (U006), and see it fail;
    - add the uv constraint `opentelemetry-api<1.46.2` to the root `pyproject.toml`
      (shared, additive, commented);
    - `uv add --package backgammon-server backgammon-protocol "fastapi>=0.166.0,<0.167"
      "pydantic>=2.14" "starlette>=1.10.0,<1.11" "uvicorn>=0.56.0,<0.57"`;
    - `uv add --dev "httpx2>=2.18.1,<2.18.2"`;
    - comment the bounds; add the deptry `DEP002` ignore for uvicorn to the server's
      `pyproject.toml`;
    - check every locked version against its PyPI `upload_time`
  - **Interface/contract notes**: runtime names: `backgammon-engine`,
    `backgammon-protocol`, `fastapi`, `pydantic`, `starlette`, `uvicorn`
  - **Implements**: F001, C001, Q017
  - **Files affected**: **W003**, **W004**, **W005**, **W006**
  - **Code quality**: **Follows**: Y108 (only what is used); **Avoids**: Z113
  - **Dependencies**: P002
  - **Validation**: U006 (the dependency test); `uv lock --check`;
    `(cd backend/server && uv run deptry src)` once the code imports them (P009)

- [x] **P004-IMPORT-CONTRACTS**: the `api` package and its import contracts
  - **Purpose**: the delivery layer exists, and the tools keep it in its place
  - **What to do**:
    - create `api/__init__.py` with its docstring;
    - make the layers contract require `api`; add the three contracts of spec Q018 after
      the existing ones;
    - probe each new contract with a temporary import in an existing module, then remove
      it
  - **Implements**: F017, C013, S007
  - **Files affected**: **W004**, **W007**
  - **Code quality**: **Follows**: Y102, ADR-002; **Avoids**: Z101
  - **Dependencies**: P003
  - **Validation**: `uv run lint-imports` (11 kept); each probe breaks its contract

### Work Package: Settings

- [x] **P005-SETTINGS**: `BG_` settings over an injected environment
  - **Purpose**: the server's settings, secure by default
  - **What to do**: write `test_settings.py` (U001) and see it fail; write
    `infrastructure/settings.py`: `Environment`, `Settings`, `SettingsError`,
    `Settings.from_environ`
  - **Interface/contract notes**: A006; M001; V001, V002; L001
  - **Implements**: F002, C002, E012, Q005, Q006
  - **Files affected**: **W008**, **W009**
  - **Code quality**: **Follows**: Y103, PY107, PY502, PY513; **Avoids**: Z113, PZ201
  - **Dependencies**: P004
  - **Validation**: `uv run pytest backend/server/tests/test_settings.py -q`

### Work Package: The API's parts

- [x] **P006-REFUSAL-TABLE**: errors to statuses and codes
  - **Purpose**: one table for REST now and the socket's codes in BG-24
  - **What to do**: write `test_api_errors.py` (U002) and see it fail; write
    `api/errors.py`: `Refusal`, `INTERNAL_ERROR_MESSAGE`, `refusal_for`
  - **Interface/contract notes**: A012; M003, M004; L002
  - **Implements**: F010 (table), C004, Q008
  - **Files affected**: **W010**, **W011**
  - **Code quality**: **Follows**: PY302, PY501, PY513, Y404; **Avoids**: Z200
  - **Dependencies**: P004
  - **Validation**: `uv run pytest backend/server/tests/test_api_errors.py -q`

- [x] **P007-SESSIONS**: the cookie and principal resolution
  - **Purpose**: who stands behind a request, and the cookie that says so
  - **What to do**: write `test_api_sessions.py` (U003, U004) and see it fail; write
    `api/sessions.py`: `SESSION_COOKIE_NAME`, `SESSION_SCHEME`, `SessionCookie`,
    `cookie_max_age`, `authenticate`, `identify` and the two dependency builders
  - **Interface/contract notes**: A007 to A011; M002
  - **Implements**: F003, F004, C003, E001 to E003, Q004, Q007
  - **Files affected**: **W012**, **W013**
  - **Code quality**: **Follows**: PY204, Y103; **Avoids**: PZ115, Z205
  - **Dependencies**: P004
  - **Validation**: `uv run pytest backend/server/tests/test_api_sessions.py -q`

- [x] **P008-VIEWS**: application values to wire values
  - **Purpose**: the API never builds a wire value by hand
  - **What to do**: write `test_api_views.py` (U005) and see it fail; write
    `api/views.py`: `USER_KINDS`, `user_view`, `snapshot_view`, `new_match`,
    `wire_response`
  - **Interface/contract notes**: A014 to A017; L004
  - **Implements**: F011, F012, C005, Q009, Q013, Q014
  - **Files affected**: **W014**, **W015**
  - **Code quality**: **Follows**: PY302, PY111 (`assert_never`); **Avoids**: Z200
  - **Dependencies**: P004
  - **Validation**: `uv run pytest backend/server/tests/test_api_views.py -q`

### Work Package: Routes

- [x] **P009-APP-FACTORY-AND-HEALTH**: `create_api`, the handlers and the health check
  - **Purpose**: an app the tests can build over the harness, refusing with
    `ErrorResponse`s from the start
  - **What to do**: write `server_api.py` and `test_api_app.py` (I001; the 404 and 405
    of I006; the docs pages) and see them fail; write `api/app.py` (`RestUseCases`,
    `create_api`), `api/health.py` and `add_error_handlers` in `api/errors.py`
  - **Interface/contract notes**: A001, A013, A018, A019; L003, L005
  - **Implements**: F005, F010 (handlers), F014, C006, C009, C014, E010, Q012
  - **Files affected**: **W010**, **W016**, **W017**, **W018**, **W019**
  - **Code quality**: **Follows**: Y101, Y103, PY102; **Avoids**: PZ201
  - **Dependencies**: P006, P007, P008
  - **Validation**: `uv run pytest backend/server/tests/test_api_app.py -q`;
    `(cd backend/server && uv run deptry src)`

- [x] **P010-IDENTITY-ROUTES**: guest sessions and the current user
  - **Purpose**: a browser becomes a guest and finds out who it is
  - **What to do**: write `test_api_identity.py` (I002, I003) and see it fail; write
    `api/identity.py` and include its router in `create_api`
  - **Interface/contract notes**: A002, A003
  - **Implements**: F006, F007, C007, S001, S002, E001 to E004, Q003
  - **Files affected**: **W017**, **W020**, **W021**
  - **Code quality**: **Follows**: Y102 (no rule in a route); **Avoids**: Z200
  - **Dependencies**: P009
  - **Validation**: `uv run pytest backend/server/tests/test_api_identity.py -q`

- [x] **P011-MATCH-ROUTES**: start a match and load it
  - **Purpose**: the slice's two match endpoints over `StartMatch` and
    `GetMatchSnapshot`
  - **What to do**: write `test_api_matches.py` (I004, I005) and see it fail; write
    `api/matches.py` and include its router
  - **Interface/contract notes**: A004, A005; V004, V005
  - **Implements**: F008, F009, C008, E005 to E009, E013, Q013, Q015
  - **Files affected**: **W017**, **W022**, **W023**
  - **Code quality**: **Follows**: Y102, Y404; **Avoids**: Z200, Z300
  - **Dependencies**: P010
  - **Validation**: `uv run pytest backend/server/tests/test_api_matches.py -q`

- [x] **P012-FAILURES**: unexpected exceptions and corrupt data
  - **Purpose**: a failure answers 500 `INTERNAL_ERROR`, reveals nothing, and is logged
    once
  - **What to do**: add the 500 cases of I006 to `test_api_app.py` (a crashing use case;
    a seat whose user is gone) and see them fail; complete the handlers
  - **Implements**: F010, E011, N003
  - **Files affected**: **W010**, **W019**
  - **Code quality**: **Follows**: PY510, PY513; **Avoids**: Z200
  - **Dependencies**: P011
  - **Validation**: `uv run pytest backend/server/tests/test_api_app.py -q`

- [x] **P013-OPENAPI-CONTRACT**: the document BG-25 exports
  - **Purpose**: every endpoint, schema and the cookie scheme, as the client generator
    needs them
  - **What to do**: write `test_api_openapi.py` (I007) and see it fail; set the app's
    metadata, operation ids, tags, documented refusals and security
  - **Interface/contract notes**: M006; V003
  - **Implements**: F013, S005, Q010, Q011
  - **Files affected**: **W017**, **W018**, **W020**, **W022**, **W024**
  - **Code quality**: **Follows**: ADR-006; **Avoids**: Z200
  - **Dependencies**: P012
  - **Validation**: `uv run pytest backend/server/tests/test_api_openapi.py -q`

- [x] **P014-API-PACKAGE**: the layer's public names
  - **Purpose**: `backgammon_server.api` exports exactly its modules' public names
  - **What to do**: write `test_api_package.py` (U006) and see it fail; re-export the
    names in `api/__init__.py`
  - **Implements**: C010
  - **Files affected**: **W007**, **W025**
  - **Code quality**: **Follows**: PY200, PY201
  - **Dependencies**: P013
  - **Validation**: `uv run pytest backend/server/tests/test_api_package.py -q`

### Work Package: Composition root

- [x] **P015-CREATE-APP**: the factory uvicorn serves
  - **Purpose**: the settings, the server and the API wired in the composition root
  - **What to do**: write `test_create_app.py` (I008) and see it fail; append
    `create_app` to `main.py`, with its imports and `__all__` entry, and a paragraph of
    its docstring (shared with BG-22: additive)
  - **Interface/contract notes**: A020; L006
  - **Implements**: F015, C011, S006, Q012
  - **Files affected**: **W026**, **W027**
  - **Code quality**: **Follows**: Y103, ADR-002
  - **Dependencies**: P014, P005
  - **Validation**: `uv run pytest backend/server/tests/test_create_app.py -q`;
    `uv run lint-imports`

- [x] **P016-MAKE-API**: `make api`
  - **Purpose**: one command runs the API on port 8000 with reload
  - **What to do**: add the `api` target after `dev`, with its own `.PHONY` line and
    `help` text (shared, additive)
  - **Implements**: F016, C012, Q016
  - **Files affected**: **W028**
  - **Code quality**: **Follows**: `AGENTS.md` (the Makefile is the single entry point)
  - **Dependencies**: P015
  - **Validation**: `make help` lists it; P020 runs it

### Work Package: Properties

- [x] **P017-PROPERTIES**: the request boundary under Hypothesis
  - **Purpose**: any valid request starts the match it asks for; any body gets 201 or
    a typed 422, never anything else
  - **What to do**: write `test_api_properties.py` (I009) with a budget of a twentieth of
    the profile, at least 25 examples, and a module-scoped client
  - **Implements**: F008, V004, R005, Q021
  - **Files affected**: **W029**
  - **Code quality**: **Follows**: Y414; **Avoids**: PZ201 (no module-level client)
  - **Dependencies**: P015
  - **Validation**: `uv run pytest backend/server/tests/test_api_properties.py -q`;
    `HYPOTHESIS_PROFILE=ci uv run pytest backend/server/tests/test_api_properties.py -q`

### Work Package: Documents

- [x] **P018-DOCS**: the REST reference and the shared documents
  - **Purpose**: the API is documented where readers look for it
  - **What to do**: write `.knowledge/02-protocol/04-rest-api.md`; add it to the chapter
    index and the master index's description; link it from the message reference's REST
    section; add "The server's delivery layer" section and a `make api` bullet to
    `architecture.md`; update `AGENTS.md` (variables, port, target), the daily workflow's
    make table and the server README (all shared edits additive)
  - **Implements**: F018, C015, Q022, S008
  - **Files affected**: **W030** to **W037**
  - **Code quality**: **Follows**: `.claude/rules/knowledge-docs.md`
  - **Dependencies**: P017
  - **Validation**: `make docs`

### Work Package: Validation

- [x] **P019-FULL-VALIDATION**: everything CI runs, and the ticket's extras
  - **Purpose**: a green tree, ready for review
  - **What to do**: run K004's commands; fix anything they find
  - **Implements**: I011, S007, S008, N006
  - **Files affected**: any
  - **Dependencies**: P018
  - **Validation**: K004

- [x] **P020-MANUAL-SMOKE**: the API on port 8000
  - **Purpose**: see the real process answer, with a real cookie
  - **What to do**: start `make api` in the background; `curl` every endpoint on
    `http://localhost:8000` (the health check, a guest session with its cookie, `me`, a
    match started and loaded, the refusals); stop the server
  - **Implements**: I010, S003, S006
  - **Files affected**: this plan (the results)
  - **Dependencies**: P019
  - **Validation**: the statuses and bodies recorded below

## 4. File Change Summary (W###)

- [x] **W001**: `.knowledge/artifacts/tickets/BG-23/spec.md` (create; P002)
- [x] **W002**: `.knowledge/artifacts/tickets/BG-23/plan.md` (create; P002, every step)
- [x] **W003**: `backend/server/pyproject.toml` (modify: dependencies, sources, deptry;
  C001; P003)
- [x] **W004**: `pyproject.toml` (modify, shared: the uv constraint, the dev
  dependency, the layers contract and three new contracts; C001, C013; P003, P004)
- [x] **W005**: `uv.lock` (modify; P003)
- [x] **W006**: `backend/server/tests/test_package.py` (modify: the dependency test;
  U006; P003)
- [x] **W007**: `backend/server/src/backgammon_server/api/__init__.py` (create; C010;
  P004, P014)
- [x] **W008**: `.../infrastructure/settings.py` (create; C002, M001; P005)
- [x] **W009**: `backend/server/tests/test_settings.py` (create; U001; P005)
- [x] **W010**: `.../api/errors.py` (create; C004, M003, M004; P006, P009, P012)
- [x] **W011**: `backend/server/tests/test_api_errors.py` (create; U002; P006)
- [x] **W012**: `.../api/sessions.py` (create; C003, M002; P007)
- [x] **W013**: `backend/server/tests/test_api_sessions.py` (create; U003, U004; P007)
- [x] **W014**: `.../api/views.py` (create; C005; P008)
- [x] **W015**: `backend/server/tests/test_api_views.py` (create; U005; P008)
- [x] **W016**: `backend/server/tests/server_api.py` (create; C014; P009)
- [x] **W017**: `.../api/app.py` (create; C009, M005; P009 to P011, P013)
- [x] **W018**: `.../api/health.py` (create; C006; P009, P013)
- [x] **W019**: `backend/server/tests/test_api_app.py` (create; I001, I006; P009, P012)
- [x] **W020**: `.../api/identity.py` (create; C007; P010, P013)
- [x] **W021**: `backend/server/tests/test_api_identity.py` (create; I002, I003; P010)
- [x] **W022**: `.../api/matches.py` (create; C008; P011, P013)
- [x] **W023**: `backend/server/tests/test_api_matches.py` (create; I004, I005; P011)
- [x] **W024**: `backend/server/tests/test_api_openapi.py` (create; I007; P013)
- [x] **W025**: `backend/server/tests/test_api_package.py` (create; U006; P014)
- [x] **W026**: `.../main.py` (modify, shared with BG-22: `create_app`; C011; P015)
- [x] **W027**: `backend/server/tests/test_create_app.py` (create; I008; P015)
- [x] **W028**: `Makefile` (modify, shared: the `api` target; C012; P016)
- [x] **W029**: `backend/server/tests/test_api_properties.py` (create; I009; P017)
- [x] **W030**: `.knowledge/02-protocol/04-rest-api.md` (create; P018)
- [x] **W031**: `.knowledge/02-protocol/index.md` (modify: the new page; P018)
- [x] **W032**: `.knowledge/index.md` (modify: the chapter's description; P018)
- [x] **W033**: `.knowledge/02-protocol/03-message-reference.md` (modify: a link to the
  REST page; P018)
- [x] **W034**: `.knowledge/artifacts/architecture/architecture.md` (modify, shared: the
  delivery-layer section and a development bullet; P018)
- [x] **W035**: `AGENTS.md` (modify, shared: variables, port, target; P018)
- [x] **W036**: `.knowledge/00-getting-started/03-daily-workflow.md` (modify: the make
  table; P018)
- [x] **W037**: `backend/server/README.md` (modify: the delivery layer; P018)
- [x] **W038**: `.../api/paths.py` (create: the prefix and the paths the API names;
  C009; P009, P010)

## 5. Integration Points (G###) (Optional)

- **G001-WEBSOCKET**: BG-24 reads `SESSION_COOKIE_NAME` from the socket's cookies, calls
  `authenticate`, maps errors with `refusal_for` (codes only), and adds its router in
  `create_api`. **Contract**: A009, A012, A019. **Implemented in**: P006, P007, P009.
- **G002-CONTRACT-EXPORT**: BG-25 exports `create_app().openapi()` and merges the
  protocol's unions into `components`. **Contract**: M006. **Implemented in**: P013,
  P015.
- **G003-FRONTEND**: BG-26 calls A002 to A005 through the generated client, with the
  cookie sent by the browser. **Contract**: A001 to A005. **Implemented in**: P009 to
  P011.
- **G004-CONTAINERS**: BG-29 runs `uvicorn backgammon_server.main:create_app --factory
  --host 0.0.0.0 --port 8000` and probes A001; BG-30 sets the cookie variables for its
  stack. **Contract**: A001, A020, M001. **Implemented in**: P005, P009, P015.

## 6. Testing Checkpoints (K###)

- [x] **K001-PARTS-GREEN**: the settings and the pure parts of `api/`
  - **After step**: P008
  - **Run**: `uv run pytest backend/server -q`; `uv run mypy backend/server/src
    backend/server/tests`; `uv run lint-imports`
  - **Validates**: U001 to U005
- [x] **K002-ROUTES-GREEN**: the app, its routes, its failures and its document
  - **After step**: P014
  - **Run**: as K001, plus `uv run ruff check backend/server`,
    `uv run ruff format --check backend/server` and
    `(cd backend/server && uv run deptry src)`
  - **Validates**: U006, I001 to I007
- [x] **K003-COMPOSITION-AND-PROPERTIES-GREEN**: the factory and the properties
  - **After step**: P017
  - **Run**: `make test-backend`; `HYPOTHESIS_PROFILE=ci uv run pytest backend/server -q`
  - **Validates**: I008, I009
- [x] **K004-FULL-VALIDATION**: everything CI runs, and the ticket's extras
  - **After step**: P020
  - **Run**: `make check`; `make test-properties`; `make docs`; `uv run lint-imports`;
    `uv run pre-commit run --files <W001 to W037>`; the manual run of P020
  - **Validates**: I010, I011; S001 to S008

## 7. Commit Points (X###)

Commits wait for the owner: this run leaves every change uncommitted on
`ft/BG-23-rest-api-guest-sessions`, and the owner commits one commit per ticket after
review.

- [ ] **X001-SPEC-AND-PLAN**: the spec and the plan (squashed into a single BG-23 commit
  after review)
  - **After step**: P002
  - **Includes files**: W001, W002
  - **Message template**: `docs: add the BG-23 spec and plan (BG-23)`
- [ ] **X002-PACKAGES-SETTINGS-AND-PARTS**: the dependencies, the contracts, the
  settings and the pure parts of the API (squashed into a single BG-23 commit after
  review)
  - **After step**: P008
  - **Includes files**: W003 to W015
  - **Message template**: `feat(server): add the settings, sessions and error mapping of the API (BG-23)`
- [ ] **X003-ROUTES-AND-COMPOSITION-ROOT**: the app, its routes, its document, the
  factory, `make api` and the properties (squashed into a single BG-23 commit after
  review)
  - **After step**: P017
  - **Includes files**: W016 to W029, W038
  - **Message template**: `feat(server): serve the REST API v1 with guest sessions (BG-23)`
- [ ] **X004-DOCS**: the REST reference and the shared documents (squashed into a single
  BG-23 commit after review)
  - **After step**: P018
  - **Includes files**: W030 to W037
  - **Message template**: `docs: document the REST API v1 (BG-23)`

Suggested message for the single commit:
`feat(server): add the REST API v1 and guest sessions (BG-23)`.

## 8. Final Validation & Acceptance

- Functional validation: F001 to F018 (K001 to K003)
- Non-functional validation: N001 to N008 (K004, review)
- Edge cases: E001 to E013 (the U- and I-tests listed in each step)
- Manual testing: P020 (`make api` and `curl` on port 8000); browsing
  `http://localhost:8000/api/v1/docs`
- Acceptance criteria: S001 to S008

## 9. Rollback Plan

- Safe stop points: X001 to X004 (each leaves a green tree)
- Revert procedure: the work is uncommitted, so discard the BG-23 changes on the branch
  and run `uv sync`; after the squash commit, revert that single commit and run
  `uv sync` to drop the new packages from the environment

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- **`httpx2`, not `httpx` (spec Q017).** The guidance expected `httpx` for FastAPI's
  test client. Starlette 1.10's `TestClient` imports `httpx2` first and deprecates
  `httpx` with a `StarletteDeprecationWarning`, which `filterwarnings = ["error"]` turns
  into failures; `httpx2` 2.18.1 is the dev dependency, and the import contract on
  `infrastructure` forbids both names.
- **No `HEAD` on the health check.** FastAPI's routes accept only the methods they
  declare, so `HEAD /api/v1/health` is 405 with `Allow: GET`; Compose probes with `GET`.
- **Malformed JSON before authentication (E013).** FastAPI parses the body before it
  resolves dependencies, so an unauthenticated request with malformed JSON gets 422;
  with well-formed JSON it gets 401. The tests pin both.

## Lessons Learned

- FastAPI merges a route's `openapi_extra` into the operation and concatenates lists, so
  `{"security": [{}]}` added to the cookie scheme's requirement documents an optional
  session: `[{"SessionCookie": []}, {}]`.
- Declaring a route's 422 response stops FastAPI from adding `HTTPValidationError`, which
  keeps every refusal of the document an `ErrorResponse`.
- With the protocol's models, FastAPI's component schemas are identical to
  `json_schemas(ref_template="#/components/schemas/{model}")`, even with
  `separate_input_output_schemas` on; turning it off is a guard for later models.
- An endpoint defined inside a router factory shadows a factory parameter of the same
  name: `async def start_match` would have replaced the `start_match` use case in its own
  closure. Explicit `operation_id`s free the function names from the contract.
- Starlette's `ServerErrorMiddleware` sends the `Exception` handler's answer, then raises
  the exception again, so the ASGI server logs it; handlers of expected errors run in the
  `ExceptionMiddleware` and must log a 5xx themselves (PY510).
- `TestClient` on `https://testserver` sends Secure cookies back, as a browser on HTTPS
  does; on `http://testserver` it keeps them and never sends them, which a test pins.
- A property that only ever refuses tests one branch: Hypothesis statistics showed about
  1% of accepted bodies until valid requests joined the strategy (about 25% now).

## Key Decisions and Deviations From Plan

- **`api/paths.py`** (W038): the prefix, the documents' URLs, the guest-session path and
  `match_path()` live in a module of their own, so that the routers and the cookie's
  messages use them without importing `app.py`, which imports the routers.
- **Explicit operation ids** (spec F013, L005, Q011): set on each route instead of derived
  from function names (see Lessons Learned).
- **No `assert_never`** (spec L004, N002): `isinstance` narrowing and a test over every
  opponent of the wire keep the mappings exhaustive without a branch coverage cannot
  reach.
- **The handlers were written with the app factory (P009)**; P012's tests then pinned
  them, and a temporary mutation (no logging) showed the logging test fails without it.
- **`server_api.py`** grew with the steps: `store_session` and `parse_set_cookie` in
  P007, then the app and client builders and `sign_in` in P009.
- **The corrupt-data test** sits with the failures in `test_api_app.py` (I006), not in
  `test_api_matches.py`.

## Validation Results

All commands ran on 2026-12-24 from the worktree, on `ft/BG-23-rest-api-guest-sessions`.

| Command | Result |
|---|---|
| `make check` | Pass: ruff, formatting (237 files), 11 import contracts kept, deptry (engine, protocol, server), mypy strict (engine 59 files, protocol 31, server 67, the shared conftest), 2,472 backend tests at 100% line and branch coverage (3,307 statements, 614 branches; the engine at 100%), 1,131 frontend tests in 41 files, 170 context files |
| `make test-properties` | Pass: 2,472 tests at 2,000 examples per property, 94 s |
| `make docs` | Pass with warnings as errors; the REST page, the delivery-layer section and the API reference of `backgammon_server.api` build |
| `uv run lint-imports` | 11 kept, 0 broken; probes showed the three new contracts break on an import of `backgammon_server.api` from the package root, of `fastapi` from `infrastructure` and of `secrets` from `api` |
| `uv run pre-commit run --files <W001 to W038>` | Every hook passes on the 38 files |
| `HYPOTHESIS_PROFILE=ci uv run pytest backend/server -q` | 511 passed in about 1.5 s |
| `uv lock --check` | The lock matches the requirements |
| PyPI `upload_time` of every newly locked release | At least 14 days before 2026-12-24 (spec Q017); `httpx2-jsfetch` 1.0 (2026-08-07), locked for Emscripten only, too |

- **The server package**: 511 tests (167 new, doctests included), 100% line and branch
  coverage.
- **The properties (I009) at the `ci` profile**: 100 examples each in about 0.1 s; of
  the arbitrary bodies, about 21% start a match and 76% are refused (the rest are
  discarded by Hypothesis).
- **The manual run (P020)**: `make api` served `http://127.0.0.1:8000` with the
  development settings; `curl` got 200 for the health check; 201 and
  `bg_session=…; HttpOnly; Max-Age=2592000; Path=/; SameSite=lax` (no Secure, as
  development asks) for a guest session; 200 and the same guest for a second visit with
  the cookie; 200 for `me`, 401 without a cookie or with an unknown one; 201 with
  `Location` for a match against Random (the guest White, Random Black, `seq` 1,
  `game_over`) and for a hot-seat money session with Jacoby; 200 and the same snapshot
  from `Location`; 401 without a cookie; 422 `INVALID_MESSAGE` for a length of 65 and for
  `"5"`; 403 for another guest; 404 for an unknown match and an unknown path; 422 for a
  malformed id; the OpenAPI document (3.1.0, five operations, `SessionCookie`, 26
  schemas) and Swagger UI. SIGTERM to the reloader stopped both processes cleanly.
