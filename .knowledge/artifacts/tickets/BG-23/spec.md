# Spec: REST API v1 and guest sessions

**File:** `.knowledge/artifacts/tickets/BG-23/spec.md`
**Task ID:** BG-23
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-23-rest-api-guest-sessions`, uncommitted;
Q003, Q005, Q006, Q015 and Q017 are worth the owner's confirmation)

---

## Overview

- **Summary.** Add the server's delivery layer for the playable slice: a FastAPI
  application in `backgammon_server.api` that stays a thin layer over BG-21's use cases
  (ADR-002):
  - guest sessions behind an opaque, server-side session cookie (HttpOnly, SameSite=Lax,
    Secure unless turned off for local development), whose `Max-Age` is the session's
    own lifetime;
  - a `Principal` resolved from that cookie for every protected request, with 401
    without a valid session and 403 for non-participants;
  - five endpoints under `/api/v1` (health, guest sessions, the current user, start a
    match, load a match) whose bodies are `backgammon_protocol`'s models;
  - one table that maps the application's and the engine's errors to a status and a
    stable `ErrorCode`, so every refusal is an `ErrorResponse`;
  - an OpenAPI 3.1 document that describes every endpoint, schema and the cookie
    scheme, with one schema per model (no `-Input`/`-Output` split);
  - settings read from `BG_` environment variables, and a composition-root factory
    that uvicorn serves on port 8000 (`make api`).
- **Problem.** BG-21 built the use cases and BG-19 the wire models, but nothing serves
  them: no browser can become a guest, start a match or load it. BG-24 (the socket)
  needs the cookie, the principal resolution and the error mapping; BG-25 needs the
  OpenAPI document; BG-26 needs the endpoints; BG-29 needs a health check and a process
  to run.
- **Goals.**
  - The delivery layer knows the application and the protocol, never an adapter; the
    application still knows neither FastAPI nor the protocol (ADR-002).
  - Every response body is a protocol model written by `model_dump_json()`, and every
    refusal an `ErrorResponse` with a stable code.
  - Every acceptance criterion covered by tests written first (Y415), against the real
    app wired with in-memory adapters and seeded or scripted dice.

## Success Criteria

- **S001-GUEST-SESSIONS**: a guest visit creates a real guest user and an opaque
  server-side session, sent in an HttpOnly, SameSite=Lax cookie that is Secure unless
  local development turns it off; guests are unrated (AC 1).
- **S002-PRINCIPALS**: every protected request resolves a `Principal` from the cookie;
  protected endpoints answer 401 without a valid session and 403 to non-participants
  (AC 2).
- **S003-ENDPOINTS**: `POST /api/v1/guest-sessions`, `GET /api/v1/me`,
  `POST /api/v1/matches`, `GET /api/v1/matches/{match_id}` and `GET /api/v1/health`
  exist, with request and response bodies from `backgammon_protocol` (AC 3).
- **S004-ERROR-CODES**: domain errors map to typed `ErrorResponse`s with stable codes and
  documented statuses (AC 4).
- **S005-OPENAPI**: the OpenAPI document describes every endpoint, schema and the cookie
  scheme; its schemas are the protocol's, one per model (AC 5).
- **S006-SETTINGS-AND-PORT**: settings come from the environment with the `BG_` prefix
  (`BG_ENV`, `BG_COOKIE_SECURE`); `make api` serves the backend on port 8000 (AC 6).
- **S007-LAYERS**: import-linter enforces that `api` imports the application and the
  protocol but no adapter, that the application imports neither FastAPI nor the
  protocol, and that only `main` wires everything (task rules).
- **S008-GREEN-AND-DOCUMENTED**: reST docstrings on every public name; the REST
  reference page; the architecture page's server section; `AGENTS.md`; `make check`,
  `make test-properties`, `make docs`, `uv run lint-imports` and `pre-commit` on every
  changed file pass; backend coverage at least 90% (DoD).

## Requirements Analysis

**Functional Requirements**

- **F001-DEPENDENCIES**: `backgammon-server` gains the runtime dependencies
  `backgammon-protocol` (workspace), `fastapi`, `starlette`, `uvicorn` and `pydantic`;
  the workspace gains the dev dependency `httpx2` (Starlette's test client). Every new
  package, transitive ones included, was released at least 14 days before 2026-12-24;
  requirements are constrained where a newer release exists (Q017).
- **F002-SETTINGS**: `Settings` holds `env` (`BG_ENV`: `development` or `production`,
  default `production`) and `cookie_secure` (`BG_COOKIE_SECURE`, default `true`);
  `Settings.from_environ(environ)` reads only `BG_` variables, ignores unknown ones and
  empty values, and raises `SettingsError` naming the variable for a bad value; a
  production setting with insecure cookies is refused (Q006, Q005).
- **F003-SESSION-COOKIE**: the session cookie is named `bg_session`; its value is the
  session id; it is HttpOnly, SameSite=Lax, `Path=/`, host-only (no `Domain`), Secure
  unless the settings turn it off, and its `Max-Age` is the session's lifetime in
  seconds, rounded up (Q004).
- **F004-PRINCIPAL-RESOLUTION**: a protected endpoint reads the cookie through the
  OpenAPI cookie scheme and resolves it with `ResolvePrincipal`; a missing or empty
  cookie raises `AuthenticationError`; an unknown or expired session raises the
  application's `SessionNotFoundError` or `SessionExpiredError`; all three become 401
  `NOT_AUTHENTICATED` (Q007).
- **F005-HEALTH**: `GET /api/v1/health` answers 200 `HealthResponse` (`{"status": "ok"}`)
  without a session (Q002).
- **F006-CREATE-GUEST-SESSION**: `POST /api/v1/guest-sessions` (no body) answers 201 with
  the new guest's `UserView` and sets the cookie; when the request already carries a
  valid session, it answers 200 with that user's `UserView`, creates nothing and sets no
  cookie; an unknown or expired cookie gets a new guest (Q003).
- **F007-READ-ME**: `GET /api/v1/me` answers 200 with the principal's `UserView`; 401
  without a valid session.
- **F008-START-MATCH**: `POST /api/v1/matches` takes a `CreateMatchRequest`, maps it to a
  `NewMatch` (Q013), calls `StartMatch` and answers 201 with the protocol's
  `MatchSnapshot` and a `Location` header naming the match; 401 without a session; 403
  for a principal that may not start a match; 422 `INVALID_MESSAGE` for an invalid body;
  422 `NOT_FOUND` if the opponent bot does not exist.
- **F009-LOAD-MATCH**: `GET /api/v1/matches/{match_id}` answers 200 with the protocol's
  `MatchSnapshot` of `GetMatchSnapshot`'s result; 401 without a session; 403 for a
  principal that holds no seat and is not an admin; 404 `NOT_FOUND` for an unknown
  match; 422 `INVALID_MESSAGE` for a match id outside the protocol's identifier format.
- **F010-ERROR-MAPPING**: `refusal_for(error)` maps any exception to a status, a code and
  a message by the table of Q008; exception handlers turn application errors, engine
  errors, request validation errors, framework HTTP errors and unexpected exceptions into
  `ErrorResponse`s; failures (5xx) carry a generic message and are logged (Q008, Q010).
- **F011-WIRE-RESPONSES**: every body is written with the protocol model's
  `model_dump_json()`, never re-validated or re-serialised by FastAPI (Q009).
- **F012-VIEWS**: mappers from application values to wire values: a principal or a
  player to a `UserView` (through an explicit table of user kinds), an application
  `MatchSnapshot` to the protocol's (`seq` is the version), and a `CreateMatchRequest`
  to a `NewMatch` (Q013, Q014).
- **F013-OPENAPI**: the document is served at `/api/v1/openapi.json` and a Swagger UI at
  `/api/v1/docs`; it is OpenAPI 3.1, with one schema per model, `ErrorResponse` for every
  documented refusal (no `HTTPValidationError`), an explicit operation id on each route,
  tags, the `SessionCookie` scheme, and the security each operation needs (Q011).
- **F014-APP-FACTORY**: `create_api(use_cases, *, session_cookie, random_bot_id)` builds
  the FastAPI application from any object that holds the four use cases
  (`RestUseCases`), the cookie writer and the id of the bot that `random` names (Q012).
- **F015-COMPOSITION-ROOT**: `main.create_app(environ=None)` reads the settings (from
  `os.environ` by default), builds the server with `build_application()` and returns
  `create_api(...)`; uvicorn serves it with `--factory` (Q012).
- **F016-MAKE-TARGET**: `make api` runs `uvicorn backgammon_server.main:create_app
  --factory --reload` on `127.0.0.1:8000` with `BG_ENV=development` and
  `BG_COOKIE_SECURE=false`, and `make help` lists it (Q016).
- **F017-IMPORT-CONTRACTS**: the layers contract requires `api` (no longer optional);
  new contracts: only `main` imports `api`; `infrastructure` imports no web framework,
  HTTP client or protocol model; `api` itself draws no random numbers and makes no ids
  (Q018).
- **F018-DOCS**: reST docstrings with examples where they help; a REST reference page
  (`.knowledge/02-protocol/04-rest-api.md`) and its index entries; a delivery-layer
  section in `architecture.md`; `AGENTS.md` (variables, port, make target); the daily
  workflow page's make table; the server README (Q022).

**Non-Functional Requirements**

- **N001-LAYERING**: ADR-002's boundaries hold and are enforced: `lint-imports` (F017)
  and `deptry` (declared and used dependencies) stay green.
- **N002-TYPES**: `mypy --strict` with the Pydantic plugin on the server's code and tests;
  no `Any` in the server's own signatures (PY109); unions are narrowed exhaustively
  (PY111).
- **N003-SECURITY**: session ids stay opaque and come from the application's id source
  only; the cookie is HttpOnly and SameSite=Lax, Secure by default, and production
  cannot turn Secure off; 5xx answers reveal nothing internal; 403 reveals only that a
  match exists (BG-21 N006); no CORS is served (Q019).
- **N004-THIN-LAYER**: routes contain no rule: they resolve the principal, map the body,
  call one use case and map the result (Y102, Z200).
- **N005-DETERMINISM**: given the same dice, clock and ids, the API answers the same
  bodies; the tests use the harness's manual clock, counting ids and scripted or seeded
  dice.
- **N006-COVERAGE**: the backend stays at least 90% and the server package at 100% line
  and branch coverage.
- **N007-CI-TIME**: the new tests add a few seconds to `make test-backend`; the two
  properties are bounded by the Hypothesis profile (Q021).
- **N008-DOCSTRINGS**: PY400 to PY405; `make docs` builds with warnings as errors.

**Dependencies**

- **D001-BG-21**: `CreateGuest` (`GuestSession(principal, session)`, 30-day lifetime),
  `ResolvePrincipal`, `StartMatch` (`NewMatch(settings, AgainstBot(bot_id) | HotSeat())`),
  `GetMatchSnapshot`, `build_application()`, `RANDOM_BOT_ID`, the error hierarchy and
  the test harness (`server_harness`, `server_fakes`, `server_builders`).
- **D002-BG-19**: `CreateMatchRequest` (`MatchToPoints` | `MoneySession`), `UserView`,
  `SeatsView`, `MatchSnapshot`, `HealthResponse`, `ErrorResponse`, `ErrorCode`,
  `IDENTIFIER_PATTERN`, `MAX_IDENTIFIER_LENGTH`, `WireModel`, `match_snapshot()`,
  `error_code()` and `json_schemas()`; every model is strict, frozen and closed.
- **D003-PACKAGES**: FastAPI 0.166.0, Starlette 1.10.0, uvicorn 0.56.0 and their
  dependencies; httpx2 2.18.1 for the test client (Q017).
- **D004-SHARED-FILES**: the root `pyproject.toml` (a uv constraint, the dev dependency,
  import-linter contracts), `backend/server/pyproject.toml`, the `Makefile`,
  `AGENTS.md`, `architecture.md`, `uv.lock` and `main.py`, which BG-17, BG-22 and BG-31
  edit in parallel: every edit is small and additive.
- **D005-DOWNSTREAM**: BG-24 reuses the cookie name, `authenticate`, `refusal_for` and
  `create_api`; BG-25 exports `create_app().openapi()`; BG-26 calls the endpoints; BG-29
  runs the factory and probes the health check; BG-30 confirms the WebKit cookie choice.

**Edge Cases**

- **E001-NO-COOKIE**: a protected request without a cookie, or with an empty one, gets
  401 `NOT_AUTHENTICATED`.
- **E002-UNKNOWN-SESSION**: a cookie naming no session gets 401; on
  `POST /api/v1/guest-sessions` it gets a new guest instead.
- **E003-EXPIRED-SESSION**: a cookie whose session has expired (at or after its expiry)
  gets 401 with the expiry in the message; on `POST /api/v1/guest-sessions`, a new
  guest.
- **E004-REPEATED-GUEST-VISIT**: `POST /api/v1/guest-sessions` with a valid cookie answers
  200 with the same user and no `Set-Cookie`; no second user is created.
- **E005-NON-PARTICIPANT**: another guest loading a match gets 403 `FORBIDDEN`; an admin
  without a seat gets 200.
- **E006-NO-PLAYER-ROLE**: a principal without the player role, or a bot, starting a
  match gets 403 `FORBIDDEN`.
- **E007-INVALID-BODIES**: a missing body, malformed JSON, a non-JSON content type, a
  string or float for `length`, an integer for `jacoby`, `length` 0 or 65, an unknown
  opponent, an unknown format `type`, a missing field or an extra field all get 422
  `INVALID_MESSAGE`, with a message that names the field.
- **E008-MISSING-BOT**: a server whose `random` bot is not a bot user answers 422
  `NOT_FOUND`.
- **E009-MALFORMED-MATCH-ID**: a match id with characters outside `[A-Za-z0-9_-]` or
  longer than 64 gets 422 `INVALID_MESSAGE`; an unknown well-formed id gets 404.
- **E010-UNKNOWN-ROUTE-OR-METHOD**: an unknown path gets 404 `NOT_FOUND` and a method a
  route does not accept gets 405 `INVALID_MESSAGE` with its `Allow` header, both as
  `ErrorResponse`s.
- **E011-UNEXPECTED-FAILURE**: an exception nobody maps gets 500 `INTERNAL_ERROR` with a
  generic message; corrupt data (a seat whose user is gone) gets the same, and is
  logged.
- **E012-SETTINGS**: an unset or empty variable takes its default; `BG_ENV=staging` or
  `BG_COOKIE_SECURE=maybe` stop the server with a `SettingsError` naming the variable;
  `BG_COOKIE_SECURE=false` without `BG_ENV=development` stops it too; unknown `BG_`
  variables (`BG_DATABASE_URL`, `BG_ANTHROPIC_API_KEY`) are ignored.
- **E013-UNAUTHENTICATED-AND-INVALID**: a request without a session and with a
  well-formed but invalid body gets 401 (the principal is resolved first); malformed JSON
  gets 422, because FastAPI parses the body before it resolves dependencies.

**Out of Scope**

- The WebSocket channel, its Origin allowlist, close codes and turn commands (BG-24);
  REST turn commands for bots (`/api/v1/bot/...`, M3).
- Exporting `contracts/openapi.json` and generating the TypeScript client (BG-25).
- The frontend's calls, its Vite proxy and its app shell (BG-26); `make dev` stays as it
  is.
- The Docker image, Compose files and their `.env` handling (BG-29); the WebKit
  end-to-end confirmation of the cookie choice (BG-30).
- Sign-out, registered accounts, OAuth, hashed session ids, `__Host-` cookie names,
  sliding expiry, rate limits on guest creation and guest clean-up (M3, ADR-010, PRD
  OQ-06).
- Ratings (M4): guests stay unrated because nothing rates anyone yet, and M4 rates
  registered users only.
- CORS: the browser reaches the API on the same origin (the Vite proxy in development,
  one uvicorn process in production).

## Technical Approach

- **Strategy.** Test-first (Y415), inside out: the packages and contracts; the settings;
  the pure parts of `api/` (the refusal table, the cookie writer and principal
  resolution, the views); the routes, one router per resource, each driven by
  `TestClient` tests against the app wired over BG-21's harness; the OpenAPI contract
  test; the composition root and `make api`; the properties; the documents; the manual
  smoke test on port 8000.
- **A thin delivery layer.** Each route resolves the principal through a dependency,
  maps the protocol body to an application value, calls one use case, and maps the
  result back with the protocol's mappers. No route checks a seat or a role: the use
  cases do (FR-205), and their errors reach the exception handlers.
- **Dependency injection by hand.** `create_api` receives the use cases and builds the
  routers from closures over them (Y103): no module-level app, no global state, no
  `app.state` lookups and no `dependency_overrides`. Each test builds its own app.
- **Wire bodies.** Routes return a Starlette `Response` holding `model_dump_json()`,
  and declare the protocol model as `response_model` for the document only (Q009).
- **Technology.** FastAPI (routing, dependencies, OpenAPI), Starlette (its HTTP
  exception), Pydantic (settings), uvicorn (the process), httpx2 through Starlette's
  `TestClient` (tests). Python 3.13 standard library otherwise.
- **Integration points.**
  - `backend/server/src/backgammon_server/api/` (new): `__init__.py`, `app.py`,
    `sessions.py`, `errors.py`, `views.py`, `health.py`, `identity.py`, `matches.py`.
  - `backend/server/src/backgammon_server/infrastructure/settings.py` (new).
  - `backend/server/src/backgammon_server/main.py` (`create_app`, additive).
  - `backend/server/pyproject.toml`, `backend/server/README.md`, the root
    `pyproject.toml`, `Makefile`, `AGENTS.md`, `uv.lock`.
  - `.knowledge/02-protocol/` (a new page and the index), `.knowledge/index.md`,
    `.knowledge/00-getting-started/03-daily-workflow.md`,
    `.knowledge/artifacts/architecture/architecture.md`.

### Related ADRs

- `ADR-002 - Layering and package boundaries` (the delivery layer, the composition root,
  the import contracts)
- `ADR-005 - Real-time protocol` (REST under `/api/v1`; the cookie the socket reuses)
- `ADR-006 - Contract code generation` (one source of wire models; the OpenAPI document
  BG-25 exports)
- No new ADR: ADR-010 (auth and sessions, planned for M3) will build on Q003 to Q007 and
  Q019, as BG-21's spec planned for its Q008 and Q015.

### Code Quality Considerations (Coding Standards IDs)

- **General:**
  - Y102-SEPARATION-OF-CONCERNS: routes deliver, use cases decide, adapters store; the
    settings live in `infrastructure/`, the cookie and error mapping in `api/`.
  - Y103-DEPENDENCY-INJECTION: `create_api` and the router factories receive every
    collaborator; `main.create_app` is the only place that builds them.
  - Y101-INTERFACE-SEGREGATION: `RestUseCases` names only the four use cases the REST
    API calls.
  - Y100-SINGLE-RESPONSIBILITY: one module per concern (sessions, errors, views) and per
    resource (health, identity, matches).
  - Y300 to Y303 (names), Y304 (comments say why).
  - Y404-PARAMETRIZE, Y406-INTEGRATION-TESTS, Y412-TEST-HELPERS, Y413-DOCTEST,
    Y414-PROPERTY-TESTING, Y415-TDD, Y416-TEST-COVERAGE.
- **Anti-patterns avoided:**
  - Z200-LEAKY-ABSTRACTION: no FastAPI or protocol type crosses into `application/`; no
    engine or application value is written to the wire without a protocol model; 5xx
    messages leak no internals.
  - Z303-OVER-MOCKING: the tests drive the real app over the real use cases and the
    in-memory database; the only fakes are BG-21's clock, ids and dice.
  - Z300-TESTING-IMPLEMENTATION: tests assert statuses, headers and bodies, not calls.
  - Z113-SPECULATIVE-GENERALITY: two settings, no `.env` loader, no CORS, no rate limit.
  - Z205-BOOLEAN-PARAMETERS: the Secure flag is configuration held by the cookie writer
    (PY204), not a flag passed to each call.
  - Z206-LONG-PARAMETER-LIST: no function takes more than four parameters.
- **Python:** PY101-PRECISE-TYPES, PY102-USE-PROTOCOLS (`RestUseCases`), PY107 (the
  `Environment` literal), PY108-FINAL, PY109-AVOID-ANY, PY111-TYPE-NARROWING,
  PY118-STRICT-MODE, PY201-PUBLIC-API, PY204-INIT-DEFINES-BEHAVIOR (the cookie writer),
  PY301-FROZEN-DATACLASSES, PY302-PURE-FUNCTIONS (the refusal table and the views),
  PY400 to PY405, PY501-EXCEPTION-HIERARCHY (application errors mapped by their bases;
  `SettingsError` for the settings), PY502-RAISE-FROM, PY510-LOGGING-EXCEPTIONS,
  PY513-ERROR-MESSAGES.
- **Python anti-patterns avoided:** PZ115-DATACLASS-WITH-BEHAVIOR (the cookie writer is a
  plain class), PZ201-GLOBAL-STATE (the cookie scheme is the only module-level object,
  and it is immutable configuration), PZ103-TYPE-CASTING-WITHOUT-VALIDATION (no `cast`).

## Detailed Component Design

- **C001-DEPENDENCIES**: `backend/server/pyproject.toml` declares `backgammon-engine`,
  `backgammon-protocol` (workspace source), `fastapi>=0.166.0,<0.167`,
  `pydantic>=2.14`, `starlette>=1.10.0,<1.11` and `uvicorn>=0.56.0,<0.57`, and tells
  deptry that uvicorn runs the app from the command line (`DEP002` ignore). The root
  adds `httpx2>=2.18.1,<2.18.2` to the dev group and the uv constraint
  `opentelemetry-api<1.46.2` (Q017).

- **C002-SETTINGS**: `infrastructure/settings.py` (M001).
  - **A006-SETTINGS-FROM-ENVIRON**: `Settings.from_environ(environ: Mapping[str, str]) ->
    Settings` (class method); raises `SettingsError` (a `ValueError`) whose message names
    each bad `BG_` variable and its value (L001).
  - **Follows:** Y103 (the environment is passed in), PY107, PY513. **Avoids:** Z113.

- **C003-SESSIONS**: `api/sessions.py`: the cookie, its OpenAPI scheme and principal
  resolution, which BG-24 reuses for the socket.
  - `SESSION_COOKIE_NAME: Final = "bg_session"`; `SESSION_SCHEME`, an `APIKeyCookie`
    named `SessionCookie` with `auto_error=False`.
  - **A007-SESSION-COOKIE**: `class SessionCookie(*, secure: bool = True)`, a plain
    class with `__slots__`; `secure` (read-only property); `write(response: Response,
    session: Session) -> None` sets the cookie of M002.
  - **A008-COOKIE-MAX-AGE**: `cookie_max_age(session: Session) -> int`: the session's
    lifetime in whole seconds, rounded up.
  - **A009-AUTHENTICATE**: `async def authenticate(resolve_principal: ResolvePrincipal,
    session_id: str | None) -> Principal`: raises `AuthenticationError` for a missing or
    empty id, and lets `ResolvePrincipal`'s errors through.
  - **A010-IDENTIFY**: `async def identify(resolve_principal: ResolvePrincipal,
    session_id: str | None) -> Principal | None`: the principal, or `None` where
    `authenticate` would refuse.
  - **A011-PRINCIPAL-DEPENDENCIES**: `principal_dependency(resolve_principal) ->
    Callable[[str | None], Awaitable[Principal]]` and
    `optional_principal_dependency(resolve_principal) -> Callable[[str | None],
    Awaitable[Principal | None]]`: FastAPI dependencies that read the cookie through
    `SESSION_SCHEME`.
  - **Follows:** Y102, PY204. **Avoids:** PZ115, Z205.

- **C004-ERRORS**: `api/errors.py` (M003, M004).
  - **A012-REFUSAL-FOR**: `refusal_for(error: Exception) -> Refusal`, pure (L002).
  - **A013-ADD-ERROR-HANDLERS**: `add_error_handlers(app: FastAPI) -> None` registers the
    handlers of L003.
  - `INTERNAL_ERROR_MESSAGE: Final`, the generic message of every 5xx;
    `code_for_status(status: int) -> ErrorCode` for what the framework refuses by
    itself; `documented_refusal(description: str) -> dict[str, object]` and the
    `NO_SESSION` description, which the routes use to document their refusals.
  - **Follows:** PY501 (map by the application's bases), PY510, PY513, PY302.
    **Avoids:** Z200 (no internals in 5xx bodies).

- **C005-VIEWS**: `api/views.py`: the mappers of F012 and the response helper.
  - `USER_KINDS: Final[Mapping[UserKind, wire.UserKind]]`, the explicit table.
  - **A014-USER-VIEW**: `user_view(user: Principal | Player) -> UserView`.
  - **A015-SNAPSHOT-VIEW**: `snapshot_view(snapshot: MatchSnapshot) ->
    wire.MatchSnapshot` (through the protocol's `match_snapshot`).
  - **A016-NEW-MATCH**: `new_match(request: CreateMatchRequest, *, random_bot_id: UserId)
    -> NewMatch` (L004).
  - **A017-WIRE-RESPONSE**: `wire_response(body: WireModel, *, status_code: int = 200) ->
    Response`: `application/json` with `body.model_dump_json()`.
  - **Follows:** PY302, Y102. **Avoids:** Z200 (no hand-built wire values).

- **C006-HEALTH-ROUTES**: `api/health.py`, `health_router() -> APIRouter`: A001.

- **C007-IDENTITY-ROUTES**: `api/identity.py`, `identity_router(create_guest:
  CreateGuest, resolve_principal: ResolvePrincipal, session_cookie: SessionCookie) ->
  APIRouter`: A002 and A003.

- **C008-MATCH-ROUTES**: `api/matches.py`, `matches_router(start_match: StartMatch,
  get_match_snapshot: GetMatchSnapshot, resolve_principal: ResolvePrincipal,
  random_bot_id: UserId) -> APIRouter`: A004 and A005.

- **C009-APP-FACTORY**: `api/app.py`, and `api/paths.py` for where everything lives:
  `API_PREFIX: Final = "/api/v1"`, `OPENAPI_URL`, `DOCS_URL`, `GUEST_SESSIONS_PATH` and
  `match_path(match_id) -> str` (the `Location` of a new match), in a module of their
  own so that the routers and the cookie's messages use them without importing the app.
  - **A018-REST-USE-CASES**: `class RestUseCases(Protocol)` with the read-only properties
    `create_guest`, `resolve_principal`, `start_match` and `get_match_snapshot`;
    `main.Application` and the tests' `Harness` both satisfy it structurally.
  - **A019-CREATE-API**: `create_api(use_cases: RestUseCases, *, session_cookie:
    SessionCookie, random_bot_id: UserId) -> FastAPI` (L005).
  - **Follows:** Y101, Y103, PY102.

- **C010-API-PACKAGE**: `api/__init__.py` documents the layer and re-exports the public
  names of its modules in a sorted `__all__` (PY200, PY201), as `application/` does.

- **C011-COMPOSITION-ROOT**: `main.py` gains **A020-CREATE-APP**
  `create_app(environ: Mapping[str, str] | None = None) -> FastAPI`, appended after
  `build_application`, plus its imports and `__all__` entry (L006).

- **C012-MAKE-TARGET**: the `Makefile`'s `api` target, its own `.PHONY` line and its
  `help` text (F016).

- **C013-IMPORT-CONTRACTS**: the root `pyproject.toml`'s import-linter section (F017,
  Q018).

- **C014-TEST-SUPPORT**: `backend/server/tests/server_api.py`: the API wired over a
  `Harness`, `TestClient`s on `https://testserver` (so that Secure cookies travel back)
  or `http://testserver`, and `sign_in(harness, user, client)`, which stores a session
  for a harness user and gives the client its cookie.

