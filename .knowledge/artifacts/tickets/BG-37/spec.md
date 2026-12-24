# Spec: PostgreSQL and the migration job in Docker Compose

**File:** `.knowledge/artifacts/tickets/BG-37/spec.md`
**Task ID:** BG-37
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `conf/BG-37-compose-database`, uncommitted; Q001, Q003
and Q005 are worth the owner's confirmation)

---

## Overview

- **Summary.** BG-29 already gave `compose.yaml` its `db` service, its one-shot `migrate`
  job and an app that waits for both, and BG-36 made the server read `BG_DATABASE_URL`.
  What is left, and what this ticket does:
  - production refuses to start without `BG_DATABASE_URL` (BG-36's Q002), in the same
    change that gives Compose its database;
  - the development database port, on `127.0.0.1` only, in `compose.override.yaml`;
  - `make db-up` and `make db-down` move onto the Compose `db` service: one database
    definition, one image pin, one volume;
  - the restart check (`docker compose restart app` loses nothing), run and recorded in
    the plan;
  - the documentation: the daily-workflow page, `AGENTS.md`, `README.md`,
    `architecture.md`.
- **Problem.** A production server that quietly keeps matches in memory breaks the promise
  of M3 (US-09, FR-605): a missing variable must stop it, not lose games. And the local
  database was still a throwaway `docker run` beside a Compose database that had no port.
- **Goals.** One path to the database for the stack and for local runs; nothing deleted
  without an explicit command; no secret in a file or a layer.

## Success Criteria

- **S001-REFUSAL**: `BG_ENV=production` (also the default) without `BG_DATABASE_URL` stops
  `create_app` with a `SettingsError` that names `BG_DATABASE_URL` and the way out;
  development keeps the in-memory fallback and its warning; the URL is still never shown.
- **S002-STACK**: `compose.yaml` alone starts `db` (PostgreSQL 17, `pg_isready`, a named
  volume), `migrate` (exits 0, a second run changes nothing) and `app` (healthy) in that
  order, with no port for the database.
- **S003-DEV-PORT**: `compose.override.yaml` publishes the database on `127.0.0.1` only
  (`BG_DB_PORT`, 55432).
- **S004-TARGETS**: `make db-up` starts the database alone and prints the URL to export;
  `make db-migrate` works against it; `make db-down` stops it, keeping the volume;
  `make docker-up` still starts everything.
- **S005-RESTART**: after `docker compose restart app`, a match is still there with its log
  and dice unchanged, and it plays on (recorded in the plan).
- **S006-DOCS**: the variables, the targets and the refusal are documented.

## Requirements Analysis

- **F001-PRODUCTION-REFUSAL**: `database_for(settings)` raises `SettingsError` when
  `settings.env` is `production` and `settings.database_url` is `None` (an empty variable
  counts as unset); the message is `the server cannot run with these settings:
  BG_DATABASE_URL: production keeps its data in PostgreSQL, so set it, or set
  BG_ENV=development to keep everything in memory`. `create_app` calls `database_for`
  unless it is given an application, so uvicorn's factory fails at once, as it does for the
  Secure-cookie rule.
- **F002-DEV-FALLBACK**: unchanged: `BG_ENV=development` without a URL gives the empty
  in-memory database and the startup warning of BG-36.
- **F003-CONTRACT-EXPORT**: `openapi_document` builds the app over `{"BG_ENV":
  "development"}`; the document does not change.
- **F004-DB-PORT**: the override adds `ports: ["127.0.0.1:${BG_DB_PORT:-55432}:5432"]` to
  `db`; `compose.yaml` adds none.
- **F005-MAKE**: `db-up` is `docker compose up --detach --wait db` and prints
  `export BG_DATABASE_URL=postgresql://backgammon:<password>@127.0.0.1:<port>/backgammon`;
  `db-down` is `docker compose stop db`; the Makefile's `DB_IMAGE`, `DB_CONTAINER` and
  `DB_PORT` go away (`BG_DB_PORT` replaces the last, exported so that Compose reads it).
- **N001-NO-NEW-PACKAGE**: nothing added to `pyproject.toml`, `uv.lock` or the frontend.
- **N002-NO-HOST-ACCESS**: `compose.yaml` still mounts nothing; the new port binds
  `127.0.0.1`; nothing is privileged or mounts the Docker socket.
- **N003-NO-DELETION**: nothing in the Makefile removes the volume.

**Edge cases**

- **E001-INJECTED-APPLICATION**: `create_app(application=...)` takes the caller's store
  without checking it: the refusal covers the store the settings name (Q002).
- **E002-BACKGAMMON-DB**: `backgammon-db` reads the same settings without a store; it
  must not refuse in production without a URL for the wrong reason (Q001).
- **E003-COMPOSE-FILE-ALONE**: with `COMPOSE_FILE=compose.yaml`, `make db-up` starts the
  database but publishes no port; the docs say the override does that.
- **E004-OLD-CONTAINER**: a `backgammon-ai-db` container of the old `make db-up` still
  holds port 55432; `docker stop backgammon-ai-db` frees it (documented).

**Out of scope**

- `compose.e2e.yaml`, its migration job and its empty database per run (BG-30, as BG-29's
  Q011 decided); BG-46 runs on it.
- The history API and migration 0003 (BG-44); the operator's commands (BG-49).

## Technical Approach

- **Strategy.** Test first for the one piece of code (the refusal), then the Makefile and
  the Compose files, then the real run in Docker, then the docs.
- **Compose.** `compose.yaml` keeps its shape; its header gains `BG_DB_PORT` and how the
  app's `BG_DATABASE_URL` is built. The override gains the `db` port.
- **Make.** `export BG_DB_PORT ?= 55432`; `DB_URL` from it and from
  `BG_DATABASE_PASSWORD ?= backgammon`.

### Related ADRs

- ADR-005 (one instance, no Redis), ADR-009 (the migration job, the store), ADR-002
  (the rule sits in the composition root).

### Code Quality Considerations (Coding Standards IDs)

- PY400 and PY401 (docstrings of `database_for`, `create_app`), PY501 (the existing
  `SettingsError`), Y415 and Z300 (behaviour tests first), Z303 (the real Settings and
  the real app, no mocks), Z113 (no new setting, no retry loop).

## Testing Strategy

- **U001-REFUSAL** (`test_composition_root.py`): production by default, named, and with an
  empty URL: `database_for` raises the exact message; development without a URL gives the
  in-memory database and no probe.
- **U002-CREATE-APP** (`test_create_app.py`): `create_app({})` and `create_app({"BG_ENV":
  "production"})` raise `SettingsError` naming `BG_DATABASE_URL` and `BG_ENV=development`;
  the production-defaults tests (Secure cookie, the socket's origins, a guest against
  Random) pass an application, which is the production setting over an injected store.
- **U003-EXISTING**: `test_api_spa.py` and `test_contracts.py` build their apps over
  development settings; the contract document and the generated client do not change
  (`make check-types`).
- **Integration, by hand, once (the transcript is in the plan):** `docker compose -f
  compose.yaml up --build --detach --wait` under a test project name; the dependency order
  and the health checks; a second `migrate` run; a guest and a match against Random over
  `curl`, a play and a roll over the WebSocket; `docker compose restart app`; the same
  match, log and dice; play on; the production image without a URL refused; `make db-up`,
  `make db-migrate`, `make db-down` over the same volume; `docker compose down`, never
  `--volumes`.
- **Not tested here:** the override's source mounts (`docker compose config` validates the
  file).

