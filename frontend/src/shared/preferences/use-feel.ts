import { useStore } from "zustand";

import type { Feel, FeelPreferences } from "./feel-preferences";

/**
 * Reads the player's animation and sound preferences, and re-renders when they change.
 *
 * @param preferences - The page's preferences.
 * @returns The speed and whether sound effects play.
 */
export function useFeel(preferences: FeelPreferences): Feel {
  return useStore(preferences.store);
}
