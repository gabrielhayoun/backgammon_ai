# Implementation Plan: Commentary: the wire, storage and replay frames

**File:** `.knowledge/artifacts/tickets/BG-66/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-66/spec.md`
**Task ID:** BG-66
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Completed (the commit point waits for review)

---

## Progress Summary

**Status:** Completed: every step done and validated; the commit point waits for review
**Last Updated:** 2026-12-26
**Completed Steps:** 9 / 9

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- The branch `ft/BG-66-commentary-backend` from `main` at 04c028e (BG-67 merged): BG-64's
  `analyse_state`, BG-65's `MeteredSeat` and `FallbackNotice`, BG-67's watchers; `uv sync`
  and `npm ci --prefix frontend` done.
- No Docker (the owner's request): the PostgreSQL tests skip themselves. No commit, push or
  pull request; no change under `.github/`; ports 8000 and 3000 untouched; no real LLM
  call; no package added; the frontend only through the generated client.

**Open questions (from spec Q###)**
- None blocking. Q002 (a `Comment` with a kind, not a bare string), Q007 (required keys,
  an empty list) and Q008 (`protocol_version` stays 2) are worth review.

**Risks (from spec R###)**
- **R001-MODEL-TEXT**, **R002-ANALYSIS-COST**, **R003-GROWTH**: documented in the spec.

## 1. Implementation Strategy

- Test first (Y415), inside out; each step keeps every package's tests green.
- Existing tests keep their meaning: an event without commentary equals what it was, a
  decision without a comment is the decision it was, and a mapping of agents is still a
  seating.

## 2. Requirements Traceability

- **F001**, **F008**: P001. **F003**, **F004**: P002. **F002**, **F003**: P003.
  **F006**, **F007**: P004. **F005**: P005. **F005** (socket, replay): P006. Wiring: P007.
  Contract: P008. Docs and **S007**: P009.

## 3. Implementation Steps (P###)

Validation: `make check` (the PostgreSQL tests skip without Docker), `make docs`,
`pre-commit` on the changed files. Every new module is at 100% line and branch coverage
but the PostgreSQL adapter's new statements, which need Docker (their contract tests run in
memory here and in PostgreSQL where Docker runs).

- [x] **P001**: the vocabulary: `Comment`, `Decision.comment`, the Claude agent's comment;
  `application/commentary.py` (`clean_commentary`, `Remark`, `Commentary`, `analysis_line`,
  `number_remarks`, `remark_of`); tests (`test_decisions.py`, `test_llm_agent.py`,
  `test_commentary.py`, U001).
- [x] **P002**: storage: `RecordedEvent.commentary`, `MatchSnapshot.commentary`,
  `MatchRepository.append(remarks=)` and `recent_commentary`, the in-memory store, the
  PostgreSQL table, rows, repository and unit of work, migration `0008`; tests
  (`test_commentary_contract.py` on both stores, `test_postgres_rows.py`,
  `test_postgres_migrations.py`, U002).
- [x] **P003**: the use case and the session: `TurnCommand.comment`, `HandleTurnCommand`,
  `MatchSession`, `CatchUp`'s snapshot tail; tests (`test_handle_turn_command.py`,
  `test_match_session.py`, `test_catch_up.py`, U003).
- [x] **P004**: the seats: the notice in `MeteredSeat` and `StandbySeat`, `AnalysingSeat`,
  `CatalogueEntry.analysed`, `with_analysis`; tests (`test_metered_seat.py`,
  `test_analysing_seat.py`, U004).
- [x] **P005**: the protocol: `commentary.py` (`CommentaryView`, the bounds), the three
  `commentary` fields, the mappers; tests (`test_commentary.py`, the frames and strategies,
  U005).
- [x] **P006**: delivery: `commentary_views`, the feed's events and snapshot, the replay's
  frames; tests (`test_api_views.py`, `test_api_feed.py`, `test_commentary_matches.py`,
  `test_claude_wiring.py`, I001).
- [x] **P007**: wiring: `with_analysis` in `build_application`, the seats' names; the
  composition tests.
- [x] **P008**: the contract: the protocol fixtures from their generator (five new ones),
  `make gen-types`.
- [x] **P009**: docs: the message, REST, handshake, Claude, TD champion and agent contract
  pages, `architecture.md`, `contracts/README.md`; validate (`make check`, `make docs`,
  `pre-commit`).
