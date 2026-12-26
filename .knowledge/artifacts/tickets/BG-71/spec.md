# Spec: Arena and leaderboard pages

**File:** `.knowledge/artifacts/tickets/BG-71/spec.md`
**Task ID:** BG-71
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-71-arena-leaderboard-pages`, on top of BG-67's branch,
uncommitted; Q001, Q002, Q008 and Q012 are worth the owner's confirmation; Q001 and Q012 are
deviations)

---

## Overview

- **Summary.** Let a guest watch the AIs and compare them (FR-211, FR-312, FR-313, US-18, US-19):
  - an **arena page** where the guest picks a bot for White and a bot for Black (a Claude model
    against another, or against TD-Gammon), each with its difficulty where the bot has levels,
    and the format, starts the match, and sees the live and the recent matches between bots;
  - a **watch view**, a game room with nothing to do: the board animating each move, the score,
    the players and the moves, with no decision panel and no command, which reconnects and
    handles the server's refusals;
  - a **leaderboard** that ranks the catalogue's bots by FIBS rating beside their points per game
    against PubEval with the intervals;
  - header links to the arena and the leaderboard.
- **Problem.** BG-67 made exhibitions and watch-only sockets possible, BG-63 and BG-59 produced
  the ratings, BG-68 the picker; nothing in the browser lets the owner pick two AIs and watch, or
  read the ratings.
- **Goals.** The watcher cannot send a command (the types say so, and a test proves it); the pages
  list what the server says and name no model; a watched match is the game room's board, animation
  queue and moves tab in watch-only mode, not a third board; the pages work with the keyboard
  alone, with reduced motion, on a 390 px phone, and are axe clean; no package is added.

## Success Criteria

- **S001-ARENA**: `/arena` has two bot pickers (White, Black) over `GET /api/v1/bots`, the
  scoring fields, and **Start the match**, which posts `POST /api/v1/arena/matches` with both
  bots, the format and both difficulties (`null` where there are none) and opens the watch view.
  Refusals (`LIMIT_REACHED`, `BOT_UNAVAILABLE`) are said in an alert (AC 1).
- **S002-LIST**: under the form, the exhibitions of `GET /api/v1/arena/matches`: **Playing now**
  (each with **Watch**) and **Finished recently** (each with **Replay**), refreshed by itself while
  the page is open, with a sentence when nothing is running and a note when a paid model plays
  (AC 1).
- **S003-WATCH**: `/arena/$matchId` shows the title, a "Watching" banner, the score with the
  Crawford badge, the cards, the connection, the board from the fixed perspective, the dice and the
  cube, the last event in a live region, the Moves tab and the settings; it has no action bar, no
  move input and no shortcut that acts (AC 2).
- **S004-WATCHER-TYPE**: a watcher session whose type has no way to send a command: `WatchClient`
  has no `send`, `WatchSession` no `act` and no decision; tests prove it with `expectTypeOf` and
  `@ts-expect-error`, and at run time with a fake socket on which nothing but `hello` is ever sent
  (AC 3).
- **S005-ORDER-AND-MOTION**: events animate in order through the room's animation queue, with the
  speed and the reduced-motion preference respected; a watcher that reconnects resumes with `hello`
  and its last `seq` (AC 4).
- **S006-CLOSE-CODES**: 4403, 4404 and 4429 stop the connection and say why; 4426 and 1009 offer a
  reload; 4401 renews the guest session, then reconnects. A match that cannot be watched is said
  plainly (AC 3).
- **S007-LEADERBOARD**: `/leaderboard` lists every bot of the catalogue with its rank, FIBS rating,
  rated matches and points per game against PubEval with the 95% interval, as numbers and as a bar,
  the report's date and how the numbers are made; the columns sort by keyboard and pointer; it reads
  on a 390 px phone (AC 5).
- **S008-NAV**: the header links **Arena** and **Leaderboard**; both pages work for a guest with no
  session yet (AC 6).
- **S009-QUALITY**: axe clean (jsdom, and Chromium on the three pages and the phone), coverage
  gates met, `make check`, `make docs` and `pre-commit` green; visual baselines are the deviation
  of Q012 (AC 7).

## Requirements Analysis

**Functional Requirements**

- **F001-WIRE-TO-DOMAIN**: `shared/match` gains `Exhibition`, `WatcherMessage`, `toExhibition(s)`
  (`arena-mapping.ts`, which checks winner and end time against the status), `toWatcherMessage`
  and `parseWatcherFrame` (the generated `zWatcherMessage`, not `zServerMessage`). `shared/api`
  gains `loadExhibitions`, `exhibitionsQueryOptions` and `startExhibitionAsGuest`, every failure an
  `ApiError`.
- **F002-LINK**: `shared/ws/match-link.ts` holds the socket's life (open, `hello` with the last
  `seq`, the close-code policy, the backoff); `WsClient` and `WatchClient` read its frames. 4429
  joins the stop list as `limit-reached`.
- **F003-WATCH-SESSION**: `WatchSession` applies snapshots and events in `seq` order, takes the
  players and the perspective from the welcome, and holds the log, the presence and the notice;
  `useWatchState` reads it; `AnimationQueue` follows any store with `match` and `lastEvent`.
- **F004-SHARED-SETUP**: the bot picker, the scoring fields and the words of the ratings move to
  `shared/match-setup` so the arena can use them (Q002); `MovesTab` moves to `shared/match-ui`.
- **F005-FORM**: `ExhibitionForm` owns a reducer (`exhibition-choice.ts`, TY715), derives the bots in
  force from it and the catalogue (TY713), starts the match (`useStartExhibition`), and asks the
  catalogue again on `BOT_UNAVAILABLE`.
- **F006-LIST**: `ExhibitionList` reads the list with TanStack Query (`refetchInterval`, TY711).
- **F007-WATCH-ROOM**: `WatchRoom` composes the board, `ScoreBoard`, `PlayerCards` (`me` may be
  `null`), `MovesTab` and `FeelControls`; `WatchConnection` says the connection's status.
- **F008-ROUTES**: `/arena`, `/arena/$matchId` (loader: guest, snapshot, watcher session, or a
  redirect: replay for a finished match, game room for the guest's own) and `/leaderboard`.
- **F009-LEADERBOARD**: `LeaderboardPage`, `LeaderboardTable` (native table, header buttons,
  `aria-sort`, a polite status), `IntervalBar`, and the pure `leaderboard.ts` (rows, ranks,
  sorting, the scale).
- **F010-DOCS**: `frontend/README.md`, `.knowledge/00-getting-started/03-daily-workflow.md`.

**Non-Functional Requirements**

- **N001-SERVER-DECIDES**: the pages list what they are told: the bots, their order, levels,
  availability and ratings are the catalogue's; the exhibitions, their status and winner are the
  server's. The watch view draws the states the server sends and applies no move (ADR-003).
- **N002-LAYERS**: imports flow `app` → `features` → `shared` → `domain`; features know no routes
  (the app gives them `links`).
- **N003-TOKENS**: colours from the theme (ADR-008); nothing animates under reduced motion.
- **N004-NO-PACKAGE**: no dependency is added (Q001).
- **N005-NO-MODEL-NAMES**: no model or bot name is in the sources outside tests and fixtures.

**Edge Cases**

- **E001-OWN-MATCH**: `/arena/<the guest's own match>` opens its game room; the guest holds a seat,
  so the socket would speak as a player, not a watcher.
