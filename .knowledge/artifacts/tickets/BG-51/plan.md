# Implementation Plan: Python bot SDK with an example bot

**File:** `.knowledge/artifacts/tickets/BG-51/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-51/spec.md`
**Task ID:** BG-51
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
- The branch `ft/BG-51-python-bot-sdk` from `main` at "feat(server): merge the Bot API, a
  bot WebSocket and a REST long-poll (BG-50) (#61)"; `uv sync` done.
- No Docker needed: the real-server tests run in the test process over the in-memory
  store (Q010). The manual run uses port 8050, and stops everything it starts.
- No commit, push, merge or rebase; no change under `.github/` (the paths filter already
  lists `sdk/**`); no change under `backend/`.

**Open questions (from spec Q###)**
- None blocking. Q002 (all asynchronous), Q008 (a pinned constant), Q010 (the real-server
  test is in-process over the in-memory store, not a separate process over PostgreSQL) and
  Q012 (the nightly matrix does not list the SDK) are worth review.

**Risks (from spec R###)**
- **R002-REST-BUDGET**: P007 tests that REST costs two calls a decision.
- **R004-IN-PROCESS-SERVER**: P010's waits all have deadlines.

## 1. Implementation Strategy

- Test-first (Y415), inside out, each step keeping `uv run pytest sdk` green and the
  package at 100% line and branch coverage.
- The workspace integration (P001) comes first, so that the type check, the import
  contracts and the coverage gate apply to every later step.

## 2. Requirements Traceability

- **F001** to **F003**: P002. **F004**, **F005**: P003. **F006**, **F007**: P004.
  **F008**: P005. **F009** to **F012**: P006, P007. **F013**: P008. **F014**: P009.
- **S001**: P001. **S002**: P004, P005. **S003**: P003. **S004**: P006, P007.
  **S005**: P008. **S006**, **S007**: P010. **S008**: P011. **S009**: P011.

## 3. Implementation Steps (P###)

- [x] **P001**: the workspace: `sdk/python/pyproject.toml`, the root `pyproject.toml`
  (members, ruff, pytest, coverage, import contracts), the Makefile, `docs/conf.py`,
  `uv.lock`; an empty package that the checks accept.
- [x] **P002**: `errors.py`, `ids.py`, `backoff.py`; tests (U001).
- [x] **P003**: `bot.py` and `ports.py`; tests (U002).
- [x] **P004**: `client.py` and `long_poll.py`; tests over `httpx2.MockTransport` (U003).
- [x] **P005**: `socket_transport.py`; tests over a scripted `websockets` server (U004).
- [x] **P006**: `runner.py`, the serve loop, the pump, the answers, dedupe, resends,
  limits, stop; tests over in-memory fakes of the ports (U005).
- [x] **P007**: the runner's matches: `play_matches`, the idle check, results; the
  property test with injected faults (U005, U006).
- [x] **P008**: `examples/random_bot.py` and its tests (U007).
- [x] **P009**: `__init__.py`: exports, the pinned version, the package test (I005).
- [x] **P010**: the real server: the in-process uvicorn rig, the token from the operator,
  the whole matches, the cut connection, the many matches, the revoked token (I001 to I004).
- [x] **P011**: docs (README, the AI chapter page and indexes, `architecture.md`,
  `AGENTS.md`, the repository tour, the Bot API pointers), validation (`make check`,
  `make docs`, `pre-commit`), the manual run, this log.

## 4. File Change Summary (W###)

New files:

- **W001** `sdk/python/pyproject.toml`, `README.md`, `src/backgammon_bot/` (`__init__.py`,
  `py.typed`, `errors.py`, `ids.py`, `backoff.py`, `bot.py`, `ports.py`, `client.py`,
  `long_poll.py`, `socket_transport.py`, `runner.py`), `examples/random_bot.py`
- **W002** `sdk/python/tests/`: `conftest.py`, helpers (`sdk_fakes.py`, `sdk_server.py`),
  `test_ids.py`, `test_backoff.py`, `test_errors.py`, `test_bot.py`, `test_client.py`,
  `test_long_poll.py`, `test_socket_transport.py`, `test_runner.py`,
  `test_runner_matches.py`, `test_runner_properties.py`, `test_example.py`,
  `test_package.py`, `test_real_server.py`; the helpers `sdk_builders.py`, `sdk_fakes.py`,
  `sdk_rest.py`, `sdk_socket.py`, `sdk_server.py`
- **W003** `.knowledge/03-ai/10-python-bot-sdk.md`; this ticket's `spec.md` and `plan.md`

Changed files:

- **W004** root `pyproject.toml`, `uv.lock`, `Makefile`, `docs/conf.py`, `AGENTS.md`,
  `README.md`
- **W005** `.knowledge/03-ai/index.md`, `.knowledge/index.md`,
  `.knowledge/artifacts/architecture/architecture.md`,
  `.knowledge/00-getting-started/02-repository-tour.md`,
  `.knowledge/02-protocol/05-bot-tokens.md`, `06-bot-api.md`, `01-overview.md`

## 6. Testing Checkpoints (K###)

- **K001**: after P005 (client and transports). **K002**: after P007 (the runner).
  **K003**: after P010 (real server). **K004**: after P011.

## 7. Commit Points (X###)

- [ ] **X001**: one BG-51 commit after review (the lead commits).

## 8. Final Validation & Acceptance

- `make check`, `make docs`, `uv run pre-commit run --files <changed>`; `make
  test-properties` is left to CI.
- The manual run's transcript in the session's scratchpad, with no token; nothing left
  running.

## 9. Rollback Plan

- Revert the branch's changes; no migration and no contract to undo.

## Implementation Log (Populate During /implement)

- **P001**: the workspace member (`members = ["backend/*", "sdk/*"]`), the SDK's
  `pyproject.toml`, ruff's `src`, pytest's `testpaths` and `pythonpath` (the SDK's tests and
  its examples), coverage's `source_pkgs`, mypy's `mypy_path`, four import contracts
  (the SDK imports no server, engine or AI package; the platform never imports it; only
  `client` imports `httpx2`, only `socket_transport` imports `websockets`) and the SDK's
  layers; the Makefile (`PY_PACKAGES`, mypy over `examples/`, 100% for the SDK in
  `test-backend`); `docs/conf.py`. `uv.lock` gains the member. `ci.yml` already lists
  `sdk/**`; no workflow changed. The Docker build's frozen sync still works without the
  SDK's folder (checked in a copy of the build context).
- **P002**: `errors.py`, `ids.py`, `backoff.py` with their tests; a Hypothesis property
  for the backoff. The package's tests mirror the backend's Hypothesis profiles in their
  own `conftest.py`. The limit error is `TooManyCallsError`: `RateLimitedError` is the
  server's name for its own, and two classes of that name made the docs' cross-references
  ambiguous.
- **P003**: the `Bot` protocol (an abstract `choose_play`, four defaults) and the ports
  (`Transport`, `BotApi`, `PollApi`). `bearer.py` builds the header and refuses a token no
  header can carry.
- **P004**: `BotClient` over `httpx2` with the status mapping of M003, and
  `LongPollTransport`; tests over `httpx2.MockTransport` through `FakeRest`.
- **P005**: `SocketTransport`: a reader task that sorts frames, futures keyed by `cmd_id`,
  the close codes of M002; tests over a real scripted `websockets` server
  (`ScriptedSocket`); a `Connector` seam, with a fake connection, for the one race a
  server cannot be made to hit on cue (a write meeting a socket the server has closed).
- **P006**: the runner: `_serving`, the pump, `SeenTurns`, the answers and their resends,
  stop and the grace, cancelling; tests over `FakeTransport`, `FakeApi`, `Sleeper` and
  `ScriptedBot`. Two design findings. A poll lists every pending decision, so a runner
  that polled again before its answer landed would get the decision back: after a batch, a
  pull transport waits for the answers (Q004). And an answer that retried while the pump
  was reconnecting waited its own backoff: Q015.
- **P007**: `play_matches`, the idle check, the results; a Hypothesis property with
  injected faults (a mutation that disabled the dedupe made it fail, a second finding:
  the grace of Q016).
- **P008**: `examples/random_bot.py` with its command line.
- **P009**: `__init__.py` with its exports and a doc example; the package test; the
  README's listing is executed by a real-server test, so it stays true.
- **P010**: `sdk_server.py` serves the composition root's app with uvicorn inside the
  test's loop; `LossyProxy` cuts a connection after the server has answered; the tests
  play whole matches over each transport, two at once, a command line run, the cut on a
  roll and on a play over each transport, and a revoked token before and during a match.
- **P011**: the docs (`sdk/python/README.md`, `.knowledge/03-ai/10-python-bot-sdk.md`, the
  indexes, `architecture.md`, `AGENTS.md`, the root README, the repository tour, the three
  protocol pages that mention the SDK); `make check` (5,770 backend tests, the SDK at
  100% line and branch, 2,453 frontend tests, contract drift), `make docs`, `pre-commit`;
  the manual run (PostgreSQL 17.11 in a container of this run, the API on port 8050, a
  token from `backgammon-bots issue`): a 3-point match over each transport, two in a row,
  and a revoked token; the container and the API were stopped and removed.
