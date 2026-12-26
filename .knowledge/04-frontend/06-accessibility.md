# Accessibility

How the client is made usable with a keyboard, a screen reader, a phone, reduced motion and any vision. Accessibility is a requirement of the board's design (ADR-007) and of the theme system (ADR-008, in the Architecture chapter), checked by tests at three levels.

## The board

- **Native controls.** The drawing is hidden from assistive technology. Input, focus and names go through 27 real buttons over it (the 24 points, the bar and the trays), and the dice and the cube are named images. No input ever attaches to an SVG shape.
- **Names say the state.** `Point 13: 5 White checkers`, then `, can move`, `, selected` or `, highlighted` as the move input needs. A screen reader hears the same words that the browser tests query.
- **One tab stop.** Arrow keys move between targets as the board is laid out, Home and End go to the ends of a row, and the last focused button stays the tab stop.
- **A focus indicator that shows everywhere.** It is two-tone, the theme's `ui.focus` over `ui.surface`, so it is visible on the bar and the trays as well as on the bed.
- **Phone targets.** At 390 px wide a point is 24.07 px wide, above the minimum of 24 px (FR-401), and the board fills the screen's width. A drag uses Pointer Events, with `touch-action: none` on the movable points only.

## Keyboard play

A whole turn, from the play page to the bot's reply, can be played with the keyboard alone: pick up and put down with Enter or Space, **Type moves** for notation, and single-key shortcuts for roll, double, undo, confirm, resign and typed moves. The shortcuts work anywhere but in a text field and never with Control, Meta or Alt, each button names its key in `aria-keyshortcuts`, and the room lists them. Escape puts a checker back. The replay's keys (Home, End and the arrows) reach any event.

## What a screen reader hears

- **Live regions.** The room says what each move did in a polite region (**Last move**), the replay says `Event 12 of 23: White played 13/7 8/7.` when the guest steps, and the watch view says the same for a live match.
- **Commentary.** A polite, atomic region announces a new bot line as `Claude Opus 5.5, comment: Hitting loose.`, at most once every four seconds; lines that wait are summed up (`3 new lines. Latest, ...`), so a bot with no pace cannot flood a screen reader, and lines present when the page opened are never announced. A setting turns the announcements off.
- **The landing hero** takes no focus and announces nothing; it pauses from the keyboard.
- **Native widgets where possible.** Settings use radios in fieldsets; the tabs follow the WAI-ARIA tabs pattern by hand (one tab stop, arrows, Home and End); the leaderboard's sortable headers are buttons that say the sort.
- **Model output is text.** Commentary never becomes markup.

## Motion and sound

When the system asks for reduced motion, every update is instant whatever the speed, the landing hero waits as a still position until the guest presses play, and the keep-in-view scrolling of the commentary is an instant move. Sound is optional and never carries information alone: the **Last move** line and the **Moves** tab say what happened. Nothing moves on its own in the replay.

## Colour and vision

- **Contrast is a test, not a hope.** Every preset passes text at 4.5:1 and graphics at 3:1, and High Contrast passes 7:1 for everything.
- **Colour is never the only signal.** The two sides can carry different marker shapes (dot, ring, cross, diamond); the Colour-blind Safe preset uses an orange and blue pair with two markers.
- **The editor warns.** It lists each failing contrast check, and previews the board through protanopia, deuteranopia, tritanopia and greyscale.

## How it is tested

| Level | What runs |
|---|---|
| Component tests (jsdom) | axe-core on a rendered tree for the pages, in the six presets where the colours matter, with the rules jsdom can judge; roles and names are how tests find everything |
| The browser suite | Playwright and axe on the playground's presets and fixtures, the settings and theme editor, with `target-size` enabled, on Chromium, Firefox, WebKit and an iPhone profile |
| The stack suite | axe on the game room in six states, the play page, the settings, the theme editor, the history and the replay, a keyboard-only turn, and a page that fits 390 px, against the production image |

The Lighthouse accessibility and performance scores and the bundle's size are budgets that the frontend's README describes with their checks (`frontend/README.md`).
