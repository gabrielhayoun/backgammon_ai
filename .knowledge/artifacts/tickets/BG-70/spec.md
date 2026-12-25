# Spec: Win-probability chart in the replay viewer

**File:** `.knowledge/artifacts/tickets/BG-70/spec.md`
**Task ID:** BG-70
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-70-win-probability-chart`, uncommitted; Q003,
Q006, Q007 and Q013 are worth the owner's confirmation)

---

## Overview

- **Summary.** Show how a match swung (FR-207, UF-10). BG-64 puts the TD network's cubeless
  chances on every replay frame; this ticket draws the viewer's side's chance of a win as a
  chart under the replay's controls, with the chance of a gammon or better as a lighter
  band, the games' boundaries, the doubles and a cursor that follows the scrubber.
- **Problem.** `ReplayFrame.analysis` reaches the client (BG-64) and the viewer ignores it.
  The chart must be a *view of the scrubber*, not a second control, and as accessible as the
  board; and it must not pretend the numbers are more than they are.
- **Goals.** Hand-drawn SVG from pure domain functions (series, reduction, scales, facts);
  a text alternative and a data table; theme tokens only; no new package; the viewer's
  keyboard controls unchanged.

## Success Criteria

- **S001-CHART**: a replay with analyses shows the chart: the viewer's win chance as a line,
  the gammon-or-better chance as a lighter band, the games' boundaries and the doubles, and a
  cursor on the frame shown (AC 1, 2).
- **S002-SEEK**: a click on the chart moves the viewer to that frame through the viewer's
  own `onFrameChange`, the one the scrubber uses (AC 2).
- **S003-TEXT**: a text alternative states the start, the biggest swing and the end; the
  chance at the frame shown is in the viewer's live region and in the chart's caption; a data
  table of the plotted points opens from a toggle (AC 3).
- **S004-HONEST**: the chart says the numbers are the network's cubeless estimate for a
  single game, not a solved position and not an equity with the cube (AC 5).
- **S005-NO-ANALYSIS**: a replay whose frames carry no analysis shows no chart, says why, and
  the viewer works as before (AC 6).
- **S006-QUALITY**: tokens only, readable in the six presets and a custom theme; nothing
  animates; axe reports no violations; coverage gates met; `make check`, `make docs` and
  `pre-commit` green (AC 4, 7).

## Requirements Analysis

**Functional Requirements**

- **F001-WIRE-TO-DOMAIN**: `ReplayFrame` gains `analysis: PositionAnalysis | null`
  (`white` and `black`, each `win`, `gammon`, `backgammon`, `equity`), mapped from the
  generated type; the generated Zod schema already reads it (TY405).
- **F002-SERIES**: `winSeries(frames)` (domain) turns one `ChartFrame` per event (its chances
  for the viewer's side, or none, and a marker) into the points of the chart: a point per
  frame that has chances, none for the others, grouped in runs of one game each; the indexes
  of the game starts and of the doubles.
- **F003-REDUCTION**: `reduceSeries(series, budget)` bounds the points drawn: a run over its
  share of the budget keeps, per bucket, its lowest and its highest win chance, and always its
  first and last point; the games' extremes are never lost (Q004).
- **F004-SCALES**: pure functions map an index to an x, a chance to a y, an x back to the
  nearest index, and a run to a line and to a band path, inside a plot rectangle (the way
  `BoardGeometry` does for the board, ADR-007).
- **F005-FACTS**: `chartFacts(series)` gives the first point, the last, the number of games
  and the biggest swing: the largest change of the win chance between two consecutive
  analysed frames of one game, not counting the step into a game's result (Q005).
- **F006-CHART**: `WinChart` (feature) takes the replay's frames, the viewer's side, the
  index shown and `onSeek`; it draws the SVG, the legend, the caption and the table toggle.
- **F007-CURSOR**: a vertical line at the index shown, with a dot on the win line when that
  frame has a point; it moves with the scrubber because both read the one `index`.
- **F008-MARKERS**: each game start is a dotted vertical line labelled `G1`, `G2`; each
  double is a diamond on the win line (Q005).
- **F009-SEEK**: a click or tap on the chart asks for the nearest frame; the chart takes no
  tab stop (Q006).
- **F010-TEXT-ALTERNATIVE**: the SVG is an image named by the visible summary (Q007): `Your
  chance to win starts at 50% (event 3), the biggest swing is from 62% to 31% (events 13 to
  14) and it ends at 100% (event 23).`
- **F011-NOW**: the chance at the frame shown, in words, in the chart's caption and appended
  to the viewer's live region (`Event 12 of 23: ... Your chance to win: 54%, gammon or
  better 18%.`); a frame without a point says so in the caption only.
- **F012-TABLE**: a "Show data table" toggle (`aria-expanded`) opens a table of the plotted
  points: event, game, chance to win, chance of a gammon or better, and a note (Double, Shown
  now).
- **F013-NOTE**: the caption says what the numbers are (S004).
- **F014-NO-CHART**: no frame with chances: the section says why instead of the chart.
- **F015-DOCS**: `frontend/README.md` (the replay section), the BG-64 docs where they point
  to this chart.

**Non-Functional Requirements**

- **N001-NO-RULES**: the chart plots what the server sent; it computes no probability and no
  position (ADR-003). The only arithmetic is the scale, the reduction and a difference.
- **N002-LAYERS**: `domain` holds the pure series and scales and knows no wire type;
  `features/replay` maps frames to chart frames and draws; the imports flow
  `app` → `features` → `shared` → `domain`.
- **N003-TOKENS**: colours come from the theme (ADR-008): `ui.accent`, `ui.text`,
  `ui.textMuted`, `ui.border`, `ui.surface`; no literal colour.
- **N004-NOT-BY-COLOUR**: the two series differ by line style (solid and dashed), by a band,
  and by a legend in words; boundaries and doubles by dotted lines, diamonds and labels.
- **N005-REDUCED-MOTION**: nothing animates (BG-45 Q005).
- **N006-NO-PACKAGE**: no dependency is added (Q001).

**Edge Cases**

- **E001-NO-ANALYSIS**: every frame `null`: no chart, a sentence (F014).
- **E002-FIRST-FRAMES**: `match_created`, `game_started` and a tied opening have no
  analysis (BG-64 E001): the line has no point there, and a game's line starts at its
  opening roll; the cursor there is a line with no dot.
- **E003-GAME-BREAK**: the line is broken at each game's start: the end of a game (exact, 0
  or 100%) is never joined to the next game's opening.
- **E004-ONE-POINT**: a single analysed frame: a dot, no band, no swing in the summary.
- **E005-FLAT**: all points equal: no swing in the summary.
- **E006-LONG-REPLAY**: thousands of frames: reduced to a bounded number of points (F003);
  the summary and the chance shown read the whole series, the table the plotted points.
- **E007-PARTIAL-ANALYSIS**: a replay of several pages in which one page has no analysis
  (BG-64 Q008): the chart has a gap there; the line is broken, and nothing is invented.
- **E008-IN-PROGRESS**: a match in progress charts its events so far.
- **E009-HOT-SEAT**: the viewer's side is White (BG-45 Q013); the wording says `White's`,
  not `Your`.