- **C015-DOCS**: the REST reference page, the index entries, the architecture section,
  `AGENTS.md`, the daily workflow page and the server README (F018, Q022).

**API Endpoints**

- **A001-HEALTH**: `GET /api/v1/health`; no session; 200 `HealthResponse`. Operation
  `check_health`, tag `health`.
- **A002-CREATE-GUEST-SESSION**: `POST /api/v1/guest-sessions`; no body; the session
  cookie is optional (security `[{"SessionCookie": []}, {}]`); 201 `UserView` with
  `Set-Cookie` for a new guest; 200 `UserView` without `Set-Cookie` for a valid session.
  Operation `create_guest_session`, tag `sessions`.
- **A003-READ-ME**: `GET /api/v1/me`; session required; 200 `UserView`; 401. Operation
  `read_me`, tag `sessions`.
- **A004-START-MATCH**: `POST /api/v1/matches`; session required; body
  `CreateMatchRequest`; 201 `MatchSnapshot` with `Location: /api/v1/matches/{match_id}`;
  401, 403, 422. Operation `start_match`, tag `matches`.
- **A005-LOAD-MATCH**: `GET /api/v1/matches/{match_id}`; session required; `match_id`
  matches `IDENTIFIER_PATTERN`, 1 to 64 characters; 200 `MatchSnapshot`; 401, 403, 404,
  422. Operation `load_match`, tag `matches`.

