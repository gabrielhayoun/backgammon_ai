# Implementation Plan: Bot API match reads and matches the operator sets up

**File:** `.knowledge/artifacts/tickets/BG-60/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-60/spec.md`
**Task ID:** BG-60
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Completed (the commit point waits for review)

---

## Progress Summary

**Status:** Completed: every step done and validated; the commit point waits for review
**Last Updated:** 2026-12-25
**Completed Steps:** 8 / 8

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- The branch `ft/BG-60-bot-match-reads` from `main` at "feat(server): merge guest-session
  hardening (BG-52) (#63)"; `uv sync` and `npm ci --prefix frontend` done.
- Docker running, for the PostgreSQL tests and the manual run only (the fixtures'
  `postgres:17.11`, Ryuk off, and one container of the run, on port 55470); everything
  started is removed at the end.
- No commit, push, merge or rebase; no new package; no change under `.github/` or `sdk/`.

**Open questions (from spec Q###)**
- None blocking. Q001 (the detail is a new route, BG-50's snapshot route stays), Q003 (404
  for a stranger) and Q006 (what the command prints) are worth review.

**Risks (from spec R###)**
- **R001-SOCKET-DISCOVERY**, **R002-LIST-BUILDS-SESSIONS**, **R003-SDK-COMPATIBILITY**:
  documented in the Bot API page.

## 1. Implementation Strategy

- Test-first (Y415), inside out, each step keeping `uv run pytest backend` green.
- The list shares BG-44's page loop (`summarise`) and the poll's broken-match handling
  (`owed_decisions`): both extracted from code that already had tests, which stay green.

## 2. Requirements Traceability

- **F001**: P001. **F002**, **F003**: P002. **F004**: P002, P005. **F005**: P003.
  **F006**: P004, P005.
- **S001**, **S002**: P001 to P003. **S003**: P005. **S004**: P004, P005. **S005**: P003,
  P006. **S006**: P007, P008.

## 3. Implementation Steps (P###)

- [x] **P001**: protocol: `bot_matches.py` (`BotMatchSummary`, `BotMatches`,
  `BotMatchDetail`), the schema roots, the fixtures from their generator; protocol tests
  (U001).
- [x] **P002**: application: the errors, `summarise` (extracted from `ListMyMatches`),
  `owed_decisions` (extracted from `ListBotDecisions`), the values, `ListBotMatches`,
  `GetBotMatch`, `SetUpBotMatch`; tests on both stores through the mini rig (U002).
- [x] **P003**: api: the views, `checked_cursor`, the two routes, `BotUseCases`; tests
  (U003, I001).
- [x] **P004**: `main.py`: the two reads in `Application`, `SetUpBotMatch` in `Operator`;
  the package, OpenAPI and wiring tests, and the test that no route reaches the operator's
  use case (I003, I004).
- [x] **P005**: `bots_cli.py`: `match`, its arguments and output; tests (I002).
- [x] **P006**: `make gen-types`: `contracts/openapi.json` and the generated client.
- [x] **P007**: whole matches between two bots over REST, and over a socket against REST,
  and through the composition root (I001).
- [x] **P008**: docs (the Bot API page, the bot-tokens guide, the REST page, the message
  reference, the overview, the indexes, `architecture.md`, the server's README,
  `AGENTS.md`) and validation (`make check`, `make docs`, `pre-commit`, the manual run).

## 4. File Change Summary (W###)

New files:

- **W001** `backend/protocol/src/backgammon_protocol/bot_matches.py`,
  `backend/protocol/tests/test_bot_matches.py`
- **W002** `backend/server/src/backgammon_server/application/`: `bot_matches.py`,
  `summaries.py`, `list_bot_matches.py`, `get_bot_match.py`, `set_up_bot_match.py`
- **W003** server tests: `server_bot_reads.py` (the mini rig over any store),
  `test_bot_match_reads.py` (the use cases on both stores), `test_api_bot_match_views.py`,
  `test_bot_match_routes.py`, `test_bot_matches_between_bots.py`
- **W004** this ticket's `spec.md` and `plan.md`

Changed files:

- **W005** protocol: `__init__.py`, `schema.py`, the fixture generator and the tests that
  know the package, the schemas and the fixtures
- **W006** server: `application/` (`__init__.py`, `errors.py`, `bot_decisions.py`,
  `list_my_matches.py`), `api/` (`__init__.py`, `bots.py`, `bot_channels.py`, `cursors.py`,
  `history.py`, `views.py`), `bots_cli.py`, `main.py`; the tests that follow (the rig, the
  package, OpenAPI, operator wiring, the guests' command, the cursors, the bots' command)
- **W007** `contracts/openapi.json`, `contracts/fixtures/protocol-messages.json`,
  `frontend/src/shared/api/generated/**` (regenerated, never edited)
- **W008** docs: `.knowledge/02-protocol/` pages and index, `architecture.md`,
  `backend/server/README.md`, `AGENTS.md`

## 6. Testing Checkpoints (K###)

- **K001**: after P002 (the use cases on both stores). **K002**: after P005 (the server
  suite). **K003**: after P008.

## 7. Commit Points (X###)

- [ ] **X001**: one BG-60 commit after review.

## 8. Final Validation & Acceptance

- `make check` (with Docker), `make docs`, `uv run pre-commit run --files <changed>`;
  `make test-properties` is left to CI.
- The manual run's transcript in the session's scratchpad; nothing left running.

## 9. Rollback Plan

- Revert the branch's changes; no migration to undo.

## Implementation Log (Populate During /implement)

- **P001**: the three bodies, `BotMatchDetail` extending `BotMatchSummary`; validators
  keep a line consistent with itself (finished means a winner, a result and an end) and a
  detail's decision the bot's own, present exactly when `owes_decision`; four fixtures,
  the finished detail from a forfeited match.
- **P002**: `summarise` and `owed_decisions` extracted; `ListBotMatches` asks the sessions
  only for the page's matches in progress; `GetBotMatch` refuses a stranger with the
  message of a missing match; `SetUpBotMatch` also bounds the length by the wire's 64, so
  that every match a bot lists is one the protocol can write.
- **P003**: the routes; `checked_cursor` moved from the history route to `cursors.py`.
- **P004**: `Application` gains `list_bot_matches` and `get_bot_match`; `Operator` gains
  `set_up_bot_match`.
- **P005**: `match WHITE BLACK` with `--length`, `--money` and `--jacoby` in one exclusive
  group, so no option can contradict another.
- **P007**: the socket-against-REST match showed that both bots are asked to be ready
  between games: the first `ready` starts the game and the other's decision goes stale
  (`STALE_TURN`), which the page now says.
- **P008**: the docs and the validation below.

## Key Decisions and Deviations From Plan

- **Q001**: the ticket proposed `GET /api/v1/bot/matches/{id}` with the decision and the
  result, and BG-50 already serves that path with a `MatchSnapshot` that BG-51's client
  reads strictly. The richer read is `GET /api/v1/bot/matches/{id}/detail`; BG-50's route
  is unchanged.
- **Q003**: 404 for a stranger, on the new route only.
- A socket that said `hello` before the operator set a match up does not learn of it until
  its next `hello` (R001); the list and the long-poll do.

## Validation Results

- `make check` exits 0 with Docker: 5,852 backend tests, PostgreSQL's included, at 100%
  line and branch coverage; 2,457 frontend tests in 112 files; mypy, ruff, ESLint, `tsc`,
  the import contracts and the contract drift check pass. (The first runs failed on two
  contract tests that counted the operations and the paths, and on the frontend's fixture
  test that names the generated schemas; both now know the two new ones.)
- `make docs` builds with warnings as errors; `uv run pre-commit run --files` on the 56
  changed and new files passes.
- The manual run over PostgreSQL 17.11 (the API on port 8070, my own container on 55470,
  started with `--rm` and stopped at the end): two bots registered with tokens from
  `backgammon-bots`, a 1-point match set up with `backgammon-bots match`, both bots
  listed it (`owes_decision` true) and played it to its end over the long-poll pair (50
  commands each); the detail read agreed from each side (`won` and `lost`, the same
  `finished_at`, no decision); a stranger bot listed nothing and got 404 `NOT_FOUND`, with
  the message of a missing match, on the match; no token, a cookie alone and a malformed
  token got 401; the command refused the same bot twice, an unknown id and a missing
  database; the server's log and the transcript hold no token.