- **E002-FINISHED**: a finished exhibition goes to its replay; one that ends while watched says who
  won and links its replay.
- **E003-NOT-WATCHABLE**: a match of another guest (or a bot match not from the arena) is refused
  with `FORBIDDEN` over REST, and the page says so plainly with a link to the arena.
- **E004-NO-RATINGS**: no report (`ratings_run` null) or an unrated bot: "Not rated", no caption of
  the run, and a sentence that says so; a rated bot without PubEval results (PubEval itself) says
  "Not measured".
- **E005-SAME-BOT**: the same bot on both sides is a valid match.
- **E006-REPLAY-ROOM-LINK**: the replay of an exhibition still in progress offers "Go to its game
  room" (BG-45), which is refused for a watcher; the arena links only finished matches to replays,
  so the case needs a typed address. Left as is.

**Out of Scope**

- A scheduler or a page that keeps matches running (BG-67 Q001); commentary tabs (BG-69); the
  landing page (BG-76); end-to-end acceptance (BG-72); visual baselines (Q012); a link to BG-83's
  tournament report (Q011); `.github/`.

## Technical Approach

- **Reuse.** The watch view is the game room without its decision half: the same `Board`,
  `AnimationQueue`, `ScoreBoard`, `PlayerCards`, `MovesTab` and `FeelControls`, over a watcher's
  store. Writing a third board was ruled out by the ticket.
- **One socket policy.** `MatchLink` was cut out of `WsClient` so that the reconnect rules exist
  once; `WsClient`'s tests pass unchanged.