Every refusal is an `ErrorResponse` (`code`, `message`).

**Algorithms**

- **L001-SETTINGS-FROM-ENVIRON**: keep the variables whose name starts with `BG_` and
  whose value is not empty; the field name is the rest of the name in lower case; validate
  with the model in lax mode (so `true`, `1`, `yes`, `on`, `false`, `0`, `no`, `off` are
  booleans), ignoring unknown fields; the model validator refuses `env == "production"`
  with `cookie_secure == False`; on a `ValidationError`, raise `SettingsError` from it,
  listing `BG_<FIELD>: <reason> (got '<value>')` for each field error and the
  validator's own message otherwise.
- **L002-REFUSAL-TABLE**: the first matching row wins:

  | Error | Status | Code | Message |
  |---|---|---|---|
  | `AuthenticationError` (missing cookie, `SessionNotFoundError`, `SessionExpiredError`) | 401 | `NOT_AUTHENTICATED` | the error's |
  | `PermissionDeniedError` (`RoleRequiredError`, `NotAParticipantError`) | 403 | `FORBIDDEN` | the error's |
  | `BotNotFoundError` | 422 | `NOT_FOUND` | the error's |
  | `UserNotFoundError` (only corrupt data) | 500 | `INTERNAL_ERROR` | generic |
  | `NotFoundError` (`MatchNotFoundError`, and any later one) | 404 | `NOT_FOUND` | the error's |
  | `StaleTurnError` | 409 | `STALE_TURN` | the error's |
  | `ConflictError` (escapes only on a bug or an id collision) | 500 | `INTERNAL_ERROR` | generic |
  | any other `ApplicationError` | 500 | `INTERNAL_ERROR` | generic |
  | `EngineError` | by `backgammon_protocol.error_code`: `WRONG_PHASE`, `WRONG_SIDE`, `CUBE_UNAVAILABLE` 409; `UNKNOWN_PLAY` 422; `INTERNAL_ERROR` 500 | that code | the error's, generic for 500 |
  | anything else | 500 | `INTERNAL_ERROR` | generic |