## Risk Assessment

- **R001-LEGACY-CONTAINER**: see E004. Mitigation: documented.
- **R002-PARALLEL-SHARED-FILES**: BG-44 edits `backend/server` (protocol, REST, migration
  0003), BG-27 and BG-28 `frontend/src/`, BG-48 `backend/ai/`; the docs are shared.
  Mitigation: small, additive edits, listed in the plan.
- **R003-DB-UP-PERSISTS**: `make db-up` used to give a throwaway database, and now keeps its
  data across `make db-down`. Mitigation: documented; `docker compose down --volumes`
  starts over, and needs the developer's decision.

## Open Questions

### Q001-WHERE-THE-REFUSAL-LIVES
**Question:** BG-36's Q002 proposed a `Settings` rule, like the Secure-cookie one. Is that
right?

**Decision:** no: the rule is in `main.database_for`, the composition root's choice of
store. `Settings` stays "what the environment says": `Settings()` is the defaults of an
empty environment, and `backgammon-db` (`make db-migrate`) and the tests read it with no
store at all. A `Settings` rule would make those fail with a message about production, or
force every caller to name a development environment. The cost is that the check runs where
the store is chosen, which is the one place that needs it, and `create_app` still fails at
build time with a `SettingsError`, before uvicorn serves anything.

