# Implementation Plan: Guest-session hardening: hashed ids, sliding expiry, Origin checks, rate limits and clean-up

**File:** `.knowledge/artifacts/tickets/BG-52/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-52/spec.md`
**Task ID:** BG-52
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Completed (the commit point waits for review)

---

## Progress Summary

**Status:** Completed: every step done and validated; the commit point waits for review
**Last Updated:** 2026-12-25
**Completed Steps:** 11 / 11

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- The branch `ft/BG-52-guest-session-hardening` from `main` at "feat(server): merge the Bot
  API, a bot WebSocket and a REST long-poll (BG-50) (#61)"; `uv sync` and `npm ci
  --prefix frontend` done.
- Docker running, for the PostgreSQL tests and the manual run only: the test fixtures'
  `postgres:17.11` (Ryuk off) and one container of the manual run, named for this ticket and
  removed at the end.
- No commit, push, merge or rebase; no new package; no change under `.github/`.

**Open questions (from spec Q###)**
- None blocking. Q003 (what the downgrade does), Q006 (a missing `Origin` goes on, `null` is
  refused), Q009 (expiry never touches matches), Q012 (the protocol stays at 2) and Q013 (the
  four settings) are worth review.

**Risks (from spec R###)**
- **R001-ALLOWLIST-FORGOTTEN**, **R002-PROXY-ADDRESS**: documented in the REST page,
  `AGENTS.md` and `SECURITY.md`.
- **R004-UNFINISHED-MATCHES-OF-GONE-GUESTS**: recorded, left to a retention ticket.
- **R006-SHARED-FILES**: P006 and P007 touch `api/app.py`, `main.py` and the test harness,
  which BG-50 changed last; the edits are additive and BG-50's tests stay green.

## 1. Implementation Strategy

- Test-first (Y415), inside out, each step keeping `uv run pytest backend` green; the
  removals of P008 come with the builders the tests share, so that one change fixes them all.
- The contract suite (P004) is the proof that both stores agree; the PostgreSQL run needs
  Docker.
- The frontend changes only through `make gen-types`.

## 2. Requirements Traceability

- **F001**, **F002**: P001. **F003**, **F004**: P002. **F005**: P006. **F006**, **F007**:
  P006. **F008**, **F009**: P006. **F010**: P002, P007. **F011**: P005. **F012**: P008.
  **F013**: P007.
- **S001**: P001 to P003. **S002**: P003. **S003**: P002, P006. **S004**: P006. **S005**:
  P006, P007. **S006**: P002, P004, P007. **S007**: P008, P009. **S008**: P004.
  **S009**: P010, P011.

## 3. Implementation Steps (P###)

- [x] **P001**: application: `Session.token_hash`, `SessionPolicy`, `SessionGrant`,
  `ResolvedSession`, `RemovedGuests`, `SessionHasher`, `SessionRepository.extend`,
  `UserRepository.remove_idle_guests`, `OriginNotAllowedError`; tests (U001, U002).
- [x] **P002**: application: `CreateGuest` and `ResolvePrincipal` (`execute_and_renew`),
  `CleanUpGuests`; tests (U003 to U005).
- [x] **P003**: infrastructure: `Sha256SessionHasher`, the in-memory store (hashed keys,
  staged extensions and removals), PostgreSQL (tables, rows, stage, repositories, unit of
  work), revision `0005`, written with `backgammon-db revision`; tests of the migration up,
  down and over real rows (I002).
- [x] **P004**: the repository contract suite: hashed keys, extension, the clean-up, on both
  stores (I001); one test of the table's contents over the whole app on PostgreSQL.
- [x] **P005**: `infrastructure/settings.py`: the four settings; tests (U009).
- [x] **P006**: api: `limits.py`, `origins.py` (`origin_dependency`), `sessions.py` (grant,
  dependencies with the user's limit), `renewal.py`, the three routers, `app.py`
  (`RestUseCases`, `allowed_origins`, the middleware), `bearer.py` on `admit`; tests
  (U006 to U008, I003 to I005).
- [x] **P007**: `main.py`: `build_application(settings=)`, the limiters, `Operator
  .clean_up_guests`; `guests_cli.py` and its script; tests (U010, I006, I007).
- [x] **P008**: the removals: `UserKind.REGISTERED`, `Role.BOT_OWNER`, `Role.ADMIN`, the
  admin branch of `require_reader`, the wire's `registered`; the tests' builders and
  tests that used them.
- [x] **P009**: `make gen-types`: `contracts/openapi.json` and the generated client; no
  hand edit.
- [x] **P010**: docs: the REST page, the handshake page, the overview's table, the message
  reference, `SECURITY.md`, `architecture.md`, `AGENTS.md`, the daily-workflow page.
- [x] **P011**: validation (`make check`, `make docs`, `pre-commit`) and the manual run; this
  log.

## 4. File Change Summary (W###)

New files:

- **W001** `backend/server/src/backgammon_server/application/clean_up_guests.py`,
  `infrastructure/postgres/migrations/versions/0005_hashed_sessions.py`,
  `api/limits.py`, `api/renewal.py`, `guests_cli.py`
- **W002** server tests: `test_clean_up_guests.py`, `test_api_hardening.py`,
  `test_api_limits.py`, `test_api_renewal.py`, `test_guests_cli.py`
- **W003** `.knowledge/artifacts/tickets/BG-52/spec.md` and `plan.md`

Changed files:

- **W004** application: `identity.py`, `ids.py`, `errors.py`, `ports.py`, `access.py`,
  `create_guest.py`, `resolve_principal.py`, `__init__.py`
- **W005** infrastructure: `tokens.py`, `memory.py`, `settings.py`, `postgres/` (`tables.py`,
  `rows.py`, `stage.py`, `repositories.py`, `unit_of_work.py`)
- **W006** api: `sessions.py`, `origins.py`, `identity.py`, `matches.py`, `history.py`,
  `bearer.py`, `errors.py`, `views.py`, `app.py`, `__init__.py`; `main.py`;
  `backend/server/pyproject.toml` (a script entry, no dependency)
- **W007** protocol: `vocabulary.py` (`UserKind`)
- **W008** server tests that follow: the harness, the rigs, `server_api.py`,
  `server_builders.py` and the tests of the removed users, sessions, the contract suite,
  the migrations, the settings, the composition root, the app, the OpenAPI document and the
  packages' public names
- **W009** `contracts/openapi.json`, `frontend/src/shared/api/generated/**` (regenerated)
- **W010** docs: `.knowledge/02-protocol/` (`01`, `02`, `03`, `04`),
  `.knowledge/00-getting-started/03-daily-workflow.md`,
  `.knowledge/artifacts/architecture/architecture.md`, `SECURITY.md`, `AGENTS.md`

## 6. Testing Checkpoints (K###)

- **K001**: after P003 (application and stores, in memory). **K002**: after P004 (both
  stores, with Docker). **K003**: after P007 (the server, whole). **K004**: after P011.

## 7. Commit Points (X###)

- [ ] **X001**: one BG-52 commit after review.

## 8. Final Validation & Acceptance

- `make check` (with Docker), `make docs`, `uv run pre-commit run --files <changed>`;
  `make test-properties` is left to CI.
- The manual run's transcript in the session's scratchpad, without a cookie value; nothing
  left running, and the one container removed.

## 9. Rollback Plan

- Revert the branch's changes. A database already at `0005` is downgraded first with
  `backgammon-db downgrade 0004`, which deletes its sessions (every guest starts again;
  users, matches and history stay).

## Implementation Log (Populate During /implement)

- **P001**: the values in `identity.py` (`SessionPolicy` with `is_due` and `expiry_from`,
  `SessionGrant`, `ResolvedSession`, `RemovedGuests`), `SessionHasher` and the two new
  repository methods in `ports.py`, `OriginNotAllowedError` as a `PermissionDeniedError`
  (so `refusal_for` answers 403 without a new row).
- **P002**: `ResolvePrincipal.execute` is unchanged for the socket; `execute_and_renew` is
  the REST path; `CleanUpGuests` fixes the cutoff and reports.
- **P003**: the in-memory store stages extensions and removals; PostgreSQL writes an
  extension as an update that only lengthens, and a removal as two `DELETE`s in the
  transaction (sessions of the idle guests, then the guests), counted from the cursor
  result. Revision `0005`: see Q003.
- **P004**: fifteen contract tests on both stores, among them the race of two extensions,
  an extension of a session the clean-up removed meanwhile, and the retention's edge.
- **P005**: four positive whole numbers; the model validator names both variables.
- **P006**: `request.state` carries the grant to `SessionRenewal`; the dependency keeps the
  grant before it counts the call, so a refused call still sets the cookie it slid.
- **P007**: the settings travel into `build_application` and `build_operator`;
  `backgammon-guests` mirrors `backgammon-bots`.
- **P008**: BOB of the tests became a guest; ADMIN and OWNER left with their tests.
- **P009**: `UserKind` loses `registered`; the 403 and 429 of the cookie routes joined the
  document.
- **P010**: see W010.
- **P011**: validation below.

## Key Decisions and Deviations From Plan

- The protocol version stays 2 (Q012); the overview's table gains the row that says why.
- `users.owner_id` stays (Q011): ADR-010 lists the kind and the roles, not the column.
- Expired sessions of guests that have matches are not purged (the clean-up removes the
  sessions of the guests it removes only): one row per guest is no growth worth a rule.
- The per-user limits are constants and the guest limit a setting, as BG-50's Q009 left
  its own (Q008).

## Validation Results

- `make check` exits 0 with Docker: 5,708 backend tests, PostgreSQL's included, at 100% line
  and branch coverage; 2,453 frontend tests in 112 files; mypy, ruff, ESLint, `tsc`, the 21
  import contracts and the contract drift check pass.
- `make docs` builds with warnings as errors; `uv run pre-commit run --files` on the 88
  changed and new files passes.
- The manual run (the API on port 8060, Vite on 3060, PostgreSQL 17.11 in a container made
  for it): headless Chromium played turns against the Random bot and resigned a game through
  the real app; curl showed a cross-origin `POST` refused with 403, a session extended on use
  with its cookie set again (and not again on the next call), an expired session answered 401
  and replaced by a new guest, a 429 with `Retry-After`, and `backgammon-guests clean-up`
  removing the one idle guest and keeping the guest with a match; `sessions` held only
  64-character hashes, and the server's log no cookie value. Everything started was stopped,
  and the container removed.
