# Implementation Plan: Docker image and Compose stack

**File:** `.knowledge/artifacts/tickets/BG-29/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-29/spec.md`
**Task ID:** BG-29
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Completed

---

## Progress Summary

**Status:** Completed: every step done and validated; the commit waits for review
**Last Updated:** 2026-12-24
**Completed Steps:** 10 / 10 (X001 waits for the review)

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- The branch `conf/BG-29-docker-compose` from `main` at "feat(frontend): merge the app
  shell, WsClient and GameSession (BG-26) (#48)"; `uv sync` and `npm ci --prefix frontend`
  done.
- Docker running locally. Every command run here follows the rules: no host-path or Docker
  socket mount, no `--privileged`, everything started is removed (`--rm`, or `docker
  compose down --volumes` on the volume this run created), and no `docker rmi`,
  `system prune` or `volume rm` on anything else. The override's mounts were only
  validated with `docker compose config`.
- No commit, push, merge or rebase.

**Open questions (from spec Q###)**
- None blocking: Q001 to Q013 are decided. Q001 (database and migration job now), Q003
  (the local stack's insecure-cookie default) and Q011 (no `compose.e2e.yaml` here) are
  worth the owner's confirmation.

**Risks (from spec R###)**: R001 (P005, P010), R002 (documented), R003 (documented), R004
(section 4).

## 1. Implementation Strategy

- Test first for the one piece of code (the SPA serving): tests, then the module, the
  settings field and the wiring. Then the image, then Compose (production file, then the
  override), the Makefile, the docs, and one validation at the end.
- The image is checked by building and running it, as the ticket asks (integration, no unit
  tests), and the Compose files by running the production file and validating the
  override.

## 2. Steps

- [x] **P001** Branch from `main`, `uv sync`, `npm ci` (preconditions).
- [x] **P002** Spec (`spec.md`): requirements, tests, Q001 to Q013.
- [x] **P003** Tests first: `backend/server/tests/test_api_spa.py` (U001 to U007),
  `test_settings.py` (U008), `test_api_package.py`; red (the module did not exist).
- [x] **P004** `api/spa.py` (`SinglePageApp`, `mount_single_page_app`), `Settings.static_dir`
  (`BG_STATIC_DIR`), the wiring and the start-up error in `create_app`, the package's
  exports; green, `spa.py` at 100% branch coverage; `lint-imports`, mypy and deptry clean;
  `contracts/openapi.json` unchanged.
- [x] **P005** `.dockerignore` (an allowlist) and `Dockerfile` (9 stages): built with the
  TLS-proxy secret, run alone read-only, non-root, capabilities dropped; the image history
  holds no certificate.
- [x] **P006** `compose.yaml`: `db`, `migrate`, `app`, the volume and the build secret;
  `docker compose up --build --detach --wait` from a state with no image.
- [x] **P007** `compose.override.yaml`: `app` on `server-dev`, `migrate` on the same image,
  `web`; `docker compose config` of the merged files; the two development images built
  and run alone, without mounts, Vite proxying to the stack's app.
- [x] **P008** Makefile: `docker-up`, `docker-down`, `docker-logs`, each with a `help`
  line; `BG_BUILD_CA_FILE`; run through `make`.
- [x] **P009** Docs: the daily-workflow page (targets, "Running the stack in Docker"),
  the getting-started index, setup and repository tour, `architecture.md` (runtime view,
  delivery layer), `AGENTS.md` (variables, ports, structure, quick reference), `README.md`,
  `frontend/README.md`.
- [x] **P010** Validation: see section 3.
- [ ] **X001** Commit: squashed into a single BG-29 commit after review.

## 3. Validation (2026-12-24)

- `make check`: green; 4,777 backend tests, backend coverage 100% (the gate is 90%, the
  engine's 100%); 1,659 frontend tests; the generated contract is unchanged.
- `make docs`: builds with warnings as errors.
- `uv run pre-commit run --files <changed files>`: see the report.
- **The image** (`backgammon-ai-app:local`): stages `frontend-deps`, `frontend-build`,
  `uv`, `venv-release`, `server-base`, `server` for production; `web-dev`, `venv-dev` and
  `server-dev` for development. 65 MB compressed, 300 MB on disk (Docker Desktop). User
  `10001:10001`. `/opt/venv` is 74 MB, the built app 0.5 MB; no uv, pip, Node or compiler.
- **Smoke test of `compose.yaml`** (`COMPOSE_FILE=compose.yaml make docker-up`, built
  from a state with no image, 14 s; then `make docker-down`):
  - `docker compose ps`: `app` Up (healthy) on `127.0.0.1:8000->8000`; `db` Up (healthy),
    `5432/tcp` inside the network only; `migrate` Exited (0).
  - Migrations: the log shows "Running upgrade -> 0001"; `\dt` lists `alembic_version`,
    `match_commands`, `match_events`, `matches`, `sessions`, `users`; a second
    `docker compose run --rm --no-deps migrate` logs no upgrade.
  - `docker compose exec app id`: `uid=10001(backgammon)`; read-only root file system,
    `CapDrop=[ALL]`, no mounts.
  - `GET /api/v1/health`: 200 `{"status":"ok"}`; `GET /`: 200 `text/html`,
    `cache-control: no-cache`; `GET /matches/<id>`: 200 the same page; the hashed script:
    200 `text/javascript`, `cache-control: public, max-age=31536000, immutable`;
    `/assets/gone.js`: 404; `POST /matches/x`: 405; `/api/v1/nope`: 404 in JSON
    (`NOT_FOUND`); `/api/v1/openapi.json`: 200.
  - `POST /api/v1/guest-sessions`: 201, a `bg_session` cookie (HttpOnly, SameSite=lax, no
    Secure, by Q003); `POST /api/v1/matches` (Random, to 3): 201 with a `Location`;
    `GET` on it: 200.
  - The match socket (a script with the `websockets` client): `Origin:
    https://evil.example` refused with HTTP 403; the allowed origin gets
    `match_created`, `game_started`, `opening_rolled`, `decision_required`; a
    `submit_play` is acknowledged, then `dice_rolled` and `play_made` of the Random bot
    arrive (its policy ran in the process pool of the read-only, non-root container) and a
    new `decision_required` for the guest.
  - The development images (`server-dev`, `web-dev`), run alone with no mount: uvicorn
    healthy; Vite ready, its health command exits 0, `/api/v1/health` through Vite's
    proxy answers 200 and the socket through it plays as above.
  - Cleanup: `docker compose down --volumes` (the volume this run created), the images
    this run built removed; the other containers on the machine untouched.

## 4. Shared files edited (R004)

- `backend/server/src/backgammon_server/main.py`: the import of `mount_single_page_app` and
  `SettingsError`, the mount at the end of `create_app`, its docstring.
- `backend/server/src/backgammon_server/infrastructure/settings.py`: the field `static_dir`,
  its line in the module docstring, the `Path` import.
- `backend/server/src/backgammon_server/api/__init__.py`: the exports of `spa.py`.
- `backend/server/tests/test_settings.py`, `test_api_package.py`: additive.
- `Makefile`, `AGENTS.md`, `README.md`, `frontend/README.md`, `architecture.md` and the
  getting-started pages: additive; nothing under `frontend/src/`, nothing under
  `.github/`.

## 5. Hand-off

- **BG-30** (`compose.e2e.yaml`, Q011): build on `docker compose -f compose.yaml -f
  compose.e2e.yaml`, which leaves the development override out. Needs from this ticket: the
  app on `127.0.0.1:${BG_PORT:-8000}`, `BG_ALLOWED_ORIGINS` for the page the browser opens
  (the default admits `http://localhost:8000` and `http://127.0.0.1:8000`; a Playwright
  container reaching the app as `http://app:8000` needs that origin in
  `BG_ALLOWED_ORIGINS`), the app's health check for `docker compose up --wait`, and an
  empty database per run (`down --volumes`, or a tmpfs for `db`). Seeded dice, if used,
  belong in that file only. The image takes the TLS-proxy secret through
  `BG_BUILD_CA_FILE`. CI does not build the image yet; adding the build to a workflow is
  CI configuration and needs approval, as does a Dependabot `docker` ecosystem entry
  (Q004).
- **BG-37**: `db` and `migrate` exist (Q001). Left to it: the database port on
  `127.0.0.1` in the override (not 55432 while `make db-up` runs on it), `.env.example`
  (Q010), the migration job in `compose.e2e.yaml`, `make db-up` on Compose, and the
  `docker compose restart app` check, which holds once BG-36 wires `BG_DATABASE_URL`.
  Compose never reads the host's `BG_DATABASE_URL` (Q006); the password variable is
  `BG_DATABASE_PASSWORD`.
- **BG-36**: the app's health check needs no change; it asks `/api/v1/health`, so a 503 for
  a down database marks the app unhealthy.
