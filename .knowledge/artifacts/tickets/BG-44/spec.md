# Spec: Match history and replay API

**File:** `.knowledge/artifacts/tickets/BG-44/spec.md`
**Task ID:** BG-44
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-44-history-replay-api`, uncommitted; Q001, Q003
and Q004 are worth the owner's confirmation)

---

## Overview

- **Summary.** Give a guest the history of its own matches and a replay of each one
  (FR-207, US-10, UF-10):
  - `GET /api/v1/me/matches`: the caller's matches, newest first, page by page, each with
    its opponent, format, score, status and result;
  - `GET /api/v1/matches/{match_id}/replay`: the match's events in `seq` order, each with
    the match view after it, so that a scrubber shows any moment without rules code
    (ADR-003, BG-19 Q006);
  - a history read model, the table `match_history`, written in the unit of work that
    changes the match (ADR-004, ADR-009), in revision `0003`.
- **Problem.** The log and the snapshot hold everything, but the API can only load the
  match as it stands, and listing a guest's matches would mean decoding every snapshot.
- **Goals.** A list that reads one indexed table and no snapshot; a replay that is the
  fold of the log, equal to the stored snapshot at its last frame, on both stores; bounded
  bodies; guests only (ADR-010): the session cookie is the only key.

## Success Criteria

- **S001-LIST**: `GET /api/v1/me/matches` lists the principal's matches, newest first,
  `limit` at a time (default 20, at most 100), with an opaque `next_cursor` (AC 1, 6).
- **S002-READ-MODEL**: the history rows are staged and written in the commit of the
  matches they describe; the query passes the repository contract suite on both stores
  (AC 2).
- **S003-REPLAY**: `GET /api/v1/matches/{id}/replay` returns the frames after `after`, at
  most `limit` of them (default 250, at most 500), each `seq`, event and state, built by
  the protocol's mappers; a match in progress returns its events so far (AC 3, 6).
- **S004-GATE**: the last frame's state equals the stored snapshot's, on both stores, for
  a played match and, by a Hypothesis property, for generated ones (AC 4; M3 "a replay
  matches the snapshot").
- **S005-ACCESS**: a guest lists only its own matches; only a seat's holder reads a
  replay; anyone else gets 403, an admin included (AC 5).
- **S006-OQ-08**: the scrubber ships now; the win-probability chart is M4's (Q006).
- **S007-GREEN-AND-DOCUMENTED**: reST docstrings; the REST page and `architecture.md`;
  the regenerated contract; `make check`, `make docs` and `pre-commit`; backend coverage
  at least 90% (DoD).

## Requirements Analysis

**Functional Requirements**

- **F001-HISTORY-QUERY**: `MatchRepository.history(user_id, *, limit, before=None) ->
  tuple[HistoryEntry, ...]`: the matches where the user holds a seat, either one or both,
  newest first by `(started_at, match_id)`, strictly before the cursor, at most `limit`
  (at least 1); the unit of work's staged rows count.
- **F002-ENTRY**: a `HistoryEntry` holds a match's id, seats, length (`None` for money),
  Jacoby flag, score, winner (`None` while it is played), start and last-write times.
- **F003-LIST-USE-CASE**: `ListMyMatches.execute(principal, *, limit, after)` returns a
  `HistoryPage`: `MatchSummary` values (the entry, both players, the sides the principal
  holds) and the cursor of the next page, if any.
- **F004-SUMMARY**: `MatchSummary.opponent` is the other seat's player, `None` in hot-seat;
  `result` is `WON` or `LOST` for a principal with one seat, `None` in progress and in
  hot-seat; `finished_at` is the last write of a finished match.
- **F005-REPLAY-USE-CASE**: `GetMatchReplay.execute(principal, match_id, *, after, limit)`
  loads the match, checks that the principal holds a seat, folds the whole log with
  `fold_events` and returns the players, the state now, the version, the frames with
  `after < seq <= after + limit`, and `next_after`: the last returned `seq` when more
  follow, else `None`.
- **F006-WIRE**: `MatchSummary`, `MatchHistory`, `ReplayFrame`, `MatchReplay`, and the
  vocabulary `MatchStatus` and `MatchResult`, strict and closed like BG-19's models;
  `replay_frame(seq, event, state)` in the mappers; all joined to the contract.
- **F007-ROUTES**: `list_my_matches` and `replay_match`, with their refusals documented
  (401, 422; 401, 403, 404, 422); the opaque cursor is rejected with 422 when invalid.
- **F008-REVISION-0003**: creates `match_history` and its index, backfills it from
  `matches` and their snapshots; the downgrade drops the table.
- **F009-DOCS**: the REST page of the protocol chapter; the server sections of
  `architecture.md`; the docstrings.

**Non-Functional Requirements**

- **N001-LAYERING**: the application sees no protocol model; the cursor's text, the
  wire's names and the models are the delivery layer's; import-linter unchanged.
- **N002-BOUNDED**: a list page has at most 100 summaries, a replay page at most 500
  frames; both limits are enforced twice, by the route and by the model.
- **N003-NO-SNAPSHOT-DECODE**: the list reads `match_history` and `users` only.
- **N004-NO-PACKAGE**: nothing is added to `pyproject.toml` or `uv.lock`.
- **N005-SHARED-FILES**: others work on the frontend, Docker and `backend/ai/` in
  parallel; edits to shared files are small and additive (`contracts/openapi.json`, the
  generated client, `application/ports.py`, `memory.py`, the PostgreSQL modules,
  `api/app.py`, `main.py`, the protocol's `__init__`, the docs).

**Edge Cases**

- **E001-EMPTY-HISTORY**: a new guest gets 200 and an empty page.
- **E002-HOT-SEAT**: one row per match, however many seats the guest holds; no opponent;
  no result; the winner is a side.
- **E003-BOT-MATCH**: counts for the guest who played it; the bot's own history is never
  served (bots have no cookie).
- **E004-IN-PROGRESS**: listed as `in_progress`, no winner; its replay returns the events
  so far, `status: in_progress`.
- **E005-FORFEIT**: `MATCH_OVER` with a winner: finished, `won` or `lost`.
- **E006-SAME-START-TIME**: ties on `started_at` order by `match_id`; paging never skips
  or repeats a match.
- **E007-NEW-MATCH-ON-TOP**: a match started between two page requests does not shift the
  next page (a keyset cursor, not an offset).
- **E008-STRANGER**: unknown match 404; a user with no seat 403; an admin has no
  exception.
- **E009-BAD-CURSOR**: not base64url, not a time and an id, or too long: 422
  `INVALID_MESSAGE`.
- **E010-AFTER-THE-END**: `after` at or beyond the last `seq`: 200 with no frames and no
  `next_after`.
- **E011-UNREADABLE-SNAPSHOT-IN-BACKFILL**: a row whose snapshot lacks a number or a side
  is backfilled with zero scores and no winner; its next write sets them right.
- **E012-STAGED-ROWS**: `history` sees the unit of work's own new and changed matches and
  no other unit of work sees them before the commit.

**Out of Scope**

- The history page and the viewer (BG-45); the win-probability field (M4); caching or
  ETags of finished replays; deleting matches (BG-52's clean-up); spectators (M5).
- A history of anyone but the caller; filters and search.

## Technical Approach

- **Strategy.** Test-first (Y415), inside out: the protocol's models and mapper; the
  application values, the port and the in-memory store (contract suite); the table, the
  rows, the PostgreSQL query and revision `0003`; the two use cases; the routes; the
  gate and the property; the contract and the docs.
- **Read model.** `match_history`: one row per distinct seat user of a match, keyed by
  `(match_id, user_id)`, holding what a list line needs, so that the list is one index
  range scan of the caller's rows, `ORDER BY started_at DESC, match_id DESC LIMIT n`, and
  hot-seat needs no de-duplication. Its rows are built from the `MatchRecord` the commit
  writes: inserted with the new match, their result columns updated with each changed one.
  The in-memory store derives the same entries from its match rows.
- **Replay.** The server folds the log (`fold_events`, as the live channel does) and the
  route maps each frame with `replay_frame`: the same event and view a socket client
  gets, so BG-45 reuses its reducer.

### Related ADRs

- `ADR-004 - Event-sourced match decider` (read models in the events' transaction; replays
  fold the log)
- `ADR-009 - Persistence and repository contract tests` (a read model gets its table in
  its ticket's revision and its rows join the stage)
- `ADR-010 - Guest-only identity` (the cookie is the only key; no admin read)
- `ADR-003 - Legal-move graph` (the client shows server views, computes none)

### Code Quality Considerations (Coding Standards IDs)

- **General:** Y228 and Y233 (the port's method and the entry value), Y235 (the log is
  untouched), Y414 (the property), Y415, Y103.
- **Anti-patterns avoided:** Z113 (no cache, no filters, no counts), Z303 (real stores in
  the contract suite), Z113 again for a `finished` column (derived from `winner`).
- **Python:** PY102, PY302 (frozen slotted values), PY400 to PY405, PY502.

## Detailed Component Design

- **C001-HISTORY-VALUES**: `application/history.py` (no port import, so the port can
  name its values): `HistoryEntry` (A001, `of(record)`, `finished`, `cursor`),
  `HistoryCursor`, `MatchResult`, `MatchSummary`, `HistoryPage`,
  `newest_first(entries, *, before, limit)`, `DEFAULT_PAGE_SIZE = 20`,
  `MAX_PAGE_SIZE = 100`; and `application/list_my_matches.py`: `ListMyMatches`.
- **C002-REPLAY**: `application/get_match_replay.py`: `MatchReplay`, `GetMatchReplay`,
  `DEFAULT_REPLAY_LIMIT = 250`, `MAX_REPLAY_LIMIT = 500`; its frames are the
  `FoldedEvent` values of `catch_up.py`.
- **C003-PORT**: **A002-HISTORY** on `MatchRepository` (F001).
- **C004-MEMORY**: `InMemoryMatchRepository.history`: committed rows overlaid by staged
  ones, filtered on the seats, then `newest_first`.
- **C005-POSTGRES**: `tables.match_history` (M001); `rows.history_rows`,
  `history_result`, `entry_of`; `PostgresUnitOfWork._write` inserts the new matches'
  rows and updates the changed ones'; `PostgresMatchRepository.history` reads the index,
  overlays the stage and applies `newest_first`.
- **C006-REVISION**: `migrations/versions/0003_match_history.py` (L001).
- **C007-PROTOCOL**: `backgammon_protocol/history.py` (the four models, M002 to M005);
  `vocabulary.MatchStatus`, `MatchResult`; the `PageCursor` alias of the cursor's text;
  `mappers.replay_frame`; `schema._ROOTS`.
- **C008-ROUTES**: `api/history.py`: `history_router(list_my_matches, get_match_replay,
  resolve_principal)`; `api/cursors.py`: `encode_cursor`, `decode_cursor`;
  `api/views.py`: `summary_view`, `history_view`, `replay_view`; `RestUseCases` and
  `create_api` gain the two use cases.
- **C009-ROOT**: `main.Application` gains `list_my_matches` and `get_match_replay`.

**Algorithms**

- **L001-REVISION-0003**: upgrade: create `match_history` (M001) and
  `ix_match_history_user_started ON (user_id, started_at, match_id)`; then
  `INSERT ... SELECT` one row per distinct seat user of each match, reading the length,
  Jacoby flag, scores and winner out of the snapshot's JSON with type guards
  (`jsonb_typeof`), zero or `NULL` when a value is not what it should be, and the times
  from the match row. Downgrade: drop the table (its index goes with it).
- **L002-NEWEST-FIRST**: sort the entries by `(started_at, match_id)` descending, keep
  those strictly below the cursor's pair, cut at `limit`.
- **L003-POSTGRES-HISTORY**: query the user's rows strictly before the cursor, newest
  first, `limit + s` of them, where `s` is the number of the unit of work's staged
  matches that the user holds (they may replace stored ones or push others out); replace
  the stored entries of staged matches by the staged ones; apply `newest_first`.
- **L004-LIST**: ask the port for `limit + 1` entries; the extra one only says that more
  follow, and the cursor is the last kept entry's `(started_at, match_id)`; load each
  distinct user of the page once.
- **L005-REPLAY**: `load match` (404), `require_participant` (403), `load_players`,
  `fold_events(None, events())`; the state now and the version are the last frame's; the
  frames are the slice after `after`; `next_after` is the last returned `seq` if frames
  remain.

## Data Model

- **M001-MATCH-HISTORY**: `match_history(match_id text FK matches.id, user_id text,
  white_user_id text, black_user_id text, length integer NULL, jacoby boolean,
  white_score integer, black_score integer, winner text NULL, started_at timestamptz,
  updated_at timestamptz)`, primary key `(match_id, user_id)`, index
  `ix_match_history_user_started (user_id, started_at, match_id)`. Immutable after the
  insert: seats, length, Jacoby, start. Rewritten with the match row: scores, winner,
  `updated_at`. Finished means `winner IS NOT NULL` (the engine sets a winner exactly
  when the match is over).
- **M002-SUMMARY**: `MatchSummary { match_id, seats, opponent: UserView | null, format,
  score, status: "in_progress" | "finished", winner: Side | null, result: "won" | "lost"
  | null, started_at, finished_at: datetime | null }`.
- **M003-HISTORY**: `MatchHistory { matches: MatchSummary[] (at most 100), next_cursor:
  string | null }`.
- **M004-FRAME**: `ReplayFrame { seq, event: MatchEvent, state: MatchView }`: an `event`
  message without its `type`.
- **M005-REPLAY**: `MatchReplay { match_id, seats, settings, status, version, frames:
  ReplayFrame[] (at most 500), next_after: integer | null }`. `version` is the `seq` of
  the match's last event now.
- No existing table or column changes.

## Testing Strategy

**Unit Test Scenarios** (no database)

- **U001-ENTRY-AND-SUMMARY**: `HistoryEntry.of` for each kind of match (to points, money,
  in progress, won, forfeited); `MatchSummary.result` and `opponent` for a guest on White,
  on Black, in hot-seat, in progress (F002, F004).
- **U002-NEWEST-FIRST**: order, ties, the cursor is exclusive, the limit (L002, E006).
- **U003-LIST**: an empty history; paging to the end with no repeat and no gap; a match
  started between pages; limits refused; names resolved once per user (L004, E001, E007).
- **U004-REPLAY**: every event type's frame; paging by `after` and `limit`; `next_after`;
  beyond the end; in progress; a stranger, an admin, an unknown match (L005, E008, E010).
- **U005-WIRE**: the four models reject extra fields, coercion and oversized lists; the
  JSON round trip; `replay_frame` equals the parts of `event_message`.
- **U006-ROWS**: `history_rows` (one row, or two), `history_result`, `entry_of` and its
  refusals of damaged rows.
- **U007-REVISION-OFFLINE**: `upgrade 0002:0003 --sql` creates the table and the index;
  `downgrade 0003:0002 --sql` drops it.
- **U008-ROUTES**: 200, 401, 403, 404, 422 of both routes; paging by cursor through the
  API; a bad cursor; the OpenAPI document lists both operations and their refusals.

**Integration Test Scenarios** (PostgreSQL, testcontainers)

- **I001-CONTRACT**: `history` on both stores: empty; newest first with ties; either seat;
  hot-seat once; the cursor; the limit; a match's score and winner follow its updates;
  staged rows count for their unit of work only (F001, E012).
- **I002-REVISION-0003**: on a database at `0002` with a finished match, one in progress,
  a hot-seat one and a damaged one, `upgrade` backfills the rows and `downgrade` drops
  the table; the schema still matches the tables (L001, E011).
- **I003-GATE**: a 3-point match against the Random bot's user and a hot-seat one are
  played through the use cases on both stores; the replay's last frame equals the stored
  snapshot's state and version, every frame equals the fold of the log up to its `seq`,
  and the history line shows the final score and winner (S004).
- **I004-PROPERTY**: Hypothesis plays generated matches on the in-memory store, a
  command at a time, and checks the same on every prefix and at the end (S004, Y414).
- **I005-API-OVER-POSTGRES**: through `create_app` over PostgreSQL, a guest plays a
  match, lists its history and replays it; a second guest gets 403 and an empty list.
- **I006-FULL-VALIDATION**: `make check`, `make docs`, `pre-commit` on the changed files.

**Test Data Requirements**

- **T001-SEEDED-MATCHES**: `SeededDiceSource`, the scripted play of `test_scripted_matches`
  (the first legal play), a manual clock that advances per match for distinct starts.

## Risk Assessment

- **R001-TIE-ORDER**: PostgreSQL orders the text `match_id` by its collation, the
  in-memory store by code point, which differ for ids with mixed case or punctuation.
  Impact low: only matches started at the same microsecond tie, and production ids are
  lower-case UUIDs. Mitigation: the contract tests break ties with plain lower-case ids.
- **R002-REPLAY-COST**: every replay page folds the whole log. Impact low now: a 5-point
  match has a few hundred events; a very long money session costs more per page.
  Mitigation: paging bounds the body, not the fold; snapshots at checkpoints can come
  later.
- **R003-BACKFILL-JSON**: the backfill reads the snapshot's JSON in SQL. Impact low.
  Mitigation: type guards, the damaged-row test, and the next write correcting a row.
- **R004-PARALLEL-SHARED-FILES**: the generated client and docs may change in parallel.
  Mitigation: additive edits; `make gen-types` after a rebase.

## Open Questions

Every question is decided for this ticket.

### Q001-READ-MODEL
**Question:** Columns on `matches`, or a table?

**Decision:** a table, `match_history`, one row per participant (M001), as ADR-009 says a
later read model gets "its table in its ticket's revision, and its rows in the stage".

**Rationale:** the list is "this user's matches, newest first": with a row per participant
it is one ordered range scan on `(user_id, started_at, match_id)`, where columns on
`matches` would need an `OR` over two seat columns and a sort. It reads no snapshot, and
`matches` (the aggregate's memento) stays as BG-35 and BG-36 left it. The cost is a
second write per command, one `UPDATE` of the match's history rows.

**Impact:** `_write` gains two statements; the in-memory store needs no table.

### Q002-PAGING
**Question:** Cursor or offset?

**Decision:** a keyset cursor on `(started_at, match_id)`, newest first; `limit` 1 to 100,
default 20. The cursor is opaque to clients: URL-safe base64 of the ISO time and the id.

**Rationale:** a guest keeps playing while it browses, and a match started between two
requests would shift an offset page and repeat a row; a cursor on the immutable start
time cannot. "Newest" is the start time for the same reason: `updated_at` moves.

**Impact:** `next_cursor` is `null` on the last page; BG-45 sends it back as `?cursor=`.

### Q003-SUMMARY-SHAPE
**Question:** What does a list line say about the result?

**Decision:** M002: `status` (in progress or finished), `winner` as a side, and `result`
from the caller's side (`won` or `lost`), `null` in progress and in hot-seat; `opponent`
is `null` in hot-seat. The format reuses the request's `MatchFormat`, the times are
`started_at` and `finished_at`.

**Rationale:** the ticket asks for the result "from the player's side; a hot-seat match
shows which side won": `winner` always names the side, `result` answers "did I win" so
that no client derives it from ids. The application computes both (`MatchSummary`), so
the route holds no rule.

**Impact:** BG-45 shows `result` when it is set, else "White won" or "Black won".

### Q004-FRAMES
**Question:** What is a frame, and where does the replay start?

**Decision:** M004: `seq`, `event` and `state`, the state after the event. There is no
"initial snapshot": frame 1 is `match_created`, whose state is the match before its first
game. Frames are paged by `after` (the last `seq` the client has, default 0) and `limit`
(default 250, at most 500); the body carries `version` and `next_after`, so a viewer sizes
its scrubber and fetches the rest.

**Rationale:** a state is about 0.7 kB of JSON, so a whole 7-point match is some hundred
kilobytes and a money session has no bound: the cap is what bounds the response, and
paging loses nothing. `ReplayFrame` is `EventMessage` without its `type`, so a viewer
applies live events and replayed ones the same way.

**Impact:** BG-45 fetches pages until `next_after` is `null`. `MatchEvent` now sits in
the REST document too (a frame carries one), no longer only in the exported contract;
both definitions are the protocol's own, so `contract_document` accepts them.

### Q005-ACCESS
**Question:** Who reads a history or a replay?

**Decision:** the list is the principal's own, whoever it is; a replay needs a seat in
the match (`require_participant`, not `require_reader`): 403 otherwise, an admin included;
404 for an unknown match, as `GET /matches/{id}` answers.

**Rationale:** ADR-010: the cookie is the only key, and no role reads another guest's
matches. The existing load keeps its admin exception until BG-52 removes the role.

**Impact:** none for `GetMatchSnapshot`.

### Q006-OQ-08
**Question:** Does the replay carry a win-probability chart now (PRD OQ-08)?

**Decision:** no. The scrubber ships now; in M4 the TD network's probabilities arrive as a
new optional field of `ReplayFrame`, a contract change then.

**Rationale:** nothing evaluates positions server-side yet; the field is additive.

**Impact:** none now.

### Q007-NO-CACHE
**Question:** Are finished replays cached?

**Decision:** not now. A finished match never changes, so a later ticket can add an ETag
without changing the shape.

**Rationale:** Z113: no measured need.

**Impact:** none.

### Q008-REVISION
**Question:** How are existing matches given their rows?

**Decision:** L001 backfills from `matches` in the same revision, reading the snapshot's
JSON with type guards; a damaged row gets zero scores and no winner until its next write.

**Rationale:** BG-36 did the same for `finished`; a guest's history must not lose its
older matches to a migration.

**Impact:** the revision is `0003`, after `0002`; the template test now expects `0004`.
