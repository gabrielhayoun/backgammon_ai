# Spec: Docker image and Compose stack

**File:** `.knowledge/artifacts/tickets/BG-29/spec.md`
**Task ID:** BG-29
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `conf/BG-29-docker-compose`, uncommitted; Q001, Q003 and
Q011 are worth the owner's confirmation)

---

## Overview

- **Summary.** Package the slice:
  - one multi-stage `Dockerfile` whose non-root runtime serves the API, the match sockets
    and the built single-page app from a single uvicorn worker;
  - `compose.yaml`: PostgreSQL with a named volume, a one-shot migration job and the app,
    each with a health check;
  - `compose.override.yaml` for development: uvicorn with reload, and Vite on port 3000
    proxying `/api` and `/ws` to the app;
  - `make docker-up`, `make docker-down` and `make docker-logs`;
  - a small, tested piece of the server's delivery layer that serves the built app, with
    the deep-link fallback (`/matches/<id>` answers `index.html`).
- **Problem.** Until now the product runs as two hand-started processes (`make api`,
  `make dev`), nothing can start it on a machine without the toolchain, and the server
  cannot serve its own frontend: a reload of `/matches/<id>` would be a 404. BG-30's browser
  suite, BG-37's database and the M2 acceptance run all need one command that starts
  everything.
- **Goals.**
  - The image holds only the server's dependency closure and the built app, and runs as
    a user that is not root.
  - Nothing secret is in a file or a layer: Compose reads `BG_` variables from the
    environment, with safe development defaults.
  - Starting the stack needs nothing but Docker, and stopping it never deletes data.

## Success Criteria

- **S001-IMAGE**: `docker build .` builds the production image: the SPA built with Node,
  the server's dependency closure (no dev tools, no Anthropic SDK, no `backgammon_training`)
  from `uv.lock`, a slim runtime as user 10001, one uvicorn worker (AC 1).
- **S002-SERVING**: from that one process, `/api/v1/health`, `/ws/matches/<id>`, the SPA at
  `/` and the deep link `/matches/<id>` all answer (AC 1).
- **S003-COMPOSE**: `compose.yaml` starts `db`, `migrate` and `app` in dependency order, with
  a health check for each long-running service; `migrate` applies the migrations and
  exits 0; a second run changes nothing (AC 2, adjusted by Q001).
- **S004-DEV**: `compose.override.yaml` enables reload and runs Vite on 3000 proxying
  `/api` and `/ws`; after `make docker-up`, `http://localhost:3000` serves the app (AC 3, 5).
- **S005-TARGETS**: `make docker-up`, `docker-down` and `docker-logs` exist, each with a
  `help` line (AC 5).
- **S006-NO-EXTRAS**: no Redis and no service beyond `db`, `migrate`, `app` and, in
  development, `web` (AC 6).
- **S007-DOCS**: the daily-workflow page, `AGENTS.md`, the architecture's runtime view, the
  repository tour, the setup page and the README say how to run the stack.

## Requirements Analysis

### Functional requirements

- **F001-STATIC-DIR**: `BG_STATIC_DIR` (`Settings.static_dir`, a path, unset by default)
  names the build of the frontend. `create_app` mounts it after the API; unset, the app
  serves the API alone.
- **F002-FILES**: a file of the build is served as it is, with its type and an `ETag`.
  Files under `assets/`, whose names carry their content's hash, get
  `Cache-Control: public, max-age=31536000, immutable`; every other response of the
  app, `index.html` included, gets `no-cache`.
- **F003-FALLBACK**: a `GET` or `HEAD` whose path is not a file and has no file extension
  is answered with `index.html` and status 200: the routes of the app (`/matches/<id>`).
- **F004-MISSING-FILE**: a path with an extension that is not a file is a 404, not HTML.
- **F005-SERVER-PATHS**: a path whose first segment is `api` or `ws` that no route of the
  API takes is a 404 in the API's JSON error (`NOT_FOUND`), never the app.