**Rationale:** a rule about a store belongs with the code that picks the store; the
tests and the contract export need one line each (`BG_ENV=development`, or an injected
application), not a change to what `Settings` means.

**Impact:** `test_contracts.py` and `contracts.py` pass `{"BG_ENV": "development"}`;
`test_api_spa.py` too; three tests of `test_create_app.py` inject an application.

### Q002-INJECTED-APPLICATION
**Question:** Does `create_app(application=...)` check the store?

**Decision:** no. The caller built the store; the refusal is about misconfiguration of the
environment, and only `main` and the tests inject.

**Rationale:** the tests that exercise production's cookies and origins keep their meaning
without a database in the test run.

**Impact:** documented in `create_app`'s docstring.

### Q003-DB-UP-ON-COMPOSE
**Question:** Does `make db-up` move onto Compose?

**Decision:** yes: `docker compose up --detach --wait db`, the override publishing the port,
and `make db-down` is `docker compose stop db`. The data lives in the stack's named volume
and survives `make db-down`.

**Rationale:** one definition (image pin, user, database, health check, volume), which is
the ticket's intent ("`make db-up` starts the database alone"); a developer who builds
something with `make api` sees it again under `make docker-up`. The BG-35 version was a
`docker run --rm` of the same image, and the Makefile's copy of the pin goes away.

**Impact:** the old disposable behaviour ("`db-down` removes the data") is gone; starting
over is `docker compose down --volumes`, a decision for the developer. The old container
name `backgammon-ai-db` is no more (E004).

### Q004-DB-PORT
**Question:** Which port, and where is it set?

**Decision:** `BG_DB_PORT`, 55432, in the override only, bound to `127.0.0.1`. Since
`make db-up` now is the Compose service, nothing else uses 55432, so the number from BG-35
is kept and the URL printed before keeps working.

**Rationale:** `compose.yaml` alone (the production file) publishes nothing: the ticket
keeps the database on the machine and off the network.

**Impact:** `BG_DB_PORT` joins `AGENTS.md`'s Compose variables.

### Q005-ENV-EXAMPLE
**Question:** The ticket asks for `.env.example` with development-only values.

**Decision:** not written here: `.env*` files cannot be written in this environment
(BG-29's Q010). Every variable has a default, so the stack needs no `.env`; the variables
are listed in `compose.yaml`'s header, `AGENTS.md` and the daily-workflow page. The file the
owner can add by hand, with the defaults as comments, is:

```
# Compose reads this file. Every line is optional: these are the defaults.
# BG_PORT=8000
# BG_DB_PORT=55432
# BG_DATABASE_PASSWORD=backgammon
# BG_ENV=development
# BG_COOKIE_SECURE=false
# BG_ALLOWED_ORIGINS=http://localhost:8000,http://127.0.0.1:8000
```

**Rationale:** the rule against writing `.env*` is the user's; a documented list serves
the same reader.

**Impact:** an acceptance line of the ticket stays open until the owner adds the file.

### Q006-E2E-COMPOSE
**Question:** The ticket says `compose.e2e.yaml` starts every run on an empty database.

**Decision:** BG-30 writes that file (BG-29's Q011) and owns its migration job and its empty
database; this ticket changes nothing there.

**Rationale:** its shape depends on BG-30's decisions.

**Impact:** see the hand-off in the plan.

### Q007-PASSWORD-IN-THE-URL
**Question:** What password does `make db-up` print?

**Decision:** `BG_DATABASE_PASSWORD` from the shell, else `backgammon`. `make` does not
read `.env`, so a password set only there is not in the printed URL; the docs say so.

**Rationale:** the alternative, asking Compose for its resolved configuration, costs a
process and a parser for a development convenience.

**Impact:** none for the defaults.

### Q008-TEST-ISOLATION
**Question:** How is the Docker run kept from other work on this machine?

**Decision:** project name `bg37test`, its own image tag (`bg37test-app:local`, through
a scratch override file outside the repository), `BG_PORT=18037` and `BG_DB_PORT=55437`;
`docker compose down`, never `--volumes`; no mounts.

**Rationale:** the stack's image tag and volume are shared by name across checkouts.

**Impact:** the plan lists what the run left (a volume and an image).
