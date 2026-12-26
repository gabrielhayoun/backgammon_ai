/**
 * The pure parts of the landing page's hero player (BG-76, TY715): what the player is
 * doing and which frame it shows (a reducer), how long each frame stays (`dwellMs`), and
 * the frame where a reduced-motion visitor finds it. Nothing here touches the board, the
 * clock or the DOM.
 *
 * @packageDocumentation
 */

import { DICE_MS, HIT_MS, HOP_MS } from "../../shared/animation";
import type { ReplayFrame } from "../../shared/match";

/** How long a roll stays after the dice have settled, in milliseconds. */
export const ROLL_BEAT_MS = 350;
/** How long a play stays after its last checker has landed. */
export const PLAY_BEAT_MS = 600;
/** How long any other event stays: the match being created, a game starting, a pass. */
export const EVENT_BEAT_MS = 600;
/** How long the match's last position stays before the hero starts again. */
export const END_HOLD_MS = 4000;
/** How long each position stays with reduced motion, where nothing moves between them. */
export const REDUCED_DWELL_MS = 1500;
/** The still position of reduced motion is the first play made after this many frames. */
export const STILL_AFTER = 24;

/** What the player does and shows. */
export interface HeroState {
  /** Whether the replay advances by itself. */
  readonly playing: boolean;
  /** The index of the frame shown, from 0. */
  readonly index: number;
  /** The index of the last frame: where the replay loops. */
  readonly last: number;
}

/** What can happen to the player. */
export type HeroAction =
  /** The visitor pressed Play. */
  | { readonly type: "play" }
  /** The visitor pressed Pause. */
  | { readonly type: "pause" }
  /** The frame has stayed long enough: show the next one, or start again. */
  | { readonly type: "tick" };

/**
 * The frame where a visitor who asked for reduced motion finds the hero: the position
 * after the first play made past {@link STILL_AFTER} frames, a game under way and not the
 * set-up; the last frame when the replay is shorter.
 *
 * @param frames - The recording's frames.
 * @returns A frame index.
 */
export function stillIndex(frames: readonly ReplayFrame[]): number {
  const found = frames.findIndex(
    (frame, index) => index >= STILL_AFTER && frame.event.type === "play_made",
  );
  return found === -1 ? Math.max(0, frames.length - 1) : found;
}

/**
 * Where the player starts: playing from the first frame, or, with reduced motion, paused
 * on a still position, waiting for the visitor to press Play (WCAG 2.2.2).
 *
 * @param frames - The recording's frames.
 * @param reducedMotion - Whether the visitor asked for reduced motion.
 * @returns The player's first state.
 */
export function initialHeroState(
  frames: readonly ReplayFrame[],
  reducedMotion: boolean,
): HeroState {
  const last = Math.max(0, frames.length - 1);
  return reducedMotion
    ? { playing: false, index: stillIndex(frames), last }
    : { playing: true, index: 0, last };
}

/**
 * The player's reducer: Play and Pause switch it, and a tick moves it to the next frame,
 * or from the last frame back to the first, so that the replay loops. A tick that arrives
 * while it is paused changes nothing.
 *
 * @param state - The player now.
 * @param action - What happened.
 * @returns The player after it, the same object when nothing changed.
 */
export function heroReducer(state: HeroState, action: HeroAction): HeroState {
  switch (action.type) {
    case "play":
      return state.playing ? state : { ...state, playing: true };
    case "pause":
      return state.playing ? { ...state, playing: false } : state;
    case "tick":
      return state.playing
        ? { ...state, index: state.index >= state.last ? 0 : state.index + 1 }
        : state;
  }
}

/** What sets how long a frame stays. */
export interface Dwell {
  /** The guest's animation speed as a factor of the base durations (1 is normal). */
  readonly factor: number;
  /** Whether the visitor asked for reduced motion: nothing moves, positions just change. */
  readonly reducedMotion: boolean;
  /** Whether the frame is the match's last. */
  readonly isLast: boolean;
}

/**
 * How long a frame stays on the board before the next one: the animation the queue plays
 * for it, which always ends in time, plus a beat to read it; the match's end holds longer.
 *
 * @param frame - The frame just shown.
 * @param dwell - The speed, the motion setting and whether it is the last frame.
 * @returns Milliseconds.
 */
export function dwellMs(frame: ReplayFrame, dwell: Dwell): number {
  const { factor, reducedMotion, isLast } = dwell;
  if (isLast) {
    return END_HOLD_MS * factor;
  }
  if (reducedMotion) {
    return REDUCED_DWELL_MS;
  }
  const { event } = frame;
  if (event.type === "opening_rolled" || event.type === "dice_rolled") {
    return (DICE_MS + ROLL_BEAT_MS) * factor;
  }
  if (event.type === "play_made") {
    const hops = event.moves.reduce(
      (total, move) => total + (move.hit ? HIT_MS : HOP_MS),
      0,
    );
    return (hops + PLAY_BEAT_MS) * factor;
  }
  return EVENT_BEAT_MS * factor;
}
