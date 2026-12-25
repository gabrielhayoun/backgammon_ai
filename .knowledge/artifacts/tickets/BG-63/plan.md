# Implementation Plan: Built-in bot catalogue: the ladder as server seats, with ratings

**File:** `.knowledge/artifacts/tickets/BG-63/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-63/spec.md`
**Task ID:** BG-63
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Completed (the commit point waits for review)

---

## Progress Summary

**Status:** Completed: every step done and validated; the commit point waits for review
**Last Updated:** 2026-12-25
**Completed Steps:** 9 / 9

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- The branch `ft/BG-63-bot-catalogue` from `main` at "feat(ai): merge FIBS ratings for bots from
  round-robins (BG-59) (#77)" (built first on #76, then moved forward without a commit);
  `uv sync` and `npm ci --prefix frontend` done.
- No Docker (the owner turned it off): the PostgreSQL tests skip themselves. No commit,
  push, merge or rebase; no new package; no change under `.github/`; ports 8000 and 3000
  untouched (a manual check runs the API on 8120).
- BG-59 merged while this was built (99ae5b1): the ratings are read with its `read_report`
  from its committed report; nothing under `backgammon_ai/arena/` or `backgammon_ai/ratings/`
  is touched.

**Open questions (from spec Q###)**
- None blocking. Q004 (the network per worker, against BG-56 Q003), Q007 (422 for an unknown
  id, no 404), Q008 (the guest limit) and Q010 (the settings) are worth review; Q002 (ratings
  shown, not sorted by) follows the owner's note on the level pair.

**Risks (from spec R###)**
- **R001-POOL-LOAD**, **R002-RATINGS-DRIFT**, **R003-LINUX-BLAS**: documented in the bot
  ladder page.

## 1. Implementation Strategy

- Test first (Y415), inside out, each step keeping the tests of its package green.
- Existing tests keep their meaning: the harnesses gain a fake catalogue holding the bots
  they already had, so no test changes what it asserts.

## 2. Requirements Traceability

- **F008**: P001. **F006**: P002. **F002**, **F004**, **F005**: P003. **F001**, **F003**: P004.
  **F007**: P005. **F009**: P006. Contract: P007. **S005**, **S006**: P007, P008. **S007**: P009.

## 3. Implementation Steps (P###)

Validation: `make check` (the PostgreSQL tests skip without Docker: 172 skipped), `make docs`,
`pre-commit` on the changed files; `make test-backend` ran 7,475 tests at 100% for the engine, the
bot SDK and the MCP server and 98% overall; every file this ticket adds is at 100% line and
branch coverage (the two misses the run showed, `td/bots.py` line 165 and `main.py` line 244, were
the champion seat's `respond_double`, now tested, and the PostgreSQL health probe, which needs
Docker).


- [x] **P001**: AI package: `PolicyPool(initializer=)`, `ChampionPolicy`, `warm_champion`;
  tests (U001).
- [x] **P002**: protocol: `catalogue.py`, `Opponent`, `BOT_UNAVAILABLE`, schema roots, the
  fixtures from their generator; tests (U002).
- [x] **P003**: application: the values, the port, `ListBotCatalogue`, `seat_of`,
  `BotUnavailableError`; `StartMatch` and `StartBotMatch` over the catalogue with the guest
  limit; the harnesses' fake catalogue; tests (U003, U005).
- [x] **P004**: infrastructure: `ratings.py`, `catalogue.py` (entries, ladder, adapter);
  tests (U003, U004).
- [x] **P005**: api: the views, the error mapping, `GET /bots`, the opponent mapping; tests
  (I001).
- [x] **P006**: composition root: seeding, agents, settings; tests (I004, U001 of settings).
- [x] **P007**: whole matches and the pool test for every rung (I002, I003); `make gen-types`.
- [x] **P008**: docs: the REST page, the Bot API page, the bot ladder, the process pool,
  `architecture.md`, `AGENTS.md` (settings); no page is added, so no index changes.
- [x] **P009**: validate: `make check`, `make docs`, `pre-commit` on the changed files, and a
  manual run of the API on port 8120 (a match against each rung over REST; done with a script that starts the app as a
  child on 8120, lists the bots, starts a match against each rung and waits for the bot's first
  play over the match's socket, then stops the child: every rung played, the first TD
  decision, which also starts the worker, took about 1 s).