- **F006-READ-ONLY**: other methods are 405; a socket that no route takes is refused; a
  path cannot leave the build folder.
- **F007-START-UP**: a `BG_STATIC_DIR` without an `index.html` stops the server with a
  `SettingsError` that names the variable.
- **F008-HEALTH**: the image's `HEALTHCHECK` and the app's Compose health ask
  `GET /api/v1/health`, with the Python of the image (there is no curl).
- **F009-MIGRATE**: `migrate` runs `backgammon-db upgrade head` from the app's image once per
  start, after `db` is healthy; `app` starts when `migrate` completed successfully.
- **F010-ORIGINS**: Compose sets `BG_ALLOWED_ORIGINS` to the page's origin: the published
  port on `localhost` and `127.0.0.1`, and in development port 3000 too.
- **F011-DEV**: in development, `app` runs the `server-dev` stage (editable install,
  `--reload` on the mounted `backend/`), and `web` runs Vite with `BG_DEV_API_URL` at the
  `app` container.

### Non-functional requirements

- **N001-NON-ROOT**: the image's `USER` is the numeric `10001:10001`; the container has a
  read-only root file system, a `/tmp` in memory, no capabilities and
  `no-new-privileges`.
- **N002-NO-HOST-ACCESS**: `compose.yaml` mounts nothing from the host; only the override
  does, read-only, for the sources. Nothing mounts the Docker socket; nothing is
  privileged.
- **N003-NO-SECRETS**: no secret in a layer or a committed file; the default database
  password is a development value, and the database has no port on the host.
- **N004-PINNED**: base images are official, at exact tags at least 14 days old (Q004).
- **N005-LISTENING**: the published ports bind `127.0.0.1` only.
- **N006-SMALL**: the runtime has no compiler, no Node and no uv.

## Technical Approach

- **The image** (`Dockerfile`, 9 stages, the repository root as context, `.dockerignore` as
  an allowlist):
  - `frontend-deps`, `frontend-build`, `web-dev`: Node 24 and `npm ci`, the production
    build (`tsc -b && vite build`, which type-checks against `contracts/fixtures`), and
    Vite's image for development;
  - `uv`, `venv-release`, `venv-dev`: Python with uv; `uv sync --frozen --no-dev
    --package backgammon-server` into `/opt/venv`, non-editable for the release, editable
    for development;
  - `server-base`, `server-dev`, `server`: slim Python, the user, the environment and the
    health check; the last stage, the production image, adds the venv, the build and
    `BG_STATIC_DIR=/app/static`.
- **Serving** (`backgammon_server/api/spa.py`): `SinglePageApp`, a Starlette `StaticFiles`
  subclass, and `mount_single_page_app(app, directory)`; wired in `create_app`.
- **Compose**: `compose.yaml` (`db`, `migrate`, `app`, volume `db-data`),
  `compose.override.yaml` (`app` on `server-dev`, `migrate` on the same dev image,
  `web`).
- **Make**: `docker-up` (`docker compose up --build --detach --wait --remove-orphans`),
  `docker-down` (`docker compose down`), `docker-logs`; `BG_BUILD_CA_FILE` exported from
  `NODE_EXTRA_CA_CERTS`.

### Related ADRs

- ADR-002 (layers: `spa.py` is delivery code and imports no adapter), ADR-005 (one instance,
  no Redis), ADR-006 (the image builds from the committed client), ADR-009 (the migration
  job).

### Code Quality Considerations (Coding Standards IDs)

- PY400 and PY401 (docstrings), PY118 (mypy strict), PY501 (the start-up error is a
  `ValueError` turned into the settings' `SettingsError`), Y415 and Z300 (behaviour tests
  first), Z303 (a real build and the real Starlette app, no mocks).

## Testing Strategy

