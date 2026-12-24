import { useSyncExternalStore } from "react";

import type { ColorScheme } from "../../domain/theme";

const DARK_SCHEME_QUERY = "(prefers-color-scheme: dark)";

// Module-level functions keep the subscription stable across renders (TY714).
function subscribe(onChange: () => void): () => void {
  const query = window.matchMedia(DARK_SCHEME_QUERY);
  query.addEventListener("change", onChange);
  return () => {
    query.removeEventListener("change", onChange);
  };
}

function getSnapshot(): ColorScheme {
  return window.matchMedia(DARK_SCHEME_QUERY).matches ? "dark" : "light";
}

/**
 * Reads the system's light or dark setting, and re-renders when it changes.
 *
 * @returns `dark` when the system prefers a dark colour scheme, `light` otherwise.
 */
export function usePreferredColorScheme(): ColorScheme {
  return useSyncExternalStore(subscribe, getSnapshot);
}
