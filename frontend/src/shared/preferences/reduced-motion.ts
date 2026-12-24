import { useSyncExternalStore } from "react";

const REDUCED_MOTION_QUERY = "(prefers-reduced-motion: reduce)";

// Module-level functions keep the subscription stable across renders (TY714).
function subscribe(onChange: () => void): () => void {
  const query = window.matchMedia(REDUCED_MOTION_QUERY);
  query.addEventListener("change", onChange);
  return () => {
    query.removeEventListener("change", onChange);
  };
}

/**
 * Reads the system's "reduce motion" setting now (TY725), for services that ask at the
 * moment they animate.
 *
 * @returns `true` when the system asks for reduced motion.
 */
export function prefersReducedMotion(): boolean {
  return window.matchMedia(REDUCED_MOTION_QUERY).matches;
}

/**
 * Reads the system's "reduce motion" setting, and re-renders when it changes.
 *
 * @returns `true` when the system asks for reduced motion.
 */
export function usePrefersReducedMotion(): boolean {
  return useSyncExternalStore(subscribe, prefersReducedMotion);
}