- **L003-HANDLERS**:
  - `ApplicationError` and `EngineError`: `refusal_for`, then an `ErrorResponse` with its
    status; a 5xx is logged with the request's method and path and the traceback
    (PY510).
  - `RequestValidationError`: 422 `INVALID_MESSAGE`; the message joins
    `<loc joined by dots>: <msg>` for every error with `; `.
  - Starlette's `HTTPException` (routing): 404 `NOT_FOUND` ("no endpoint is served at
    <path>"), 405 `INVALID_MESSAGE` ("<method> is not allowed on <path>"), 401
    `NOT_AUTHENTICATED`, 403 `FORBIDDEN`, any other 4xx `INVALID_MESSAGE` and 5xx
    `INTERNAL_ERROR` with the exception's detail; its headers (such as `Allow`) are
    kept.
  - `Exception`: 500 `INTERNAL_ERROR`, generic; Starlette then re-raises it, so the ASGI
    server logs it once.
- **L004-NEW-MATCH**: format `MatchToPoints(length)` → `MatchSettings(length=length,
  crawford=True, jacoby=False)`; `MoneySession(jacoby)` → `MatchSettings(length=None,
  crawford=False, jacoby=jacoby)`; opponent `random` → `AgainstBot(bot_id=random_bot_id)`
  (the principal plays White, BG-21 Q022); `hot_seat` → `HotSeat()`. mypy narrows the
  format union by `isinstance`, and a test enumerates every opponent of the wire, so a
  new member fails a check (PY111) without an unreachable branch.