- **Routes.** The watch route's loader reads the match as the guest first: that creates the session
  the watcher's socket needs, gives the view its first state and the players' names before the
  welcome, and lets the server's refusal say "not watchable".

### Related ADRs

ADR-017 (the arena and watch-only connections), ADR-003 (the server decides), ADR-005 (sockets),
ADR-006 (the generated client is not edited), ADR-008 (tokens), ADR-010 (guests), ADR-002 (layers).

### Code Quality Considerations (Coding Standards IDs)

- **TY106/TY400**: the watcher message union and its exhaustive switches. **TY107**: branded ids.
  **TY405**: every frame and body is parsed. **TY600**: the watcher cannot send. **TY711**: the
  list, the catalogue and the start through TanStack Query. **TY712**: the sessions are Zustand
  vanilla stores owned by classes. **TY715**: the form's reducer. **TY720 to TY725**: native
  radios, a native table with `aria-sort`, header buttons, live regions, focusable scroll region.

## Detailed Component Design

- **C001-MATCH-LINK** (`shared/ws/match-link.ts`): `MatchLink`, `ConnectionStatus`.
- **C002-WATCH-CLIENT** (`shared/ws/watch-client.ts`): `WatchClient` (events `opened`, `message`,
  `refusal`, `invalidFrame`; `connect`, `resync`; no `send`).
- **C003-WATCH-SESSION** (`shared/game-session/watch-session.ts`, `session-notice.ts`).
- **C004-ARENA-API** (`shared/api/arena.ts`), **C005-MAPPERS** (`shared/match/arena-mapping.ts`,
  `match-mapping.ts`, `server-frame.ts`).
- **C006-SETUP** (`shared/match-setup/`): `BotPicker` (with `showRatingsNote`), `BotOption`,
  `DifficultyChoice`, `ChoiceRow`, `ScoringFields` (callbacks, not a reducer), `scoring.ts`,
  `bot-text.ts` (`signedPoints`), `use-bot-catalogue.ts`, `styles.ts`.
- **C007-ARENA** (`features/arena/`): `ArenaPage`, `ExhibitionForm`, `ExhibitionList`, `WatchRoom`,
  `WatchConnection`, `exhibition-choice.ts`, `arena-text.ts`, `use-start-exhibition.ts`.
- **C008-BOTS** (`features/bots/`): `LeaderboardPage`, `LeaderboardTable`, `IntervalBar`,
  `leaderboard.ts`, `leaderboard-text.ts`.
- **C009-APP** (`app/`): `ArenaRoute`, `WatchRoute`, `LeaderboardRoute`, `watch-loader.ts`,
  `WatchError` and `describeWatchError`, `app-context.ts` (`watch`, `animate(session, me | null)`),
  the header's links.

## Testing Strategy

- **U001**: `MatchLink` through `WsClient`'s suite (unchanged) and `WatchClient`'s (hello only, close
  codes, 4401, resync, abort, no `send`); the watcher frames and mappers; `WatchSession`'s order,
  gaps, snapshots, reconnection, notices, and the type-level proof (`expectTypeOf`,
  `@ts-expect-error`); the arena REST calls; the exhibition reducer and words; the leaderboard's
  ranks, sorting and scale.