- **U001 to U008** (`backend/server/tests/test_api_spa.py`, over the real REST API of a
  harness, with a fixture build in `tmp_path`):
  - U001-ROOT-AND-FALLBACK: `/` and `/matches/<id>` answer `index.html`, 200, `text/html`;
  - U002-FILES: a file is sent as it is; `assets/` is immutable, everything else
    `no-cache`; an `If-None-Match` gets 304; `HEAD` gets the headers;
  - U003-MISSING-FILE: a missing script or `robots.txt` is a 404;
  - U004-SERVER-PATHS: `/api`, `/api/v1/nothing`, `/api/v2/health` and `/ws` are the JSON
    `NOT_FOUND`; the API's health, docs and guest sessions still answer over the app;
  - U005-READ-ONLY: `POST` is 405; `/%2e%2e/secret.txt` is a 404; a socket is refused;
  - U006-START-UP: no `index.html` or no folder is a `ValueError`;
  - U007-WIRING (I001): `create_app` with `BG_STATIC_DIR` serves the build and the API;
    without it the app serves the API alone and `/` is 404; a folder without a build is a
    `SettingsError` naming `BG_STATIC_DIR`;
  - U008-SETTINGS (`test_settings.py`): `BG_STATIC_DIR` is read as a path; unset or empty
    is `None`.
  - `test_api_package.py` knows the new module and its exports.
- **Integration (by hand, once, at the end; the transcript is in the plan):** build the
  production image; `docker compose up -d --wait`; the migration applied (`\dt`,
  `alembic_version`) and run again; health, `/`, a deep link, an asset, a guest, a match;
  the match socket (a wrong `Origin` refused with 403, a play acknowledged, the Random bot
  answering from the process pool inside the read-only, non-root container); the
  development images built and probed alone, with Vite proxying to the app, sockets
  included; `docker compose down --volumes` for what the run created.
- **Not tested here:** the override's mounts and reload (`docker compose config` validates
  the file; it is the developer's own workflow), and CI (BG-30 runs the stack there).

## Risk Assessment

- **R001-CA-PROXY**: a network that intercepts TLS breaks every download of the build.
  Mitigation: the optional build secret `ca` (Q009).
- **R002-ONE-PROJECT-NAME**: the project is named `backgammon-ai`, so two checkouts share
  containers and the volume. Mitigation: one stack per machine is the intended use;
  `COMPOSE_PROJECT_NAME` overrides it.
- **R003-DEV-IMAGE-DRIFT**: the dev images copy the sources at build time and mount the
  live ones over them. Mitigation: a lockfile or configuration change says `make docker-up`
  again (it rebuilds), in the docs.
- **R004-PARALLEL-SHARED-FILES**: BG-27, BG-28 and BG-36 edit `frontend/src/` and the
  server's `main.py`, `settings.py` and `test_settings.py`. Mitigation: the edits here are
  additive and small (Q002), and listed in the plan.

## Open Questions

### Q001-SCOPE
**Question:** The ticket puts PostgreSQL and the migration job in M3 (BG-37). Where do
they go?

**Decision:** `compose.yaml` has `db` and `migrate` now, as the plan says, since
`backgammon-db` (BG-35) already exists and the app needs only `BG_DATABASE_URL`, which the
server reads from BG-36. BG-37 keeps: the database port on `127.0.0.1` in the override, an
empty database per e2e run, `.env.example`, `make db-up` on Compose, and the restart check.

**Rationale:** one file that already has its final shape; BG-37 shrinks to a check.

**Impact:** until BG-36 merges, `db` is migrated and idle, and the app keeps its data in
memory (the docs say so).

### Q002-SPA-SERVING
**Question:** How does one process serve the app, and where does the code live?

**Decision:** `api/spa.py`, a `StaticFiles` subclass mounted at `/` after the API
(F001 to F007), set by `BG_STATIC_DIR`. Unknown `/api` and `/ws` paths are the JSON 404, a
missing file with an extension is a 404, any other unknown path is `index.html`.
`create_app` calls `mount_single_page_app`; the OpenAPI document does not change.

