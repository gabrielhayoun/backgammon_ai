import { useStore } from "zustand";

import type { Preferences, PreferencesState } from "./preferences";

/**
 * Reads a slice of the player's preferences, and re-renders when it changes (TY712).
 *
 * @param preferences - The page's preferences.
 * @param select - Picks what the component renders, such as `(state) => state.theme`; a
 *   slice that is the same value as before does not re-render.
 * @returns The selected slice.
 */
export function usePreferences<Slice>(
  preferences: Preferences,
  select: (state: PreferencesState) => Slice,
): Slice {
  return useStore(preferences.store, select);
}
