# Spec: Commentary panel in the game room, the arena's watch view and the replay

**File:** `.knowledge/artifacts/tickets/BG-69/spec.md`
**Task ID:** BG-69
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-69-commentary-panel`, on top of BG-66 and BG-71,
uncommitted; Q001, Q003, Q006 and Q012 are worth the owner's confirmation; Q001 and Q012 are
deviations)

---

## Overview

- **Summary.** Let a guest read what a bot says about its play (FR-315, FR-406, US-16, PRD
  OQ-09), where it plays:
  - a **Commentary tab** beside the moves, in the game room against a bot and in the arena's
    watch view, so that Claude against Claude is readable live: each line names its author, its
    kind (comment, analysis, notice) and its text, in event order;
  - a **live region** that announces new lines politely, throttled, which the guest can turn off;
  - a sentence, for a bot that does not comment, that says so, from a new field of the bot
    catalogue (`commentary`), never from a bot's id;
  - the seat's **notice** (it fell back to the heuristic bot), in the panel and in words in the
    connection area;
  - the **replay**: the commentary of the frame shown, in step with the scrubber, and marks on the
    move list where a frame has some.
- **Problem.** BG-66 carries commentary from the bots to the wire, the store and the replay's
  frames, and BG-71 gave the owner a watch view; nothing in the browser reads a `commentary` array.
- **Goals.** The owner reads what Claude says, live and afterwards; text is only ever text; a
  fast bot cannot flood a screen reader; no rule about which bot comments lives in TypeScript; no
  package is added.

## Success Criteria

- **S001-TAB**: the game room against a bot and the watch view have a **Commentary** tab beside
  **Moves**; a line shows the bot's name and colour, its kind and its text, oldest first; the newest
  stays in view without taking the focus; long lines wrap and nothing overflows 390 px; hot-seat has
  no Commentary tab (AC 1, 2, 4).
- **S002-TEXT**: a line's text is a text node: markup in a comment is shown as characters (AC 2,
  TZ103).
- **S003-ANNOUNCE**: new lines are announced in a polite live region, at most once every 4 s with a
  burst summed up; lines already there when the page opens are not announced; the guest turns
  announcements off in the settings, and the choice is kept on the device; nothing animates under
  reduced motion (AC 3).
- **S004-SILENT**: with a bot whose catalogue entry says `commentary: "none"`, the tab says that bot
  does not comment on its plays; for a bot that analyses or comments and has said nothing yet, it says
  what to expect (AC 4).
- **S005-NOTICE**: a `notice` line is a line of the panel and a sentence under the connection's
  status, naming the seat (AC 5).
- **S006-ONCE**: lines received after a reconnect or a snapshot appear once and in order (AC 7).
- **S007-REPLAY**: the replay shows the lines of the frame shown, follows the scrubber, the keys and
  the chart, and its move list marks the events that have commentary, in words for a screen reader
  too (AC 6).
- **S008-CATALOGUE**: `GET /api/v1/bots` says for each bot whether it comments, analyses or says
  nothing, from the server's own catalogue; the contract, the golden fixtures and the REST page say
  so (AC 4, the user's note on BG-66).
- **S009-QUALITY**: axe clean in jsdom on the room, the watch view and the replay, and in Chromium on
  the stack run; coverage gates met; `make check`, `make docs` and `pre-commit` green; the visual
  baseline is the deviation of Q012 (AC 8).

## Requirements Analysis

**Functional Requirements**

- **F001-WIRE-TO-DOMAIN**: `shared/match` gains `CommentaryLine`, `CommentaryKind`, the mapper
  `toCommentaryLine` (a line's `seq` must be its event's, TY405), the `commentary` of the `event`
  and `snapshot` messages and of a `ReplayFrame`, and `BotEntry.commentary`.
- **F002-MERGE**: `mergeCommentary(held, incoming)` keeps the lines in `seq` order, in arrival
  order within a `seq`, once for each `(seq, author, kind)`. `GameSession` and `WatchSession` keep
  one list (`commentary`) beside the `log` and merge every snapshot's and event's lines into it.
- **F003-DERIVED**: pure functions derive what the screen needs from the list, the seats and the
  catalogue (TY713): `speakersOf(seats, catalogue)` (who talks, and how), `noticesOf(lines, seats)`
  (the latest notice of each seat), `linesAt(lines, seq)`.
- **F004-TABS**: `MatchTabs` (`shared/match-ui`) replaces `MovesTab`: a native tab list built as
  the old one was, now with arrow keys, Home and End, and the Commentary tab only when a seat is held
  by a bot.
- **F005-PANEL**: `CommentaryPanel` lists the lines (`CommentaryLineItem`), notes the silent bots,
  and keeps the newest in view; `CommentaryAnnouncer` is the live region over `useThrottledAnnouncement`
  and the pure `pendingLines` and `waitBefore`.
- **F006-PREFERENCE**: `Preferences` gains `announceCommentary` (default `true`), read with the
  other preferences (each part parsed on its own), set by a checkbox of `FeelControls`.
- **F007-NOTICES**: `BotNotices` says the latest notice of each seat under the connection's status,
  in the game room and in the watch view.
- **F008-ROOMS**: `GameRoom` and `WatchRoom` take the bot catalogue as a prop (`bots`), which the
  routes read with `useBotCatalogue` (Q004), and show the tabs and the notices.
- **F009-REPLAY**: `ReplayCommentary` shows the frame's lines, in a polite live region, and the silent
  bots' note; `ReplayMoveList` marks the frames with commentary.
- **F010-SERVER**: the catalogue entry gains `commentary` (`none`, `comment`, `analysis`): the
  protocol's `CatalogueBot`, the application's `CatalogueBot`, the infrastructure's `CatalogueEntry`
  (replacing BG-66's `analysed` flag), the view, the golden fixture, `contracts/openapi.json` and the
  generated client (`make gen-types`).
- **F011-DOCS**: `frontend/README.md`, `.knowledge/00-getting-started/03-daily-workflow.md`,
  `.knowledge/02-protocol/04-rest-api.md` and `03-message-reference.md`.

**Non-Functional Requirements**

- **N001-SERVER-DECIDES**: the panel only shows; what a bot said and when is the server's (ADR-003).
  No bot id is in the sources outside tests and fixtures.
- **N002-LAYERS**: imports flow `app` -> `features` -> `shared` -> `domain`; the replay and the two
  rooms share the lines' components through `shared/match-ui`.
- **N003-TEXT**: model text is rendered as a React text node and never parsed as markup (TZ103).
- **N004-TOKENS**: colours from the theme (ADR-008); nothing animates under reduced motion.
- **N005-NO-PACKAGE**: no dependency is added (Q001).

**Edge Cases**

- **E001-SAME-BOT**: one bot may hold both seats of an exhibition: a line is named by its `side`
  (the colour), and the bot's name comes from the seat.
- **E002-UNLISTED-BOT**: a bot absent from the catalogue (Claude while the switch or the budget hides
  it, or the list not loaded yet) is `unknown`: the panel makes no claim about it and shows what it
  receives.
- **E003-OVERLAP**: a snapshot's last 20 lines may repeat lines already held, and an event may repeat
  a line a snapshot carried: the key `(seq, author, kind)` drops the copy.
- **E004-FIRST-OPENING**: lines present when the page opens (a snapshot, a mid-match visit) are
  history: they are listed, not announced.
- **E005-TAB-HIDDEN**: announcements come from the tab area, not from the panel, so a guest on the
  Moves tab still hears them.
- **E006-NO-BOT-SEAT**: hot-seat, and a replay of hot-seat, show no commentary at all.

**Out of Scope**

- The server's wire and storage (BG-66); the win-probability chart (BG-70); end-to-end acceptance
  (BG-72); an unread counter on the tab; commentary of outside bots; `.github/`; Docker runs and
  the visual baseline (Q012).

## Technical Approach

- **One list, derived views.** The sessions keep one `commentary` list; per-event lines, the notices
  and the silent-bot note are functions of it (TY713). `AppliedEvent` does not carry commentary a
  second time.
- **Tabs as before.** `MovesTab` built its tab list by hand (BG-27); the new tabs do the same, with
  the keys the pattern asks for (Q001).
- **Props, not a fetch, in the room.** The rooms stay pure (TY703): the routes read the catalogue
  (TanStack Query, already cached by the new-game page) and hand it down (Q004).

### Related ADRs

ADR-003 (the server decides), ADR-005 (sockets), ADR-006 (generated client), ADR-008 (tokens),
ADR-010 (guests), ADR-017 (the arena, watchers).

### Code Quality Considerations (Coding Standards IDs)

- **TY703** (no services in components), **TY713** (derive), **TY712** (stores in classes), **TY714**
  (effects only for the timer and the scroll), **TY720 to TY725** (native tabs, live regions, a
  focusable scroll region, reduced motion), **TY405** (every frame is parsed), **TZ103** (text, never
  markup), **TZ402**.

## Detailed Component Design

- **C001-TYPES** (`shared/match/match-types.ts`, `commentary.ts`): `CommentaryLine`, `CommentaryKind`,
  `CommentarySpeaker`, `mergeCommentary`, `speakersOf`, `noticesOf`, `linesAt`.
- **C002-MAPPERS** (`match-mapping.ts`, `history-mapping.ts`, `bot-mapping.ts`, `bot-types.ts`).
- **C003-SESSIONS** (`shared/game-session/`): `GameSessionState.commentary`, `WatchState.commentary`.
- **C004-UI** (`shared/match-ui/`): `MatchTabs`, `MovesList`, `CommentaryPanel`,
  `CommentaryLineItem`, `CommentaryAnnouncer`, `use-throttled-announcement.ts`, `announcement.ts`
  (`pendingLines`, `waitBefore`, `newestSeq`), `commentary-text.ts` (`announcementText`), `BotNotices`, `commentary-text.ts`.
- **C005-PREFERENCES** (`shared/preferences/`): `announceCommentary`, `FeelControls`.
- **C006-FEATURES** (`features/game/GameRoom.tsx`, `features/arena/WatchRoom.tsx`,
  `features/replay/ReplayCommentary.tsx`, `ReplayMoveList.tsx`, `ReplayViewer.tsx`).
- **C007-APP** (`app/GameRoomRoute.tsx`, `WatchRoute.tsx`, `ReplayRoute.tsx`): read the catalogue.
- **C008-SERVER** (`backgammon_protocol/commentary.py`, `catalogue.py`; `backgammon_server`
  `application/catalogue.py`, `infrastructure/catalogue.py`, `commentary.py`, `api/views.py`,
  `main.py`).

## Testing Strategy

- **U001**: merging (order, duplicates, overlap, within a `seq`), `speakersOf`, `noticesOf`,
  `linesAt`; the mappers (a line's `seq`, an author, the frame's lines, the catalogue field);
  `pendingLines`, `waitBefore` and the hook with fake timers (first line at once, a burst summed up, the gap,
  off, history not announced); the preference's parse and write; the sessions' merge on snapshots,
  events, gaps and reconnection.
- **I001**: Testing Library with a fake session and the fake socket: a commenting bot (Claude's
  frames), an analysing bot, a silent bot, a notice, hot-seat, an unlisted bot, markup as text,
  announcements and the toggle, the tabs' keys, a long line, the watch view; MSW for the replay's
  frames and the catalogue; axe in jsdom on each.
- **S001**: backend: the catalogue port and the view for the three ways of talking, the Claude entries
  and the TD entries, the REST body, the protocol model, the fixture.
- **E001**: `e2e/stack/commentary.spec.ts` on Chromium against the worktree's API and Vite: a guest
  plays a few turns against TD 0-ply and the tab shows analysis lines; against Random it says the bot
  does not comment; axe on both. The existing `random-bot`, `arena`, `replay` and `reconnect` specs
  run again.

## Risk Assessment

- **R001-FLOOD**: a fast bot's lines could flood a screen reader: the throttle (Q008).
- **R002-FOCUS**: scrolling the newest line into view could steal the focus or move the page: the
  panel sets its own scroll offset and calls no `focus()` or `scrollIntoView` (Q007).
- **R003-MODEL-TEXT**: model text is untrusted: text node only, and a test with markup (N003).

## Open Questions

Every question is decided for this ticket.

### Q001-NATIVE-TABS
**Question:** The ticket names React Aria Components' tabs. Use them?
**Decision:** no: a hand-built tab list as BG-27's `MovesTab` was, with the keys of the WAI-ARIA
pattern (arrows, Home, End, automatic activation, one tab stop). **Rationale:** no React Aria package
is in the project (BG-68 Q001, BG-71 Q001 chose native elements) and the user's instruction is to
build the tabs as the existing ones and add no package. **Impact:** none on behaviour; a deviation
from the ticket's text.

### Q002-ONE-LIST
**Decision:** a session keeps one `commentary` list beside its `log`, merged and de-duplicated on
`(seq, author, kind)` and ordered by `seq`; `AppliedEvent` is unchanged. **Rationale:** TY713: the
notices, the lines of an event and the silent-bot note are derived; a second copy on each event could
disagree with the snapshot's.

### Q003-CATALOGUE-FIELD
**Decision:** `CatalogueBot.commentary` is `none`, `comment` or `analysis`, required, set from the
server's catalogue entry (`analysed: bool` of BG-66 becomes `commentary: BotCommentary`); Random,
Heuristic, PubEval and Heuristic 1-ply are `none`, the TD bots `analysis`, the Claude bots (also the
stand-ins of a server that cannot call Claude) `comment`. **Rationale:** the client must not hard-code
bot ids (ADR-003): a rule in TypeScript means a missing field. A `notice` is not part of it: any
metered bot may fall back, and the line says so. Additive on a GET (`protocol_version` stays 2).

### Q004-CATALOGUE-BY-PROPS
**Decision:** the routes read the catalogue with `useBotCatalogue` and give the rooms `bots`
(`BotCatalogue | null`). **Rationale:** a room stays a pure function of its props and its session
(TY703), the existing room tests need no network, and the new-game page has the query warm.
**Impact:** two lines in each of three route components; no route changes.

### Q005-WHO-TALKS
**Decision:** `speakersOf` lists the seats held by a bot (user kind `bot`) with how the catalogue says
it talks, or `unknown` when it is not listed. The Commentary tab exists exactly when that list is not
empty (a guest against a bot, a watched bot match; never hot-seat). **Rationale:** derived from the
seats, with no flag to keep in step.

### Q006-DEFAULT-TAB
**Decision:** the Commentary tab is the selected one at first when a seat's bot comments (Claude);
otherwise Moves, as before; the guest's choice then holds. **Rationale:** reading Claude is why a
guest opens such a match; the analysis of a TD bot is a side note, and Moves stays the default there.

### Q007-NEWEST-IN-VIEW
**Decision:** the panel sets its own scroll offset to the end when lines arrive, only while the guest
is at the end (it never pulls a guest back who scrolled up to read), never calls `focus()` or
`scrollIntoView`, and moves instantly, with no animation at all. **Rationale:** "without stealing
focus" and reduced motion; a smooth scroll fires scroll events on the way, which would make the panel
think the guest had left the end; the move list in the replay does the same (instantly).

### Q008-ANNOUNCEMENTS
**Decision:** a polite, atomic, visually hidden live region that is always mounted; a line is
announced as `<name>, <kind>: <text>`; at most one announcement every 4 s; lines that wait are
summed up (`N new lines. Latest, <name>, <kind>: <text>`); lines present when the page opens are not
announced; the preference `announceCommentary` (default on) lives in the settings (a checkbox of
`FeelControls`, so also on the settings page) and, off, empties the region. **Rationale:** a fast bot
(arena at pace 0) can say a line a second; the sum keeps the latest and the count.

### Q009-ON-ARRIVAL
**Decision:** a line shows when the session applies its event, not when the board has finished
animating it. **Rationale:** the lines name no square; the board catches up within a second, and
holding lines back would need the queue to publish its `seq`. Cheap to change.

### Q010-NOTICE-TEXT
**Decision:** the connection area says the latest notice of each seat in the server's own words
(they name the bot and who plays now), prefixed by the seat's colour, as a plain paragraph (the panel's
live region announces it once). **Rationale:** the sentence is the server's; the client adds only where
it applies.

### Q011-REPLAY
**Decision:** the replay shows the lines of the frame shown in a section of the viewer (not tabs: it
has one list and the chart), under the board, with its note for silent bots; the lines are in a polite
live region and the sentence about silence is outside it; the move list marks a frame with commentary
with a speech-bubble glyph and the words ", with commentary" for a screen reader. **Rationale:**
scrubbing is the guest's own act, like the event's own announcement; a live region over the lines
tells a screen reader the new frame's lines without a second copy of the text, and stepping over
plain events says nothing.

### Q012-NO-BASELINES
**Question:** The ticket asks for a committed visual baseline of the tab.
**Decision:** none is made: Docker is off at the owner's request, so `make e2e-update` and
`make e2e-docker` were not run, and a baseline made on another machine is never committed. Made up with
component tests, axe in jsdom and in the stack run, and screenshots. To do when Docker is back: a
fixture of the room with commentary in the playground suite.

### Q013-PHONE
**Decision:** the panel's lines wrap with `overflow-wrap: anywhere` and the panel never sets a width,
so 390 px holds; a Chromium check at 390 px in the stack spec asserts the page does not scroll
sideways.

### Q014-NO-BACKFILL
**Decision:** a room or a watch view that opens mid-match lists only the lines it receives: the REST
snapshot that opens it carries no commentary, and its first `hello` names the snapshot's `seq`, so no
older line comes. What was said before is in the replay (all of it), and a snapshot catch-up (the last
20 lines) is listed. **Rationale:** a backfill needs the server to send recent commentary on every
connect or a second REST read; BG-66 chose neither, and a reload of a game against Claude is rare next
to reading it live. **Impact:** a reload empties the panel until the next play; an owner who wants the
history opens the replay. A later ticket may make `hello` ask for it.

### Q015-ANALYSED-BECOMES-COMMENTARY
**Decision:** BG-66's `CatalogueEntry.analysed: bool` is replaced by `commentary`, rather than kept
beside it. **Rationale:** two fields would say one thing twice (`analysed` is `commentary ==
"analysis"`), and the composition root's `with_analysis` reads the same value the catalogue serves.