- **L005-CREATE-API**: build `FastAPI(title="Backgammon AI", version=<the server's
  version>, openapi_url="/api/v1/openapi.json", docs_url="/api/v1/docs",
  redoc_url=None, swagger_ui_oauth2_redirect_url=None,
  separate_input_output_schemas=False, openapi_tags=<health, sessions, matches>)`;
  add the error handlers; include the three routers, each under `/api/v1` and with an
  explicit `operation_id` on every route.
- **L006-CREATE-APP**: `settings = Settings.from_environ(os.environ if environ is None
  else environ)`; `application = build_application()`; return
  `create_api(application, session_cookie=SessionCookie(secure=settings.cookie_secure),
  random_bot_id=RANDOM_BOT_ID)`.

## Data Model

- **M001-SETTINGS**: `Settings(BaseModel)`, frozen, `extra="ignore"`, attribute docstrings:
  - `env: Environment = "production"`, where `type Environment = Literal["development",
    "production"]` (`BG_ENV`);
  - `cookie_secure: bool = True` (`BG_COOKIE_SECURE`).
  - **V001-SETTINGS-VALUES**: `env` is one of the two names; `cookie_secure` a boolean
    spelling (L001).
  - **V002-SECURE-IN-PRODUCTION**: `cookie_secure` is true unless `env` is
    `development`.
- **M002-SESSION-COOKIE**: `Set-Cookie: bg_session=<session id>; HttpOnly;
  Max-Age=<lifetime in seconds>; Path=/; SameSite=lax[; Secure]`: no `Domain`, no
  `Expires`; 2,592,000 seconds for the default 30 days.
- **M003-REFUSAL**: `Refusal(status: int, error: ErrorResponse)`, a frozen, slotted,
  keyword-only dataclass: how the API refuses a request.
- **M004-ERROR-TABLE**: L002, held as tuples of `(error class, status, code)` and a
  mapping from engine codes to statuses, both `Final`.
- **M005-REST-USE-CASES**: A018.
- **M006-OPENAPI-DOCUMENT**: OpenAPI 3.1.x; `info.title` "Backgammon AI" and
  `info.version` the server's version; the five paths of A001 to A005; the component
  schemas are exactly those of `json_schemas(ref_template="#/components/schemas/{model}")`
  for the models the routes use, so BG-25 can merge the WebSocket unions into the same
  `components`; one security scheme, `SessionCookie` (`apiKey`, `in: cookie`, `name:
  bg_session`).
  - **V003-ONE-SCHEMA-PER-MODEL**: no schema name ends with `-Input` or `-Output`, and
    neither `HTTPValidationError` nor `ValidationError` appears.
- **Request validation** (from the protocol, as FastAPI applies it):
  - **V004-STRICT-BODY**: `CreateMatchRequest` is validated in strict Python mode from
    the decoded JSON: no coercion, no extra field, a known discriminator, `length` from
    1 to 64 (E007).
  - **V005-MATCH-ID-PATH**: `match_id` matches `^[A-Za-z0-9_-]+$` with 1 to 64 characters
    (E009).
- **Immutability.** `Settings` is frozen; `Refusal` is a frozen dataclass; the tables are
  `Final` tuples and `MappingProxyType`s; `SessionCookie` keeps its flag in a slot with a
  read-only property. **Follows:** PY300, PY301, PY319.

## Testing Strategy

**Unit Test Scenarios**

- **U001-SETTINGS**: defaults from an empty environment; development with insecure
  cookies; every boolean spelling; production refusing insecure cookies; a bad `BG_ENV`
  and a bad `BG_COOKIE_SECURE` raise `SettingsError` naming the variable and the value;
  unknown `BG_` variables, other variables and empty values are ignored; the model is
  frozen (F002, V001, V002, E012).
- **U002-REFUSAL-TABLE**: parametrised over every application error class and the
  engine's refusal families: each maps to its status and code; expected refusals keep the
  error's message; `UserNotFoundError`, `ConflictError`, a bare `ApplicationError`, an
  engine error without a code and a `RuntimeError` give 500 `INTERNAL_ERROR` with the
  generic message; each refusal's body is a valid `ErrorResponse` (F010, L002).
- **U003-PRINCIPAL-RESOLUTION**: `authenticate` refuses a missing and an empty id with
  `AuthenticationError`, raises `SessionNotFoundError` for an unknown id and
  `SessionExpiredError` at the expiry, and returns the principal of a valid session;
  `identify` returns `None` in the three refusing cases (F004, E001 to E003).
- **U004-SESSION-COOKIE**: the written header has every attribute of M002, with and
  without Secure; `cookie_max_age` is 2,592,000 for 30 days and rounds a fraction of a
  second up (F003).
- **U005-VIEWS**: `user_view` of a guest, a registered player and a bot, from a principal
  and from a player; the kinds table covers every `UserKind` and only the wire's kinds;
  `snapshot_view` gives `seq` = version, the seats and the mapped state; `new_match` for
  the four combinations of opponent and format; `wire_response` writes the model's JSON
  with its status and media type (F012, F011, L004).
- **U006-PACKAGE**: `backgammon_server.api` exports exactly the public names of its
  modules; the server's runtime dependencies are, by name, the engine, the protocol,
  FastAPI, Pydantic, Starlette and uvicorn (C010, F001).

**Integration Test Scenarios**

- **I001-HEALTH**: 200 `{"status": "ok"}` without a cookie (A001).
- **I002-GUEST-SESSIONS**: 201 with the guest's `UserView` (kind `guest`) and the cookie's
  attributes, Secure and not; the cookie resolves through `GET /api/v1/me`; a second
  `POST` with the cookie answers 200 with the same user and no `Set-Cookie`; an unknown or
  expired cookie gets a new guest and a new cookie (A002, S001, E002 to E004).
- **I003-ME**: 200 with the session's user; 401 `NOT_AUTHENTICATED` without a cookie, with
  an unknown one and with an expired one (the clock moved past 30 days) (A003, S002,
  E001 to E003).
- **I004-START-MATCH**: 201 against `random` (the guest plays White, the Random bot Black)
  and in hot-seat (the guest on both sides), to points and for money; the state starts
  between games at version 1; `Location` names the match and loading it gives the same
  snapshot; 401 without a session; 403 for a user without the player role and for a bot;
  422 `INVALID_MESSAGE` for each body of T003; 422 `NOT_FOUND` when `random` names no bot
  (A004, E006 to E008, E013).
