/**
 * Replay navigation (BG-45): which frame a step, a jump or a URL reaches. Pure
 * TypeScript, and no rules of backgammon: the frames are the server's (ADR-003).
 *
 * @packageDocumentation
 */

export type { FrameMarks, ReplayCommand } from "./replay-navigation";
export {
  canMoveThrough,
  frameOfIndex,
  indexOfFrame,
  moveThrough,
} from "./replay-navigation";
