# Implementation Plan: Structured logs with request, match and command correlation (ADR-018)

**File:** `.knowledge/artifacts/tickets/BG-73/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-73/spec.md`
**Task ID:** BG-73
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Completed (the commit point waits for review)

---

## Progress Summary

**Status:** Completed: every step done and validated; the commit point waits for review
**Last Updated:** 2026-12-26
**Completed Steps:** 10 / 10

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- The branch `ft/BG-73-structured-logs` from `main` at be8f612 (BG-69 merged), on top of
  BG-65's metered seat and BG-67's arena; `uv sync` done.
- No Docker (the owner's request): the PostgreSQL tests skip themselves. No commit, push or
  pull request; no change under `.github/`; ports 8000 and 3000 untouched (the manual run
  uses 8173); no image built; no real LLM call; no package added.

**Open questions (from spec Q###)**
- None blocking. Q004 (the request layer outside the error middleware, so a test client no
  longer raises an unhandled exception), Q006 (the fallback side channel in
  `backgammon_ai`) and Q007 (only the process's own environment sets the logs up) are worth
  review.

**Risks (from spec R###)**
- **R001-DUPLICATE**, **R002-SECRET**, **R003-VOLUME**, **R004-DRIFT**: documented in the
  spec.

## 1. Implementation Strategy

- Test first (Y415), inside out: the vocabulary, the handler, the request layer, then each
  place that logs; every step keeps the whole suite green.
- Existing tests keep their meaning: messages are unchanged, so the tests that read them
  still pass; the two that read the old behaviour (the unhandled exception raised again,
  the failure message with a path) and one that counted `INFO` lines were updated.

## 2. Requirements Traceability

- **F001**: P001. **F002**: P002. **F003**: P003. **F004**: P004. **F005**, **F006**,
  **F007**, **F008**, **F009**: P005 to P007. **F010**: P008. **F011**: P009.
  **S008-CANARIES**: P004 and P010.

## 3. Implementation Steps (P###)

Validation: `nice -n 10 make check` (the PostgreSQL tests skip without Docker),
`make docs`, `pre-commit` on the changed files, and the manual run.

- [x] **P001**: the settings: `log_format` (defaults by `BG_ENV`) and `log_level`, in any
  case; tests (`test_logs.py`, U002).
- [x] **P002**: the vocabulary and the context: `application/logs.py` (`EventName`,
  `EventFields`, `event`, `Correlation`, `bind`, `bind_correlation`, `fresh`); tests
  (`test_logs.py`, U001), including concurrent tasks.
- [x] **P003**: the handler: `infrastructure/logs.py` (`JsonFormatter`, `TextFormatter`,
  `Redactor`, `secrets_of`, `configure_logging`); the conftest fixture that restores the
  loggers; tests (`test_logs.py`, U002).
- [x] **P004**: the request layer: `api/request_log.py`, `_ObservedApi` in `api/app.py`, the
  error code left on the request by `api/errors.py`, `RandomIdSource.new_correlation_id`;
  tests (`test_request_log.py`, `test_logs_scenarios.py`, U003, I001) and the canary
  scenario (I002).
- [x] **P005**: sockets and commands: `socket.connected`, `socket.closed` (in a `finally`),
  `socket.refused`, `socket.slow`, `socket.failed`, `command.refused` and `command.failed` in
  `api/connection.py`, `bot_connection.py`, `channels.py`, `bot_channels.py`;
  `command.applied` and `command.repeated` and the ids in `HandleTurnCommand`; the
  correlation carried by `MatchSession`'s submissions; tests (`test_logs_scenarios.py`,
  `test_api_connection.py`, I001).
- [x] **P006**: bots and the arena: `backgammon_ai/fallbacks.py` and the reports of
  `PolicyAgent`, `ClaudeAgent`, `MeteredSeat` and `StandbySeat`; `bot.decided`, `bot.failed`
  and the session's events; `arena.started`; `sweep.completed`; tests (`test_fallbacks.py`,
  `test_policy_agent.py`, `test_llm_agent.py`, `test_logs_scenarios.py`, U004).
- [x] **P007**: paid calls and the rest: `llm.call` in `UsageRecorder`, the guards'
  events, the ratings, analysis, commentary and catalogue events, the composition root's
  start-up events and `configure_logging`; tests (`test_llm_guards.py`,
  `test_logs_scenarios.py`).
- [x] **P008**: uvicorn: `--no-access-log` in `make api` and the Dockerfile's two commands,
  `BG_LOG_FORMAT` and `BG_LOG_LEVEL` through `compose.yaml`.
- [x] **P009**: docs: ADR-018 and its entries in `architecture.md` (the ADR list, a section,
  the quality table), the operator's page and its index entry, `AGENTS.md`, the server
  README; the contract test (`test_logs_contract.py`, I003).
- [x] **P010**: validate: `make check`, `make docs`, `pre-commit`; the manual run on port
  8173 (a guest, a match against the Random bot, a turn over the socket), its lines saved
  and read with `jq`.
