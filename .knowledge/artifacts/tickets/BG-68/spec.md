# Spec: Bot picker and new-match setup

**File:** `.knowledge/artifacts/tickets/BG-68/spec.md`
**Task ID:** BG-68
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-68-bot-picker`, uncommitted; Q001, Q007, Q009 and
Q011 are worth the owner's confirmation; Q011 is a deviation)

---

## Overview

- **Summary.** Let a guest choose who to play (FR-314, US-17). The new-game page lists the
  ladder from `GET /api/v1/bots`, in the server's order, each bot with its name, a line
  about how it plays and its rating when there is one; Claude's models are listed only when
  the catalogue includes them, each with a choice of difficulty; hot-seat is one more entry,
  apart from the ladder. The last opponent, format and difficulty are remembered.
- **Problem.** BG-63 and BG-65 made every rung and every Claude model playable through the
  API, but the page still offers "the Random bot" and hot-seat, and sends `difficulty:
  null`. The owner wants to pick Claude, and soon the GPT models, from the browser, without
  the page knowing any model by name.
- **Goals.** The list is built from data only; refusals are said in words and announced;
  the page works with the keyboard alone, while loading, when the catalogue fails, and with
  no network edge but MSW in tests; no package is added; the structure of the picker can be
  reused by the arena pages (BG-67, BG-71) without change.

## Success Criteria

- **S001-LIST**: the new-game page reads the catalogue through the generated client and
  TanStack Query and shows the bots as a labelled radio group (native radios, Q001, Q013), in the server's order, each
  with its name, summary and (when present) rating as text; hot-seat is one more entry in
  the same group, after a separator (AC 1).
- **S002-CLAUDE**: an entry that offers difficulties (Claude's three models today) reveals
  a difficulty choice when selected, preselected to the bot's default; the choice is sent as
  `difficulty`. Nothing on the page names Claude otherwise, and no model name is in the
  frontend's sources outside tests (AC 2).
- **S003-START**: starting sends the bot's id, the format and the difficulty (`null` for a
  bot without levels and for hot-seat). `BOT_UNAVAILABLE` and `LIMIT_REACHED` are said in
  words in an alert, and the list is fetched again on `BOT_UNAVAILABLE` (AC 3).
- **S004-MEMORY**: the last opponent, format and difficulty are kept in the preferences
  service and restored; a stored bot that the catalogue no longer lists, or lists as
  unavailable, falls back to the first available rung (AC 4).
- **S005-STATES**: a skeleton while the catalogue loads, an error with "Try again" when it
  fails, and hot-seat usable in both (AC 6).
- **S006-RATINGS**: ratings are shown as ratings, with their meaning in the page's text:
  bots only, relative, from 5-point matches with the cube, from a 1500 start, with the run's
  size (AC 1, implementation notes).
- **S007-QUALITY**: keyboard alone, every control named, refusals announced, axe clean in
  jsdom and in Chromium; coverage gates met; `make check`, `make docs` and `pre-commit`
  green (AC 5, 7).

## Requirements Analysis

**Functional Requirements**

- **F001-WIRE-TO-DOMAIN**: `shared/match` gains `BotCatalogue`, `BotEntry`, `BotRating`,
  `PubEvalRecord`, `RatingsRun` and `Difficulty`, mapped from the generated types by
  `toBotCatalogue`, which checks what the schema cannot (E007). `shared/api` gains
  `botCatalogueOptions(api)` and `loadBotCatalogue`, every failure an `ApiError`.
- **F002-PREFERENCES**: `PreferencesState.newGame` holds `{ opponent, difficulty, format,
  length, jacoby }`, parsed part by part from `localStorage` (TY405); `setNewGame` saves it.
- **F003-CHOICE**: `new-game.ts` holds the form's state and its reducer (TY715):
  `NewGameChoice`, `newGameReducer`, `choiceFromPreferences`, `chosenOpponent` (the choice
  resolved against the catalogue), `toCreateMatchRequest` and `toPreferences`.
- **F004-PICKER**: `BotPicker` renders the group (legend, entries or the loading and error
  states, an `extra` slot for hot-seat); `BotOption` one bot (over `ChoiceRow`, the radio
  row that hot-seat uses too); `DifficultyChoice` the levels.
- **F005-FORM**: `NewGameForm` owns the reducer, reads the catalogue (`useBotCatalogue`),
  starts the match (`useStartMatch`), remembers the choice on success, refetches the list on
  `BOT_UNAVAILABLE`, and shows refusals in an alert.
- **F006-WORDS**: `bot-text.ts` writes a rating, the ratings' caption and the names of the
  difficulties.
- **F007-MESSAGES**: `describeErrorCode` says `LIMIT_REACHED` and `BOT_UNAVAILABLE` for this
  form (Q008).
- **F008-DOCS**: `frontend/README.md` (the play section), `.knowledge/00-getting-started`
  (how to play), the BG-65 and BG-63 mentions that said "BG-68 will".

**Non-Functional Requirements**

- **N001-SERVER-DECIDES**: the page lists what it is told and never decides whether Claude
  is available (ADR-003's spirit): the entries, their order, their difficulties and their
  availability are the catalogue's.
- **N002-LAYERS**: imports flow `app` → `features` → `shared` → `domain`; the wire types
  stay in `shared`; the feature exposes only `index.ts`.
- **N003-TOKENS**: colours from the theme (ADR-008); nothing animates under reduced motion.
- **N004-ACCESSIBLE**: native radios (TY720), one radio group, every control named, the
  summary and rating as the radio's description, the refusal in `role="alert"`, a loading
  status, and a focus ring from the theme.
- **N005-NO-PACKAGE**: no dependency is added (Q001).
- **N006-NO-MODEL-NAMES**: no model or bot name is hard-coded outside tests and fixtures.

**Edge Cases**

- **E001-STALE-BOT**: the stored bot is not in the catalogue, or is not available: the
  first available bot is chosen; nothing is written until the guest starts.
- **E002-STALE-DIFFICULTY**: the stored difficulty is not offered by the chosen bot: its
  default is used.
- **E003-UNAVAILABLE**: a bot with `available: false` is listed, disabled, with "Not
  available right now" in its description (BG-63 Q006); it is never selected.
- **E004-NONE-AVAILABLE**: no bot is available (or the catalogue is empty): nothing is
  selected, "Start the game" is disabled, and hot-seat can still be chosen.
- **E005-CATALOGUE-FAILS**: the error state; hot-seat can be chosen and started. A failed
  refetch with a list already shown keeps the list.
- **E006-REFUSED-ON-START**: `BOT_UNAVAILABLE`: the sentence, the list refetched, the
  selection falls back if the bot is gone. `LIMIT_REACHED`: the sentence; nothing refetched.
- **E007-BAD-CATALOGUE**: duplicate ids, a default difficulty that is not offered, a default
  without levels or levels without a default, rungs out of order: a `WireMappingError`, so
  the page shows the error state instead of a wrong list.
- **E008-NO-RATING**: a bot without a rating shows none; with no rated bot there is no
  caption.
- **E009-LONG-LIST**: more bots than rungs today (the GPT models later): one group, arrow
  keys between entries, one tab stop.

**Out of Scope**

- Watching bots play each other (BG-67, BG-71); sorting or filtering the list; a rating for
  Claude or the GPT models; visual baselines (Q011); the leaderboard (BG-71); commentary
  (BG-69).

## Technical Approach

- **`shared/match`**: `bot-types.ts` (types) and `bot-mapping.ts` (`toBotCatalogue`).
- **`shared/api`**: `bots.ts` (`BOT_CATALOGUE_KEY`, `loadBotCatalogue`,
  `botCatalogueOptions`); `error-messages.ts`; `Difficulty` re-exported.
- **`shared/preferences`**: `new-game.ts` (the stored shape and its parser) used by
  `preferences.ts`.
- **`features/play`**: `new-game.ts`, `bot-text.ts`, `use-bot-catalogue.ts`, `BotPicker.tsx`,
  `BotOption.tsx`, `ChoiceRow.tsx`, `DifficultyChoice.tsx`, `ScoringFields.tsx`,
  `NewGameForm.tsx`, `PlayPage.tsx` (takes `preferences`; its form column is a little
  wider, 28 rem, for the longer entries), `styles.ts`; `app/PlayRoute.tsx` passes the
  preferences from the router's context.
- **Test data**: `src/test/bot-catalogue.ts` builds catalogues (the ladder, with and without
  the Claude entries, with ratings); `catalogueHandler` in `src/test/mock-api.ts`.
- **Browser**: `e2e/stack/bot-picker.spec.ts`; the other stack specs keep working because
  the first available rung is the default.

### Related ADRs

ADR-003 (the server decides), ADR-006 (the generated client is not edited), ADR-008 (tokens),
ADR-010 (guests, preferences in the browser), ADR-002 (layers).

### Code Quality Considerations (Coding Standards IDs)

- **TY107**: bot ids are `UserId`s. **TY405**: the catalogue and the stored choice are parsed.
- **TY711**: the catalogue through TanStack Query. **TY715**: the form through a reducer.
- **TY713**, **TY703**: the chosen opponent is derived at render, never stored twice.
- **TY720** to **TY724**: native radios, names and descriptions, an alert, keyboard use.

## Detailed Component Design

- **C001-TYPES** (`bot-types.ts`): `Difficulty = "easy" | "medium" | "hard"`;
  `BotEntry { id: UserId, name, summary, rung, available, difficulties, defaultDifficulty,
  rating: BotRating | null }`; `BotRating { fibs, played, won, vsPubEval: PubEvalRecord |
  null }`; `RatingsRun { asOf, matchLength, matches, matchesPerPair, cube }`;
  `BotCatalogue { bots, run }`. All read-only (TY300).
- **C002-NEW-GAME** (`new-game.ts`): `OpponentPreference = { kind: "hot_seat" } | { kind:
  "bot", id }`; `NewGameChoice { opponent: OpponentPreference | null, difficulty, format,
  length (text), jacoby }`; `NewGameAction` (`choose-bot`, `choose-hot-seat`,
  `choose-difficulty`, `choose-format`, `set-length`, `set-jacoby`);
  `ChosenOpponent = { kind: "hot_seat" } | { kind: "bot", bot, difficulty }`.
  - **L001-CHOSEN**: `chosenOpponent(choice, catalogue)`: hot-seat stays; otherwise the
    stored bot if the catalogue lists it as available, else the first available bot, else
    `null`; its difficulty is the choice's if the bot offers it, else the bot's default
    (`null` for a bot without levels).
  - **L002-REQUEST**: `toCreateMatchRequest(choice, chosen)`: `opponent` is the bot's id or
    `hot_seat`; `difficulty` the chosen one or `null`; the format as before.
  - **L003-REMEMBER**: `toPreferences(choice, chosen)`: the chosen opponent, the
    difficulty (kept as it was for a bot without levels), the format, the length when valid
    and the Jacoby choice.
- **C003-PICKER** (`BotPicker.tsx`): a `<fieldset>` with a legend, the native labelled group
  of radios (Q013); the state is `loading` (a skeleton in a status), `error` (an alert, "Try again") or `ready` (the
  entries, the ratings' caption); `extra` renders after a separator in the same group.
- **C004-ENTRY** (`BotOption.tsx`, over `ChoiceRow.tsx`): a label around a radio named by the
  bot's name
  (`aria-labelledby`) and described by its summary and rating (`aria-describedby`); when
  selected and it offers levels, `DifficultyChoice` follows the label.
- **C005-DIFFICULTY** (`DifficultyChoice.tsx`): a fieldset "Difficulty" with a radio per
  level, in the entry's order, and one sentence saying what a level means.
- **C006-FORM** (`NewGameForm.tsx`): the picker with the hot-seat entry as `extra`,
  `ScoringFields`, the alert, the button.

## Data Model

- **M001-STORED-CHOICE** (`localStorage`, key `bg.preferences.v1`, field `newGame`):
  `{ opponent: { kind: "hot_seat" } | { kind: "bot", id } | null, difficulty: "easy" |
  "medium" | "hard" | null, format: "match" | "money", length: 1..64, jacoby: boolean }`.
  The version of the envelope stays 1: a missing or bad part falls back alone.
- **M002-QUERY**: key `["bot-catalogue"]`; no retry, no refetch on focus; stale at once, so
  that each visit asks again.

## Testing Strategy

**Unit Test Scenarios**

- **U001-MAPPING**: a catalogue maps (Claude's levels, ratings, the run, no run); each
  malformed catalogue of E007 is refused.
- **U002-REDUCER**: every action; `chosenOpponent` for hot-seat, a listed bot, a stale bot,
  an unavailable bot, no bot; the difficulty's fallbacks; the request for each case;
  `toPreferences`.
- **U003-WORDS**: a rating with and without PubEval figures, negative figures, the caption
  with and without the cube, the names of the difficulties.
- **U004-PREFERENCES**: `newGame` defaults, saved and restored, each bad part falling back
  alone, a bad whole, storage that throws.
- **U005-MESSAGES**: the two sentences.

**Integration Test Scenarios** (Testing Library by role and name, MSW)

- **I001-LIST**: the ladder in the server's order with summaries and ratings; the caption;
  hot-seat after the ladder; the first available bot selected by default.
- **I002-CLAUDE**: a catalogue with the Claude entries shows them; selecting one reveals the
  difficulty, preselected to the default; the request carries it; a catalogue without Claude
  shows no difficulty and nothing about it; the ladder's request has `difficulty: null`.
- **I003-START**: the id and format sent; hot-seat; refusals (`BOT_UNAVAILABLE` refetches
  and says so, `LIMIT_REACHED`); the page works with the keyboard (arrow keys move the
  selection).
- **I004-MEMORY**: a started choice is restored on the next visit; a stored bot that is gone
  falls back; a stored difficulty that is not offered falls back.
- **I005-STATES**: the skeleton; the failure and its retry; hot-seat started from the
  failure; a disabled entry.
- **I006-ACCESSIBILITY**: axe on the page in each of the states.
- **I007-APP**: App-level: the preferences reach the route, a restored choice survives a
  reload of the app (`App.test.tsx`).
- **I008-BROWSER**: the stack spec: the bot list in the order the server gives, choose TD
  0-ply by name, start a 1-point match, the room names the bot, the choice is restored, axe.

**Test Data**

- **T001-CATALOGUES**: `src/test/bot-catalogue.ts`: the wire form of a ladder and of the
  ladder plus three Claude entries, built by functions so a test changes one field.

## Risk Assessment

- **R001-STALE-LIST**: a bot disappears between the list and the start. Mitigation: the
  server refuses with `BOT_UNAVAILABLE`; the page says so and refetches (S003).
- **R002-LONG-LABELS**: names and summaries wrap on a phone. Mitigation: the entry is a
  block of text; the group scrolls with the page; checked at 375 px in Chromium.
- **R003-SILENT-FALLBACK**: a refetch changes the selection without the guest acting.
  Mitigation: no refetch on window focus (M002); the only refetches are a visit, "Try
  again" and a refusal, which says to choose another.

## Open Questions

### Q001-NATIVE-RADIOS
**Question:** The ticket names React Aria Components. Use it?
**Decision:** no: native radio inputs, styled as BG-42's picker is. **Rationale:** BG-27 Q001
and BG-42 Q001 chose native elements per TY720, and no React Aria package is in the project;
the group needs nothing a native radio group lacks (one tab stop, arrows, names, a native
disabled state), and a package would add a second way to build a widget and a bundle chunk.
**Impact:** none on behaviour; recorded as a deviation from the ticket's text.

### Q002-ONE-GROUP
**Decision:** the ladder and hot-seat are one radio group (`name` shared), with hot-seat
after a separator and its own heading-less block. **Rationale:** the guest chooses exactly
one opponent: one tab stop, arrows across every entry, one selected value; two groups would
allow two selections. **Impact:** `BotPicker`'s `extra` slot.

### Q003-DERIVED-SELECTION
**Decision:** the form stores what the guest chose (`opponent`, possibly `null`), and the
opponent in force is derived at render by `chosenOpponent`. **Rationale:** TY713; the list
arrives after the first render and can change after a refusal, and a stored copy of the
fallback would have to be kept in step. **Impact:** a stale bot never reaches the request.

### Q004-WHAT-IS-AVAILABLE
**Decision:** an entry with `available: false` is shown, disabled, with a sentence; the
fallback is the first available entry, which is the first rung while it is available (the
ticket's "first rung"). **Rationale:** BG-63 Q006 lists the ladder always, so that a picker
can show it disabled; the server's order is the ladder's and the page adds no rule.

### Q005-DIFFICULTY
**Decision:** the choice appears for any entry whose `difficulties` is not empty, is
preselected to the remembered level if the entry offers it and to `default_difficulty`
otherwise, and its value is always sent (`null` for an entry without levels, and for
hot-seat). The sentence says what a level means: "A higher level thinks longer before each
play: it plays better, and takes longer." **Rationale:** BG-65 Q-wire (`difficulty` is sent
always); the effort of Claude's calls is what the level sets, and the page does not say what
costs money, since the daily budget is the operator's.

### Q006-WHEN-IT-IS-REMEMBERED
**Decision:** on a successful start, not on every change. **Rationale:** "the last opponent"
is the one the guest last played; a refused start (an unavailable bot) must not be
remembered, and a form left unstarted changes nothing. A bot without levels keeps the
remembered difficulty, so that Opus's "hard" survives a game against Random. **Impact:**
`Preferences.setNewGame` once per match.

### Q007-START-DISABLED
**Decision:** "Start the game" is disabled while no opponent is in force (loading, an error
with no hot-seat chosen, no bot available) and while a start is pending. **Rationale:** the
page says why next to the group (the status, the alert); a click that can only fail is worse,
and the stack specs click the button as soon as the page opens, which Playwright waits for.
**Impact:** the length's validation stays on submit, as before.

### Q008-REFUSALS
**Decision:** `BOT_UNAVAILABLE` becomes "That opponent is not available any more: the list
has been updated, choose another one." and `LIMIT_REACHED` "Too many requests, or too many
matches in progress: finish or resign one of your matches, or wait a moment, then try
again." **Rationale:** the code covers a 429 (a rate) and a 409 (too many matches, or a
Claude match already in progress); the client cannot tell them apart, so the sentence offers
both remedies, and does not name Claude. The alert keeps `role="alert"` (an assertive live
region, as BG-26's). **Impact:** `error-messages.ts` and its test.

### Q009-RATINGS-TEXT
**Decision:** an entry's rating reads "Rating 1563 (won 62 of 100 rated matches). Against
PubEval: +0.19 points a game (95% range +0.12 to +0.26)."; one caption under the ladder says
"Ratings compare these bots with each other only, not with people: each came from N-point
matches with the doubling cube, every bot starting at 1500; the run of DATE rated M matches,
K per pair." The order is never changed by a rating (BG-63 Q002); a bot without a rating
shows none. **Rationale:** the ticket's implementation notes. **Impact:** `bot-text.ts`.

### Q010-REUSE-BY-THE-ARENA
**Decision:** `BotPicker`, `BotEntry` and `DifficultyChoice` take data and callbacks and know
neither the mutation nor hot-seat; the form supplies both. **Rationale:** the arena's pages
(BG-67, BG-71) need to choose two bots; they can render two pickers with different names and
legends. **Impact:** none now; the props are the contract.

### Q011-NO-BASELINES
**Question:** The ticket asks for a visual baseline in the six presets. Done?
**Decision:** no. Docker is off at the owner's request (`make e2e-update` and `make
e2e-docker` run in the Linux image), and a baseline made on another machine must never be
committed (`.claude/rules/frontend.md`). In their place: component tests, axe in jsdom,
the stack spec `bot-picker.spec.ts` and the existing stack accessibility spec of the play
page (axe in Chromium, contrast included), run natively against the worktree's own servers,
and a screenshot of the page. **Impact:** a deviation from the acceptance text, to be made
up with `make e2e-update` when Docker is back; the page is outside the playground (it needs
a server), so a baseline would need a stack-suite screenshot, which BG-72 owns.

### Q013-NATIVE-GROUP
**Decision:** the group is a native `<fieldset>` with a `<legend>`, not a `role="radiogroup"`
element. **Rationale:** jsx-a11y's strict set refuses an interactive role on a fieldset; the
fieldset is what BG-26's form used and what the Scoring group and the difficulty still are, so
the three look and read alike (a group named "Opponent", with its radios); a screen reader
announces the position of each radio in its name group either way. **Impact:** tests and the
stack spec find it with `getByRole("group", { name: "Opponent" })`.

### Q012-NO-RETRY
**Decision:** the catalogue query does not retry and does not refetch on window focus; the
page offers "Try again". **Rationale:** as the history (BG-45): a refusal will not change by
itself, a retry delays the error by seconds, and a refetch on focus could change the
guest's selection unasked (R003).
