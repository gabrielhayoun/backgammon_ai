# Implementation Plan: Bot users and hashed bot tokens issued by the operator

**File:** `.knowledge/artifacts/tickets/BG-49/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-49/spec.md`
**Task ID:** BG-49
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Completed (the commit point waits for review)

---

## Progress Summary

**Status:** Completed: every step done and validated; the commit point waits for review
**Last Updated:** 2026-12-24
**Completed Steps:** 9 / 9

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- The branch `ft/BG-49-bot-tokens` from `main` at "feat(server): merge the match history and
  replay API (BG-44) (#53)"; `uv sync` and `npm ci --prefix frontend` done.
- Docker running, for the PostgreSQL tests only: the `postgres:17.11` image through the test
  fixtures (Ryuk off, no mount, no `--privileged`); every container removed after.
- No commit, push, merge or rebase; no new package.

**Open questions (from spec Q###)**
- None blocking. Q001 (the Bot API's routes stay in BG-50), Q006 (built-in bots hold no
  token) and Q011 (no token without a database) are worth review.

**Risks (from spec R###)**
- **R001-PREFIX-COLLISION**: the unique key and E005's test.
- **R002-LAST-USE-WRITES**: the throttle's test.
- **R003-PARALLEL-SHARED-FILES**: additive edits, listed in section 4.
- **R004-HISTORY**: no command takes a secret.

## 1. Implementation Strategy

- Test-first (Y415), inside out: values, ports and errors; the in-memory store with the
  contract suite; the table, revision and PostgreSQL repository; the token source; the use
  cases; the wiring and the command line; the docs.
- Every step keeps the rest of `uv run pytest backend/server backend/protocol` green.

## 2. Requirements Traceability

- **F001**, **F002**: P001. **F008**: P002, P003, P004. **F009**: P003. **F003** to
  **F007**: P005. **F010**, **F011**: P006. Docs: P007.
- **S001**: P006. **S002**: P004. **S003**: P005. **S004**: P006. **S005**: P002, P003.
  **S006**: P007, P008.

## 3. Plan Steps

- [x] **P001**: values, ids, errors, ports (`BotTokenRepository`, `TokenSource`, `bots()`,
  `new_bot_token_id`); `repr` tests.
- [x] **P002**: in-memory repositories; the token and bot contract tests (K001).
- [x] **P003**: the table, rows, stage, repository, unit of work, key mapping and revision
  `0004`; schema and migration tests; the contract suite on PostgreSQL (K002).
- [x] **P004**: `RandomTokenSource` and `RandomIdSource.new_bot_token_id`, tested.
- [x] **P005**: the five use cases, tested over a rig.
- [x] **P006**: `build_application`, `Operator`, `bots_cli.py` and the console script;
  CLI, no-HTTP and PostgreSQL tests (K003).
- [x] **P007**: the operator page, `architecture.md`, `AGENTS.md`, the READMEs.
- [x] **P008**: `make check`, `make docs`, `pre-commit` (K004).
- [x] **P009**: the log below.

## 4. File Change Summary (W###)

New files:

- **W001** `backend/server/src/backgammon_server/application/bot_tokens.py`,
  `operator_bots.py`, `verify_bot_token.py`
- **W002** `backend/server/src/backgammon_server/infrastructure/tokens.py`
- **W003** `backend/server/src/backgammon_server/infrastructure/postgres/migrations/versions/0004_bot_tokens.py`
- **W004** `backend/server/src/backgammon_server/bots_cli.py`
- **W005** `backend/server/tests/server_bots.py`, `test_bot_tokens.py`,
  `test_token_source.py`, `test_operator_bots.py`, `test_verify_bot_token.py`,
  `test_bots_cli.py`, `test_operator_wiring.py`
- **W006** `.knowledge/02-protocol/05-bot-tokens.md`
- **W007** `.knowledge/artifacts/tickets/BG-49/spec.md` and `plan.md`

Changed files (shared ones, additive edits):

- **W008** `application/ids.py`, `errors.py`, `ports.py`, `__init__.py`;
  `infrastructure/memory.py`, `ids.py`; `infrastructure/postgres/tables.py`, `rows.py`,
  `stage.py`, `repositories.py`, `unit_of_work.py`, `errors.py`, `__init__.py`
- **W009** `main.py` (`tokens`, `verify_bot_token`, `Operator`, `build_operator`,
  `close_operator`); `backend/server/pyproject.toml` (one script)
- **W010** server tests that follow the new ports and the head revision: `server_fakes.py`
  (`CountingIds`, `WrappedUnitOfWork`), `server_sessions.py`, `test_package.py`,
  `test_repository_contract.py`, `test_postgres_migrations.py`, `test_postgres_schema.py`,
  `test_postgres_errors.py`
- **W011** docs: `.knowledge/02-protocol/index.md`, `.knowledge/index.md`,
  `.knowledge/artifacts/architecture/architecture.md`, `AGENTS.md`,
  `backend/server/README.md`

## 6. Testing Checkpoints (K###)

- **K001**: after P002. **K002**: after P003. **K003**: after P006. **K004**: after P008.

## 7. Commit Points (X###)

Squashed into a single BG-49 commit after review:

- [ ] **X001**: squashed into a single BG-49 commit after review.

## 8. Final Validation & Acceptance

- `make check` (with Docker), `make docs`, `uv run pre-commit run --files <changed>`;
  `make test-properties` is left to CI.
- No container labelled `backgammon-ai.tests` is left.

## 9. Rollback Plan

- Revert the branch's changes; on a database already at `0004`,
  `backgammon-db downgrade 0003` first drops `bot_tokens`.

## Implementation Log (Populate During /implement)

- **P001**: `application/bot_tokens.py` (`BotToken` with `with_revocation`, `with_use`,
  `with_changes` and `conflict_with`; `NewToken`; `IssuedToken`), `BotTokenId` and
  `TokenHash`, four errors, and the ports `BotTokenRepository`, `TokenSource`,
  `UnitOfWork.bot_tokens`, `UserRepository.bots` and `IdSource.new_bot_token_id`.
- **P002**: `InMemoryBotTokenRepository` (the new tokens, the revocations and the uses
  staged apart, applied column by column at the commit) and `bots()`;
  `test_bot_token_contract.py`, 14 tests on both stores.
- **P003**: table `bot_tokens`, `token_row` and `token_of`, the stage, `PostgresBotTokenRepository`
  and `bots()`, the two single-column updates of `_write`, the three keys in the error
  mapping, revision `0004` written with `backgammon-db revision -m "bot tokens" --rev-id
  0004`; the migrations tests now expect `0004` as head and `0005` as the template's next
  id.
- **P004**: `infrastructure/tokens.py`: `RandomTokenSource` (`bgb_` and
  `secrets.token_urlsafe(32)`, SHA-256 hex, a strict shape check before any hashing) and
  `RandomIdSource.new_bot_token_id`.
- **P005**: `RegisterBot`, `IssueBotToken`, `ListBots`, `RevokeBotToken` in
  `operator_bots.py`, `VerifyBotToken`; `server_bots.BotRig` for the tests.
- **P006**: `main.py` (`tokens`, `Application.verify_bot_token`, `Operator`,
  `build_operator`, `close_operator`, and the re-exports the command line needs);
  `bots_cli.py` and the script `backgammon-bots`; the CLI tests over memory and over
  PostgreSQL (create, issue, verify, revoke, verify again).
- **P007**: `.knowledge/02-protocol/05-bot-tokens.md`, its two indexes, the REST page's
  note, the daily workflow, `architecture.md`, `AGENTS.md`, the server's README.
- **P008**: validation, below.
- **P009**: this log.

## Key Decisions and Deviations From Plan

- The operator's use cases are not re-exported by `Application` but by the application
  package like every use case; keeping them out of `Application` is what keeps routes from
  receiving them, and `test_operator_wiring.py` checks it.
- `bots_cli.py` may not import adapters (import-linter), so `main.py` re-exports
  `Settings`, `SettingsError` and `StorageError` for it.
- `build_application` has a sixth parameter, `tokens`, hence one `noqa: PLR0913`.
- The ticket's `GET /api/v1/bot/me`, the Bearer dependency and the cookie and Bearer
  separation moved to BG-50 (Q001); renaming and retiring a bot were not built.
- The token contract tests sit in their own file, `test_bot_token_contract.py`, beside the
  rest of the contract suite, to leave the shared file alone.
- A `revoke` prints no time: the use case returns the stored token, and `list` shows the
  first revocation time.

## Validation Results

- `make check`: green. Backend 5,188 tests, 100% of statements and branches (engine 100%);
  frontend 74 files and 1,659 tests; 21 import contracts kept; the contract and the
  generated client up to date (nothing changed there). No PostgreSQL test skipped.
- `make docs`: build succeeded.
- `uv run pre-commit run --files <the 48 changed files>`: every hook passed (ruff, mypy
  strict, import-linter, whitespace and end-of-file).
- The operator's commands were also run once through `main` against a throw-away
  PostgreSQL from the test fixtures: create, issue, list, revoke and a refused prefix.
  No container labelled `backgammon-ai.tests` is left; no volume was created or deleted.
