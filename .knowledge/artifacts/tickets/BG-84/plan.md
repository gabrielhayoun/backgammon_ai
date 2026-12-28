# Implementation Plan: ChatGPT bots in the server's catalogue, beside Claude

**File:** `.knowledge/artifacts/tickets/BG-84/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-84/spec.md`
**Task ID:** BG-84
**Created:** 2026-12-28
**Author:** Hayoun-Gabriel
**Status:** Done but for the owner's steps, uncommitted (one BG-84 commit after review)

---

## Progress Summary

**Status:** Done. The commit point (X001) and the live game (M001) stay unchecked, for the owner.
**Last Updated:** 2026-12-28
**Completed Steps:** 10 / 10

---

## 0. Preconditions and Risks

- Branch `ft/BG-84-chatgpt-seats` from `origin/main`, in its own worktree. No commit, push or pull request by the agent; `.github/` is untouched.
- No OpenAI or Anthropic call, no `.env` read, no Docker, no browser: every test uses a fake `LlmClient` or a fake transport.
- Risks: R001 (the live call is untested until the owner adds credit), R002 (prices).

## 1. Implementation Strategy

- **Test first, outside in:** the model table, the settings, the guard, the composition root with a fake client, the REST catalogue, the operator's command; then the contract and the docs.
- **One builder for both providers:** `claude_entries` and `openai_entries` share `_llm_entries`, so Claude's behaviour is exercised by the tests that already exist.

## 2. Requirements Traceability

| Spec item | Steps | Checks |
|---|---|---|
| S001, Q001, Q004 | P001, P004 | U001, I001 |
| S002, Q002, Q003 | P002, P003, P004 | U003, I002 |
| S003, Q008 | P004 | I002 |
| S004, S005 | P004 | I002 |
| S006, Q009 | P007 | `test_compose_llm.py`, which reads the Compose files |
| S007 | P009, P010 | K001 |
| Q011 | P006, P008 | `make check-types` |
| S008 | M001 | the owner |

## 3. Implementation Steps (P###)

- [x] **P001-MODELS**: `OPENAI`, `OPENAI_MODELS`, `PAID_MODELS` (tests first).
- [x] **P002-SETTINGS**: `BG_OPENAI_DIFFICULTY`, `BG_OPENAI_KILL_SWITCH` (tests first).
- [x] **P003-GUARD**: `LlmGuard.for_provider` (tests first).
- [x] **P004-WIRING**: `_llm_entries`, `openai_entries`, `openai_client_from`, `usage_of(provider=)`, stand-ins, `catalogue_bot_ids`, `built_in_bots`, `build_application`, `create_app`; the tests of Claude updated to the new seeded bots (tests first).
- [x] **P005-OPERATOR**: the `llm` command's texts and status line (tests first).
- [x] **P006-API-TEXT**: the REST descriptions, then `make gen-types`.
- [x] **P007-COMPOSE**: `compose.yaml`, `compose.e2e.yaml`, the Dockerfile's comment, a test that reads them.
- [x] **P008-DOCS**: `AGENTS.md`, the settings page, the LLM players page, the Claude page's pointer, the REST page, the epic file.
- [x] **P009-VALIDATE**: `nice -n 10 make check`; the server suite with `BG_TEST_DATABASE_URL` (bot counts in the start-up message updated); `make docs`.
- [x] **P010-PRE-COMMIT**: `uv run pre-commit run --files <changed files>`.

## 4. File Change Summary (W###)

- **W001** `backend/server/src/backgammon_server/` (`infrastructure/llm.py`, `infrastructure/settings.py`, `application/llm_guards.py`, `main.py`, `bots_cli.py`, `api/catalogue.py`, `api/matches.py`, `api/arena.py`) and `backend/server/tests/`.
- **W002** `compose.yaml`, `compose.e2e.yaml`, `Dockerfile` (a comment), `contracts/openapi.json` and `frontend/src/shared/api/generated/` (regenerated).
- **W003** `AGENTS.md`, `.knowledge/` (the LLM players page, the settings page, the REST page, the epic file, this spec and plan).

## 5. Testing Checkpoints (K###)

- [x] **K001-CHECK**: `nice -n 10 make check`.
- [x] **K002-POSTGRES**: the server suite with `BG_TEST_DATABASE_URL=postgresql://backgammon@127.0.0.1:55499/backgammon`.
- [x] **K003-DOCS**: `make docs`; `uv run pre-commit run --files <changed files>`.

## 6. Commit Points (X###) and the owner's step (M###)

- [ ] **X001-BG-84**: one commit, by the owner.
- [ ] **M001-LIVE-GAME**: after the owner adds credit to the OpenAI account and approves the spend, one recorded game, for example `uv run backgammon-arena gpt-6-luna random --games 1 --seed 1 --env-file .env --record runs/gpt --max-spend-usd 2`, and the figures added to the LLM players page.

## 7. Validation Results

- `nice -n 10 make check` exits 0: 9,395 Python tests passed and 210 skipped for want of Docker, backend coverage 98.35%, 3,038 frontend tests, and the contract and the generated client up to date.
- The server suite with `BG_TEST_DATABASE_URL=postgresql://backgammon@127.0.0.1:55499/backgammon`: 3,080 passed, none skipped (the start-up message's bot counts are 16 added, 11 of 11 available, since the two ChatGPT users are seeded; the PostgreSQL-only `test_create_app_postgres.py` carries the new count).
- `make docs` builds with no warning; `uv run pre-commit run --files <changed files>` passes.
- No browser, Docker, OpenAI or Anthropic call was made.
- New tests: `test_chatgpt_wiring.py` (35: the model table, the catalogue with both, one or no client, the guards shared, whole matches with records and comments, the deadline, a restart, a stand-in, the arena, the client builder and `create_app`), `test_compose_llm.py` (6), and additions to `test_llm_guards.py` (4), `test_settings.py`, `test_bots_cli_llm.py` (2). `server_paid.py` holds the rig that `test_claude_wiring.py` and the new file share.