**Rationale:** a mount goes after every route, so the API wins without ordering tricks; a
`StaticFiles` subclass keeps its path-traversal protection, `ETag` and `HEAD`. An unset
variable keeps the tests, `make api` and `export-contracts` unchanged. Not serving the app
for a missing `.js` avoids a page of HTML where a script was expected.

**Impact:** a few lines in `main.py`, one field in `Settings`; BG-36 edits the same files
(additively).

### Q003-COOKIE-AND-ORIGINS
**Question:** Production cookies are Secure, and Secure cookies over plain
`http://localhost` are refused by some browsers. What does the stack do?

**Decision:** the image defaults to production: secure cookies, no allowed origin. The
Compose stack is a local, plain-HTTP stack, so `compose.yaml` sets `BG_ENV=development` and
`BG_COOKIE_SECURE=false` as variables (`${BG_ENV:-development}`), with
`BG_ALLOWED_ORIGINS` at the published port's page on `localhost` and `127.0.0.1`; the
override adds port 3000. Behind TLS: `BG_ENV=production BG_COOKIE_SECURE=true`.

**Rationale:** the choice is deliberate and visible at the top of the file, and the
server's own refusal (insecure cookies outside development) still guards a production
deployment, which would set `BG_ENV` itself.

**Impact:** documented in `AGENTS.md` and the daily-workflow page.

### Q004-BASE-IMAGES
**Question:** Which base images, and which tags?

**Decision:** official images at exact tags (Docker Hub's `last_updated`, the day the tag
was last built; the 14-day cut is 2026-12-10):
- `node:24.23.0-trixie-slim`, 2026-12-01 (24.24.0 is 2026-12-19: too new);
- `python:3.13.17-slim-trixie`, 2026-10-24 (3.13.18 is 2026-12-23: too new);
- `postgres:17.11`, 2026-11-06 (BG-35 recorded its build as 2026-11-05; 17.12 is
  2026-12-19: too new);
- uv `0.12.20` from PyPI, installed with pip into the build stage only: 2026-09-28, the
  date `uv --version` prints, and the version the repository already runs.

**Rationale:** Debian-based images avoid musl surprises with `psycopg[binary]` and with
Rolldown's and Tailwind's native binaries; `slim` keeps the runtime small. uv is not an
official image (`ghcr.io/astral-sh/uv` is not in the allowed list), hence pip.

**Impact:** tags are not digests. Dependabot's `docker` ecosystem would keep them current,
but that file is CI configuration and needs the maintainer's approval (hand-off).

### Q005-IMAGE-LAYOUT
**Question:** How is the environment built and moved?

**Decision:** `uv sync --frozen --no-dev --no-editable --package backgammon-server` into
`/opt/venv` in a build stage, copied whole into the runtime, which has the same Python
image, so the interpreter's path matches; bytecode is compiled at build
(`UV_COMPILE_BYTECODE`), and `PYTHONDONTWRITEBYTECODE` keeps the runtime read-only.

**Rationale:** the lockfile decides every version; `--package` installs the server's
closure only (alembic, fastapi, psycopg, pydantic, sqlalchemy, starlette, uvicorn,
websockets, and the engine, protocol and AI packages); the runtime holds no uv, pip
cache or compiler.

**Impact:** the image is 65 MB compressed (300 MB on disk in Docker Desktop: the Python
base is 160 MB of it, the environment 74 MB, the app 0.5 MB).

### Q006-DATABASE-URL
**Question:** Does Compose read `BG_DATABASE_URL`?

**Decision:** no. It reads `BG_DATABASE_PASSWORD` (default `backgammon`) and builds the
URL for the containers: `postgresql://backgammon:<password>@db:5432/backgammon`.

**Rationale:** `make db-up` tells developers to `export BG_DATABASE_URL=...@127.0.0.1:55432`;
a host variable of the same name would otherwise replace the container's URL and break the
stack.