**Out of Scope**

- A chart library; dragging to scrub; hover read-outs; the commentary (BG-69); a chart in
  the game room; the equity or the cube-aware chances; new visual baselines (Q013).

## Technical Approach

- **Domain** (`src/domain/replay/win-chart.ts`, exported from the module's `index.ts`): types,
  `winSeries`, `reduceSeries`, `chartFacts`, `pointAt`, scales and paths.
- **Shared** (`src/shared/match`): `PositionAnalysis` and `SideChances` types, mapped in
  `toReplayFrame`.
- **Feature** (`src/features/replay`): `chart-view.ts` (frames to chart frames, the words),
  `WinChart.tsx`, `WinChartPlot.tsx`, `WinChartTable.tsx`, `use-chart-seek.ts`; the viewer
  gains the section, the live-region sentence and a second `useReplayKeys`.
- **Test data**: `withAnalysis(replay)` in `src/test/replay-fixtures.ts` gives Alice's recorded
  match illustrative chances on the frames that show a position (the golden fixture's frames
  carry `null`; BG-64's `match-replay-analysed` covers five frames).

### Related ADRs

ADR-003 (the client draws the server's numbers), ADR-007 (SVG for looks, HTML for names and
input), ADR-008 (tokens), ADR-002 (layers), ADR-006 (the generated client is not edited).

### Code Quality Considerations (Coding Standards IDs)

- **TY302**, **TY303**: pure functions in `domain`, derived values computed in render, not
  stored (**TY713**, **TY703**).
- **TY720**, **TY722**, **TY725**: a real button with `aria-expanded`, a real table, a text
  alternative for the image.
- **TZ103**, **Y414**: no unbounded drawing; named constants for budget and sizes.
- **TZ422** avoided: the SVG is decorative to assistive technology's input (a pointer
  shortcut that has keyboard equivalents in the scrubber, the buttons and the keys).

## Detailed Component Design

- **C001-SERIES** (`win-chart.ts`): `ChartMarker = "game-start" | "double"`;
  `ChartChances { win, gammon }`; `ChartFrame { chances | null, marker | null }`;
  `ChartPoint { index, win, gammon, game }`; `WinSeries { count, runs, starts, doubles }`.
  - **L001-RUNS**: a point's `game` is the number of game starts at or before its index (at
    least 1); a run is the points of one game.
  - **L002-REDUCE**: the budget is shared among runs in proportion to their length (at least
    4 each); a run reduced to `buckets = floor((limit - 2) / 2)` buckets keeps each bucket's
    first lowest and first highest win, and the run's first and last point; at most `limit`.
