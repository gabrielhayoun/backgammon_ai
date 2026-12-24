/**
 * Moving through a replay (BG-45): which frame a command reaches from the one shown. The
 * viewer only shows frames the server sent (ADR-003), so navigation works on the
 * frames' positions and on two marks the viewer reads off their events: where a turn is
 * over and where a game starts. It knows no rule of backgammon.
 *
 * @packageDocumentation
 */

/** What an event of the log says about the turn and the game it belongs to (Q004). */
export interface FrameMarks {
  /** The event starts a game (`game_started`). */
  readonly startsGame: boolean;
  /** The event ends a turn (`play_made`, `turn_passed`): the board has settled. */
  readonly endsTurn: boolean;
}

/** What a person can ask of the viewer: a jump to either end, or a step of some size. */
export type ReplayCommand =
  | { readonly kind: "start" }
  | { readonly kind: "end" }
  | {
      readonly kind: "step";
      readonly unit: "event" | "turn" | "game";
      readonly direction: "back" | "forward";
    };

function clamp(value: number, low: number, high: number): number {
  return Math.min(Math.max(value, low), high);
}

function isMarked(
  marks: readonly FrameMarks[],
  index: number,
  unit: "turn" | "game",
): boolean {
  const mark = marks[index];
  return unit === "turn" ? mark?.endsTurn === true : mark?.startsGame === true;
}

function stepMarked(
  marks: readonly FrameMarks[],
  from: number,
  unit: "turn" | "game",
  direction: "back" | "forward",
): number {
  const last = marks.length - 1;
  if (direction === "forward") {
    for (let index = from + 1; index <= last; index += 1) {
      if (isMarked(marks, index, unit)) {
        return index;
      }
    }
    return last;
  }
  for (let index = from - 1; index >= 0; index -= 1) {
    if (isMarked(marks, index, unit)) {
      return index;
    }
  }
  return 0;
}

/**
 * The frame a command reaches (Q004). One event is the next or previous frame. A turn
 * is over at its `play_made` or `turn_passed` event: forward goes to the next such
 * frame after the one shown, back to the last one before it, so stepping back from the
 * middle of a turn first reaches the end of the turn before. A game starts at its
 * `game_started` event, likewise. Where there is no such frame, a step goes to the end
 * it is heading for.
 *
 * @param marks - One entry per frame, in order.
 * @param index - The frame shown, from 0; one outside the replay counts as the nearest end.
 * @param command - What was asked.
 * @returns The index of the frame to show, always inside the replay (0 when it is empty).
 */
export function moveThrough(
  marks: readonly FrameMarks[],
  index: number,
  command: ReplayCommand,
): number {
  const last = marks.length - 1;
  if (last < 0) {
    return 0;
  }
  const from = clamp(index, 0, last);
  switch (command.kind) {
    case "start":
      return 0;
    case "end":
      return last;
    case "step":
      if (command.unit === "event") {
        return command.direction === "forward"
          ? Math.min(from + 1, last)
          : Math.max(from - 1, 0);
      }
      return stepMarked(marks, from, command.unit, command.direction);
  }
}

/**
 * Tells whether a command would move the viewer, for the controls that should say they
 * have nowhere to go.
 *
 * @param marks - One entry per frame.
 * @param index - The frame shown.
 * @param command - What would be asked.
 * @returns `true` when the command reaches another frame.
 */
export function canMoveThrough(
  marks: readonly FrameMarks[],
  index: number,
  command: ReplayCommand,
): boolean {
  return moveThrough(marks, index, command) !== index;
}

/**
 * The index of the frame a URL names. Frames are numbered from 1 as the server numbers
 * events (`seq`); a missing or out-of-range number means the nearest frame.
 *
 * @param frame - The `seq` in the URL, if any.
 * @param count - How many frames the replay has.
 * @returns An index from 0 to `count - 1` (0 for an empty replay).
 */
export function indexOfFrame(frame: number | null, count: number): number {
  if (frame === null || count <= 0) {
    return 0;
  }
  return clamp(Math.trunc(frame) - 1, 0, count - 1);
}

/**
 * The number a frame is given in the URL and in words: its position from 1.
 *
 * @param index - The frame's index.
 * @returns Its `seq`.
 */
export function frameOfIndex(index: number): number {
  return index + 1;
}
