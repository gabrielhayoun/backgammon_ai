# Spec: Animation queue and sound

**File:** `.knowledge/artifacts/tickets/BG-28/spec.md`
**Task ID:** BG-28
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-27-move-input-game-room` after BG-27, uncommitted;
Q001, Q003 and Q005 are worth the owner's confirmation)

---

## Overview

- **Summary.** Make the game feel alive. An `AnimationQueue` (in `src/shared/animation`)
  plays the session's events in `seq` order: the opponent's checkers hop one move at a
  time, hit checkers fly to the bar, dice tumble, and reduced motion makes every update
  instant. A `SoundBoard` (in `src/shared/audio`) synthesises the dice, checker and hit
  sounds with the Web Audio API. The speed and the sound are settings kept in
  `localStorage` until preferences sync in M3.
- **Problem.** BG-27's board jumps from one server state to the next: a bot's play
  lands in one frame, and nothing says a die was rolled.

## Success Criteria

- **S001-ORDER**: events play strictly in `seq` order; every frame is a state the server
  sent, or a step of one of its moves; once the queue is empty, the board equals the
  session's state.
- **S002-FEEL**: each hop takes 220 ms × the speed factor; hits fly to the bar; dice
  tumble; reduced motion gives instant updates.
- **S003-SOUND**: dice, checker and hit sounds through Web Audio, which can be turned off.
- **S004-GATES**: `src/shared` ≥ 90%, `src/features` ≥ 80%, `src/domain` ≥ 95%;
  `make check` green.

## Requirements Analysis

**Functional Requirements**
- **F001-QUEUE**: `AnimationQueue` subscribes to the session's store while it runs, and
  turns each applied event into steps: `dice_rolled` and `opening_rolled` → a dice
  step; an opponent's `play_made` → one hop per move, each showing the position after
  that move; every other event → the event's state at once. A step lasts its duration,
  then the next one starts (the injected `Scheduler`).
- **F002-OWN-PLAYS**: a play of a side this page plays (its moves are already on the
  board, BG-27) is applied at once: nothing moves twice.
- **F003-CATCH-UP**: a snapshot empties the queue and shows the snapshot; a backlog of
  more than three events is skipped to the latest state.
- **F004-BOARD-MOTION**: `Board` takes a `motion` (M002): after it draws the new state, it
  flies the moved checker from where it was (a hop, lifted on the way) and the hit
  checker to the bar, or tumbles the dice, with the Web Animations API; ids stay stable
  (ADR-007), so every other checker keeps its element.
- **F005-REDUCED-MOTION**: with `prefers-reduced-motion: reduce`, steps take no time:
  the queue applies each event at once, and the board gets no motion.
- **F006-SPEED**: Slow (× 1.5), Normal (× 1) and Fast (× 0.5); hop 220 ms, hit flight
  330 ms, dice 400 ms, each times the factor.
- **F007-SOUND**: `SoundBoard.play(cue)` for `dice`, `checker` and `hit`, synthesised
  (no audio files); the context is created on the first use and resumed on the room's
  first pointer or key press (autoplay rules); silent when sound is off or Web Audio is
  missing.
- **F008-WHEN-SOUNDS-PLAY**: the queue's steps (dice, each hop, each hit), and the
  player's own moves on the board (checker or hit).
- **F009-SETTINGS**: a "Settings" disclosure in the room: animation speed (radio group)
  and "Sound effects" (checkbox); kept in `localStorage` (`bg.feel.v1`), read with Zod,
  defaults Normal and on.
- **F010-BUSY-WHILE-MOVING**: while the queue plays, the action bar waits and the board
  takes no input; the room's score, cards and outcome follow the shown state.
- **F011-DOCS**: `frontend/README.md` (animation, sound, settings, accessibility).

**Non-Functional Requirements**
- **N001-NO-INVENTED-STATE**: intermediate positions only draw the server's moves
  (`positionAfter`, as the protocol describes); dice show their real faces while they
  tumble.
- **N002-NO-NEW-PACKAGES**: the Web Animations and Web Audio APIs directly (Q001).
- **N003-LAYERS**: audio and animation are `shared` services; features never touch Web
  Audio (the ticket's note); services are classes with injected platforms (TY502).
- **N004-ACCESSIBILITY**: reduced motion respected (TY725); sound never carries
  information alone; the settings are native radios and a checkbox.

**Dependencies**
- **D001-BG-27**: the room, the board, `positionAfter`, own plays already drawn.
- **D002-BG-26**: `GameSession`'s store (`lastEvent`, `match`), `Scheduler`.

**Edge Cases**
- **E001-SNAPSHOT-MID-ANIMATION**: the timer is cancelled; the snapshot shows at once.
- **E002-TIE-OPENING**: an opening tie has no game to show: no dice step.
- **E003-AUDIO-MISSING**: no `AudioContext` (or creation throws): silence.
- **E004-STORAGE-BLOCKED**: `localStorage` missing, throwing or holding junk: defaults.
- **E005-ROOM-LEFT**: aborting the run cancels the timer and unsubscribes.
- **E006-SPEED-CHANGE**: a new speed applies from the next step.

**Out of Scope**
- Server-side preferences (M3); music; animating the player's own moves (Q005); moving
  other checkers of a compressed stack (they snap).

## Technical Approach

- `src/shared/animation`: `AnimationQueue` (a class with a Zustand vanilla store, like
  `GameSession`), `useAnimationQueue` (runs it while mounted) and the step types.
- `src/domain/move/move-flights.ts`: `checkerFlights(geometry, before, side, move)`: the
  centres the moved and the hit checkers fly between, and their new ids.
- `src/shared/board`: the `motion` prop and `useBoardMotion` (a layout effect: the
  animation starts before the first paint of the new state).
- `src/shared/audio`: `SoundBoard` and its synthesis; `src/shared/preferences`:
  `FeelPreferences` (speed, sound) and `usePrefersReducedMotion`.
- `src/features/game`: `FeelSettings`; the room renders the queue's state.
- `src/app`: the platform gains `storage`, `prefersReducedMotion` and
  `createAudioContext`; the context builds the preferences and the sound board; the
  room's loader builds the queue.

### Related ADRs

- ADR-007 (stable checker ids for the animation queue), ADR-003 (moves drawn, never
  decided), ADR-008 (theme tokens), ADR-002 (layers).

### Code Quality Considerations (Coding Standards IDs)

- **Y221-OBSERVER-PATTERN**, **TY712**: the queue observes the session's store and
  exposes its own.
- **TY502**: `run(signal)`; **TY503**: typed cues; **TY725**: reduced motion.
- **TY714**: layout effect for the board's animations, effect for the audio unlock.
- **TY405**: preferences read from storage with Zod.
- **Avoids:** TZ303 (no shared mutable state), TZ412 (every effect cleans up).

## Detailed Component Design

- **C001-ANIMATION-QUEUE** (`animation-queue.ts`).
  - Constructor `new AnimationQueue(options: AnimationQueueOptions)` (M003).
  - **A001-RUN**: `run(signal: AbortSignal): void`: shows the session's state, then
    follows it until aborted.
  - `readonly store: ReadonlyStore<AnimationState>` (M001).
  - **L001-STEPS**: as F001; a step's duration is its base × the speed factor, 0 with
    reduced motion; a step of 0 ms applies at once and the next follows synchronously;
    the sound cue plays when a timed step starts.
  - **L002-IDLE**: an empty queue shows the session's current `match`, `step: null`.
- **C002-FLIGHTS** (`move-flights.ts`): **A002-FLIGHTS** `checkerFlights(geometry, before,
  side, move): readonly CheckerFlight[]` (M004).
- **C003-BOARD-MOTION** (`use-board-motion.ts`): **A003-MOTION** `BoardProps.motion?:
  BoardMotion`; for a move, each flight's element is animated from its old centre to
  its place (an arc lifted by 0.6 diameters at mid-flight for a hop); for dice, each die
  turns and grows into place. Runs once per motion `id`.
- **C004-SOUND-BOARD** (`sound-board.ts`): **A004-PLAY** `play(cue)`, **A005-UNLOCK**
  `unlock()`; options `{ createContext, enabled }`. Synthesis: `checker`, a short
  falling triangle tone; `hit`, a lower, longer one with a noise burst; `dice`, four
  short band-passed noise clicks.
- **C005-PREFERENCES** (`feel-preferences.ts`): **A006-PREFERENCES** `new
  FeelPreferences(storage)`; `store`, `setSpeed`, `setSound`; `speedFactor(speed)`.
  `usePrefersReducedMotion()` (`use-prefers-reduced-motion.ts`).
- **C006-ROOM** (`src/features/game`): `FeelSettings`; `GameRoom` takes `feel:
  GameFeel` (`animations`, `preferences`, `sounds`), renders the queue's `match` and
  `step`, unlocks audio on the first press.

## Data Model

- **M001-ANIMATION-STATE**: `{ match: MatchState | null; step: AnimationStep | null }`.
- **M002-STEP**: `{ id: number; kind: "move"; side: Side; move: GraphMove-like; before:
  BoardPosition; durationMs } | { id; kind: "dice"; durationMs }`; the board's
  `BoardMotion` is the same shape.
- **M003-OPTIONS**: `{ session: ReadonlyStore<GameSessionState>; scheduler: Scheduler;
  timing: () => { speed: AnimationSpeed; reducedMotion: boolean }; sounds?:
  SoundPlayer; isOwnSide: (side) => boolean }`.
- **M004-FLIGHT**: `{ id: CheckerId; from: Vec2; to: Vec2; kind: "hop" | "hit" }`.
- **M005-PREFERENCES**: `{ speed: "slow" | "normal" | "fast"; sound: boolean }`.

## Testing Strategy

**Unit**
- **U001-QUEUE-ORDER**: events in `seq` order, one hop per move, the dice step, sounds;
  the final state equals the session's.
- **U002-QUEUE-CATCH-UP**: a snapshot mid-animation; a long backlog; own plays.
- **U003-QUEUE-REDUCED-MOTION**: no step, no timer; every state at once.
- **U004-FLIGHTS**: moved and hit checkers' ids and centres, in both orientations.
- **U005-BOARD-MOTION**: the right elements animated once per motion (a spy on the
  platform's `animate`).
- **U006-SOUND-BOARD**: a fake `AudioContext`: nodes scheduled per cue, silence when off
  or missing, unlock resumes.
- **U007-PREFERENCES**: defaults, storage round trip, junk refused, storage that throws.

**Integration**
- **I001-ROOM-ANIMATED**: a bot's play shows hop by hop; the buttons wait; sounds play.
- **I002-ROOM-INSTANT**: reduced motion: the final state at once.
- **I003-SETTINGS**: speed and sound changed in the room, kept in storage.

## Risk Assessment

- **R001-JSDOM-NO-ANIMATE**: jsdom has no `Element.animate`: a platform shim in
  `src/test/setup.ts`; the real thing in the manual run.
- **R002-AUTOPLAY**: browsers start audio suspended; unlocked on the first press.
- **R003-SVG-TRANSFORMS**: CSS transforms on SVG groups use user units, which are
  checker diameters here; checked in Chromium and WebKit.

## Open Questions

- **Q001-NO-MOTION-PACKAGE**: Motion (approved) or the platform? **Decision:** the Web
  Animations API through one hook: hops, flights and tumbles are a few keyframes, and a
  package would add weight without removing code. Motion stays an option for later
  layout transitions.
- **Q002-QUEUE-OWNERSHIP**: **Decision:** one queue per room, built by the room's loader
  (the composition, TZ421), run by the room while mounted.
- **Q003-OWN-PLAYS-INSTANT**: **Decision:** the player's own moves stay instant (direct
  manipulation, with a sound); only events this page did not draw animate.
- **Q004-BACKLOG**: **Decision:** more than three events waiting → skip to the latest
  state: the board never lags far behind (a reconnect's catch-up).
- **Q005-SOUND-ON-BY-DEFAULT**: **Decision:** sound on, Normal speed, until the player
  changes them.
- **Q006-SPEEDS**: **Decision:** three named speeds; "instant" is reduced motion's.