- **C002-SCALES**: `ChartPlot { left, top, width, height }`; `xOfIndex(index, count, plot)`
  (a single frame sits in the middle), `yOfChance(chance, plot)` (0 at the bottom, 1 at the
  top, clamped), `indexOfX(x, count, plot)` (nearest, clamped), `linePath`, `bandPath`
  (rounded to a tenth).
- **C003-FACTS**: `chartFacts(series)` and `pointAt(series, index)`.
- **C004-VIEW** (`chart-view.ts`): `chartFramesOf(frames, side)`, `markerOf(event)`,
  `chartSummary(facts, owner)`, `chanceNow(point, index, owner)`, `chartOwner(seats, side)`,
  `NO_CHART_TEXT`, `CHART_NOTE`.
- **C005-CHART** (`WinChart.tsx`): the section "Win probability": heading, caption (note and
  the chance now), the plot, the legend, the toggle and the table; or the no-analysis text.
- **C006-PLOT** (`WinChartPlot.tsx`): `viewBox="0 0 400 180"`; the grid (0, 50, 100%), the
  bands and lines per run, the boundaries, the doubles, the cursor.
- **C007-SEEK** (`use-chart-seek.ts`): a click listener on the SVG (TY714) that turns the
  pointer's x into an index.

## Data Model

- **M001-CHART-FRAME**, **M002-POINT**, **M003-SERIES**: as C001; all read-only (TY300).
- **M004-CONSTANTS**: `MAX_CHART_POINTS = 400`; the plot of 400 by 180 view units with
  margins left 40, right 8, top 14, bottom 24.

## Testing Strategy

**Unit Test Scenarios**

- **U001-SERIES**: frames to points (nulls skipped), runs split at game starts, the
  indexes of starts and doubles, an empty series.
- **U002-REDUCTION**: under budget unchanged; over budget bounded; first, last and extremes
  kept; the budget shared between runs; fast-check: subsequence in order, extremes kept,
  bounded.
- **U003-SCALES**: x, y and the inverse, a single frame, clamping, the paths.
- **U004-FACTS**: first, last, the swing within a game and never across games, flat, a single
  point, `pointAt`.
- **U005-WORDS**: the summary and the sentence of the chance now, for a guest and in
  hot-seat; `chartFramesOf` picks the viewer's side and the markers.
- **U006-MAPPING**: `toReplayFrame` maps `analysis` (both sides) and `null`.

**Integration Test Scenarios** (Testing Library by role and name, MSW)