- **I005-LOAD-MATCH**: after an opening roll with scripted dice, 200 with exactly the
  protocol's snapshot of the stored match; 401; 403 for another guest; 200 for an admin
  without a seat; 404 for an unknown id; 422 for a malformed id (A005, E005, E009).
- **I006-FAILURES**: an unknown path 404 and a wrong method 405 with `Allow`, both
  `ErrorResponse`s; a use case that crashes gives 500 with the generic message; a match
  whose seat's user is gone gives 500, and the failure is logged with its traceback
  (E010, E011).
- **I007-OPENAPI-CONTRACT**: the document pins the OpenAPI version, `info`, the five paths
  and their methods, operation ids, tags, success and refusal statuses with their schema
  references, the request body, the path parameter's constraints, the security of each
  operation and the cookie scheme; it has no `-Input`/`-Output` schema and no
  `HTTPValidationError`; every component schema equals the protocol's export of the same
  name; the JSON and the Swagger UI are served under `/api/v1` (S005, M006).
- **I008-COMPOSITION-ROOT**: `create_app` with an empty environment writes Secure cookies;
  with development settings it does not; production with insecure cookies raises
  `SettingsError`; without an argument it reads `os.environ`; the wired app lets a guest
  start a match against the built-in Random bot and load it (F015, S006).
- **I009-PROPERTIES**: any valid `CreateMatchRequest` starts a match whose settings and
  seats are the ones asked for; any JSON body gets 201 exactly when the protocol accepts
  it and 422 `INVALID_MESSAGE` otherwise, never another status (F008, V004).
- **I010-MANUAL-SMOKE**: `make api` in the background, then `curl` on
  `http://localhost:8000` for every endpoint: the cookie, a snapshot, the refusals; the
  server stopped afterwards.
- **I011-FULL-VALIDATION**: `make check`, `make test-properties`, `make docs`,
  `uv run lint-imports` and `uv run pre-commit run --files <changed files>` pass (S007,
  S008).

**Test Data Requirements**

- **T001-HARNESS-USERS**: BG-21's users (Alice, Bob, an admin, the Random bot, a guest
  without the player role) in the harness's database; sessions are stored straight into
  it by `sign_in`.
- **T002-DICE**: `ScriptedDice((3, 1))` for an opening that White wins; the composition
  root's test uses `build_application()`'s own dice.
- **T003-INVALID-BODIES**: no body; `{`; a `text/plain` body; `length` `"5"`, `5.0`, 0 and
  65; `jacoby` 1; opponent `nobody`; format type `both`; a missing `opponent`; an extra
  field.
- **T004-CLOCK**: the harness's `ManualClock`, advanced by 30 days to expire a session.

## Risk Assessment

- **R001-WEBKIT-SECURE-LOCALHOST**: WebKit may refuse a Secure cookie over
  `http://localhost`. Impact high for BG-30 (no session), probability medium.
  Mitigation: Secure is a setting; `make api` and the end-to-end stack turn it off with
  `BG_ENV=development`; BG-30's WebKit run confirms (Q005).
- **R002-PARALLEL-SHARED-FILES**: BG-17, BG-22 and BG-31 edit the same root files and
  `main.py`. Impact medium, probability high. Mitigation: additive edits only, listed in
  the plan; `uv.lock` is regenerated by `uv lock` after a rebase, and the constraints keep
  the same versions.
- **R003-YOUNG-RELEASES**: FastAPI, uvicorn, Starlette, OpenTelemetry API and httpx2 ship
  often, and the newest releases are younger than two weeks. Impact low, probability
  certain. Mitigation: upper bounds and one uv constraint, commented, for Dependabot to
  widen (Q017).
- **R004-STARLETTE-TEST-CLIENT**: Starlette 1.10's `TestClient` deprecates `httpx` in
  favour of `httpx2`, and `filterwarnings = ["error"]` turns the warning into a failure.
  Impact medium, probability certain with `httpx`. Mitigation: `httpx2` is the dev
  dependency (Q017).
- **R005-FASTAPI-VALIDATION-MODE**: FastAPI validates bodies in Python mode, where strict
  models refuse arrays for tuples and text for UUIDs or dates. Impact low:
  `CreateMatchRequest` holds none (BG-19 R002). Mitigation: the property I009 checks that
  FastAPI and the protocol's JSON-mode validation agree on every body.
- **R006-GUEST-SESSION-OVERWRITE**: a cross-site form posting to
  `/api/v1/guest-sessions` arrives without the cookie (SameSite=Lax) and so creates a
  guest whose cookie replaces the victim's. Impact low (a guest loses its matches, which
  M2 cannot recover anyway), probability low. Mitigation: recorded for BG-24's Origin
  allowlist and ADR-010 (Q019).
- **R007-SPEC-VERSUS-FRAMEWORK**: the OpenAPI document depends on FastAPI's generator.
  Impact medium (BG-25's drift check), probability medium on upgrades. Mitigation: I007
  pins the parts the client generator relies on.

## Open Questions

Every question below has been decided for this ticket; the decisions are recorded so that
BG-24, BG-25, BG-26, BG-29, BG-30 and M3 can rely on them.

### Q001-PACKAGE-LAYOUT
**Question:** Where does the delivery layer go, and how is it split?

**Decision:** `backgammon_server/api/`, flat: `app.py` (`create_api`, `RestUseCases`),
`paths.py` (the prefix and the paths the API names), `sessions.py` (the cookie and
principal resolution), `errors.py` (the refusal table and the handlers), `views.py`
(application to wire values), and one router module per resource: `health.py`,
`identity.py` (guest sessions and the current user), `matches.py`.
The settings go to `infrastructure/settings.py`, as ADR-002 and the ticket place them.
Tests: `test_api_*.py`, `test_settings.py`, `test_create_app.py` and the helper module
`server_api.py`, beside BG-21's.

**Rationale:** one module per concern keeps each reviewable (Y100) and lets BG-24 reuse
`sessions.py` and `errors.py` without the REST routes; flat modules keep imports short
(Y109).

**Impact:** BG-24 adds a WebSocket module to `api/` and includes its router in
`create_api`.

### Q002-ROUTES-AND-STATUSES
**Question:** What are the final paths, methods and statuses?

**Decision:** A001 to A005: the ticket's paths, with the match's path parameter named
`match_id`; 201 for both creations; 200 for reads and for a repeated guest visit; 401,
403, 404 and 422 as F007 to F009 list; 405 and 500 as the handlers of L003 give them.
`POST /api/v1/matches` also answers `Location: /api/v1/matches/{match_id}`.

**Rationale:** the ticket's proposal, with `match_id` rather than `id` so the generated
client's parameter says what it is; `Location` is the standard answer to a 201.

**Impact:** BG-25's client exposes these operations; BG-26 calls them.

### Q003-REPEATED-GUEST-VISIT
**Question:** What does `POST /api/v1/guest-sessions` do when the request already carries
a session?

**Decision:** if the cookie resolves to a principal, answer 200 with that user's
`UserView`, create nothing and set no cookie. If it is missing, unknown or expired,
create a guest and answer 201 with a new cookie.

**Rationale:** a client can call it on every start without losing its guest, and with
it every match the guest has started (FR-201); an explicit sign-out arrives with
accounts in M3. Answering 409 would push the same check onto every client.

**Impact:** BG-26 may call it unconditionally at start-up instead of `GET /me` first;
the operation documents both 200 and 201.

### Q004-COOKIE
**Question:** What is the cookie's name, value and attributes?

**Decision:** `bg_session`, whose value is the session id (an opaque 256-bit token from
the id source); HttpOnly; SameSite=Lax; `Path=/` so that `/api` and `/ws` both get it;
host-only (no `Domain`); Secure unless the settings turn it off; `Max-Age` the
session's own lifetime (`expires_at - created_at`, rounded up to whole seconds), so the
cookie and the session end together; no `Expires`, which every browser in the matrix
replaces with `Max-Age`.

**Rationale:** ADR-005 and the plan's auth decisions (opaque server-side session,
HttpOnly, Secure, SameSite=Lax). Deriving `Max-Age` from the session itself means one
lifetime, set once in the composition root (BG-21 Q015). A `__Host-` prefix would need
Secure everywhere, including local development, so it waits for ADR-010.

