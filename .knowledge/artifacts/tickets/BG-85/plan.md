# Implementation Plan: Docker-free development: PostgreSQL tests, a development database and the browser stack suite, natively

**File:** `.knowledge/artifacts/tickets/BG-85/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-85/spec.md`
**Task ID:** BG-85
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `conf/BG-85-docker-free` for the owner's review

---

## Progress Summary

**Status:** Every P### step is done; the commit point waits for the review
**Last Updated:** 2026-12-26
**Completed Steps:** 8 / 8 (the run with a database and the last `make check` are in the final report)

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `conf/BG-85-docker-free` from `origin/main`.
- No commit, push or pull request; no change under `.github/`, to the Dockerfile or to the Compose
  files; no `docker` command anywhere. The PostgreSQL that already runs on `127.0.0.1:55499` is the
  owner's: it is used (its tests make and drop `bg_test_*` databases on it) and never stopped or
  touched otherwise.
- `README.md` is not edited: BG-79 rewrites it.
- No new package; no LLM call (the fake Anthropic API answers).

**Open questions:** all decided in the spec (Q001 to Q010); Q002, Q004 and Q005 are worth the owner's
confirmation.

**Risks:** R001 (P001), R002 (P004), R003 (P003).

## 1. Implementation Strategy

- Test first (Y415) where there is logic: the names and the clean-up, the failures, the local
  server's messages, the runner's settings and its process handling. The browser run itself is the
  validation.
- Share what two callers need once (`scratch_database.py`), so that the test server and the browser
  run have one rule about what they may drop.
- Keep every Docker path as it was.

## 2. Requirements Traceability

- F001: P001; F002: P001, P002; F003: P003; F004: P004, P005; F005: P006.
- N001 to N005, E001 to E006: the steps named; S001 to S005: P007.

## 3. Implementation Steps (P###)

### P001: the test server on an existing server (F001, F002, N002, N003, E001, E002)
Tests first: `test_scratch_database.py` (names, `with_database`, `redacted`, refusals before any
connection, a real create and drop, the command), the named-server tests (the run's names, the
template dropped at the end, the others untouched, two runs, never the container, a missing
server fails and shows no password), `test_postgres_availability.py` (the skip names the variable).
Then `scripts/scratch_database.py` and the change of `server_postgres.py`:
`PostgresServer(start, environ, process_id)`, `maintenance_url()`, `stop()` dropping what the
run made on a named server. The MCP server's tests share the helper and need no change.

### P002: the browser run's database (F002, Q007)
The scratch module's command: `E2E_DATABASE_URL=... scratch_database.py create | drop NAME`, which
reads the URL from the environment and never from an argument (N002).

### P003: the development database (F003, N003, N005, E003, E004)
Tests first: `test_local_postgres.py`: the URLs and options with fakes, finding the programs
and the install message, a stop with no data folder, the command's messages, then a real server in a
temporary folder (TCP only, kept data, a taken port, a migration). Then `scripts/local_postgres.py`,
`make db-local-up`, `db-local-down`, `db-local-url` and `/.local/` in `.gitignore`.

### P004: the runner's logic (F004, N004, E005, E006)
Tests first: `native-stack.test.ts` (the environment, `stackSettings` against
`compose.e2e.yaml`, the choice of browsers, the arguments, a free port, `Services` with real
child processes: waiting, a service that exits, one that cannot start, one that never answers,
one that ignores SIGTERM, the stop order, an environment of its own). Then `scripts/native-stack.ts`,
and `stopServer`'s grace time and its handling of a process that a signal ended.

### P005: the runner (F004, Q005, Q006, Q008, Q009)
`scripts/e2e-native.ts`, `"e2e:native"` in `package.json`, `make e2e-native`: build, scratch
database, the services, the health checks, Chromium by default (the other browsers on request),
Playwright, and the clean-up on every way out (success, failure, SIGINT, SIGTERM).

### P005b: quiet browsers (F006, Q008, Q011)
Added at the owner's request when WebKit played the game's sounds aloud: `e2e/support/sound.ts`
(`soundOff`, `soundOn`), `use.storageState` in both configs, `sound: false` in the sweep's own stored
preferences, `e2e/stack/sound.spec.ts`; the runner's default becomes Chromium alone and `chooseProjects`
loses the Firefox probe. Verified in Chromium only: no WebKit, iPhone or Firefox launch after that.

### P006: the documents (F005, S004)
`.knowledge/00-getting-started/01-setup.md` and `03-daily-workflow.md` (the native path first, Docker
optional), `.knowledge/05-operations/01-running-it.md`, `AGENTS.md` (Environment Setup, Testing,
Quick Reference), the Makefile's help, the blueprint's ticket, this spec and plan.

### P007: gates and the runs
`BG_TEST_DATABASE_URL=... nice -n 10 make check`, and `make check` without it; `make db-local-up`,
`make db-migrate`, the API on the database, `make db-local-down`; `make e2e-native` in memory and
with `E2E_DATABASE_URL` (Chromium only after the owner's request); `make docs`; `uv run pre-commit run --files ...`.

## 4. Validation

See the final report: the counts of the PostgreSQL tests run and skipped, `make check` with and
without the variable, the projects of `make e2e-native` (in memory, and with a database), the local
database's start, migration, API and stop, `make docs` and `pre-commit`. Not done: Firefox where it
does not launch (E005), the Linux image's visual baselines (out of scope).
