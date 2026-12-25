# Implementation Plan: Claude in the product: seat, live kill switch, daily budget and usage

**File:** `.knowledge/artifacts/tickets/BG-65/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-65/spec.md`
**Task ID:** BG-65
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Completed (the commit point waits for review)

---

## Progress Summary

**Status:** Completed: every step done and validated; the commit point waits for review
**Last Updated:** 2026-12-25
**Completed Steps:** 10 / 10

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- The branch `ft/BG-65-claude-in-product` from `main` at "feat(server): merge the built-in
  bot catalogue (BG-63) (#78)", moved forward without a commit onto BG-82's merge (f3f9968):
  the neutral `LlmAgent`, its `before_call` gate and BG-82's `pricing.py`, which this ticket
  uses instead of a copy of its own; `uv sync` and `npm ci --prefix frontend` done.
- No Docker (the owner's request): the PostgreSQL tests skip themselves. No commit, push or
  pull request; no change under `.github/`; ports 8000 and 3000 untouched.
- The key stays in the git-ignored `.env`; only the smoke script reads it, in code, and
  never prints it.

**Open questions (from spec Q###)**
- None blocking. Q002 (dollars), Q003 (the tally), Q004 (hidden and unknown), Q008 (the
  deadline), Q012 (limits) and Q014 (every key sent) are worth review.

**Risks (from spec R###)**
- **R001-ONE-VISITOR**, **R002-PRICES**, **R003-SLOW-HARD**: documented in the Claude page.

## 1. Implementation Strategy

- Test first (Y415), inside out; each step keeps its package's tests green.
- Existing tests keep their meaning: a mapping of agents is still a seating, a match without
  a difficulty reads as before, and the request bodies of the tests send `difficulty: null`.

## 2. Requirements Traceability

- **F001**: BG-82's module. **F002**, **F003**, **F004**: P002, P003. **F005**: P002.
  **F007**: P004. **F006**: P005. **F009**: P006. **F008**: P007. Contract: P008. Docs: P009.
  **S009**: P010.

## 3. Implementation Steps (P###)

Validation: `make check` (the PostgreSQL tests skip without Docker), `make docs`,
`pre-commit` on the changed files. Every module this ticket adds is at 100% line and branch
coverage but `postgres/operator_stores.py`, whose statements need Docker (its contract
suite, `test_llm_stores.py`, runs in memory here and in PostgreSQL where Docker runs).

- [x] **P001**: pricing: first a module of this ticket's, then, after BG-82 merged its own
  with the agreed interface, BG-82's alone (the copy was set aside, unmerged).
- [x] **P002**: application: `llm_usage.py`, `llm_guards.py`, `operator_llm.py`, the
  ports, the catalogue's new fields, `BotSeating` and `FixedSeating`; tests
  (`test_llm_guards.py`, U002).
- [x] **P003**: application: `Seats` difficulties, `StartMatch` and `StartBotMatch`
  (difficulty, metered limit), `MatchSessions` over a seating; tests
  (`test_metered_matches.py`, U003, U004).
- [x] **P004**: infrastructure: the stores in memory and in PostgreSQL, the tables, the
  rows, migration 0006; tests (`test_llm_stores.py`, `test_postgres_migrations.py`,
  `test_postgres_rows.py`, U005).
- [x] **P005**: infrastructure: `CatalogueEntry` fields, hidden entries,
  `CatalogueSeating`, `MeteredSeat` around BG-82's `before_call` gate, `StandbySeat`,
  `LlmModel`, the settings; tests (`test_metered_seat.py`, `test_built_in_catalogue.py`,
  `test_settings.py`, U006). The seat's tests found a spin in `UsageRecorder.close`,
  which now forgets the writes it waited for.
- [x] **P006**: composition root: the Claude entries, `usage_of`, `call_bound`, the
  stand-ins, seeding, shutdown; the import contract admits `backgammon_server.main`;
  `compose.yaml`, the server's `llm` extra (`uv.lock`: metadata only), the image installs
  it; tests (`test_claude_wiring.py`, I001).
- [x] **P007**: the operator's `llm` command; tests (`test_bots_cli_llm.py`, I003).
- [x] **P008**: protocol and API: `CreateMatchRequest.difficulty`,
  `CatalogueBot.difficulties` and `default_difficulty`, always sent (Q014); the fixtures from
  their generator; `make gen-types`; the frontend sends `difficulty: null`; tests
  (`test_api_claude.py`, the protocol's tests, I002).
- [x] **P009**: docs: the Claude page, the REST page, the bot-tokens guide,
  `architecture.md`, `AGENTS.md`; no page added, so no index changes.
- [x] **P010**: validate, and the smoke run (M001): one real decision per model through the
  seat, recorded in the session's scratchpad (`bg65-smoke.txt`): all three played, 1.9 to
  2.9 s, $0.0145 in all.