**Impact:** BG-24 reads `bg_session` from the socket's cookies; BG-30's end-to-end
tests find the cookie under that name.

### Q005-SECURE-COOKIES-ON-LOCALHOST
**Question:** How do browsers treat a Secure cookie on `http://localhost`, and how does the
server cope?

**Decision:** Secure is a setting, `BG_COOKIE_SECURE`, true by default; `false` is
accepted only with `BG_ENV=development`, and `make api` sets both. What the project
knows, without a browser test here: Chromium, and Firefox in its recent versions, treat
`http://localhost` as a potentially trustworthy origin and keep a Secure cookie set over
it; WebKit (Safari, and Playwright's WebKit) has historically refused one, so it is the
browser to confirm. BG-30 runs WebKit end to end and records the answer; until then, the
end-to-end stack should run with `BG_ENV=development` and `BG_COOKIE_SECURE=false`, which
works in every browser.

**Rationale:** secure by default (an unset variable never weakens a cookie), and a
production server cannot be misconfigured into sending its session over plain HTTP,
while local development works in every browser.

**Impact:** BG-29's Compose files set the two variables for development and end-to-end
runs only; BG-30 confirms; the decision feeds ADR-010.

### Q006-SETTINGS
**Question:** How are settings read: `pydantic-settings`, or a small model?

**Decision:** a small Pydantic model over an injected mapping:
`Settings.from_environ(environ)`, with `BG_ENV` (`development` or `production`, default
`production`) and `BG_COOKIE_SECURE` (default `true`). Only `BG_` variables are read;
unknown ones are ignored (so the documented `BG_DATABASE_URL` and `BG_ANTHROPIC_API_KEY`
can be set before their tickets), empty ones count as unset, and a bad value raises
`SettingsError` naming the variable. No `.env` file is read by the server.

**Rationale:** two settings do not justify two more packages (`pydantic-settings` and
`python-dotenv`); injecting the mapping keeps tests hermetic (Y103), with no environment
patching; Pydantic's lax mode already parses booleans. Docker Compose reads `.env` for
the containers (BG-29). When secrets arrive (BG-34, M3), the loader can become a
`pydantic-settings` class without changing its callers.

**Impact:** `AGENTS.md` documents the variables; a third environment (`test`) can be
added when a ticket needs behaviour that differs from development.

### Q007-PRINCIPAL-RESOLUTION
**Question:** How does a request become a `Principal`?

**Decision:** FastAPI's `APIKeyCookie` (`bg_session`, scheme `SessionCookie`,
`auto_error=False`) reads the cookie and documents it; `authenticate` raises the
application's `AuthenticationError` when it is missing or empty, and otherwise calls
`ResolvePrincipal`, whose `SessionNotFoundError` and `SessionExpiredError` pass through;
all are 401. Protected routes depend on `principal_dependency`, built per app from the
wired `ResolvePrincipal`; the guest-session route depends on
`optional_principal_dependency`, which turns a refusal into `None`.

**Rationale:** one path for every request (FR-205); the application already has the
right error, "no valid session stands behind the request", so no second hierarchy is
needed; `auto_error=True` would answer FastAPI's own 401 body instead of an
`ErrorResponse`. 401 answers carry no `WWW-Authenticate` challenge: cookie sessions have
no registered scheme.

**Impact:** BG-24 calls `authenticate(resolve_principal,
websocket.cookies.get(SESSION_COOKIE_NAME))` for the socket.

### Q008-ERROR-MAPPING
**Question:** Which status and code does each error get?

**Decision:** the table of L002, in `refusal_for`: application errors by class, most
specific first; engine errors through the protocol's `error_code`, with 409 for a state
that refuses the command and 422 for an unknown play; everything else 500
`INTERNAL_ERROR`. Expected refusals keep their own messages, which BG-21 wrote for
clients (PY513); failures answer `INTERNAL_ERROR_MESSAGE` and are logged.
`BotNotFoundError` is 422 `NOT_FOUND`: the bot is named by the request's body, not its
path. `UserNotFoundError` and `ConflictError` are 500: they only escape on corrupt data,
a bug or an id collision.

**Rationale:** BG-21 grouped its errors for this mapping (Q013 there); BG-19 kept the
engine-to-code table in the protocol (Q009 there). One table serves REST now and the
socket's codes in BG-24, which ignores the statuses.

**Impact:** `STALE_TURN` and the engine's codes cannot occur over M2's REST routes, but
are mapped and tested for BG-24 and the bot endpoints of M3.

### Q009-WIRE-RESPONSES
**Question:** How are response bodies serialised?

**Decision:** routes return `wire_response(model, status_code=...)`, a Starlette
`Response` holding `model.model_dump_json()`, and declare the model as `response_model`
for the document only; FastAPI neither re-validates nor re-serialises them.

**Rationale:** BG-19's note: the models are strict, so the wire form is the one the
protocol writes; re-validating a dump in strict Python mode is wasted work and could
refuse what the protocol itself wrote. Each body is checked once, when the model is
built.

**Impact:** a response model's schema in the document is the protocol's (I007); tests
compare bodies with the protocol's own serialisation.

### Q010-REQUEST-VALIDATION
**Question:** How are invalid requests answered?

**Decision:** FastAPI validates the body with the protocol's strict model; every
`RequestValidationError`, malformed JSON included, answers 422 `INVALID_MESSAGE` with a
message listing each error as `body.format.match.length: Input should be less than or
equal to 64`. Path parameters are validated the same way.

**Rationale:** BG-19's error code for a body that is not a valid message; a readable
message names the field (PY513) without a second schema for validation errors.

**Impact:** the document declares `ErrorResponse` for 422 on every route that takes a
body or a parameter, so `HTTPValidationError` never appears.

### Q011-OPENAPI
**Question:** What does the OpenAPI document look like, and where is it served?

**Decision:** OpenAPI 3.1 at `/api/v1/openapi.json`, with Swagger UI at `/api/v1/docs`
(no ReDoc, no OAuth2 redirect page): everything under `/api`, which the Vite proxy
forwards and which leaves the root to the SPA (BG-29). `separate_input_output_schemas`
is off; refusals are documented per route with `ErrorResponse`; each route sets its
operation id (`check_health`, `create_guest_session`, `read_me`, `start_match`,
`load_match`), so that renaming a Python function never changes the contract; tags
`health`, `sessions` and `matches`; `info.version` is the server's version. A contract
test pins these parts and checks that every component schema equals the protocol's own
export.

**Rationale:** ADR-006: one document, generated from the protocol's models; stable
operation ids give the generated client readable function names; schemas identical to
`json_schemas()` let BG-25 add the WebSocket unions to `components` without conflict.
Swagger UI loads its assets from a CDN, which is acceptable for a developer page.

**Impact:** BG-25 exports `create_app().openapi()`, adds the unions and generates the
client; changing an operation id is a contract change.

### Q012-COMPOSITION-ROOT
**Question:** Who builds the FastAPI app, and how does uvicorn start it?

