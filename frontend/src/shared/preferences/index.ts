/**
 * The player's preferences on this device (BG-28): how fast the board animates, whether
 * sound effects play, and the system's reduced-motion setting. Kept in `localStorage`
 * until preferences sync with the server in M3.
 *
 * @packageDocumentation
 */

export type { AnimationSpeed, Feel, KeyValueStorage } from "./feel-preferences";
export {
  ANIMATION_SPEEDS,
  DEFAULT_FEEL,
  FEEL_STORAGE_KEY,
  FeelPreferences,
  speedFactor,
} from "./feel-preferences";
export { prefersReducedMotion, usePrefersReducedMotion } from "./reduced-motion";
export { useFeel } from "./use-feel";
