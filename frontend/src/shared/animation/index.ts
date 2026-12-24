/**
 * The feel of the game (BG-28): `AnimationQueue`, which plays a session's events on the
 * board in `seq` order, and the hook that runs it while the board is shown.
 *
 * @packageDocumentation
 */

export type {
  AnimationQueueOptions,
  AnimationState,
  AnimationStep,
  AnimationTiming,
} from "./animation-queue";
export {
  AnimationQueue,
  DICE_MS,
  HIT_MS,
  HOP_MS,
  MAX_BACKLOG,
} from "./animation-queue";
export { useAnimationQueue } from "./use-animation-queue";