**Decision:** `api.create_api(use_cases, *, session_cookie, random_bot_id)` builds it from
any object with the four use cases (`RestUseCases`, a protocol that `main.Application`
and the tests' `Harness` both satisfy); `main.create_app(environ=None)` reads the
settings, calls `build_application()` and `create_api`; uvicorn runs
`backgammon_server.main:create_app --factory`. Importing `main` still builds nothing.

**Rationale:** ADR-002: only the composition root knows every layer, and the API cannot
import `main`; a protocol avoids a second bundle of the same use cases (Y101), and the
factory keeps tests free to wire their own app.

**Impact:** BG-22's changes to `build_application` need no change here as long as the
four use cases stay on `Application`; BG-24 extends `RestUseCases` or adds its own.

### Q013-MATCH-REQUEST
**Question:** How does a `CreateMatchRequest` become a `NewMatch`?

**Decision:** L004. A match to points always plays the Crawford rule and never the
Jacoby rule; a money session never the Crawford rule; the cube limit and the variant are
the engine's defaults. `random` is the built-in Random bot, whose id `main` passes in;
the principal plays White against it.

**Rationale:** BG-19 Q013 (no Crawford flag; the union makes invalid mixes impossible);
BG-21 Q014 and Q022 (bots are users; colours only label sides).

**Impact:** a later request field (a side, a bot id) maps here without touching the use
case.

### Q014-VIEWS
**Question:** How do application values become wire values?

**Decision:** `user_view` maps a principal or a player to a `UserView` through the
explicit `USER_KINDS` table; `snapshot_view` passes the match id, the version as `seq`,
the two players as `SeatsView` and the state to the protocol's `match_snapshot`.

**Rationale:** BG-19 Q011: vocabularies translate through explicit tables, so renaming an
application kind fails a test instead of changing the wire.

**Impact:** U005 fails when `UserKind` and the wire's kinds drift.

### Q015-BOT-NOT-FOUND
**Question:** What does the API answer when `random` names no bot?

**Decision:** 422 `NOT_FOUND`, with the application's message.

**Rationale:** in M2 only a mis-wired server can do it, but the mapping is per error, and
once M3 lets a request name any bot, a bot that does not exist is a problem with the
body (422), not a missing resource at the request's URL (404).

**Impact:** tested by wiring an app whose `random_bot_id` names a guest.

### Q016-PORT-AND-MAKE-TARGET
**Question:** How does a developer run the API?

**Decision:** `make api`: `BG_ENV=development BG_COOKIE_SECURE=false uv run uvicorn
backgammon_server.main:create_app --factory --reload --reload-dir backend --host
127.0.0.1 --port 8000`. Port 8000 as `AGENTS.md` reserves it; loopback only; reload
watches `backend/` alone, so the polling reloader does not scan `.venv` or
`node_modules`.

**Rationale:** the ticket's port; uvicorn without its `standard` extra reloads by
polling, which stays cheap on the backend's few hundred files.

**Impact:** BG-26's Vite proxy targets `http://localhost:8000`; BG-29's image runs the
same factory on `0.0.0.0:8000`.

### Q017-PACKAGES
**Question:** Which releases are locked, and how are younger ones held back?

**Decision:** every new package was released at least 14 days before 2026-12-24:

| Package | Version | Released | Why |
|---|---|---|---|
| fastapi | 0.166.0 | 2026-12-09 | runtime; `<0.167` (0.167.0 is from 2026-12-10, later ones younger) |
| starlette | 1.10.0 | 2026-10-24 | runtime, imported for its `HTTPException`; `<1.11` (1.11.0 is from 2026-12-18) |
| uvicorn | 0.56.0 | 2026-12-07 | runtime, the process; `<0.57` (0.57.0 is from 2026-12-14) |
| opentelemetry-api | 1.46.1 | 2026-12-04 | FastAPI's dependency; root uv constraint `<1.46.2` (2026-12-17) |
| anyio | 4.16.0 | 2026-11-01 | Starlette's dependency |
| annotated-doc | 0.0.7 | 2026-11-18 | FastAPI's dependency |
| h11 | 0.16.0 | 2025-04-24 | uvicorn's and httpcore2's dependency |
| httpx2 | 2.18.1 | 2026-12-07 | dev: Starlette's `TestClient`; `<2.18.2` (2026-12-23) |
| httpcore2 | 2.18.1 | 2026-12-07 | httpx2's dependency, pinned by it |
| truststore | 0.10.5 | 2026-10-12 | httpx2's dependency |

`pydantic`, `typing-extensions`, `typing-inspection`, `idna` and `click` are already
locked. `httpx2` replaces the `httpx` the ticket's guidance expected: Starlette 1.10's
`TestClient` imports `httpx2` and deprecates `httpx` with a warning, which
`filterwarnings = ["error"]` would turn into failing tests. `pydantic-settings` is not
used (Q006). uvicorn comes without its `standard` extra; BG-24 adds a WebSocket library.

**Rationale:** the project's rule for new dependencies; bounds and the constraint state
why in comments, so Dependabot can widen them once the releases have aged.

**Impact:** `uv lock` after a rebase keeps these versions.

### Q018-IMPORT-CONTRACTS
**Question:** Which import contracts change?

**Decision:** the layers contract becomes `main`, then `api | infrastructure`, then
`application` (`api` no longer optional), so `api` and `infrastructure` never import
each other; the existing contracts keep the application free of FastAPI, the protocol
and the adapters, and only `main` importing `infrastructure`. Three contracts are added
after the existing ones:
- protected: only `backgammon_server.main` imports `backgammon_server.api`;
- forbidden: `backgammon_server.infrastructure` imports no `fastapi`, `starlette`,
  `uvicorn`, `httpx`, `httpx2` or `backgammon_protocol`: adapters know neither the web
  nor the wire;
- forbidden, direct imports only: `backgammon_server.api` imports no `random`, `secrets`
  or `uuid`: session and match ids come from the application's id source.

**Rationale:** the task's rules (`api` imports the application and the protocol, never
an adapter; only `main` wires everything) and ADR-002 (protocol models and FastAPI stay
in the delivery layer). FastAPI and Starlette import `uuid` and `secrets` themselves, so
the last contract counts only the layer's own imports.

**Impact:** `uv run lint-imports` checks 11 contracts, 7 of them on the server.

### Q019-CSRF-AND-ORIGINS
**Question:** What protects the cookie-authenticated routes from cross-site requests?

**Decision:** in M2, SameSite=Lax (no cookie on a cross-site `POST`), JSON bodies (a
cross-site form cannot send `application/json`, and `text/plain` fails validation) and
no CORS headers. The remaining gap is R006. An Origin check for unsafe methods joins
BG-24's Origin allowlist or ADR-010.

**Rationale:** the slice's state-changing routes all need the session, which a
cross-site request does not carry; the guest-session route only creates a guest.

**Impact:** BG-24 may apply its allowlist to unsafe REST methods as well.

### Q020-GUESTS-UNRATED
**Question:** How are guests unrated?

**Decision:** a guest is a user of kind `guest`, shown as such in every `UserView`; M2
rates nobody, and M4's ratings will rate registered users only (the PRD's FR-201). No
field or code path is added for it now.

**Rationale:** Z113: there is no rating to exclude a guest from yet.

**Impact:** M4 filters on the kind.

### Q021-TESTS-AND-PROPERTIES
**Question:** How are the routes tested, and how large are the properties?

**Decision:** `TestClient` against `create_api` over BG-21's `Harness` (real use cases and
in-memory database, manual clock, counting ids, scripted dice), on `https://testserver`
so Secure cookies travel back; setup steps that call use cases directly run with
`asyncio.run`. The two properties of I009 run a twentieth of the profile's examples, at
least 25 (25 locally, 100 in CI, 5,000 at night), each against one module-scoped client.

**Rationale:** the ticket asks for the real app with in-memory adapters; BG-21's harness
already holds the users and fakes (Z303). Each example is a full HTTP round trip, so the
budget follows BG-21 Q025's scaling.

**Impact:** the measured cost is recorded in the plan.

### Q022-DOCS
**Question:** Where is the REST API documented?

**Decision:** a new page in the wire protocol chapter,
`.knowledge/02-protocol/04-rest-api.md` (endpoints, the cookie, principals, refusals and
codes, the OpenAPI document, running it locally), listed in the chapter index and the
master index; a "The server's delivery layer" section in `architecture.md` and a
development bullet for `make api`; `AGENTS.md` (variables, port, target); the make table
of the daily workflow page; the server README; reST docstrings for the API reference.

**Rationale:** the REST endpoints are part of the wire contract the chapter describes;
the docs site mirrors the chapter, so the page is published with no `docs/` change.

**Impact:** BG-25 adds how to regenerate the client; BG-24 adds the socket's pages.