**Impact:** a password with characters that need URL escaping is not supported by the
default; letters and digits are fine.

### Q007-ENTRY-POINTS
**Question:** What does `make docker-up` run, and how is the production file run alone?

**Decision:** `docker compose up --build --detach --wait --remove-orphans`, which merges
the override: Vite on 3000 is the ticket's acceptance URL. `COMPOSE_FILE=compose.yaml`
runs the production file alone, the app serving the build on 8000. `docker-down` is
`docker compose down` (no `--volumes`); `docker-logs` follows the last 100 lines.

**Rationale:** the ticket's acceptance run is `make docker-up` then
`http://localhost:3000`; the variable is Compose's own, so no extra target.

**Impact:** BG-30's workflow names its files with `-f`, which leaves the override out.

### Q008-HARDENING
**Question:** How hardened is the app's container?

**Decision:** non-root user 10001, `read_only: true` with a `/tmp` tmpfs (the bots' worker
processes), `cap_drop: [ALL]`, `no-new-privileges`; the same for `migrate`.

**Rationale:** cheap, and checked by the smoke test, which plays a move against the
Random bot through the process pool under these settings.

**Impact:** anything that must write needs a volume or a tmpfs.

### Q009-TLS-PROXY
**Question:** How does the build work behind a TLS-intercepting network?

**Decision:** the optional build secret `ca`, as `frontend/e2e/Dockerfile` does: Compose's
`build-ca` secret is the file `BG_BUILD_CA_FILE` (the Makefile sets it from
`NODE_EXTRA_CA_CERTS`; `/dev/null` otherwise), and the three downloading steps export it as
`NODE_EXTRA_CA_CERTS`, `PIP_CERT` or `SSL_CERT_FILE`.

**Rationale:** the build fails on this machine without it; the secret never reaches a
layer (the image history was checked).

**Impact:** none elsewhere.

### Q010-ENV-FILE
**Question:** Is there an `.env.example`?

**Decision:** no, in this ticket: `.env*` files cannot be written in this environment.
The variables, their defaults and their meaning are in `AGENTS.md` and the daily-workflow
page, and `compose.yaml` states them at its top.

**Rationale:** every variable has a safe default, so the stack needs no `.env`.

**Impact:** BG-37 lists `.env.example` among its paths; it writes it.

### Q011-E2E-COMPOSE
**Question:** Does this ticket write `compose.e2e.yaml`?

**Decision:** no; BG-30 does. The ticket lists it in BG-29's criteria, but its shape
depends on decisions that are BG-30's: how the Playwright image reaches the stack, whether
dice are seeded (only there, never in production settings), and an empty database per run.

**Rationale:** writing it blind would guess BG-30's spec.

**Impact:** BG-30 builds on `-f compose.yaml -f compose.e2e.yaml`; see the plan's hand-off.

### Q012-DEV-MOUNTS
**Question:** What does the override mount?

**Decision:** `./backend` read-only for the app and the migration job (the editable
install points there), and `frontend/src`, `frontend/dev`, `frontend/index.html` and
`contracts/fixtures` read-only for Vite. `node_modules` stays in the image.

**Rationale:** the developer's own live-reload workflow; narrow mounts keep a stale
`node_modules` volume from hiding a dependency change.

**Impact:** validated with `docker compose config`; the images it uses were built and
probed standalone, without mounts.

### Q013-HEALTH-CHECK
**Question:** Where does the app's health check live?

**Decision:** in the image, in the production and the development stage:
`GET /api/v1/health` through `urllib`, every 10 s, 3 s timeout, 20 s start period, 3
retries. `migrate` disables it. `web` has its own, a `fetch` of Vite's page.

**Rationale:** the image is self-describing; Compose inherits it, so `--wait` and
`depends_on: service_healthy` work with one definition.

**Impact:** the image listens on port 8000.