- **I001-CHART**: the chart renders with its summary, legend and note; the cursor follows
  the scrubber; the live region says the chance; a click on the chart moves the frame (and
  the URL's callback); the table opens and marks the frame shown; no analysis: no chart and
  the reason; the chart takes no tab stop (only the toggle); keys on the toggle step the
  replay.
- **I002-ACCESSIBILITY**: axe on the viewer with the chart, the table open, and without
  analysis.
- **I003-REGRESSION**: BG-45's page tests unchanged.

**Test Data**

- **T001-ANALYSED-MATCH**: Alice's match with illustrative chances (`withAnalysis`).

## Risk Assessment

- **R001-MISLEADING-NUMBERS**: a cubeless single-game estimate read as the match's odds.
  Mitigation: the caption (Q008) and the legend; the data table repeats it.
- **R002-CONTRAST**: the series on six presets and a custom theme. Mitigation: only tokens
  whose contrast the themes already guarantee (Q010); verified in Chromium with axe,
  contrast included.
- **R003-LONG-REPLAY**: thousands of frames. Mitigation: the reduction (F003), a bounded
  table; loading is unchanged (Q012).
- **R004-SMALL-SCREEN**: text in an SVG that scales down. Mitigation: a 400-unit view box,
  few labels; the facts are in HTML text as well.

## Open Questions

### Q001-NO-CHART-LIBRARY
**Question:** Draw by hand or add a chart library?
**Decision:** by hand, in SVG. **Rationale:** one line, one band, a few marks; the ticket
asks for domain functions in the manner of `BoardGeometry`; a library adds a dependency to
keep current, its own markup that would have to be made accessible, and a bundle chunk, for
one chart of a few hundred points. **Impact:** about 250 lines of pure functions and 200 of
components, all tested.

### Q002-DOMAIN-KNOWS-NO-WIRE
**Question:** Does the domain read `ReplayFrame`?
**Decision:** no: it takes `ChartFrame`s, which the feature builds from the frames for one
side. **Rationale:** `domain` sits below `shared` (TY204); the viewer's side is picked
once, where the frames are known. **Impact:** `chartFramesOf` in the feature.

### Q003-WHAT-IS-PLOTTED
**Question:** What is on the chart, and how are games joined?
**Decision:** the viewer's `win` as a solid line and its `gammon` (the chance of a gammon
or better) as a dashed line over a lighter band under it, on a 0 to 100% scale; one run per
game, the line broken between games; no point for a frame without analysis. **Rationale:**
BG-64 says to plot `white.win` or `black.win` directly; a game's last frame is exact (0 or
100%) and the next game starts at about 50%, so joining them would draw a swing that never
happened. **Impact:** `WinSeries.runs`; the win line is the one that carries the story, the
band the "how much".

### Q004-REDUCTION
**Question:** How is a long replay reduced?
**Decision:** a budget of `MAX_CHART_POINTS` (400) points, shared among the games in
proportion to their length; per bucket the lowest and highest win chance and the game's first
and last point are kept. The summary and the chance shown read the unreduced series; the
table lists the plotted points and says how many events they stand for. **Rationale:** a
min-max reduction keeps the shape and every peak and trough; a 5-point match has about 200
frames and is not reduced at all. **Alternatives:** a moving average (loses the extremes the
ticket says to keep); the largest-triangle method (more code, the same picture at this size).
**Impact:** the gammon line's own peaks may be smoothed in a very long game.

### Q005-MARKERS-AND-SWING
**Question:** What is marked, and what is the "biggest swing"?
**Decision:** a game start is a dotted line labelled `G<n>` at its `game_started` frame; a
double is a diamond at its `cube_offered` frame (the take or drop that follows is in the
table's events and the move list, and would stack a second mark on the first); the swing is
the largest change of the win chance between two consecutive analysed frames of the same
game, leaving out the step into a game's ending (a chance of exactly 0 or 1 is its result,
BG-64 E-endings, not an estimate: otherwise the "biggest swing" is always the last move).
**Rationale:** between games the chance resets, which is no swing; a roll repeats
the position it follows (BG-64 E004), so the largest change is always a play or a cube
answer. **Impact:** `chartFacts`.

