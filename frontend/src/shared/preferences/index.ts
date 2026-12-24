/**
 * The player's preferences on this device (BG-28, BG-42): the theme, how fast the board
 * animates, whether sound effects play, and the system's reduced-motion setting. Kept in
 * `localStorage`; nothing goes to the server (ADR-010).
 *
 * @packageDocumentation
 */

export type { FeelControlsProps } from "./FeelControls";
export { FeelControls } from "./FeelControls";
export type { AnimationSpeed, KeyValueStorage, PreferencesState } from "./preferences";
export {
  ANIMATION_SPEEDS,
  DEFAULT_PREFERENCES,
  Preferences,
  PREFERENCES_STORAGE_KEY,
  PREFERENCES_VERSION,
  speedFactor,
} from "./preferences";
export { prefersReducedMotion, usePrefersReducedMotion } from "./reduced-motion";
export { usePreferences } from "./use-preferences";
