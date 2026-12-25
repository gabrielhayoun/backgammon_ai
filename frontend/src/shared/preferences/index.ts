/**
 * The player's preferences on this device (BG-28, BG-42): the theme, how fast the board
 * animates, whether sound effects play, what the new-game page remembers (BG-68), and the
 * system's reduced-motion setting. Kept in
 * `localStorage`; nothing goes to the server (ADR-010).
 *
 * @packageDocumentation
 */

export type { FeelControlsProps } from "./FeelControls";
export { FeelControls } from "./FeelControls";
export type {
  NewGamePreferences,
  OpponentPreference,
  ScoringPreference,
} from "./new-game";
export { DEFAULT_NEW_GAME, parseNewGame } from "./new-game";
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
