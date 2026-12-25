# Implementation Plan: Bot API: bot WebSocket and REST long-poll

**File:** `.knowledge/artifacts/tickets/BG-50/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-50/spec.md`
**Task ID:** BG-50
**Created:** 2026-12-24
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
- The branch `ft/BG-50-bot-api` from `main` at "feat(server): merge bot users and hashed
  bot tokens issued by the operator (BG-49) (#56)"; `uv sync` and `npm ci --prefix
  frontend` done.
- Docker running, for the PostgreSQL tests and the manual run only: the test fixtures'
  `postgres:17.11` (Ryuk off) or `make db-up`; everything started is removed at the end.
- No commit, push, merge or rebase; no new package; no change under `.github/`.

**Open questions (from spec Q###)**
- None blocking. Q003 (version 2), Q007 (422 for an unknown opponent), Q009 (the values)
  and Q011 (503 over REST) are worth review.

**Risks (from spec R###)**
- **R001-POLL-AND-SHUTDOWN**, **R002-REVOCATION-WINDOW**: documented.
- **R003-PROTOCOL-BUMP**: P009 changes the browser's constant and the tests that wrote 1.
- **R004-SHARED-FILES**: P004 keeps BG-24's tests unchanged.

## 1. Implementation Strategy

- Test-first (Y415), inside out, each step keeping `uv run pytest backend` green.
- The socket base class (P004) is a pure refactor: BG-24's tests are its proof.

## 2. Requirements Traceability

- **F001** to **F003**: P001. **F004**: P002, P005. **F005**, **F007**, **F008**,
  **F010**: P005, P006. **F006**, **F009**: P002. **F011**: P004, P007. **F012**: P002,
  P003. **F013**: P005. **F014**: P008.
- **S001**: P001, P009. **S002**, **S003**, **S005**, **S007**: P005, P006, P008.
  **S004**: P007. **S006**: P002, P003. **S008**: P010. **S009**: P011.

## 3. Implementation Steps (P###)

- [x] **P001**: protocol: `CommandMessage`, `LIMIT_REACHED`, version 2, `bot.py` (messages,
  bodies, parsers), `bot_decision`, schema roots, fixtures; protocol tests (U001).
- [x] **P002**: application: `AuthenticatedBot` and the verifier's answer, the errors, the
  `RateLimiter` port, `require_bot_player`, `record_new_match`, `ListBotDecisions`,
  `StartBotMatch`; tests (U003).
- [x] **P003**: `infrastructure/limits.py`: `InMemoryRateLimiter`; tests (U002).
- [x] **P004**: `api/connection.py`: `SocketConnection` extracted; BG-24's tests green
  (U005).
- [x] **P005**: `api/errors.py` (429, 409, 503, headers), `bearer.py`, `paths.py`,
  `commands.py` and `views.py` mappings; tests (U006).
- [x] **P006**: `bot_feed.py` and the REST routes of `bots.py`; `create_api(bots=)`;
  tests (U004, I001 to I004).
- [x] **P007**: `bot_connection.py`, `bot_channels.py`, the socket route; tests (I005).
- [x] **P008**: `main.py` wiring; whole matches over each transport, the stateful test, the
  composition root, BG-49's wiring test adjusted (I006 to I008).
- [x] **P009**: `make gen-types`; the browser's version 2 and `LIMIT_REACHED` sentence; its
  fixture test knows the bot schemas.
- [x] **P010**: docs: the Bot API page, the message reference, the REST page, the overview,
  the handshake and bot-token pages, the chapter and master indexes, `architecture.md`,
  `contracts/README.md`.
- [x] **P011**: validation (`make check`, `make docs`, `pre-commit`) and the manual run over
  PostgreSQL; this log.

## 4. File Change Summary (W###)

New files:

- **W001** `backend/protocol/src/backgammon_protocol/bot.py`, `backend/protocol/tests/
  test_bot_messages.py`
- **W002** `backend/server/src/backgammon_server/application/bot_decisions.py`,
  `start_bot_match.py`; `infrastructure/limits.py`; `api/bearer.py`, `bot_feed.py`,
  `bot_connection.py`, `bot_channels.py`, `bots.py`
- **W003** server tests: `server_bot_api.py` (the rig), `test_bot_decisions.py`,
  `test_start_bot_match.py`, `test_rate_limiter.py`, `test_bot_feed.py`,
  `test_bot_rest.py`, `test_bot_socket.py`, `test_bot_connection.py`,
  `test_bot_matches_whole.py`, `test_bot_properties.py`
- **W004** `.knowledge/02-protocol/06-bot-api.md`; this ticket's `spec.md` and `plan.md`

Changed files:

- **W005** protocol: `messages.py`, `mappers.py`, `vocabulary.py`, `schema.py`,
  `__init__.py`, tests and `protocol_fixtures.py`
- **W006** server: `application/` (`access.py`, `bot_tokens.py`, `errors.py`, `ports.py`,
  `start_match.py`, `verify_bot_token.py`, `__init__.py`), `api/` (`app.py`,
  `commands.py`, `connection.py`, `errors.py`, `paths.py`, `views.py`, `__init__.py`),
  `main.py`; tests that follow (BG-49's verifier and wiring tests, the package and OpenAPI
  tests, the protocol version in socket tests)
- **W007** `contracts/openapi.json`, `contracts/fixtures/protocol-messages.json`,
  `frontend/src/shared/api/generated/**` (regenerated); `frontend/src/shared/api/
  protocol-version.ts`, `error-messages.ts` and the tests that wrote version 1
- **W008** docs: `.knowledge/02-protocol/` pages and index, `.knowledge/index.md`,
  `.knowledge/artifacts/architecture/architecture.md`, `contracts/README.md`

## 6. Testing Checkpoints (K###)

- **K001**: after P003 (protocol and application). **K002**: after P004 (BG-24 intact).
  **K003**: after P008 (the server). **K004**: after P011.

## 7. Commit Points (X###)

- [ ] **X001**: one BG-50 commit after review.

## 8. Final Validation & Acceptance

- `make check` (with Docker), `make docs`, `uv run pre-commit run --files <changed>`;
  `make test-properties` is left to CI.
- The manual run's transcript in the session's scratchpad; nothing left running.

## 9. Rollback Plan

- Revert the branch's changes; no migration to undo.

## Implementation Log (Populate During /implement)

- **P001**: `CommandMessage` and `check_decision_actions` in `messages.py`, `parse_frame`
  (the shared parser, which now reads a bot envelope's `match_id` and nested `cmd_id`
  into `InvalidMessageError`), `LIMIT_REACHED`, `PROTOCOL_VERSION` 2; `bot.py`;
  `bot_decision` beside `decision_message` (they share the kind and actions); five schema
  roots; ten new fixtures from a fifth scenario; `test_bot_messages.py` and the mapper,
  schema, package and fixture tests.
- **P002**: `AuthenticatedBot` (`VerifyBotToken` returns it; BG-49's tests read
  `.principal`), `LimitReachedError` with `RateLimitedError` and `TooManyMatchesError`,
  the `RateLimiter` port, `require_bot_player`, `players_of` and `record_new_match`
  extracted from `StartMatch`, `ListBotDecisions`, `StartBotMatch`.
- **P003**: `InMemoryRateLimiter`: a sliding window log per key on the injected clock,
  idle keys evicted oldest first; a Hypothesis property checks the window.
- **P004**: `SocketConnection` holds BG-24's reader, sender, queue, aborts and close;
  `Connection` keeps its public interface, and BG-24's tests pass unchanged but for the
  unsupported version, now `PROTOCOL_VERSION + 1`.
- **P005**: `refusal_for` maps the new errors; `Refusal` gains `retry_after`, `challenge`
  and `headers`, and only a 500 is a failure (503 keeps its message); `bearer.py`;
  `bot_ack_message`, `bot_error_message`, `bot_hello_first_message`; `bot_decision_view`,
  `bot_new_match`; the Bot API's paths.
- **P006**: `BotFeed` (subscribers per bot, the long-poll's bell and slot) and `bots.py`
  (five routes; the command body read in JSON mode by a wrap validator; the poll raced
  against the ASGI disconnect); `create_api(bots=)` adds the routes, the socket and the
  `bots` tag.
- **P007**: `BotConnection` and `BotChannels`; tests over `TestClient` and over fake
  sockets.
- **P008**: `main.py` wires the limiter, the two use cases and the channels; whole
  matches over each transport, through the composition root with the real pool, and
  the stateful machine; BG-49's route test now checks that the only routes about bots
  are the Bot API's, and that none registers a bot or issues a token.
- **P009**: `make gen-types`; the browser's `PROTOCOL_VERSION` 2, a sentence for
  `LIMIT_REACHED`, its fixture test reads the bot schemas, and five tests that wrote
  version 1.
- **P010**: `06-bot-api.md`; the overview, the handshake page, the message reference,
  the REST page, the bot-token page, the chapter and master indexes, `architecture.md`,
  `contracts/README.md`, the server's README.
- **P011**: validation below; the manual run over PostgreSQL.

## Key Decisions and Deviations From Plan

- The rate began at 600 calls a minute; the manual run showed a bot playing the Random
  bot at full speed over REST meet it in its third game, so it is 1,200 (Q009).
- `test_bot_connection.py` joined the tests of W003, for a store that fails under a
  socket and for a decision announced twice.
- FastAPI 0.166 wraps included routers, so `app.routes` no longer lists their paths:
  BG-49's route test reads the OpenAPI paths and the sockets' named routes.
- `CommandMessage` is the protocol's now, so the API layer no longer re-exports it (the
  API reference could not resolve the re-export): its modules and tests import it from
  `backgammon_protocol`.
- `contracts.py` keeps building the app with production defaults here; BG-37, merging
  next, switches it to development settings, and the new tests already use development
  settings or an injected application.

## Validation Results

- `make check` exits 0 with Docker: 5,496 backend tests, PostgreSQL's included, at 100%
  line and branch coverage; 1,919 frontend tests in 88 files; mypy, ruff, ESLint, `tsc`,
  the 21 import contracts and the contract drift check pass.
- `make docs` builds with warnings as errors; `uv run pre-commit run --files` on the 90
  changed and new files passes.
- The manual run over PostgreSQL 17.11 (the API on port 8040): a bot registered and given
  a token with `backgammon-bots` finished a 3-point match against the Random bot over the
  REST pair (122 commands, a duplicate acked as one, a stale turn refused 409) and another
  over `/ws/bot` (116 commands); once the token was revoked, `/api/v1/bot/me` answered 401
  and the socket closed with 4401; the server's log never holds the token.