- **I001**: Testing Library with MSW and the fake socket: the list (live, finished, empty, failing,
  refreshing), the form (levels, request bodies, refusals, keyboard, a start in flight), the watch
  room (events in order, animation and reduced motion, presence, close codes, notices, the end),
  the leaderboard (with and without ratings, sorting by pointer and keyboard), the routes (header
  links, the loader's three redirects and refusals), axe in jsdom.
- **E001**: `e2e/stack/arena.spec.ts` on Chromium against the worktree's API and Vite: TD 0-ply
  against Random, watched, listed, watched by a second guest, a private game refused, the guest's
  own match opened as a room, the leaderboard sorted by keyboard, a 390 px phone, axe on each page.

## Risk Assessment

- **R001-WATCHER-OWN-MATCH**: a guest opening its own match as a watch view would get a player's
  frames on a watcher's parser: the loader redirects (E001), and an unreadable frame would only be
  a notice.
- **R002-POLLING**: the list asks every 5 s while open; TanStack Query pauses a hidden tab, and the
  server's list is bounded to 50.
- **R003-PACE**: at the default 1.5 s a 1-point match takes about 3 minutes: the spec waits for a few
  moves, never the end, and the run uses `BG_ARENA_PACE=0.3`.

## Open Questions

Every question is decided for this ticket.

### Q001-NATIVE-TABLE
**Question:** The ticket names React Aria Components for the sortable table. Use it?
**Decision:** no: a native `<table>` whose sortable headers contain buttons and carry `aria-sort`.
**Rationale:** BG-68 Q001 chose native elements (TY720) and no React Aria package is in the project;
the table needs nothing a native one lacks, and a package would add a second way to build a widget
and a bundle chunk. **Impact:** none on behaviour; a deviation from the ticket's text.

### Q002-SHARED-SETUP
**Decision:** the picker, the scoring fields and the words of the ratings move from `features/play`
to `shared/match-setup`, and `MovesTab` from `features/game` to `shared/match-ui`. **Rationale:** a
feature cannot import another feature (TY204), and the ticket asks to reuse them. BG-45 did the same
for the replay. `ScoringFields` takes callbacks, so the new-game form and the arena form each keep
their own reducer. **Impact:** imports in `features/play` and `features/game`; no behaviour change.

### Q003-MATCH-LINK
**Decision:** the socket's life moves out of `WsClient` into `MatchLink`; `WatchClient` is a second
reader of its frames. **Rationale:** the reconnect rules (close codes, backoff, `hello`) must exist
once, and a client with no `send` is the type-level proof the ticket asks for; the alternatives were
a copy of 200 lines, or a `send` that refuses at run time. **Impact:** `WsClient`'s behaviour and
tests are unchanged.

### Q004-WATCH-STATE
**Decision:** `WatchSession` has its own state type (`WatchState`: players, perspective, `seq`,
match, last event, log, presence, notice) rather than a `GameSessionState` with a null decision;
`AnimationQueue` now asks only for `match` and `lastEvent`. **Rationale:** a state with no decision
and no `answering` cannot be mistaken for a player's.

### Q005-LOADER-FIRST
**Decision:** the watch route's loader reads the match over REST as the guest, then opens the
session. **Rationale:** it creates the guest session the socket needs, gives the view its players
and first state at once, and lets the server's `FORBIDDEN` say "not watchable". A finished match
goes to its replay (BG-67's note), and the guest's own match to its room (E001).

### Q006-4429
**Decision:** close code 4429 stops the client with the reason `limit-reached`, a sentence of its
own in the watch view and a generic one in the game room. **Rationale:** BG-67 closes a watcher
past its limits with 4429; retrying at once would meet the same limit.

### Q007-FORM-DEFAULTS
**Decision:** White starts as the first available bot and Black as the second (the same one if only
one is available), a 1-point match, and nothing is remembered. **Rationale:** a 1-point match is
the one a person can follow to its end; the arena is occasional, so no preferences are added.

### Q008-LINK-NAMES
**Decision:** a line's link says **Watch** or **Replay**, and its accessible name starts with those
words and adds the match and its start, as the history's does. **Rationale:** axe's
`label-content-name-mismatch` flagged "Watch live" over "Watch the…", which the stack run caught.

### Q009-REFRESH
**Decision:** the list refreshes every 5 s through `refetchInterval`, an option of the query that
the page can set (`refreshMs`, for tests), and keeps the list on screen when a refresh fails.

### Q010-LEADERBOARD-ORDER
**Decision:** every bot of the catalogue is listed; rank follows the FIBS rating and never the
sorting; unrated bots come last in either direction and have no rank. Interval bars share one
scale, from the lowest end or zero to the highest end or zero, rounded outward to a quarter point,
so zero (PubEval's own result) is always on it. **Rationale:** a rank that moved with the sorting
would be a second ranking; bars on different scales could not be compared.

### Q011-NO-TOURNAMENT-LINK
**Decision:** no link to BG-83's tournament report: `.knowledge/03-ai/17-llm-tournament.md` is not
on this branch, and the page does not depend on it. The link is one line when it lands.

### Q012-NO-BASELINES
**Question:** The ticket asks for visual baselines and axe in the six presets.
**Decision:** neither is made: Docker is off at the owner's request, so `make e2e-update` and
`make e2e-docker` were not run, and a baseline made on another machine is never committed. Made up
with component tests, axe in jsdom (contrast and target size excepted) and in Chromium on the three
pages and a phone, the stack spec, and screenshots. The six-preset matrix needs the playground
suite or the image: to do when Docker is back.

### Q013-PHONE
**Decision:** below the `sm` breakpoint the rated-matches column gives way and the PubEval value
and its range stack, so the table fits 390 px without sideways scrolling of the page; where it is
still wider it scrolls inside a focusable, labelled region. **Rationale:** the numbers that matter
(rank, bot, rating, PubEval) stay; a Chromium check at 390 px asserts the page does not scroll.