### Q006-INTERACTION
**Question:** How does the chart move the viewer, and what is its keyboard story?
**Decision:** a click listener on the SVG calls `onSeek(frame)`, the prop the viewer passes
to its scrubber (`onFrameChange`), so the URL, the board and the list move together; the
SVG has no role of a control and no tab stop. Keyboard users have the scrubber, the buttons,
the list and the keys, and the chart's section listens for the same keys (`useReplayKeys`) so
they work while focus is on its toggle or in its table. The only tab stop the chart adds is
its table toggle. **Rationale:** an SVG shape as a button is TZ422; a pointer shortcut that
duplicates controls that already exist is what a chart is for. The listener is attached in
an effect (TY714), as the keys' is. **Impact:** `use-chart-seek.ts`.

### Q007-TEXT-ALTERNATIVE
**Question:** Where is the figure at the frame shown, for a screen reader?
**Decision:** the SVG is `role="img"` named by the visible summary; the chance at the frame
shown is a sentence in the caption and is appended to the viewer's one live region (`Event
12 of 23: White played 13/7 8/7. Your chance to win: 54%, gammon or better 18%.`); a frame
without a point (the first events of a game) adds nothing to the live region and says so in
the caption. **Rationale:** BG-45 F013 keeps a single live region; stepping then announces the
swing a guest came to see, with no second region to talk over it. **Impact:** `ReplayViewer`
passes the sentence to the status line; `announcement` is unchanged, and so is the slider's
value text.

### Q008-HONESTY
**Question:** How is "an estimate" said?
**Decision:** a caption under the heading: "The TD network's estimate for a single game,
without the cube: not a solved position, and not the match equity." **Rationale:** BG-64 Q001
and the ticket. **Impact:** `CHART_NOTE`.

### Q009-NO-ANALYSIS
**Question:** What is shown without analysis?
**Decision:** the section stays, with its heading and one sentence: the server has no
analysis of this replay's positions (no network, or no game has been played yet), so there is
no chart. **Rationale:** an absent section would leave a guest wondering where the feature
went; the viewer works as before. **Impact:** `NO_CHART_TEXT`.

### Q010-COLOURS
**Question:** Which tokens, and why do they pass?
**Decision:** the win line `ui.accent`; the gammon line, the labels and the boundaries
`ui.textMuted`; the cursor, the dot and the diamonds `ui.text`; the grid `ui.border` (it is
decoration: the labels say what it marks); the band `ui.accent` at a low fill opacity
(decoration: the dashed line on its edge carries it). **Rationale:** the themes already
guarantee `ui.accent` and `ui.textMuted` against `ui.surface` (graphics 3:1, text 4.5:1; 7:1
in the high-contrast preset), and the panel is `ui.surface`. **Impact:** no new token.

### Q011-REDUCED-MOTION
**Decision:** nothing animates: the cursor jumps with the scrubber, with no transition.
**Rationale:** BG-45 Q005; no `prefers-reduced-motion` branch is needed.

### Q012-LOADING
**Question:** BG-45 R003 allowed progressive loading when the chart came; is it needed?
**Decision:** no. A page of 500 frames is analysed in about a millisecond (BG-64 Q005) and a
5-point match is one or two pages; the viewer still reads every page before it shows.
**Impact:** none; the bound stays `MAX_REPLAY_PAGES`.

### Q013-NO-NEW-BASELINES
**Question:** The ticket asks for committed baselines of the chart (a finished match, a long
match, no analysis). Done?
**Decision:** no. The replay viewer needs a session and a server, and is outside the
playground (`dev/`), so a baseline would need a new dev page, its entry in the build guard and
the Docker image's run; BG-72 owns the end-to-end specs for the chart. No existing baseline
changed (the playground does not use the chart). In their place: component tests, axe in
jsdom, a stack-suite check that a finished match's replay shows the chart (when the server
has the champion), and a Chromium run with axe, contrast included, on the six presets.
**Impact:** a deviation from the acceptance text, flagged for the owner.

### Q014-VIEWER-WORDS
**Question:** `Your` or `White's`?
**Decision:** `Your` when the guest holds one seat; `White's` in hot-seat, where the viewer's
side is White (BG-45 Q013). **Impact:** `chartOwner`.
