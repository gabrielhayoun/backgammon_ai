import { z } from "zod";

import {
  BAR_PIP,
  type BoardPosition,
  type BoardTarget,
  type BoardView,
  CENTERED_CUBE,
  createBoardPosition,
  type DiceState,
  isSide,
  NO_DICE,
  OFF_PIP,
  type Side,
  toOtherSidePoint,
  toPointNumber,
} from "../../domain/board";
import { isThemePresetId, type ThemePresetId } from "../../domain/theme";

// The positions of a clip (BG-89): `backend/ai/scripts/clip_data.py` turns a recorded game
// into frames, and the page `dev/clip.html` draws them on the app's real board. This
// module reads a frame as the board wants it: a view (the checkers, the dice, the cube)
// and the two targets that the latest move touched, outlined. Nothing here works out a
// position: the engine did, in Python, and the frame holds the counts.

const SIDE = z.enum(["white", "black"]);
const FACE = z.union([
  z.literal(1),
  z.literal(2),
  z.literal(3),
  z.literal(4),
  z.literal(5),
  z.literal(6),
]);
const COUNTS = z.array(z.number().int().min(0));

/** What the page reads of a frame of the clip's data; the other fields are the composer's. */
export const CLIP_FRAME_SCHEMA = z.object({
  position: z.object({ white: COUNTS, black: COUNTS }),
  dice: z.object({ roller: SIDE, values: z.tuple([FACE, FACE]) }).nullable(),
  move: z
    .object({
      side: SIDE,
      start: z
        .number()
        .int()
        .min(OFF_PIP + 1)
        .max(BAR_PIP),
      end: z
        .number()
        .int()
        .min(OFF_PIP)
        .max(BAR_PIP - 1),
      hit: z.boolean(),
    })
    .refine((move) => move.end < move.start, "a checker only moves forward")
    .nullable(),
});

/** A frame, as the page reads it. */
export type ClipFrame = z.infer<typeof CLIP_FRAME_SCHEMA>;

/** The board's settings, from the page's URL. */
export interface ClipSettings {
  /** The built-in theme the board wears. */
  readonly preset: ThemePresetId;
  /** The side at the bottom of the board. */
  readonly viewer: Side;
  /** The board's width in CSS pixels, which is the picture's width at scale 1. */
  readonly width: number;
}

/** The settings that the URL leaves out. */
export const DEFAULT_CLIP_SETTINGS: ClipSettings = Object.freeze({
  preset: "midnight",
  viewer: "white",
  width: 1080,
});

/**
 * Reads the page's settings from its URL.
 *
 * @param search - The URL's query: `preset`, `viewer` and `width`.
 * @returns The settings; a parameter that is missing or not valid takes its default.
 */
export function parseClipSettings(search: string): ClipSettings {
  const parameters = new URLSearchParams(search);
  const preset = parameters.get("preset");
  const viewer = parameters.get("viewer");
  const width = Number(parameters.get("width"));
  return {
    preset: isThemePresetId(preset) ? preset : DEFAULT_CLIP_SETTINGS.preset,
    viewer: isSide(viewer) ? viewer : DEFAULT_CLIP_SETTINGS.viewer,
    width:
      Number.isInteger(width) && width >= 100 ? width : DEFAULT_CLIP_SETTINGS.width,
  };
}

/**
 * Reads a frame that came from outside the page.
 *
 * @param data - A frame of the clip's JSON.
 * @returns The frame.
 * @throws ZodError when it holds no position, or a dice or a move that no board has.
 */
export function parseClipFrame(data: unknown): ClipFrame {
  return CLIP_FRAME_SCHEMA.parse(data);
}

function toDice(dice: ClipFrame["dice"]): DiceState {
  return dice === null
    ? NO_DICE
    : { kind: "rolled", roller: dice.roller, values: dice.values };
}

/**
 * The view a frame draws: its position and dice, and the cube the game was played with
 * (the records are cubeless, so the cube stays in the middle at 1).
 *
 * @param frame - The frame.
 * @returns What the board shows.
 * @throws RangeError when the position is not one a board can hold.
 */
export function clipView(frame: ClipFrame): BoardView {
  const position: BoardPosition = createBoardPosition(frame.position);
  return { position, dice: toDice(frame.dice), cube: CENTERED_CUBE };
}

/**
 * The two places the latest move of a frame touched, to outline: where the checker left
 * and where it landed, or the bar's half and the tray for a hit and a bear-off.
 *
 * @param frame - The frame.
 * @param viewer - The side at the bottom: points are numbered from its side.
 * @returns The targets, none for a frame that holds no move.
 */
export function clipHighlights(frame: ClipFrame, viewer: Side): readonly BoardTarget[] {
  const { move } = frame;
  if (move === null) {
    return [];
  }
  const target = (pip: number): BoardTarget => {
    if (pip === BAR_PIP) {
      return { kind: "bar" };
    }
    if (pip === OFF_PIP) {
      return { kind: "off", side: move.side };
    }
    const point = toPointNumber(pip);
    return {
      kind: "point",
      point: move.side === viewer ? point : toOtherSidePoint(point),
    };
  };
  return [target(move.start), target(move.end)];
}
