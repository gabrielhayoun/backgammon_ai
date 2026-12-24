# Spec: Match history page and replay viewer

**File:** `.knowledge/artifacts/tickets/BG-45/spec.md`
**Task ID:** BG-45
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-45-history-replay-viewer`, uncommitted; Q001,
Q003, Q005 and Q010 are worth the owner's confirmation)

---

## Overview

- **Summary.** Let a guest review its own games (FR-207, US-10, UF-10):
  - a **history page** (`/history`) lists the guest's matches, newest first, page by
    page, each with its opponent, format, result, score and date, a link to its replay,
    and a note that the history belongs to this browser (ADR-010);
  - a **replay viewer** (`/matches/$matchId/replay?frame=N`) shows the match on the
    board, read-only, at any of its events: a scrubber, buttons and keys to step one
    event, one turn or one game either way and to jump to either end, a move list in
    step with it, a live region that says the current event, and the frame in the URL.
- **Problem.** BG-44 serves the data (`GET /api/v1/me/matches`,
  `GET /api/v1/matches/{id}/replay`); the app has no page for it. The viewer must show
  the server's frames and work out no position of its own (ADR-003).
- **Goals.** One board, the game room's words and panels reused rather than copied; the
  list and the viewer fully usable by keyboard and screen reader; every response read
  with the generated Zod schemas and checked once more where a schema cannot express it
  (TY405); no new package, no contract change.

## Success Criteria

- **S001-HISTORY**: the history page lists a guest's matches page by page; each row opens
  its replay; an empty history says how to start a match; the page says whose history it
  is (AC 1, 2).
- **S002-VIEWER**: the viewer shows the board read-only at the current frame with the
  dice, the cube, the score and the Crawford badge, and marks the current event in the
  move list (AC 3).
- **S003-NAVIGATION**: a scrubber reaches any event; buttons and keys step one event, turn
  or game either way and jump to the start or the end; a live region says the current
  event (AC 4).
- **S004-URL**: the position is in the URL, so a link opens the same moment (AC 5).
- **S005-GATE**: at the last frame the board equals the match's final snapshot from
  `GET /api/v1/matches/{id}`, in a component test over a recorded full match (AC 6).
- **S006-IN-PROGRESS**: a match in progress shows its events so far, with a link to its
  game room (AC 7).
- **S007-QUALITY**: reduced motion respected (nothing moves, Q005); axe reports no
  violations on both pages; coverage gates met; `make check`, `make docs` and
  `pre-commit` green (AC 8, DoD).

## Requirements Analysis

**Functional Requirements**

- **F001-HISTORY-LIST**: `HistoryPage` reads `GET /api/v1/me/matches` as the guest and
  lists each match as a row: the format and the opponent ("Random", or "Hot-seat" when
  `opponent` is `null`), the result (`Won`, `Lost`, `In progress`, or the side that won
  in hot-seat), the score from the guest's side first (White first in hot-seat), the
  start date as a `<time>`, and the links "Replay" (every row) and "Game room" (matches in
  progress).
- **F002-PAGING**: a "Show older matches" button asks for the next page with the
  previous `next_cursor`, until there is none; the button's name and the status line
  say how many matches are shown; focus moves to the first match of a new page.
- **F003-EMPTY-AND-ERRORS**: an empty history says how to start (a link to the play
  page); a failed load says why (`describeApiError`) with "Try again".
- **F004-OWNERSHIP-NOTE**: the page says that the history belongs to this browser:
  clearing its cookies, or playing from another browser, starts a new and empty history.
- **F005-REPLAY-LOAD**: `loadReplayAsGuest` reads every page of
  `GET /api/v1/matches/{id}/replay` (`after` = the previous page's `next_after`) and
  returns one `Replay`: seats, settings, status, version and every frame, mapped to
  domain types. It refuses a replay whose frames are not `1..version` without a gap
  (`invalid-response`).
- **F006-VIEWER**: `ReplayPage` shows loading, failure (with "Try again") and the viewer:
  the title, the score with the Crawford badge, the player cards (pip counts of the
  position shown), the board, the current event in words, the controls and the move list.
- **F007-BOARD**: the board is the game room's `Board`, without `input` and without
  `motion`: the frame's game position, dice and cube; the guest's side at the bottom
  (White in hot-seat); a frame without a game shows the opening set-up (Q009).
- **F008-NAVIGATION-DOMAIN**: `moveThrough(marks, index, command)` in `src/domain/replay`
  gives the index a command reaches: one event, turn or game back or forward, the start,
  the end; a turn ends at a `play_made` or `turn_passed` event, a game starts at a
  `game_started` event (Q004). It never leaves `0..count-1`.
- **F009-SCRUBBER**: a native range input (Q001) from 1 to the number of events, named
  "Event", whose value text is the event in words; dragging or pressing a key moves the
  frame at once.
- **F010-BUTTONS**: Start, Previous game, Previous turn, Previous event, Next event, Next
  turn, Next game and End; a button that would not move says so with `aria-disabled` and
  keeps the focus (a disabled button would drop the keyboard user's place).
- **F011-KEYS**: while focus is in the controls or the move list (not the board, whose
  arrow keys move its focus): Left and Right one event, Shift with them one turn, Page
  Up and Page Down one game, Home and End the ends (Q011); ignored with Ctrl, Alt or
  Meta; each button carries `aria-keyshortcuts`; a "Keyboard
  shortcuts" disclosure lists them.
- **F012-MOVE-LIST**: an ordered list of every event in words, each a button that jumps
  to it; the current one has `aria-current="step"` and is scrolled into view (without
  smooth scrolling).
- **F013-LIVE-REGION**: a polite `role="status"` line, visible under the board, says
  `Event 12 of 23: White played 13/7 8/7.`; it is the only live region of the viewer.
- **F014-URL**: the route's search holds `frame`, the `seq` of the event shown (1-based);
  every move of the viewer replaces the URL's entry (Back leaves the viewer, it does not
  rewind it); an absent, malformed or too small `frame` means the first event, a too
  large one the last (Q002).
- **F015-IN-PROGRESS**: for `status: in_progress` the viewer says that it shows the
  events so far, with a link to the game room.
- **F016-ROUTES**: `/history` and `/matches/$matchId/replay` in the router; the header
  gains "History"; the game room links to its match's replay; the replay links back to
  the history.
- **F017-WIRE-TO-DOMAIN**: `toMatchSummary`, `toHistoryPage` and `toReplayPage` map the
  generated types to read-only domain types with branded ids, and check what the schemas
  cannot: consecutive frame numbers, a page that starts after the one before it.
- **F018-SHARED-WORDS-AND-PANELS**: the pure words of a match (`matchTitle`, `scoreText`,
  `crawfordText`, `describeEvent`, `outcomeText`) and the score and player-card panels
  move from `src/features/game` to `src/shared/match-ui`, so that the room, the history
  and the viewer say the same things (Q006).
- **F019-DOCS**: `frontend/README.md` (history, replay, keyboard); the REST page; the
  repository tour; `contracts/README.md` for the new fixtures.

**Non-Functional Requirements**

- **N001-NO-RULES**: no position is computed: each frame's `state` is drawn as it came
  (ADR-003). The only client-side data are the opening set-up for a frame without a game
  (already used by the play page) and the guest's side for the board.
- **N002-LAYERS**: `app` → `features` → `shared` → `domain`; a feature is imported through
  its `index.ts`; features hold no route: they take link builders (Q007).
- **N003-BOUNDARY**: every response goes through the generated SDK's Zod validators and
  `toApiError`; nothing stored is read.
- **N004-ACCESSIBILITY**: native buttons, links, list and range input, real labels
  (TY720 to TY725); a live region; focus kept when a control stops being useful; the
  focus ring and tokens of the theme (ADR-008); no information by colour alone.
- **N005-REDUCED-MOTION**: no animation, no smooth scroll (Q005).
- **N006-NO-PACKAGE-FOR-THE-APP**: nothing is added to the app's dependencies; `axe-core`,
  already in the lockfile through `@axe-core/playwright`, is declared as a dev dependency
  for the component tests (Q012).
- **N007-SHARED-FILES**: others work in the same tree; edits to shared files are small and
  additive (`router.ts`, `RootLayout.tsx`, `mock-api.ts`, `protocol-messages.json` and its
  generator).

**Edge Cases**

- **E001-EMPTY-HISTORY**: 200 with no matches and no cursor: the empty message.
- **E002-HOT-SEAT-ROW**: no opponent, no result; "White won 3 to 1"; the score is White's
  first.
- **E003-MONEY-ROW**: "Money game" (with "Jacoby rule" when it applies); no length.
- **E004-FOUND-ON-LAST-PAGE**: no cursor: no "older" button; the status says all are shown.
- **E005-STRANGER**: 403 on a replay of a match without the guest: "You are not playing in
  this match" through `describeApiError`; 404 likewise; neither retries on its own.
- **E006-FRAME-IN-URL-OUT-OF-RANGE**: clamped, shown, and the URL is left as it is until
  the next move.
- **E007-GAME-NULL**: a frame whose game is `null` (before the first game, while a game
  waits for its opening roll) draws the opening set-up and names no dice (Q009).
- **E008-LAST-FRAME-BUTTONS**: at the end the forward controls are `aria-disabled`, and a
  press does nothing; the same at the start for the backward ones.
- **E009-LONG-MATCH**: a replay of several pages is read in full before it is shown (Q003);
  the list scrolls inside its own region.
- **E010-INVALID-REPLAY**: a gap in the frames, or a version that differs from the
  frames' count: `invalid-response`, the viewer shows the failure.
- **E011-NO-SESSION**: a cookie the server no longer knows: `withGuest` renews the guest
  and asks again, which finds an empty history (ADR-010) or a 403 for a replay.
- **E012-SCRUB-WHILE-LOADING**: nothing to scrub until the replay has loaded.

**Out of Scope**

- The win-probability chart (M4, BG-44 Q006); animating the steps (Q005); a "flip the
  board" control; autoplay; sharing a replay with another guest (a link opens only for
  a seat's holder, ADR-010); export (BG-52 and later); end-to-end specs (BG-46).

## Technical Approach

- **Domain first** (`src/domain/replay`, pure): frame navigation.
- **Wire** (`src/shared/match`, `src/shared/api`): the domain types of the history and the
  replay; mappers; `loadHistoryPage` and `loadReplayAsGuest` over `withGuest`; the Query
  options (`historyQueryOptions`, `replayQueryOptions`).
- **Shared UI** (`src/shared/match-ui`): the words, `ScoreBoard`, `PlayerCards` and the
  styles the game room had, now shared; `OPENING_VIEW` in `src/shared/board`.
- **Features**: `src/features/history` (page, rows, words); `src/features/replay` (page,
  viewer, controls, move list, keys hook, words).
- **App**: two route components and routes; links in the header and the room.
- **Data for tests**: golden fixtures `match-replay-finished`, `match-snapshot-finished`
  and `match-history-page` in `contracts/fixtures/protocol-messages.json`, written by the
  protocol's generator from Alice's real 23-event match (Q010); MSW serves them in pages.

### Related ADRs

- ADR-003 (the client shows the server's views), ADR-007 (the board's overlay is the
  accessible layer), ADR-008 (theme tokens), ADR-010 (guests only: the history is the
  cookie's), ADR-002 (layers), ADR-006 (generated contract, never edited).

### Code Quality Considerations (Coding Standards IDs)

- **TY100**, **TY106**, **TY107**, **TY300**: strict types, a closed command union,
  branded ids, read-only data.
- **TY400**, **TY405**: exhaustive switches; every response validated.
- **TY702**, **TY703**, **TY710**, **TY711**, **TY713**, **TY714**: pure renders; words and
  navigation in pure modules; one owner per piece of state (the URL owns the frame,
  TanStack Query the data); effects only to attach a key listener and to scroll or focus
  the DOM.
- **TY707**, **TY720** to **TY725**: lists with stable keys; native controls, names,
  states, keyboard, live region.
- **TY740**, **TY741**: Testing Library by role and name; MSW at the network edge.
- **Avoids:** TZ410 (state synced by effects), TZ420 (rules in components), TZ422
  (clickable SVG), TZ423 (testing internals).

## Detailed Component Design

- **C001-NAVIGATION** (`src/domain/replay/replay-navigation.ts`):
  - **A001-MARKS** `FrameMarks { startsGame, endsTurn }`.
  - **A002-COMMAND** `ReplayCommand`: `{ kind: "start" } | { kind: "end" } | { kind:
    "step"; unit: "event" | "turn" | "game"; direction: "back" | "forward" }`.
  - **A003-MOVE** `moveThrough(marks, index, command): number` (L001); **A004-CAN**
    `canMoveThrough(...)`; **A005-INDEX** `indexOfFrame(frame, count)` and `frameOfIndex`
    (the URL's `frame` and the index differ by one, clamped).
  - **L001-STEP**: event: `index ± 1`, clamped; turn: the next index after `index` whose
    mark ends a turn (the last index when none), or the last such index before it (0 when
    none); game: likewise with `startsGame`; start 0; end `count - 1`; no marks: 0.
- **C002-TYPES** (`src/shared/match/match-types.ts`): `MatchFormat`, `MatchSummary`,
  `HistoryPage`, `ReplayFrame`, `ReplayPage`, `Replay`.
- **C003-MAPPING** (`src/shared/match/history-mapping.ts`): `toMatchSummary`,
  `toHistoryPage`, `toReplayFrame`, `toReplayPage`.
- **C004-API** (`src/shared/api/history.ts`): `HISTORY_PAGE_SIZE`, `REPLAY_PAGE_SIZE`,
  `MAX_REPLAY_PAGES`, `HISTORY_KEY`, `replayKey`, `loadHistoryPage`, `historyQueryOptions`,
  `loadReplayAsGuest`, `replayQueryOptions`.
- **C005-MATCH-UI** (`src/shared/match-ui`): `match-text.ts`, `ScoreBoard`,
  `PlayerCards`, `styles.ts`; `src/shared/board/opening-view.ts`.
- **C006-HISTORY** (`src/features/history`): `HistoryPage` (props `links`: `HistoryLinks`,
  `MatchLinkTarget`), with its rows; `history-text.ts` (`matchLabel`, `outcomeLine`,
  `formatStarted`, `replayLinkLabel`, `roomLinkLabel`).
- **C007-REPLAY** (`src/features/replay`): `ReplayPage` (props `matchId`, `frame`,
  `onFrameChange`, `links`: `ReplayLinks`), `ReplayViewer`, `ReplayControls`,
  `ReplayMoveList`; `replay-view.ts` (`marksOf`, `boardViewOfFrame`, `positionOfFrame`,
  `announcement`, `describeReplayError`, `scrollOffset`); `replay-keys.ts`
  (`commandOfKey`, `CONTROLS`, `SHORTCUTS`); `use-replay-keys.ts`.
- **C008-APP** (`src/app`): `HistoryRoute`, `ReplayRoute`, the two routes, the `frame`
  search (`replay-search.ts`, a Zod schema), the link classes (`links.ts`), the header's
  and the room's links.
- **C009-FIXTURES** (`backend/protocol/tests/protocol_fixtures.py`): the three fixtures;
  `src/test/replay-fixtures.ts` (parsed fixtures, the MSW pages).

## Data Model

- **M001-SUMMARY**: `MatchSummary { matchId, seats, opponent: User | null, format:
  MatchFormat, score, status, winner, result, startedAt: string, finishedAt: string |
  null }`; `MatchFormat { length: number | null; jacoby: boolean }`.
- **M002-HISTORY-PAGE**: `HistoryPage { matches, nextCursor: string | null }`.
- **M003-FRAME**: `ReplayFrame { seq, event: MatchEvent, state: MatchState }`.
- **M004-REPLAY**: `Replay { matchId, seats, settings, status, version, frames }`; a
  `ReplayPage` is a replay's page with `nextAfter`.
- **M005-SEARCH**: `{ frame?: number }`, an integer of at least 1.
- **M006-QUERY-KEYS**: `["history"]` (infinite) and `["replay", matchId]`.

## Testing Strategy

**Unit Test Scenarios**

- **U001-NAVIGATION**: each command on fixture marks (next and previous turn, next and
  previous game, the ends, no marks, one frame); **U002-PROPERTIES** (fast-check): the
  result is always in range, forward never goes back and back never goes forward, a
  forward turn from a non-final frame moves or ends on the last, a command twice is
  never behind once.
- **U003-MAPPING**: summaries (won, lost, hot-seat, money, in progress), a history page,
  a replay page; gaps, a first frame that is not `after + 1` and a duplicate refused.
- **U004-LOAD**: `loadReplayAsGuest` over pages (1, 2 and 3 pages, a version that differs,
  a `next_after` that does not grow, a page cap); `loadHistoryPage` as a guest (renewed
  once).
- **U005-WORDS**: `match-text` (moved with its tests), `history-text`, `replay-view`
  (`marksOf`, `viewOf`, the announcement), `commandOfKey`.
- **U006-URL**: the search schema: absent, `"7"`, `7`, `0`, `-1`, `1.5`, text.

**Integration Test Scenarios** (Testing Library by role and name, MSW)

- **I001-HISTORY**: rows of a recorded page (won, lost, hot-seat, in progress), the
  ownership note, links, paging to the end with focus on the first new row, the empty
  history, a failure and its retry, a 401 renewed.
- **I002-VIEWER**: the first frame, stepping with buttons and with keys, the scrubber, a
  click in the move list, turns and games, the ends and `aria-disabled`, the live region,
  Crawford badge and cube at their frames, in progress and its link.
- **I003-URL**: `frame` read, clamped, written by every move (replace), through the real
  router.
- **I004-GATE**: a recorded finished match, replayed to its last frame, draws the board
  of `GET /api/v1/matches/{id}`.
- **I005-ACCESSIBILITY**: axe on the history page and on the viewer (jsdom; contrast is
  the board tests' and the manual run's).
- **I006-APP**: the app's routes through the router: History in the header, a row's
  replay link, the game room's link.

**Test Data**

- **T001-RECORDED-MATCH**: Alice's match to 5 against Random (23 events, two games, a
  Crawford game, a double and a taken cube, a rejected and an accepted resignation, a
  tied opening), as `match-replay-finished`.

## Risk Assessment

- **R001-FOCUS-LOSS**: a control that disables itself or a button that disappears drops the
  keyboard user's place. Mitigation: `aria-disabled` for the step buttons; focus moved to
  the first new row after paging (F002).
- **R002-ARROWS-ON-THE-BOARD**: Left and Right already move focus between the board's
  points. Mitigation: the keys are scoped to the controls and the list, not the board
  (F011).
- **R003-LONG-REPLAY**: a long money session has thousands of events; the viewer loads
  them all before it shows. Impact low now: bodies are paged and a 5-point match has
  some hundred events. Mitigation: `MAX_REPLAY_PAGES`, and progressive loading can come
  with the M4 chart.
- **R004-PARALLEL-SHARED-FILES**: the router, the header and the shared test helpers are
  edited by other tickets. Mitigation: additive edits.
- **R005-MOVED-GAME-CODE**: moving words and panels out of `features/game` can break the
  room. Mitigation: a move without behaviour change, the room's tests untouched but for
  imports.

## Open Questions

### Q001-NATIVE-SLIDER
**Question:** The ticket names "a React Aria slider". Add React Aria Components?

**Decision:** no: a native `<input type="range">`, labelled "Event", with `aria-valuetext`
(the event in words). **Rationale:** the native range input is a slider for every
assistive technology and takes the arrow, Home, End and Page keys; BG-27 Q001 kept the
app free of React Aria until a widget needs more than a native one does (the M4 tabs);
nothing here does. A package costs a bundle chunk and a dependency to keep current.
**Impact:** a deviation from the acceptance text, not from its meaning; a later ticket
can swap the element without changing the viewer's props.

### Q002-FRAME-IN-URL
**Question:** How does the URL hold the position?

**Decision:** `?frame=<seq>` on `/matches/$matchId/replay`, the event's own `seq`
(1-based, as the server numbers it and as the live region says it); moves use
`replace`; a missing or invalid value means 1, one too large the last frame, and the URL
is rewritten only when the viewer moves. **Rationale:** a link then reads "event 12";
`replace` keeps Back useful (it returns to the history, not to the previous frame);
leaving a bad URL alone is less surprising than redirecting. **Impact:** `ReplayPage`
takes `frame` and `onFrameChange`; the route owns the URL. The search parser always
returns the `frame` key (`undefined` when invalid): the router merges a route's search
over the raw one it parsed, so a key left out would let `?frame=twelve` through as it came
(found by the route test).

### Q003-LOAD-ALL-PAGES
**Question:** Does the viewer load the replay page by page as the guest scrubs?

**Decision:** no: one query reads every page (a bounded loop) and the viewer shows once
it has them all. **Rationale:** a scrubber over a log of unknown length needs its length;
a 5-point match is one or two pages; a loop is far simpler than a sparse, lazily filled
list. **Alternatives:** an infinite query that fills the list as pages arrive (a better
first paint for very long money games). **Impact:** `MAX_REPLAY_PAGES` (200 pages, 100,000
events) and the checks of F005 keep a faulty server from looping forever.

### Q004-STEP-ANCHORS
**Question:** What are a "turn" and a "game" when stepping?

**Decision:** a turn is over at its `play_made` or `turn_passed` event; a game starts at
its `game_started` event. Stepping forward goes to the next such frame after the current
one (the last frame when none); stepping back goes to the last one before it (the first
frame when none). **Rationale:** the log has no turn number; these events are exactly
where the board settles (after a turn) and where a new game begins, and the rule needs
no knowledge of the game's rules, only of the event's name. Going back from the middle of
a turn or game first reaches its own start, as "previous track" does. **Impact:** the
domain takes `FrameMarks`, the feature derives them from the events.

### Q005-NO-ANIMATION
**Question:** Are the steps animated (BG-28)?

**Decision:** no. The viewer jumps to a frame; it passes the board no `motion`.
**Rationale:** the animation queue plays a live session's events and holds its own clock;
a replay jumps in both directions and to any frame, which a queue of forward steps does
not model. Showing the state as it is satisfies "reduced motion is respected" by
construction, and no timer can leave a stale board. **Impact:** a later ticket may animate
single forward steps; `ReplayViewer` is the one place to add it.

### Q006-SHARED-EXTRACTION
**Question:** How do the viewer and the history reuse the room's words and panels, when a
feature cannot import another?

**Decision:** move them to `src/shared/match-ui` (`match-text.ts`, `ScoreBoard`,
`PlayerCards`, `styles.ts`), without behaviour change; `features/game` imports them from
there; its tests of the words move with them. **Rationale:** ESLint's boundaries forbid
feature-to-feature imports (TY204), and copying the words would let the room and the
replay describe the same event differently. **Alternatives:** duplicate (drift); export
from `features/game` (breaks the layering). **Impact:** a mechanical diff in
`features/game`.

### Q007-ROUTER-AGNOSTIC-FEATURES
**Question:** How does a feature link to another page?

**Decision:** it takes link builders as a prop (`links.replay(matchId, content)`), as the
play page takes `onStarted` and the room takes `children`; the app builds them with
TanStack's `Link`. **Rationale:** feature tests need no router; the route table stays in
`app`. **Impact:** `HistoryLinks` and `ReplayLinks`.

### Q008-ROUTES-AND-ENTRY-POINTS
**Question:** Where do guests reach the history?

**Decision:** `/history` with a "History" link in the header, next to the title;
`/matches/$matchId/replay` from each history row, from the game room ("Replay") and back
to the history from the viewer. **Rationale:** the header is on every page, and a guest
who has just finished a match is in the room. **Impact:** `RootLayout`, `router.ts`,
`GameRoomRoute`.

### Q009-NO-GAME-FRAMES
**Question:** What does the board show when a frame has no game?

**Decision:** the opening set-up, with no dice, as the play page's preview shows it
(`OPENING_VIEW`, now in `src/shared/board`). **Rationale:** those frames come before a
game's opening roll, where the next position is the standard set-up; an empty board would
read as a fault. It is display data, not a rule (N001). **Impact:** `OpeningPreview`
imports the view from `shared/board`.

### Q010-RECORDED-FIXTURES
**Question:** Where does "a recorded full match" for MSW come from?

**Decision:** three new golden fixtures in `contracts/fixtures/protocol-messages.json`,
written by the protocol's generator from Alice's real match (the one whose events the file
already quotes): the finished replay, its final snapshot and a history page. The contract
tests of both languages read them with the protocol's models and the generated schemas.
**Rationale:** the file's README anticipates "event streams"; a hand-written log in
TypeScript could drift from what the server writes, and a log recorded once by a script
outside the repository could not be regenerated. **Impact:** a change to a test generator
and to a golden file, not to the wire: the models and `openapi.json` are untouched.

### Q011-KEYS
**Question:** Which keys, and where?

**Decision:** Left and Right step one event; Shift with them, one turn; Page Up and
Page Down, one game; Home and End the ends; active while focus is in the controls or the
move list. **Rationale:** the arrows are what the ticket asks for and what a range input
already uses; Shift widens the same gesture; Page keys are the usual "larger step" of
sliders; Alt with the arrows would be the browser's Back and Forward. The board is left
out because its points use the arrows for focus (R002). **Impact:** `commandOfKey`, a
listener on the controls' container; a disclosure lists them.

### Q012-AXE-IN-COMPONENT-TESTS
**Question:** How is "axe reports no violations" kept true?

**Decision:** `axe-core` (4.14.1, already in `package-lock.json` through
`@axe-core/playwright`) becomes an explicit dev dependency, and the page tests run it on
the rendered pages with every rule but the two that need a browser's layout and painting
(`color-contrast`, `target-size`). The manual run repeats it in Chromium with `@axe-core/playwright`, contrast
included. **Rationale:** a test guards it on every `make check`; the browser suite for
these pages is BG-46's. **Impact:** `package.json` and the lockfile's root entry.

### Q013-VIEWER-SIDE
**Question:** Which side is at the bottom?

**Decision:** the guest's own seat; White in hot-seat. **Rationale:** the room's rule for
a match against a bot; hot-seat would turn the board at every turn in a replay, which
makes it hard to follow. **Impact:** `viewerOf(seats, me.id)`.

### Q014-QUERIES-NOT-LOADERS
**Question:** Route loaders or Query hooks?

**Decision:** Query hooks in the features (`useInfiniteQuery`, `useQuery`), no router
loader; failures show in the page. **Rationale:** the pages render their own loading and
failure states, the history needs paging state that a loader does not keep, and the
route's search changes (the frame) must not reload data. **Impact:** `retry: false`, with
"Try again", because a refusal (403, 404) will not change by itself.
