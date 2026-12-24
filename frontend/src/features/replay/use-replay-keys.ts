import { type RefObject, useEffect, useEffectEvent } from "react";

import type { ReplayCommand } from "../../domain/replay";
import { commandOfKey } from "./replay-keys";

/**
 * Listens to the key presses inside an element (TY714: a subscription to the browser)
 * and hands the ones that mean a replay command to `onCommand`; a key it uses does not
 * reach the page (no scrolling, no native step of the slider on top of it). The element
 * is the controls and the list of events, not the board, whose arrow keys move its own
 * focus (spec R002).
 *
 * @param element - The element whose key presses count; it must be mounted.
 * @param onCommand - Does what a command asks.
 */
export function useReplayKeys(
  element: RefObject<HTMLElement | null>,
  onCommand: (command: ReplayCommand) => void,
): void {
  const handle = useEffectEvent((event: KeyboardEvent) => {
    const command = event.defaultPrevented ? null : commandOfKey(event);
    if (command !== null) {
      event.preventDefault();
      onCommand(command);
    }
  });
  useEffect(() => {
    const target = element.current;
    if (target === null) {
      return undefined;
    }
    const listener = (event: KeyboardEvent) => {
      handle(event);
    };
    target.addEventListener("keydown", listener);
    return () => {
      target.removeEventListener("keydown", listener);
    };
  }, [element]);
}
