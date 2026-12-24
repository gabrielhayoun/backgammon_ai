# Implementation Plan: PostgreSQL and the migration job in Docker Compose

**File:** `.knowledge/artifacts/tickets/BG-37/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-37/spec.md`
**Task ID:** BG-37
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (every step done and validated; the commit waits for the review)

---

## Progress Summary

**Status:** every step but X001 done; validation results are at the end
**Last Updated:** 2026-12-24
**Completed Steps:** 9 / 10 (X001 waits for the review)

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- The branch `conf/BG-37-compose-database` from `main` at "build: merge the Docker image and
  the Compose stack (BG-29) (#52)"; `uv sync` and `npm ci --prefix frontend` done.
- Docker running locally. Rules kept: no host-path or Docker-socket mount, no
  `--privileged`; the test project is `bg37test` (own image tag, own ports); only plain
  `docker compose down`, never `--volumes`, `volume rm`, `rmi` or `system prune`; the
  override's dev services (`app`, `migrate` and `web` with mounts) were not started, only
  `db` (no mount) and the validation `docker compose config`.
- No commit, push, merge or rebase.

**Open questions (from spec Q###)**: none blocking. Q001 (the refusal sits in
`database_for`, not in `Settings`), Q003 (`make db-up` on Compose, data kept) and Q005 (no
`.env.example`, which `.env*` rules forbid here) are worth the owner's confirmation.

**Risks (from spec R###)**: R001 (documented), R002 (section 4), R003 (documented).

## 1. Implementation Strategy

- Test first for the refusal, then the code; then the Compose files and Makefile; the real
  run in Docker; the docs; one validation at the end.

## 2. Steps

- [x] **P001** Branch from `main`, `uv sync`, `npm ci` (preconditions).
- [x] **P002** Spec (`spec.md`): requirements, tests, Q001 to Q008.
- [x] **P003** Tests first: `test_composition_root.py` (U001), `test_create_app.py` (U002)
  and the production-defaults tests with an injected application; `test_api_spa.py` and
  `test_contracts.py` over development settings (U003). Red: `database_for` returned the
  in-memory database in production.
- [x] **P004** `main.database_for` refuses production without a URL; docstrings of
  `database_for`, `create_app` and the module; `settings.py`'s docstring; `contracts.py`
  builds the app over `{"BG_ENV": "development"}`. Green: 1,204 server tests pass.
- [x] **P005** `compose.override.yaml`: the `db` port on `127.0.0.1:${BG_DB_PORT:-55432}`;
  `compose.yaml`: header (`BG_DB_PORT`, how the app's URL is built); `Dockerfile`: comment
  only.
- [x] **P006** `Makefile`: `db-up` is `docker compose up --detach --wait db`, `db-down` is
  `docker compose stop db`; `BG_DB_PORT` and `BG_DATABASE_PASSWORD` for the printed URL;
  `DB_IMAGE`, `DB_CONTAINER` and `DB_PORT` removed; `make help` lines.
- [x] **P007** The run in Docker (section "Implementation Log"): the stack in dependency
  order, a second migration, a match, `docker compose restart app`, the production
  refusal in the image, `make db-up`, `make db-migrate`, `make db-down`.
- [x] **P008** Docs: the daily-workflow page, `AGENTS.md`, `README.md`, `architecture.md`.
- [x] **P009** Validation (section 8): `make check`, `make docs`, `pre-commit` on the
  changed files, `docker compose config --quiet` for every Compose file.
- [ ] **X001** Squashed into a single BG-37 commit after review.

## 3. File Change Summary

| File | Change |
|---|---|
| `backend/server/src/backgammon_server/main.py` | `database_for` refuses production without a URL; three docstrings |
| `backend/server/src/backgammon_server/contracts.py` | the export builds the app over a development environment |
| `backend/server/src/backgammon_server/infrastructure/settings.py` | docstring only |
| `backend/server/tests/test_composition_root.py`, `test_create_app.py`, `test_api_spa.py`, `test_contracts.py` | the refusal's tests; development settings or an injected application where production-without-a-database was built |
| `compose.override.yaml`, `compose.yaml`, `Dockerfile` | the dev database port; comments |
| `Makefile` | `db-up`, `db-down` on Compose; `BG_DB_PORT` |
| `.knowledge/00-getting-started/03-daily-workflow.md`, `.knowledge/artifacts/architecture/architecture.md`, `AGENTS.md`, `README.md` | the new behaviour |
| `.knowledge/artifacts/tickets/BG-37/spec.md`, `plan.md` | these documents |

## 4. Shared files edited (R002)

- `backend/server/src/backgammon_server/main.py`, `contracts.py`, `infrastructure/settings.py`:
  small and additive (the refusal and docstrings); nothing in the history API's modules.
- `architecture.md`, the daily-workflow page, `AGENTS.md`, `README.md`: edited lines, no
  new section; the other tickets add theirs.
- Nothing under `frontend/src/`, `backend/ai/`, `.github/`, `pyproject.toml` or `uv.lock`;
  `contracts/openapi.json` and the generated client are unchanged.

## 5. Hand-off

- **BG-30** (`compose.e2e.yaml`): the migration job and the empty database per run are
  yours (Q006). `-f compose.yaml -f compose.e2e.yaml` leaves the development override out,
  so the database has no host port there; the app's `BG_DATABASE_URL` is always set by
  `compose.yaml`. Production now refuses to start without it: any other service or test
  that builds `create_app({})` with the production defaults needs `BG_ENV=development` (or an
  injected application). Seeded dice stay in your file only. Use your own project name and
  image tag when you try it next to other checkouts.
- **BG-46** (the browser-level restart): `docker compose restart app` keeps matches, as the
  transcript below shows, and the app comes back healthy after about 6 s; a socket client
  that says `hello` with `last_seq` 0 gets the whole log again, then the same pending
  decision. The command ids survive too: a resent `submit_play` after the restart was
  answered `duplicate: true`.
- **BG-49**: the operator's commands run in the app container against `BG_DATABASE_URL`
  (already set there), or on the host after `make db-up`.
- **Owner**: `.env.example` (Q005); `docker stop backgammon-ai-db` if an old `make db-up`
  container is still running.

## 6. Testing Checkpoints (K###)

- **K001**: the refusal tests red, then green (P003, P004).
- **K002**: `make check-types` shows no drift (contract unchanged).
- **K003**: the Docker run (below) is green end to end.

## 7. Commit Points (X###)

- [ ] **X001** squashed into a single BG-37 commit after review.

## 8. Final Validation & Acceptance

See "Validation Results" at the end.

## 9. Rollback Plan

Revert the commit: Compose and the Makefile go back to BG-29 and BG-35, and the server
back to BG-36's in-memory fallback in every environment. Nothing in the database changes
(no migration here).

---

## Implementation Log

**Docker run, 2026-12-24.** Project `bg37test`, image `bg37test-app:local` (a scratch
override file names it; the repository's `backgammon-ai-app:local` is untouched), app on
`127.0.0.1:18037`, `-f compose.yaml` plus that scratch file only (no development
override, no mounts).

```
$ docker compose -f compose.yaml -f <scratch>/bg37test.yaml up --build --detach --wait
 Volume bg37test_db-data Created
 Container bg37test-db-1 Created / Container bg37test-migrate-1 Created / Container bg37test-app-1 Created
 Container bg37test-db-1 Started -> Healthy
 Container bg37test-migrate-1 Started -> Exited
 Container bg37test-app-1 Started -> Healthy

$ docker compose ps --all
app       running   Up 24 seconds (healthy)
db        running   Up 31 seconds (healthy)
migrate   exited    Exited (0) 24 seconds ago

$ docker compose logs migrate
Running upgrade  -> 0001, Baseline: guests and bots, their sessions, and the matches with their logs.
Running upgrade 0001 -> 0002, Unfinished matches: a flag on each match, and an index of those not over.

$ curl -i /api/v1/health            -> HTTP/1.1 200 OK  {"status":"ok"}
$ curl -c jar -X POST /api/v1/guest-sessions
{"id":"553842d6-e748-48f4-bd3e-50798cfe1720","display_name":"Guest 1720","kind":"guest"}
$ curl -b jar -X POST /api/v1/matches  {"opponent":"random","format":{"type":"match","length":3}}
HTTP/1.1 201 Created   location: /api/v1/matches/1af8ee08-991c-490a-884d-b0528905e589
```

The socket (a scratch script with the `websockets` client, the allowed origin, the guest's
cookie): the opening roll gave the guest the play, so one play first, then one roll.

```
event seq=1 match_created / seq=2 game_started / seq=3 opening_rolled [2, 1]
decision_required turn_id=3 side=white kind=play
>>> submit_play turn_id=3
event seq=4 play_made (white)          ack duplicate=false
event seq=5 dice_rolled black [3, 6]   event seq=6 play_made (black)   (the Random bot, in the process pool)
decision_required turn_id=6 side=white kind=turn actions=[roll, offer_double, offer_resign]
>>> roll turn_id=6
event seq=7 dice_rolled white [1, 4]
decision_required turn_id=7 side=white kind=play

$ GET /api/v1/matches/<id>   seq 7, phase awaiting_play, game_number 1, dice [1, 4]
$ psql: select seq, event_type, payload->'dice' from match_events
1 MatchCreated | 2 GameStarted | 3 OpeningRolled [2, 1] | 4 PlayMade | 5 DiceRolled [3, 6]
6 PlayMade | 7 DiceRolled [1, 4]

$ docker compose restart app
 Container bg37test-app-1 Restarting / Started       (up --detach --wait: app Healthy, migrate run again)
app       Up 6 seconds (healthy)
db        Up About an hour (healthy)
migrate   Exited (0) 3 seconds ago      (a second run: it logged no "Running upgrade" line)

after the restart, with the same guest cookie:
$ GET /api/v1/matches/<id>   byte-for-byte the body before the restart: yes
$ the event log in PostgreSQL: identical to the one before: yes (7 events, same dice)
socket, hello from seq 0: events 1 to 7 replayed with the same dice, presence, then
  decision_required turn_id=7 side=white kind=play
a resent submit_play with the first play's command id: ack duplicate=true (the command ids
  are stored too)
play on, with a new command id:
  event seq=8 play_made (white), ack duplicate=false
  event seq=9 dice_rolled black [2, 3]   (new dice, drawn once, for the new roll)
  event seq=10 play_made (black)
  decision_required turn_id=10 side=white kind=turn
log: 1..7 unchanged, 8..10 appended
```

The production refusal, in the image, with no variable (`docker run --rm`, no mounts):

```
$ docker run --rm bg37test-app:local
...
backgammon_server.infrastructure.settings.SettingsError: the server cannot run with these
settings: BG_DATABASE_URL: production keeps its data in PostgreSQL, so set it, or set
BG_ENV=development to keep everything in memory
exit code: 1
```

Then the stack down, and `make db-up` over the same volume:

```
$ docker compose -f compose.yaml -f <scratch>/bg37test.yaml down        (no --volumes)
$ COMPOSE_PROJECT_NAME=bg37test BG_DB_PORT=55437 make db-up
docker compose up --detach --wait db
 Container bg37test-db-1 Created / Started / Healthy
PostgreSQL is up. Point the server and the migrations at it with:
  export BG_DATABASE_URL=postgresql://backgammon:backgammon@127.0.0.1:55437/backgammon
$ docker ps          bg37test-db-1   127.0.0.1:55437->5432/tcp   Up 6 seconds (healthy)
$ BG_DATABASE_URL=... make db-migrate    (changed nothing: context lines only, no "Running upgrade")
$ psql   0002 | 10 events | 1 match       (the data of the earlier run, in the same volume)
$ COMPOSE_PROJECT_NAME=bg37test make db-down     docker compose stop db   -> Exited (0)
$ COMPOSE_PROJECT_NAME=bg37test docker compose down                       (no --volumes)
```

`docker compose -f compose.yaml config` shows one published port (the app's); the default
merge shows the database on `127.0.0.1:55432`.

**Left on this machine by the run** (for the owner to delete): the volume `bg37test_db-data`
and the image `bg37test-app:local` (and Docker's build cache). No container of the project is
left.

## Key Decisions and Deviations From Plan

- The refusal sits in `database_for`, not in `Settings` (Q001): a deviation from BG-36's
  Q002, which proposed a `Settings` rule, and the reason is `backgammon-db` and `Settings()`.
- `make db-up` moved onto Compose and keeps its data (Q003); the old throwaway container is
  gone.
- No `.env.example` (Q005); no `compose.e2e.yaml` (Q006).

## Validation Results

Run once, at the end, on a machine under a heavy load from parallel work (load average
above 100):

- `make check`: ruff, ruff format, import-linter, deptry (4 packages), mypy `--strict` clean;
  backend 4,837 tests passed, coverage 100.00% (the gate is 90%, the engine 100%); the
  frontend's 1,659 tests passed in 74 files; `validate-context` OK (170 files);
  `check-types`: "The contract and the generated client are up to date". The first run
  of the frontend step reported three "Failed to start forks worker ... Timeout waiting
  for worker to respond" errors from the overloaded machine (all 1,626 tests that ran
  passed); the step passes on its own rerun, and nothing under `frontend/` changed here.
- `make docs`: build succeeded, warnings as errors.
- `uv run pre-commit run --files <the 16 changed files>`: every hook passed (the frontend
  and context hooks had no file to check).
- `docker compose config --quiet`: `compose.yaml` alone and the default merge of
  `compose.yaml` with `compose.override.yaml` are valid. `compose.override.yaml` alone is
  not a Compose project (it names the build secret `build-ca`, which `compose.yaml`
  defines), as BG-29 designed it.
- Tests added: U001 (3 cases) and the development case in `test_composition_root.py`,
  U002 (2 cases) in `test_create_app.py`; the rest were edited, none removed.
