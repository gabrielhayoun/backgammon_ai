import { useEffect, useEffectEvent } from "react";

import { type Shortcut, shortcutOf } from "./shortcuts";

/**
 * Listens to the document's key presses while the room is shown (TY714: a subscription
 * to the browser), and hands each shortcut to `onShortcut`; a shortcut it uses does not
 * reach the page (no letter typed, no scrolling).
 *
 * @param onShortcut - Does what a shortcut asks; returns whether it did anything.
 */
export function useShortcuts(onShortcut: (shortcut: Shortcut) => boolean): void {
  const handle = useEffectEvent((event: KeyboardEvent) => {
    const shortcut = shortcutOf(event);
    if (shortcut !== undefined && onShortcut(shortcut)) {
      event.preventDefault();
    }
  });
  useEffect(() => {
    const listener = (event: KeyboardEvent) => {
      handle(event);
    };
    document.addEventListener("keydown", listener);
    return () => {
      document.removeEventListener("keydown", listener);
    };
  }, []);
}
